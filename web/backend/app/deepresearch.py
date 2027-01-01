"""„Gründliche Recherche" (RG-10, Task 34): server-seitige Recherche-Jobs.

Der Kern-Unterschied zum /ask-Stream: die Recherche läuft in einem
Hintergrund-Thread WEITER, wenn der Client die Verbindung verliert —
Tab-Wechsel, App-Navigation, zugeklappter Laptop. Clients klemmen sich per
SSE wieder an (Replay aller bisherigen Events + live weiter); der fertige
Bericht steht zusätzlich persistent in ``deep_research_jobs`` (ratslotse.sqlite)
und überlebt damit auch App- und Server-Neustarts.

Ablauf eines Jobs (Phasen wie im Design 8a):
zerlegen → je Facette suchen → Dokumente lesen (Zusatzquellen je Kanal,
dann volle Vorlagen-Auszüge) → Bericht schreiben (Token-Stream) → done. Jeder
Rahmen trägt die Laufzeit (``elapsed``), die Fortschrittsrahmen eine geschätzte
Restzeit (``remaining``, s. ``remaining_seconds``). „Abbrechen" stoppt sofort vor
dem nächsten LLM-/Suchschritt; fertige Facetten bleiben als Material für
einen Teilbericht erhalten (Design 8c⑥).
"""
from __future__ import annotations

import json
import logging
import math
import threading
import time
from collections.abc import Sequence
from dataclasses import dataclass, field

from council.store import CouncilStore
from kern import features
from kern.store import Store

from .person_gate import EventMask

_log = logging.getLogger(__name__)

# Wie viele Treffer je Facette in den Pool gehen und wie viele Beschlüsse der
# Bericht maximal liest. 28 Kandidaten × bis zu 4000 Zeichen Vorlagen-Auszug
# passen bequem in das Kontextfenster des Berichts-Modells.
JE_FACETTE = 14
MAX_KANDIDATEN = 28
VOLLTEXT_TOP = 10          # so viele Kandidaten mit großem Vorlagen-Auszug …
VOLLTEXT_ZEICHEN = 4000
KURZTEXT_ZEICHEN = 800     # … der Rest mit kompaktem
TOKEN_BUENDEL = 150        # Token-Deltas zu Events bündeln (Replay bleibt schlank)

#: Presse im Bericht — weiter geöffnet als der „Aktuelles von der Stadt"-Block
#: der schnellen Antwort. Dessen Vorgaben (top_k=3, min_score=0.45) sind dort
#: richtig: Der Block soll nur erscheinen, wenn es wirklich Einschlägiges gibt.
#: Für einen Bericht, der 28 Beschlüsse und 24 Wortbeiträge liest, sind drei
#: Meldungen zu wenig — die Debatten wurden hier längst auf 12 geöffnet, die
#: Presse nie nachgezogen.
PRESSE_TOP = 10
PRESSE_MIN = 0.40
#: So viele Wortbeitrags-Kandidaten prüft der Cross-Encoder vor den 12 Plätzen
#: im Bericht. Bei 36 (Dreifaches) lagen die Aussagen der Verwaltung zum
#: Schlossplatz-Spielplatz auf Vektor-Rang 130 bis 277 und kamen nie hinein
#: (Gold-Test 30.09.2026); die Frage selbst zu betten (embeddings.py) holt zwei
#: von drei auf Rang 7 bis 45. 150 Paare kosten den Reranker Sekunden — der
#: Bericht läuft Minuten.
WORTBEITRAG_KANDIDATEN = 150
#: Wie viel eines Beitrags der Cross-Encoder liest (die Zusatzkanäle der
#: schnellen Frage: 150 Zeichen) und wie viele Debatten der Bericht bekommt.
#: Pienings Begründung (569 Zeichen, die Gründe hinten) fiel bei 150 unter den
#: Cutoff, mit 700 stand sie auf Rang 25 (Gold-Test 30.09.2026) — 24 Plätze
#: sind fast der Bericht-Deckel von 28 Beschlüssen.
WORTBEITRAG_PAIR_MAX = 700
DEBATTEN_TOP = 24
#: Stellen aus Anlagen im Bericht (Schalter `anlagen-stellen`): je Stelle rund
#: 900 Zeichen, zusammen etwa so viel wie die sechs Anlagen-Fundstellen vorher.
ANLAGEN_STELLEN = 8


def _hat_stellen_index(store) -> bool:
    """Ohne gebauten Index bleibt es beim alten Anlagen-Kanal."""
    from council import attachment_passages as ap
    return ap.has_index(store)
MAX_PARALLEL = 4           # globaler Deckel gleichzeitiger Recherchen
TAGES_KONTINGENT = 5       # je Konto (RG-10: „noch n von 5 heute")

#: Wartezeit vor der Fertig-Meldung. Zwei Dinge sollen in dieser Spanne noch
#: passieren dürfen: Ein Client, der gerade am Job hängt, verarbeitet das
#: ``done``-Event und meldet „gesehen"; und wer die App in genau dieser Sekunde
#: öffnet, sieht den Bericht, bevor das Banner kommt.
MELDE_VERZUG = 12
#: Ziel des Antippens: Auf der Frage-Seite holt sich der Client einen fertigen,
#: noch ungesehenen Bericht von selbst zurück (8d) — es braucht keine eigene
#: Job-Route.
MELDE_ZIEL = "/council?tab=decisions&mode=fragen"

# Wie in council.py: Reranker-Logits → ehrliche absolute Relevanz.
RERANK_BIAS = 1.5

# Restzeit bis zum ersten Satz des Berichts. Bis 11/2026 versprach die Karte
# „~ noch 30 Sek" — gemessen am 09.11.2026 waren es auf Prod 36 bis 58 s, auf
# dev (2 Kerne) 93 bis 106 s. Eine feste Zahl kann für beide nicht stimmen;
# deshalb misst der Job, wie schnell SEINE Teilfragen gehen, und schätzt den
# Rest daraus. Die Bausteine, gemessen an drei Läufen auf dev und den
# Suchschritten auf Prod:
#: Zerlegen (ein Modellaufruf) — auf beiden Servern rund 3 s.
DECOMPOSE_SECONDS = 3.0
#: Vom Start des Berichts bis zum ersten Satz — 5 bis 7 s, ein Modellaufruf.
FIRST_TEXT_SECONDS = 7.0
#: Je Teilfrage, solange noch keine gemessen ist (Prod ~4 s, dev ~10 s).
FACET_DEFAULT_SECONDS = 6.0
#: So viele Teilfragen nimmt die Schätzung vor der Zerlegung an.
FACETS_DEFAULT = 4
#: Die Zusatzquellen (Ratsdebatten, Presse, Anlagen) kosten etwa so viel wie
#: drei Teilfragen: dev 31 bis 35 s bei 9 bis 12 s je Teilfrage. Es ist
#: derselbe Reranker auf derselben Maschine, die Verhältnisse wandern mit.
EXTRAS_IN_FACETS = 3.0
#: Das Nachfassen (Schalter ``recherche-agentisch``): zwei bis fünf
#: Modellaufrufe und ein paar Suchen. Geschätzt, bis Messungen vorliegen.
AGENT_SECONDS = 30.0
#: Welcher Anteil der Zusatzquellen nach dem jeweiligen Kanal noch aussteht —
#: die Wortbeiträge sind der Löwenanteil (dev 25 von 33 s, Prod 10,6 von 12).
EXTRAS_LEFT_AFTER = {"press": 0.95, "speeches": 0.2, "attachments": 0.0}


@dataclass
class DeepJob:
    """Ein laufender (oder gestoppter, Teilbericht-fähiger) Job im Speicher."""
    id: str
    user_id: int
    question: str
    conversation_id: int | None = None
    #: Die letzten Gesprächsrunden (wie bei /ask), um Rückbezüge aufzulösen.
    verlauf: list[dict] = field(default_factory=list)
    #: Das Modell des Berichts — beim Einreichen aus den Rechten des Kontos
    #: bestimmt (``qa.deep_model_for``) und auch in der Job-Zeile vermerkt.
    #: ``None`` = ``qa.DEEP_MODEL``. Ein Teilbericht nach Stopp schreibt mit
    #: demselben Modell wie der Job, zu dem er gehört.
    model: str | None = None
    #: Lief der Job mit dem Recht ``premium_models``? Geht mit dem
    #: ``done``-Ereignis an den Client, der daraus den Hinweis im Bericht macht.
    premium: bool = False
    #: Fasst die Recherche nach (``council/research_agent.py``)? Beim
    #: Einreichen aus dem Schalter ``recherche-agentisch`` gesetzt; ein Messlauf
    #: setzt es selbst. ``agent_model``: ``None`` = Vorgabe des Moduls.
    agent: bool = False
    agent_model: str | None = None
    #: Report from blocks in one call (``council/report_plan.py``) — set on
    #: submit for Recherche Plus with the switch ``recherche-bausteine``.
    blocks: bool = False
    agent_done: bool = False
    #: Eigenständige Fassung der Frage — wird zu Beginn des Laufs aus Frage +
    #: Verlauf gebildet. Leer, solange (oder wenn) nichts aufzulösen war.
    recherche_frage: str = ""
    events: list[dict] = field(default_factory=list)
    #: Keeps the names of locked people out (``kern/person_lock.py``).
    mask: EventMask = field(init=False)
    cond: threading.Condition = field(default_factory=threading.Condition)
    done: bool = False
    stop: threading.Event = field(default_factory=threading.Event)
    # Nach einem Stopp: alles Nötige, um auf Wunsch noch den Teilbericht zu
    # schreiben (Design 8c⑥ „Teilbericht zeigen").
    material: dict | None = None
    facetten_fertig: int = 0
    facetten_gesamt: int = 0
    #: Decisions found so far, over all sub-questions.
    found: int = 0
    #: Wie viele Clients gerade per SSE am Job hängen — entscheidet, ob es zum
    #: Schluss eine Push-Meldung gibt (wer zusieht, braucht kein Banner).
    zuschauer: int = 0
    #: Einmal melden, nicht je Anlauf (Teilbericht nach Stopp, Fehler nach
    #: Teilbericht …).
    gemeldet: bool = False
    #: Für die Restzeit: Start des Jobs, Zeitpunkt der Zerlegung und die
    #: gemessene Dauer je Teilfrage (``None``, solange keine fertig ist).
    start: float = field(default_factory=time.monotonic)
    facets_started: float | None = None
    per_facet: float | None = None

    def __post_init__(self) -> None:
        self.mask = EventMask(self.question)

    @property
    def suchfrage(self) -> str:
        """Womit gesucht, zerlegt und berichtet wird: bei einer Anschlussfrage
        die aufgelöste Fassung, sonst die getippte. ``question`` bleibt daneben
        stehen — sie ist, was der Mensch geschrieben hat, und gehört so in
        Anzeige, Gesprächs-Turn und DB."""
        return self.recherche_frage or self.question


_registry: dict[str, DeepJob] = {}
_reg_lock = threading.Lock()


def _emit(job: DeepJob, event: dict) -> None:
    # Jeder Rahmen außer den Text-Häppchen trägt, wie lange der Job schon
    # läuft (``elapsed``, Sekunden). Damit zeigt die Karte auch nach dem
    # Wiederverbinden die echte Laufzeit statt bei null anzufangen.
    if event.get("type") != "token":
        event = {**event, "elapsed": round(time.monotonic() - job.start, 1)}
    with job.cond:
        job.events += job.mask(event)
        job.cond.notify_all()


def remaining_seconds(job: DeepJob, step: str, extras_left: float = 1.0) -> int:
    """Geschätzte Sekunden, bis der Bericht zu erscheinen beginnt.

    Die Schätzung rechnet in Teilfragen: Sobald eine fertig ist, kennt der Job
    das Tempo dieses Servers, und die übrigen Schritte skalieren damit (s. die
    Konstanten oben). ``extras_left`` ist der Anteil der Zusatzquellen, der
    noch aussteht.
    """
    d = job.per_facet or FACET_DEFAULT_SECONDS
    extras = EXTRAS_IN_FACETS * d
    if step == "zerlegen":
        rest = DECOMPOSE_SECONDS + FACETS_DEFAULT * d + extras + FIRST_TEXT_SECONDS
    elif step == "suchen":
        left = max(0, job.facetten_gesamt - job.facetten_fertig)
        rest = left * d + extras + FIRST_TEXT_SECONDS
    elif step == "lesen":
        rest = extras * extras_left + FIRST_TEXT_SECONDS
    else:
        rest = FIRST_TEXT_SECONDS
    if job.agent and not job.agent_done and step != "schreiben":
        rest += AGENT_SECONDS
    return round(rest)


def _finish(job: DeepJob) -> None:
    with job.cond:
        job.done = True
        job.cond.notify_all()


def get_job(job_id: str) -> DeepJob | None:
    with _reg_lock:
        return _registry.get(job_id)


def laufende_jobs(user_id: int | None = None) -> int:
    with _reg_lock:
        return sum(1 for j in _registry.values()
                   if not j.done and (user_id is None or j.user_id == user_id))


#: Plätze, die ein Start gerade belegt, bevor sein Job in ``_registry`` steht.
#: Zwischen der Prüfung und dem Anlegen liegt ein Modell-Aufruf (die Analyse
#: der Frage, bis zu 8 s). Ohne Reservierung sahen 40 gleichzeitige Starts
#: desselben Kontos alle „0 laufend, 0 heute" und liefen alle los — vorbei am
#: Tageskontingent, an „eine je Konto" und am globalen Deckel
#: (Sicherheitsprüfung 10/2026, F5).
_reserviert: dict[int, int] = {}


def platz_reservieren(user_id: int) -> str | None:
    """Einen Recherche-Platz belegen. ``None`` heißt: belegt, bitte
    ``platz_freigeben`` aufrufen, sobald der Job registriert ist (oder der
    Start scheitert). Sonst der Grund der Ablehnung: ``"konto"`` (läuft schon
    eine) oder ``"voll"`` (globaler Deckel)."""
    with _reg_lock:
        laufend = [j for j in _registry.values() if not j.done]
        eigene = sum(1 for j in laufend if j.user_id == user_id) + _reserviert.get(user_id, 0)
        if eigene >= 1:
            return "konto"
        if len(laufend) + sum(_reserviert.values()) >= MAX_PARALLEL:
            return "voll"
        _reserviert[user_id] = _reserviert.get(user_id, 0) + 1
        return None


def platz_freigeben(user_id: int) -> None:
    with _reg_lock:
        rest = _reserviert.get(user_id, 0) - 1
        if rest > 0:
            _reserviert[user_id] = rest
        else:
            _reserviert.pop(user_id, None)


def material_vollstaendig(job: DeepJob) -> bool:
    """Waren beim Stopp schon ALLE Facetten fertig? Dann ist ein
    „Teilbericht" in Wahrheit der ganze Bericht — und zählt wie einer (F17)."""
    return job.facetten_gesamt > 0 and job.facetten_fertig >= job.facetten_gesamt


def laufende_ids() -> list[str]:
    """IDs der Recherchen, deren Thread in DIESEM Prozess noch läuft."""
    with _reg_lock:
        return [k for k, j in _registry.items() if not j.done]


def registry_aufraeumen(max_fertige: int = 50) -> None:
    """Fertige Jobs irgendwann aus dem Speicher werfen — die Wahrheit liegt
    ohnehin in der DB; hier geht es nur um den Replay laufender Sitzungen."""
    with _reg_lock:
        fertige = [k for k, j in _registry.items() if j.done]
        for k in fertige[:-max_fertige] if len(fertige) > max_fertige else []:
            del _registry[k]


def sse_events(job: DeepJob, ab: int = 0):
    """Alle Events ab Index ``ab`` — erst Replay, dann live bis zum Ende.
    Niemals unter gehaltenem Lock yielden (der Consumer kann beliebig
    langsam sein); Keepalive-Kommentare halten Proxies bei Laune."""
    i = max(0, ab)
    with job.cond:
        job.zuschauer += 1
    try:
        while True:
            with job.cond:
                while i >= len(job.events) and not job.done:
                    if not job.cond.wait(timeout=15):
                        break  # Timeout → Keepalive senden
                batch = job.events[i:]
                i += len(batch)
                fertig = job.done and i >= len(job.events)
            if batch:
                for e in batch:
                    yield "data: " + json.dumps(e, ensure_ascii=False) + "\n\n"
            elif not fertig:
                yield ": ping\n\n"
            if fertig:
                return
    finally:
        # Auch bei Verbindungsabbruch (GeneratorExit) — sonst zählte ein
        # weggeklappter Laptop für immer als Zuschauer und die Meldung bliebe
        # aus, genau wenn sie gebraucht wird.
        with job.cond:
            job.zuschauer = max(0, job.zuschauer - 1)


def start_job(job: DeepJob, ratslotse_db: str, council_db: str) -> None:
    """Job registrieren und den Recherche-Thread starten."""
    with _reg_lock:
        _registry[job.id] = job
    threading.Thread(target=_run, args=(job, ratslotse_db, council_db),
                     daemon=True, name=f"deep-{job.id}").start()


#: How long the request for a partial report waits for the thread to reach the
#: stop: one sub-question or one source, no more is begun after a stop.
STOP_WAIT_SECONDS = 15


def wait_for_stop(job: DeepJob, timeout: float = STOP_WAIT_SECONDS) -> bool:
    """The clients offer the partial report as soon as the stop is accepted,
    the thread notices the stop a little later."""
    with job.cond:
        return job.cond.wait_for(lambda: job.done, timeout=timeout)


class _Stopped(Exception):
    """Skips a source that has not been read yet."""


def _unless_stopped(job: DeepJob) -> None:
    if job.stop.is_set():
        raise _Stopped


def teilbericht_starten(job: DeepJob, ratslotse_db: str, council_db: str) -> bool:
    """Nach einem Stopp: aus dem gesicherten Material doch noch den
    (Teil-)Bericht schreiben. False, wenn kein Material da ist."""
    if job.material is None or not job.material.get("candidates"):
        return False
    with job.cond:
        job.done = False
        # The app leaves the stream when it stops a research and comes back
        # where it left: it would read the old „gestoppt“ first and leave again.
        # Replaced in place, so that every counter of a client stays valid.
        for i, event in enumerate(job.events):
            if event.get("type") == "gestoppt":
                job.events[i] = {"type": "phase", "phase": "schreiben",
                                 "remaining": remaining_seconds(job, "schreiben"),
                                 "elapsed": event.get("elapsed")}
    job.stop.clear()
    threading.Thread(target=_schreiben_und_abschliessen,
                     args=(job, ratslotse_db, council_db, True),
                     daemon=True, name=f"deep-part-{job.id}").start()
    return True


def _melde_text(status: str, question: str) -> tuple[str, str]:
    """Titel und Text der Fertig-Meldung. Die Frage steht im Text, nicht im
    Titel: Auf dem Sperrbildschirm ist der Titel fett und kurz, die Frage darf
    umbrechen — und ohne sie wüsste bei zwei Recherchen am Tag niemand, welche
    gemeint ist."""
    kurz = question.strip()
    if len(kurz) > 120:
        kurz = kurz[:119].rsplit(" ", 1)[0] + " …"
    zitat = "„" + kurz + "“"
    if status == "fehler":
        return ("Recherche fehlgeschlagen",
                f"{zitat} — der Versuch zählt nicht gegen dein Tageskontingent.")
    if status == "teilbericht":
        return ("Teilbericht ist fertig", zitat)
    return ("Deine Recherche ist fertig", zitat)


def melden(job: DeepJob, ratslotse_db: str, status: str) -> None:
    """Fertig-Meldung anstoßen — verzögert und nur, wenn niemand zusieht.

    Wer den Bericht gerade vor sich hat, bekommt kein Banner über den eigenen
    Text (Tims Vorgabe). „Niemand sieht zu" heißt hier zweierlei, und beides
    muss zutreffen: kein SSE-Client mehr am Job **und** der Bericht ist nicht
    als gesehen gemeldet. Die zweite Bedingung ist die belastbarere — eine
    schlafende App kann ihre Verbindung noch offen halten, ohne dass jemand
    hinschaut, aber „gesehen" meldet der Client nur bei sichtbarem Tab.
    """
    if job.gemeldet:
        return
    job.gemeldet = True
    t = threading.Timer(MELDE_VERZUG, _melden_jetzt, args=(job, ratslotse_db, status))
    t.daemon = True   # ein Neustart soll nicht auf die Meldung warten
    t.name = f"deep-melden-{job.id}"
    t.start()


def _melden_jetzt(job: DeepJob, ratslotse_db: str, status: str) -> None:
    from kern import delivery

    try:
        if job.zuschauer > 0:
            return
        # Ohne APNs/FCM (Web-only-Deployment, Tests) gibt es nichts zu melden —
        # dann auch keine DB anfassen.
        if not delivery.push_ready():
            return
        store = Store(ratslotse_db, einmal=True)
        try:
            row = store.deep_job_get(job.id, job.user_id)
            if not row or row.get("seen"):
                return
            owner = store.get_owner_delivery(job.user_id)
        finally:
            # Vor dem Versand schließen: send_push räumt abgelaufene Tokens über
            # eine eigene Verbindung ab, und zwei offene Handles auf dieselbe
            # Datei sind unnötig.
            store.close()
        if not owner:
            return
        title, text = _melde_text(status, job.suchfrage)
        if delivery.push_quittung(owner, title, text, MELDE_ZIEL):
            _log.info("deep %s: Fertig-Meldung an Konto %s (%s)", job.id, job.user_id, status)
    except Exception:  # noqa: BLE001 — eine Meldung darf nichts umbringen
        _log.exception("deep %s: Fertig-Meldung fehlgeschlagen", job.id)


def _quellen_payload(m: dict, cited: list[int]) -> dict:
    """Der persistierte Quellen-Block — deckungsgleich mit dem sources-Event,
    damit der Client einen fertigen Job identisch rendern kann."""
    return {"sources": m["sources"], "press_releases": m["presse_kompakt"],
            "debates": m["debatten_kompakt"], "planning_procedures": m["planning_procedures"],
            "attachments": m.get("anlagen_kompakt", []),
            "facets": m["facet_names"], "facets_done": m["facets_done"],
            "documents_read": m["documents_read"], "period": m["period"], "cited": cited,
            # Worauf sich der Bericht bezieht (bei Anschlussfragen die
            # aufgelöste Fassung): Ein aus der DB wiederhergestellter Turn
            # soll denselben Schlüssel tragen wie der live gezeigte.
            "context": m.get("context"),
            # The report as blocks (Recherche Plus) — a reopened report is drawn the same way.
            "bausteine": m.get("bausteine")}


def _notizen(result) -> dict | None:
    """Das Ergebnis des Nachfassens fürs Material — ``None`` ohne Schleife."""
    if result is None:
        return None
    from council import research_agent
    return {"block": research_agent.notes_block(result), "findings": result.findings,
            "open": result.open, "calls": result.calls, "rounds": result.rounds,
            "log": result.log, "before": result.before, "error": result.error}


def _material(job: DeepJob, store: CouncilStore, facetten: list[dict], candidates: list[dict], *,
              presse: Sequence[dict] = (), debatten: Sequence[dict] = (),
              anlagen: Sequence[dict] = (), geld: dict | None = None,
              planungen: Sequence[dict] = (), aktuelle_vorlagen: Sequence[dict] = (),
              notizen: dict | None = None) -> dict:
    """What the report is written from, and what the client shows as sources.
    After a stop during the search only the decisions are there."""
    from council import qa
    # Runtime-Import statt Modul-Import: routers.council importiert dieses
    # Modul — zur Laufzeit ist der Router längst geladen, beim Modul-Import
    # wäre es ein Zirkel.

    from .routers.council import _qa_source

    years = sorted({str(c.get("session_date") or "")[:4]
                    for c in candidates if c.get("session_date")})
    return {
        "candidates": candidates, "press_releases": list(presse), "debates": list(debatten),
        "money": geld or {}, "planning_procedures": list(planungen), "attachments": list(anlagen),
        "aktuelle_vorlagen": list(aktuelle_vorlagen),
        "facet_names": [f["name"] for f in facetten],
        "facets_done": job.facetten_fertig,
        "documents_read": (len(candidates) + len(debatten) + len(presse) + len(anlagen)
                           + len(aktuelle_vorlagen)),
        "period": f"{years[0]}–{years[-1]}" if len(years) > 1 else (years[0] if years else ""),
        "context": job.suchfrage,
        # Die Notizen des Nachfassens: als Block für den Berichts-Prompt
        # und roh für den Messlauf (scripts/eval_deep_gold.py).
        "notes": notizen,
        # Der Aktenstand wie bei /ask (``qa.aktenstand``): Ohne ihn las der
        # Bericht einen Beschluss von 2018 als Gegenwart (Review 05.10.2026).
        "records_state": qa.aktenstand(store, candidates),
        "sources": [_qa_source(c) for c in candidates],
        "presse_kompakt": [{"title": p.get("title"), "url": p.get("url"),
                            "date": p.get("date"),
                            "excerpt": (p.get("auszug") or "")[:600]}
                           for p in presse],
        "debatten_kompakt": [{"speaker": d.get("speaker"), "party": d.get("party"),
                              "art": d.get("art"), "top": d.get("top"),
                              "excerpt": (d.get("text") or "")[:2000],
                              "committee": d.get("committee"),
                              "date": d.get("session_date"),
                              "minutes_url": d.get("minutes_url"),
                              "minutes_page": d.get("page")} for d in debatten],
        "anlagen_kompakt": [{"nr": a.get("nr"), "label": a.get("label"),
                             "url": a.get("url"),
                             "template_number": a.get("template_number"),
                             "template_title": a.get("template_title"),
                             "excerpt": (a.get("citation") or "")[:220]}
                            for a in anlagen],
    }


def _emit_sources(job: DeepJob, m: dict) -> None:
    _emit(job, {"type": "sources", "mode": "research", "qtype": "deep",
                "question": job.suchfrage, "sources": m["sources"],
                "press_releases": m["presse_kompakt"], "debates": m["debatten_kompakt"],
                "attachments": m["anlagen_kompakt"],
                "planning_procedures": m["planning_procedures"],
                "documents_read": m["documents_read"], "period": m["period"]})


def _read_templates(job: DeepJob, store: CouncilStore, candidates: list[dict]) -> None:
    """Partial votes and the reasoning of the templates, into the candidates."""
    # Änderungs- und GO-Anträge gehören zum Beschluss (wie in /ask).
    try:
        teile = store.subvotes_of(candidates)
        for c in candidates:
            if teile.get(c["id"]):
                c["subvotes"] = teile[c["id"]]
    except Exception:  # noqa: BLE001 — Zusatz, nie Blocker
        _log.exception("deep %s: Teilabstimmungen nicht geladen", job.id)
    try:
        from council import vorlagen as vorlagen_mod
        texts = store.vorlage_texts_for([c.get("template_number") or "" for c in candidates])
        for i, c in enumerate(candidates):
            t = texts.get((c.get("template_number") or "").strip())
            if t:
                grenze = VOLLTEXT_ZEICHEN if i < VOLLTEXT_TOP else KURZTEXT_ZEICHEN
                c["vorlage_excerpt"] = vorlagen_mod.excerpt(t, grenze)
            # Was das Nachfassen in der Vorlage nachgelesen hat, steht oft
            # hinter dem Auszug (die Zahl auf Seite drei) — also dazu.
            if c.get("passage") and c["passage"][:80] not in (c.get("vorlage_excerpt") or ""):
                c["vorlage_excerpt"] = ((c.get("vorlage_excerpt") or "")
                                        + " … WEITER HINTEN IN DER VORLAGE: " + c["passage"]).strip()
    except Exception:  # noqa: BLE001 — Auszüge sind Kür, nie Blocker
        pass


def _keep_finished_facets(job: DeepJob, store: CouncilStore, facetten: list[dict],
                          beste: dict[int, float]) -> None:
    """After a stop during the search: the hits of the finished facets become
    the material of the partial report the client offers."""
    from council import qa

    if not beste:
        return
    try:
        best = sorted(beste.items(), key=lambda kv: -kv[1])[:MAX_KANDIDATEN]
        candidates = store.get_decisions_by_ids([did for did, _ in best])
        qa.markiere_veraltete(store, candidates)
        _read_templates(job, store, candidates)
        job.material = _material(job, store, facetten, candidates)
        _emit_sources(job, job.material)
    except Exception:  # noqa: BLE001 — a stop must always come through
        _log.exception("deep %s: Material nach Stopp nicht gesichert", job.id)


def _run(job: DeepJob, ratslotse_db: str, council_db: str) -> None:
    """Der komplette Recherche-Ablauf. Läuft im eigenen Thread mit eigenen
    DB-Verbindungen (SQLite-Objekte sind nicht thread-übergreifend nutzbar)."""
    from council import qa
    store = CouncilStore(council_db, einmal=True)
    try:
        # ---- Phase 1: zerlegen -------------------------------------------
        _emit(job, {"type": "phase", "phase": "zerlegen", "remaining": remaining_seconds(job, "zerlegen")})
        # Anschlussfragen tragen ihr Thema nicht im Text („Nochmal bitte
        # ausführlich"). Ohne diesen Schritt zerlegte das Modell genau diesen
        # Satz und recherchierte am Thema vorbei — wie /ask liefert die
        # Analyse die eigenständige Fassung (Tims Befund 30.08.2026).
        if job.verlauf:
            try:
                job.recherche_frage = (qa.analyse_query(job.question, verlauf=job.verlauf)
                                       .get("question") or "").strip()
            except Exception:  # noqa: BLE001 — schlimmstenfalls die Originalfrage
                _log.warning("deep %s: Frage-Auflösung scheiterte", job.id, exc_info=True)
            if job.recherche_frage and job.recherche_frage != job.question:
                _log.info("deep %s: Anschlussfrage aufgelöst → %r", job.id, job.recherche_frage)
        facetten = qa.deep_zerlege(job.suchfrage)
        job.facetten_gesamt = len(facetten)
        job.facets_started = time.monotonic()
        _emit(job, {"type": "facets", "facets": [f["name"] for f in facetten],
                    "remaining": remaining_seconds(job, "suchen")})

        # ---- Phase 2: je Facette suchen ----------------------------------
        try:
            from council import embeddings as emb
        except Exception:  # noqa: BLE001 — ohne fastembed keine Recherche
            emb = None
        # Akkuratheits-Paket: Entitäts-Anker der HAUPTfrage in jede
        # Facetten-Suche, Frische-Bonus bei Sachstands-Formulierung.
        anker = qa.anker_ids_fuer(store, job.suchfrage)
        frisch = qa.recency_intent(job.suchfrage)
        beste: dict[int, float] = {}
        for f in facetten:
            if job.stop.is_set():
                _keep_finished_facets(job, store, facetten, beste)
                _gestoppt(job, ratslotse_db)
                return
            hits: list[tuple[int, float]] = []
            if emb is not None:
                try:
                    hits = emb.hybrid_search(store, f["question"], f["terms"],
                                             top_k=JE_FACETTE, pool=45,
                                             anker_ids=anker, recency=frisch)
                except Exception:  # noqa: BLE001 — eine kaputte Facette killt nicht den Job
                    _log.warning("deep %s: Facette %r ohne Treffer (Suche scheiterte)",
                                 job.id, f["name"], exc_info=True)
            neu = 0
            for did, s in hits:
                if did not in beste:
                    neu += 1
                    beste[did] = s
                elif s > beste[did]:
                    beste[did] = s
            job.facetten_fertig += 1
            job.found = len(beste)
            job.per_facet = (time.monotonic() - (job.facets_started or job.start)) / job.facetten_fertig
            _emit(job, {"type": "facette", "name": f["name"], "treffer": len(hits),
                        "neu": neu, "fertig": job.facetten_fertig,
                        "gesamt": job.facetten_gesamt, "remaining": remaining_seconds(job, "suchen")})

        geordnet = sorted(beste.items(), key=lambda kv: -kv[1])[:MAX_KANDIDATEN]
        candidates = store.get_decisions_by_ids([did for did, _ in geordnet])
        direkte = qa.direkte_vorlagen(store, job.suchfrage, job.question)
        direkte_ids = [i for d in direkte for i in d.get("decision_ids") or []]
        if direkte_ids:
            have = {c["id"] for c in candidates}
            nachgeladen = store.get_decisions_by_ids(
                [i for i in dict.fromkeys(direkte_ids) if i not in have])
            by_id = {c["id"]: c for c in candidates + nachgeladen}
            vorn = [by_id[did] for did in dict.fromkeys(direkte_ids) if did in by_id]
            vorn_set = {c["id"] for c in vorn}
            candidates = vorn + [c for c in candidates if c["id"] not in vorn_set]
        qa.markiere_veraltete(store, candidates)
        score = dict(geordnet)
        for c in candidates:
            logit = score.get(c["id"])
            c["score"] = (round(1.0 / (1.0 + math.exp(-(logit + RERANK_BIAS))), 3)
                          if logit is not None else None)

        # Zusatzkanäle wie im /ask-Pfad — Debatten hier breiter (DEBATTEN_TOP),
        # der Bericht hat einen eigenen Debatten-Abschnitt.
        begriffe_alle = " ".join(dict.fromkeys(
            " ".join(f["terms"] for f in facetten).split()))[:300]
        presse_rows: list[dict] = []
        debatten_rows: list[dict] = []
        anlagen_rows: list[dict] = []
        anlagen_stellen = features.an("anlagen-stellen") and _hat_stellen_index(store)
        # Ab hier lief die Karte bis 11/2026 auf „Teilfragen durchsuchen" weiter,
        # obwohl alle fertig waren — auf dev eine halbe Minute ohne ein
        # sichtbares Zeichen, auf Prod gut zehn Sekunden. Die Zusatzquellen sind
        # deshalb ein eigener Schritt mit je einem Rahmen pro Kanal. „lesen"
        # statt einer neuen Phase: Die ausgelieferte App kennt nur die vier,
        # und „Dokumente lesen" beschreibt diesen Schritt richtig.
        channels = list(EXTRAS_LEFT_AFTER) if emb is not None else []
        _emit(job, {"type": "phase", "phase": "lesen", "channels": channels,
                    "remaining": remaining_seconds(job, "lesen")})

        def channel_done(name: str, hits: int) -> None:
            _emit(job, {"type": "channel", "name": name, "hits": hits,
                        "remaining": remaining_seconds(job, "lesen", EXTRAS_LEFT_AFTER[name])})

        if emb is not None:
            try:
                _unless_stopped(job)
                # Volltext statt Begriffsliste, und breiter als der UI-Block:
                # siehe PRESSE_TOP.
                hits_p = emb.search_presse(store, job.suchfrage, job.suchfrage,
                                           top_k=PRESSE_TOP, min_score=PRESSE_MIN)
                presse_rows = store.presse_by_ids([pid for pid, _ in hits_p])
            except Exception:  # noqa: BLE001 — Zusatz, nie Blocker
                pass
            channel_done("press", len(presse_rows))
            try:
                _unless_stopped(job)
                hits_w = emb.search_wortbeitraege(store, job.suchfrage, begriffe_alle, top_k=DEBATTEN_TOP,
                                                 kandidaten=WORTBEITRAG_KANDIDATEN,
                                                 pair_max=WORTBEITRAG_PAIR_MAX,
                                                 alt_vor=qa.alte_reden_grenze(job.suchfrage))
                debatten_rows = store.wortbeitraege_by_ids([wid for wid, _ in hits_w])
                # Aussprache zu den Top-Beschlüssen dazu (wie in /ask): Der
                # Bericht zitiert die Station ohnehin — dann gehört ihre
                # Debatte dazu, auch wenn sie Fachsprache spricht.
                have = {d["id"] for d in debatten_rows}
                debatten_rows += [w for w in store.wortbeitraege_zu_beschluessen(
                    candidates[:10], max_gesamt=8) if w["id"] not in have]
                qa.parteien_aufloesen(store, debatten_rows)
            except Exception:  # noqa: BLE001
                pass
            channel_done("speeches", len(debatten_rows))
            # Plan „Akte“, Phase 3 (Schalter `akten-suche`): dieselbe Ergänzung
            # aus der Akte des Vorgangs wie in /ask — neueste Beschlüsse,
            # passende Wortbeiträge samt jüngster Aussagen der Verwaltung,
            # neueste Pressemitteilungen (council/akte_suche.py).
            akte: dict | None = None
            if features.an("akten-suche") and candidates and not job.stop.is_set():
                try:
                    from council import akte_suche
                    if direkte or not akte_suche.sammlungsfrage(job.suchfrage):
                        akte = akte_suche.material(store, job.suchfrage, candidates)
                        if akte.get("curated"):
                            from council import themenakten as _themenakten

                            d_key = str((akte.get("akte") or {}).get("curated_dossier") or "")
                            presse_rows, candidates, debatten_rows = _themenakten.filter_foreign_context(
                                d_key, job.suchfrage,
                                press=presse_rows,
                                decisions=candidates,
                                speeches=debatten_rows,
                                keep_decision_ids=set(akte.get("all_decision_ids") or ()),
                                keep_press_ids={int(p["id"]) for p in akte["press"]},
                                keep_speech_ids={int(w["id"]) for w in akte["speeches"]},
                            )
                        have = {c["id"] for c in candidates}
                        candidates += [d for d in akte["decisions"]
                                       if d["id"] not in have][:akte_suche.BESCHLUESSE]
                        if akte.get("curated"):
                            # Kuratierte Kernbeschlüsse nach vorn sichern, damit
                            # sie in der Recherche nicht hinter dem Kandidaten-Deckel liegen.
                            cur_ids = {d["id"] for d in akte["decisions"][:akte_suche.BESCHLUESSE]}
                            by_id = {c["id"]: c for c in candidates}
                            promoted = [by_id[d["id"]] for d in akte["decisions"][:akte_suche.BESCHLUESSE]
                                        if d["id"] in by_id]
                            rest = [c for c in candidates if c["id"] not in cur_ids]
                            candidates = promoted + rest
                        have = {d["id"] for d in debatten_rows}
                        neu = [w for w in akte["speeches"] if w["id"] not in have]
                        qa.parteien_aufloesen(store, neu)
                        debatten_rows += neu
                        kurat_auszug = {
                            p["id"]: p["auszug_kuratiert"]
                            for p in akte["press"] if p.get("auszug_kuratiert")
                        }
                        if kurat_auszug:
                            for p in presse_rows:
                                if p["id"] in kurat_auszug:
                                    p["auszug_kuratiert"] = kurat_auszug[p["id"]]
                        have = {p["id"] for p in presse_rows}
                        presse_rows += [p for p in akte["press"] if p["id"] not in have]
                except Exception:  # noqa: BLE001 — die Akte ist Zusatz, nie Blocker
                    _log.exception("Akte nicht geladen")
            # Alte Reden bei Fragen ohne Rückblick nach hinten und gedeckelt (wie /ask).
            if not (akte and akte.get("curated")
                    and "vorgeschichte" in ((akte.get("akte") or {}).get("subtopics") or ())):
                debatten_rows = qa.alte_reden_hinten(debatten_rows, qa.alte_reden_grenze(job.suchfrage))
            # Beleg nachlesbar machen: PDF-URL des Protokolls je Beitrag
            # (deckungsgleich mit /ask, damit beide Wege gleich rendern).
            qa.protokolle_verlinken(store, debatten_rows)
            try:
                _unless_stopped(job)
                # Task 33: Anlagen (Gutachten, Konzepte). Die schnelle Frage
                # nutzt denselben Kanal inzwischen gezielt über ihren Plan.
                if anlagen_stellen:
                    # Schalter `anlagen-stellen`: Stellen aus dem ganzen Text
                    # (council/attachment_passages.py), je Stelle eine Quelle
                    # mit Seite und Kapitel — statt des besten der ersten acht
                    # Abschnitte je Anlage.
                    from council import attachment_passages as ap
                    anlagen_rows = ap.attachment_rows(store, ap.search(
                        store, job.suchfrage, k=ANLAGEN_STELLEN, terms=begriffe_alle,
                        min_relevance=ap.MIN_RELEVANCE))
                else:
                    hits_a = emb.search_anlagen(store, job.suchfrage, begriffe_alle, top_k=6)
                    anlagen_rows = store.anlagen_by_ids([did for did, _, _ in hits_a])
                    fundstellen = {did: fs for did, _, fs in hits_a}
                    for a in anlagen_rows:
                        a["citation"] = fundstellen.get(a["document_id"], "")
                # nr = Beleg-Nummer der Anlage. Prompt (`[A<nr>]`) und Karten-
                # Liste im Frontend zählen darüber gemeinsam — ohne sie hinge
                # die Zuordnung an der Listenreihenfolge zweier Datenwege.
                for i, a in enumerate(anlagen_rows):
                    a["nr"] = i + 1
            except Exception:  # noqa: BLE001
                pass
            channel_done("attachments", len(anlagen_rows))
        # ---- Nachfassen: das Gefundene gegen die Frage halten -------------
        # Eine Werkzeug-Schleife benennt, was fehlt, und sucht gezielt nach
        # (council/research_agent.py). Jeder Schritt geht als ``step`` in den
        # Strom: ``text`` öffnet einen Eintrag, ``detail`` ist sein Ergebnis —
        # derselbe Rahmen wie der Suchweg von „Frag den Rat“. Die Phase bleibt
        # „lesen“: Die ausgelieferte App kennt nur die vier und überliest
        # ``step``.
        notizen = None
        if job.agent and emb is not None and candidates and not job.stop.is_set():
            from council import research_agent
            pool = research_agent.Pool(candidates, debatten_rows, presse_rows,
                                       attachments=anlagen_rows if anlagen_stellen else None)
            try:
                notizen = research_agent.run(
                    store, job.suchfrage, facetten, pool,
                    emit=lambda e: _emit(job, {"type": "step", **e,
                                               "remaining": remaining_seconds(job, "lesen", 0.0)}),
                    stop=job.stop.is_set, model=job.agent_model, emb=emb)
            except Exception:  # noqa: BLE001 — Zusatz, nie Blocker
                _log.exception("deep %s: Nachfassen scheiterte", job.id)
            job.agent_done = True
            for i, a in enumerate(anlagen_rows):   # das Nachfassen hängt Stellen an
                a["nr"] = i + 1
            for c in candidates:
                if c["id"] in pool.passages:
                    c["passage"] = pool.passages[c["id"]]
            qa.markiere_veraltete(store, candidates)
        if job.stop.is_set():
            _read_templates(job, store, candidates)
            job.material = _material(job, store, facetten, candidates, presse=presse_rows,
                                     debatten=debatten_rows, anlagen=anlagen_rows,
                                     notizen=_notizen(notizen))
            _emit_sources(job, job.material)
            _gestoppt(job, ratslotse_db)
            return
        try:
            orte = store.orte_fuer_decisions([c["id"] for c in candidates])
            for c in candidates:
                c.update(orte.get(c["id"], {}))
        except Exception:  # noqa: BLE001
            pass
        try:
            planungen = store.geplante_beratungen_fuer(
                [k for c in candidates[:20] if (k := c.get("kvonr"))])
            gesehen_p = {p["kvonr"] for p in planungen}
            planungen += [p for p in store.kommende_beratungen([str(w) for w in begriffe_alle.split()])
                          if p["kvonr"] not in gesehen_p]
        except Exception:  # noqa: BLE001
            planungen = []
        sitzungen = qa.finde_sitzungen(store, job.suchfrage) or qa.finde_sitzungen(store, job.question)
        aktuelle_vorlagen: list[dict] = [d for d in direkte if not d.get("decision_ids")]
        try:
            aktuelle_vorlagen += qa.finde_aktuelle_vorlagen(
                store, job.question, begriffe_alle, sitzungen=sitzungen, direkte=direkte)
            if len(aktuelle_vorlagen) == sum(1 for d in direkte if not d.get("decision_ids")) \
                    and job.suchfrage != job.question:
                aktuelle_vorlagen += qa.finde_aktuelle_vorlagen(
                    store, job.suchfrage, begriffe_alle, sitzungen=sitzungen, direkte=direkte)
        except Exception:  # noqa: BLE001
            pass
        # Der Haushalts-Kontext kommt aus derselben Stelle wie bei /ask
        # (`qa.geld_kontext`, seit 17.08. vierzehn Quellen). Vorher hingen
        # hier drei fest verdrahtete Aufrufe — der lange Bericht kannte damit
        # weder Schulden noch Investitionen, Stellenplan oder Änderungslisten.
        #
        # `typ="topic"` und nicht `"money"`, obwohl das Auffangnetz damit
        # entfällt: Bis hierher lud diese Stelle die Plan-Zahlen bei JEDER
        # Frage, und zwar über `begriffe_alle` — also über die expandierten
        # Begriffe. Die Query-Expansion ist ausdrücklich angewiesen, eine
        # Sachstands-Frage zusätzlich als Finanzierungs-Frage zu formulieren;
        # „Wie ist der Stand beim Stadion?" trug damit „Kosten" hinein und zog
        # den halben Haushalt in einen Bericht, der nichts davon wollte. Genau
        # gegen diesen Weg sind die Facetten gebaut (s. Abschnittskopf in
        # `council/qa.py`), und der lange Bericht hat keinen Grund, ihn offen
        # zu lassen. Die Frage entscheidet, die Begriffe füllen.
        geld = qa.geld_kontext(store, job.suchfrage, begriffe_alle, "topic")

        job.material = _material(
            job, store, facetten, candidates, presse=presse_rows, debatten=debatten_rows,
            anlagen=anlagen_rows, geld=geld, planungen=planungen,
            aktuelle_vorlagen=aktuelle_vorlagen, notizen=_notizen(notizen))
        m = job.material
        gelesen = m["documents_read"]
        _emit_sources(job, m)

        if not candidates and not aktuelle_vorlagen:
            # Ehrlich beenden statt einen leeren „Bericht" zu erfinden. Der
            # Job zählt trotzdem als gelaufen (er hat gesucht) — aber der
            # Text sagt klar, dass nichts da ist.
            text = ("Dazu habe ich in den Ratsunterlagen nichts Belastbares gefunden. "
                    "Versuche es mit einer konkreteren Frage — oder als schnelle Frage.")
            _emit(job, {"type": "token", "text": text})
            _emit(job, {"type": "done", "cited": [], "documents_read": gelesen,
                        "period": m["period"], "conversation_id": None,
                        "premium_model": False})
            _db_update(ratslotse_db, job.id, "fertig", bericht=text,
                       quellen_json=json.dumps(_quellen_payload(m, []), ensure_ascii=False))
            _finish(job)
            melden(job, ratslotse_db, "fertig")
            return

        # ---- Phase 3: lesen (volle Vorlagen-Auszüge) ---------------------
        if job.stop.is_set():
            _gestoppt(job, ratslotse_db)
            return
        _emit(job, {"type": "phase", "phase": "lesen", "dokumente": gelesen,
                    "remaining": remaining_seconds(job, "lesen", 0.0)})
        _read_templates(job, store, candidates)

        # ---- Phase 4: schreiben ------------------------------------------
        _schreiben_und_abschliessen(job, ratslotse_db, council_db, False)
    except Exception:  # noqa: BLE001 — terminaler Fehler → ehrlich melden
        _log.exception("deep %s: Recherche fehlgeschlagen", job.id)
        _fehler(job, ratslotse_db)
    finally:
        store.close()


def _bausteine_schreiben(job: DeepJob, ratslotse_db: str, council_db: str, m: dict,
                         candidates: list[dict]) -> tuple[str, bool]:
    """The report from blocks (Recherche Plus, switch ``recherche-bausteine``).

    One call picks the form and fills the blocks (``report_plan.write_oneshot``).
    The chosen form appears as a step in the progress card, the text goes out
    in the usual token frames — every client shows the Markdown version. An
    empty string means: no report, the caller writes the old one.
    """
    from council import report_plan
    _emit(job, {"type": "step", "text": "Form des Berichts wählen"})
    store = None
    try:
        # Procedure, vote and reading fill themselves from the council store.
        store = CouncilStore(council_db, einmal=True)
        res = report_plan.write(job.suchfrage, candidates, model=job.model, oneshot=True,
                                conn=store._conn,  # noqa: SLF001
                                presse=m.get("press_releases"), debatten=m.get("debates"),
                                geld=m.get("money"), planungen=m.get("planning_procedures"),
                                anlagen=m.get("attachments"), stand=m.get("records_state"),
                                notizen=(m.get("notes") or {}).get("block", ""),
                                aktuelle_vorlagen=m.get("aktuelle_vorlagen"))
    except Exception:  # noqa: BLE001 — the old report takes over
        _log.warning("deep %s: report from blocks failed", job.id, exc_info=True)
        res = None
    finally:
        if store is not None:
            store.close()
    if res is None or job.stop.is_set():
        _emit(job, {"type": "step", "detail": "wie gewohnt"})
        return "", False
    _emit(job, {"type": "step", "detail": res.plan.get("form") or "eigene Form"})
    # The blocks as data, for clients that draw them (web: components/
    # bericht-bausteine.tsx); the Markdown below stays the version for all.
    m["bausteine"] = res.blocks
    _emit(job, {"type": "blocks", "blocks": res.blocks, "form": res.plan.get("form")})
    gezaehlt = _zaehlt_ab_jetzt(job, ratslotse_db, False)
    text = res.markdown
    for i in range(0, len(text), TOKEN_BUENDEL):
        _emit(job, {"type": "token", "text": text[i:i + TOKEN_BUENDEL]})
    return text, gezaehlt


def _schreiben_und_abschliessen(job: DeepJob, ratslotse_db: str, council_db: str,
                                teilbericht: bool) -> None:
    """Phase „Bericht schreiben" + Persistenz + Gesprächs-Anhang. Läuft am Ende
    von ``_run`` — oder als eigener Thread für den Teilbericht nach Stopp."""
    from council import qa

    import time as time_mod

    m = job.material or {}
    candidates = m.get("candidates") or []
    try:
        _emit(job, {"type": "phase", "phase": "schreiben", "remaining": remaining_seconds(job, "schreiben")})
        vermerk = ""
        if teilbericht:
            fehlend = m.get("facet_names", [])[m.get("facets_done", 0):]
            vermerk = (f"**Teilbericht — {m.get('facets_done', 0)} von "
                       f"{len(m.get('facet_names', []))} Facetten.**"
                       + (f" Nicht mehr untersucht: {', '.join(fehlend)}." if fehlend else "")
                       + "\n\n")
            if vermerk:
                _emit(job, {"type": "token", "text": vermerk})
        # Der Berichts-Stream darf reißen (Provider-Limits, Netz) — anders als
        # bei /ask wartet hier niemand auf Millisekunden: einfach mit Backoff
        # komplett neu generieren. Ein replace-Event räumt den Torso beim
        # Client weg, die Event-Liste bleibt für Replays konsistent.
        buf = ""
        gezaehlt = False
        if job.blocks and not teilbericht:
            buf, gezaehlt = _bausteine_schreiben(job, ratslotse_db, council_db, m, candidates)
        for versuch in range(0 if buf else 3):
            if versuch > 0:
                _emit(job, {"type": "replace", "text": vermerk})
            buf, gesendet = "", 0
            try:
                for delta in qa.deep_bericht_stream(job.suchfrage, candidates,
                                                    presse=m.get("press_releases"),
                                                    debatten=m.get("debates"),
                                                    geld=m.get("money"),
                                                    planungen=m.get("planning_procedures"),
                                                    anlagen=m.get("attachments"),
                                                    stand=m.get("records_state"),
                                                    notizen=(m.get("notes") or {}).get("block", ""),
                                                    aktuelle_vorlagen=m.get("aktuelle_vorlagen"),
                                                    model=job.model):
                    if job.stop.is_set():
                        break
                    buf += delta
                    # Deltas bündeln: weniger, dafür tragfähige Events — der
                    # Replay nach einem Reconnect bleibt so klein.
                    if len(buf) - gesendet >= TOKEN_BUENDEL:
                        if not gezaehlt:
                            gezaehlt = _zaehlt_ab_jetzt(job, ratslotse_db, teilbericht)
                        _emit(job, {"type": "token", "text": buf[gesendet:]})
                        gesendet = len(buf)
                if len(buf) > gesendet:
                    if not gezaehlt:
                        gezaehlt = _zaehlt_ab_jetzt(job, ratslotse_db, teilbericht)
                    _emit(job, {"type": "token", "text": buf[gesendet:]})
                break
            except Exception:  # noqa: BLE001 — riss der Stream: neuer Anlauf
                if versuch == 2:
                    raise
                _log.warning("deep %s: Bericht-Stream riss (Versuch %d/3) — neuer Anlauf",
                             job.id, versuch + 1, exc_info=True)
                time_mod.sleep(5 * (versuch + 1))
                if job.stop.is_set():
                    break
        if job.stop.is_set() and not teilbericht:
            # Stopp mitten im Schreiben: Material bleibt gesichert, ein
            # „Teilbericht zeigen" generiert daraus einen sauberen Text.
            _gestoppt(job, ratslotse_db)
            return

        bericht = vermerk + buf
        _, cited = qa.resolve_citations(bericht, {c["id"] for c in candidates})

        ratslotse = Store(ratslotse_db, einmal=True)
        try:
            conversation_id = _gespraech_anhaengen(ratslotse, job, bericht, m, cited)
            # Ein „Teilbericht" aus vollständigem Material ist der ganze
            # Bericht und zählt deshalb wie einer: `deep_jobs_heute` rechnet
            # nur `fertig` (und laufende) — Stopp kurz vor dem Schreiben plus
            # „Teilbericht zeigen" war sonst ein Bericht außerhalb des
            # Kontingents, beliebig oft (F17).
            status = "teilbericht" if teilbericht and not material_vollstaendig(job) else "fertig"
            ratslotse.deep_job_update(job.id, status, bericht=bericht,
                                quellen_json=json.dumps(_quellen_payload(m, cited),
                                                        ensure_ascii=False))
        finally:
            ratslotse.close()
        _emit(job, {"type": "done", "cited": cited, "documents_read": m.get("documents_read", 0),
                    "period": m.get("period", ""), "conversation_id": conversation_id,
                    "teilbericht": teilbericht, "premium_model": job.premium})
        _finish(job)
        melden(job, ratslotse_db, status)
        registry_aufraeumen()
    except Exception:  # noqa: BLE001
        _log.exception("deep %s: Bericht scheiterte", job.id)
        _fehler(job, ratslotse_db)


def _gespraech_anhaengen(ratslotse: Store, job: DeepJob, bericht: str,
                         m: dict, cited: list[int]) -> int | None:
    """„Bericht erscheint hier im Gespräch": mit Einwilligung (saves_conversations)
    den Bericht als Turn ins laufende Gespräch hängen — best-effort."""
    try:
        if ratslotse.get_qa_speichern(job.user_id) != 1:
            return None
        conversation_id = job.conversation_id
        neu = conversation_id is None
        if neu:
            conversation_id = ratslotse.qa_gespraech_start(job.user_id, job.suchfrage)
            if conversation_id is None:
                return None
        zitiert = set(cited)
        # Der volle Anzeige-Stoff gehört in den Gesprächs-Snapshot — ein
        # später geladener Recherche-Turn soll aussehen wie frisch erzeugt
        # (Presse, Debatten, Anlagen, Planungen, Meta-Zahlen; Tims Befund
        # 10.08. zu verschwindenden Blöcken in geladenen Gesprächen).
        quellen_json = json.dumps(
            {"sources": [s for s in m.get("sources", []) if s.get("id") in zitiert],
             "cited": cited, "research": True,
             # Damit ein wieder geöffneter Bericht noch geteilt werden kann
             # (Teilen nimmt nur die Server-Kopie, s. qa_share_anlegen).
             "deep_job_id": job.id,
             "press_releases": m.get("presse_kompakt", []),
             "debates": m.get("debatten_kompakt", []),
             "attachments": m.get("anlagen_kompakt", []),
             "planning_procedures": m.get("planning_procedures", []),
             "documents_read": m.get("documents_read"), "period": m.get("period"),
             "context": m.get("context"), "premium_model": job.premium,
             "bausteine": m.get("bausteine")},
            ensure_ascii=False)
        if not ratslotse.qa_turn_speichern(conversation_id, job.user_id, job.question,
                                     bericht, quellen_json):
            if neu:
                ratslotse.qa_gespraech_loeschen(conversation_id, job.user_id)
            return None
        return conversation_id
    except Exception:  # noqa: BLE001 — Speichern ist Zusatz, nie Blocker
        return None


def _db_update(ratslotse_db: str, job_id: str, status: str, bericht: str | None = None,
               quellen_json: str | None = None) -> None:
    """Kurzlebige eigene Verbindung — der Job-Thread darf keine Request-Stores
    teilen, und offene Handles sollen nicht liegen bleiben."""
    store = Store(ratslotse_db, einmal=True)
    try:
        store.deep_job_update(job_id, status, bericht=bericht, quellen_json=quellen_json)
    finally:
        store.close()


def _zaehlt_ab_jetzt(job: DeepJob, ratslotse_db: str, teilbericht: bool) -> bool:
    """Der erste Berichtstext geht raus: Ab hier zählt der Job zum Kontingent.

    Bis 10/2026 zählte ein gestoppter Job nie — auch dann nicht, wenn der
    Bericht schon fast vollständig beim Client stand (zweite Prüfung, F1). Ein
    Teilbericht aus unvollständigem Material bleibt frei, wie die Karte es
    verspricht. Gibt zurück, ob die Markierung gesetzt ist (dann nicht noch
    einmal).
    """
    if teilbericht and not material_vollstaendig(job):
        return True  # bleibt frei — nichts zu markieren, aber auch nicht erneut prüfen
    try:
        store = Store(ratslotse_db, einmal=True)
        try:
            store.deep_job_mark_counted(job.id)
        finally:
            store.close()
    except Exception:  # noqa: BLE001 — der Bericht hat Vorrang vor der Zählung
        _log.exception("deep %s: Kontingent-Markierung gescheitert", job.id)
    return True


def _gestoppt(job: DeepJob, ratslotse_db: str) -> None:
    hat_material = bool(job.material and job.material.get("candidates"))
    _emit(job, {"type": "gestoppt", "facets_done": job.facetten_fertig,
                "facets_total": job.facetten_gesamt,
                "partial_report_possible": hat_material})
    try:
        _db_update(ratslotse_db, job.id, "gestoppt")
    except Exception:  # noqa: BLE001
        pass
    _finish(job)


def _fehler(job: DeepJob, ratslotse_db: str) -> None:
    _emit(job, {"type": "fehler"})
    try:
        _db_update(ratslotse_db, job.id, "fehler")
    except Exception:  # noqa: BLE001
        pass
    _finish(job)
    # Auch der Fehlschlag wird gemeldet: Wer die App weggelegt hat, wartet sonst
    # auf einen Bericht, der nie kommt. Ein Stopp dagegen (``_gestoppt``) war
    # eine bewusste Handlung — der meldet sich nicht selbst zurück.
    melden(job, ratslotse_db, "fehler")
