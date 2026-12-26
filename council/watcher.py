from __future__ import annotations

import json
import os
import re
from pathlib import Path
import logging

from kern import digest_email, llm, notify, prompts
from . import item_place, ris, themen_mail
from .ergebnisse import sitzung_href
from .scraper import CouncilScraper, CouncilSession
from .store import CouncilStore

logger = logging.getLogger("council.watcher")

BASE_URL = ris.BASE  # die Adresse steht in council/ris.py
# Themen-Zuordnung ist Klassifikation mit kleinem JSON — hier zählt Präzision
# bei Alltagssprache. Per Env tauschbar, seit 28.08.26 Standard: gpt-5.6-luna
# (Nachfolger des zwei Jahre alten 4o-mini; Vergleich siehe council/impact.py).
MODEL = os.environ.get("COUNCIL_WATCHER_MODEL", "openai/gpt-5.6-luna")


# So viel Vorlagentext bekommt das Modell je TOP zu sehen. Der Anfang trägt
# die Substanz (Betreff, Sachverhalt); 700 Zeichen halten 27 TOPs zusammen
# unter ~20k Zeichen — komfortabel für gpt-4o-mini und billig.
_VORLAGE_AUSZUG = 700


# Der Kopf jeder Vorlage ist Formular („Ausdruck vom: … Seite: 1/4 … Amt für
# … Vorlagen-Nr.: … Beratungsfolge: …") — 700 Zeichen davon sagen NICHTS über
# den Inhalt. Die Substanz beginnt am ersten dieser Marker (gemessen an
# Oldenburger Vorlagen: „Anlass" und „Beschlussvorschlag" decken den Großteil).
_VORLAGE_START = re.compile(
    r"(Anlass|Sachverhalt|Sachdarstellung|Beschlussvorschlag|Begründung)\s*:", re.IGNORECASE)


def _vorlagen_auszuege(store, session: CouncilSession) -> dict[str, str]:
    """template_number → aussagekräftiger Auszug aus dem Vorlagentext."""
    nrs = [i.template_number for i in session.agenda_items if i.is_public and i.template_number]
    if not nrs or store is None:
        return {}
    try:
        texte = store.vorlage_texts_for(nrs)
    except Exception:  # noqa: BLE001 — Anreicherung ist Kür, nie Blocker
        return {}
    out: dict[str, str] = {}
    for nr, text in texte.items():
        sauber = " ".join(str(text or "").split())
        if len(sauber) <= 60:
            continue
        m = _VORLAGE_START.search(sauber[:3000])
        out[nr] = sauber[m.start():m.start() + _VORLAGE_AUSZUG] if m else sauber[:_VORLAGE_AUSZUG]
    return out


class UnusableAnswerError(RuntimeError):
    """The model answered, but not with the JSON object the matching needs."""


def _classify_agenda(session: CouncilSession, topics: list[dict],
                     store=None) -> dict[int, list[str]]:
    """
    Returns {topic_id: [item_numbers_matched]}.
    Only called for future sessions with agenda items.

    ZWEI STUFEN (Tims Wunsch 12.08.): Erst die Zuordnung über die Titel wie
    bisher, dann eine Gegenprüfung der Kandidaten am VORLAGENTEXT — „Sanierung
    Grundschule X" und „Neubau Sporthalle an der Grundschule X" klingen im
    Titel gleich nah, erst der Sachverhalt entscheidet.

    Warum nicht alles in einem Aufruf: Die Vorlagen-Auszüge im Haupt-Prompt
    haben das Modell messbar abgelenkt — es übersah dann sogar den
    offensichtlichen Titel-Treffer („Ermittlungen Abfallentsorgung
    Fliegerhorst" fiel bei Thema „Fliegerhorst" durch). Die Prüfung sieht
    deshalb nur die wenigen Kandidaten, dafür mit Text.
    """
    if not session.agenda_items or not topics:
        return {}

    orte = _ortsangaben(store, session)
    items_text = "\n".join(
        f"{i.item_number}: {i.title}" + (f" [{i.template_number}]" if i.template_number else "")
        + (f" (Ort: {', '.join(orte[i.item_number])})" if orte.get(i.item_number) else "")
        for i in session.agenda_items
        if i.is_public
    )
    topics_text = "\n".join(
        f"{idx + 1}. {t['name']}: {t['description']}"
        for idx, t in enumerate(topics)
    )

    system = prompts.get("council_watcher_system")
    prompt = prompts.render(
        "council_watcher_user",
        committee=session.committee,
        session_date=session.session_date,
        items_text=items_text,
        topics_text=topics_text,
    )

    resp = llm.chat_complete(
        model=MODEL, _geduld=True, _ersatz=llm.ersatz_fuer(MODEL),
        # Ohne den Namen lief der Watcher in keiner Kostenstatistik und für
        # keinen Modell-Prüfstand (eval/pruefstand.py). Er steht bewusst NICHT
        # in `llm.OHNE_NUTZEREINGABE`: Der Prompt trägt die
        # Themenbeschreibungen der Nutzer*innen, also bleibt es bei ZDR.
        _feature="council_watcher",
        response_format={"type": "json_object"},
        # Zuordnung ist Klassifikation, keine Textproduktion: Ohne
        # temperature=0 lieferte derselbe Prompt mal drei Treffer, mal keinen
        # (hier an der 27-TOP-Sitzung gemessen) — und wer benachrichtigt wird,
        # darf nicht vom Würfel abhängen.
        temperature=0,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
        # Seit die Treffer Nummer UND Titel tragen (#438), ist die Antwort
        # deutlich länger — mit 512 Token riss sie bei großen Tagesordnungen
        # mitten im JSON ab (hier beim Test an der 27-TOP-Sitzung gemessen).
        max_tokens=4000,
    )
    # "No usable answer" is not "no match": run_watcher skips this account for
    # this session and leaves the agenda unclassified, so the next run asks again.
    roh = (resp.choices[0].message.content or "").strip()
    if roh.startswith("```"):
        roh = roh.strip("`")
        roh = roh[roh.find("{"):]
    try:
        data = json.loads(roh)
    except json.JSONDecodeError as exc:
        raise UnusableAnswerError(f"unbrauchbares JSON ({exc.msg})") from exc
    if not isinstance(data, dict) or not isinstance(data.get("matches") or [], list):
        raise UnusableAnswerError("kein Objekt mit einer Trefferliste")

    auszuege = _vorlagen_auszuege(store, session)
    per_nr = {i.item_number: i for i in session.agenda_items}

    # Erst alle Vorschläge einsammeln, dann prüfen: So steht vor dem ersten
    # Prüf-Aufruf fest, ob überhaupt ein Kandidat ohne Vorlage dabei ist —
    # nur dann lohnt (und kostet) das Nachladen der TOP-Kurzfassungen.
    vorschlaege: list[tuple[int, list[str]]] = []
    for m in data.get("matches") or []:
        try:
            idx = int(m["topic_index"]) - 1
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
        # Neues Format: [{"number", "title"}]. Der Rückfall auf ["Ö 6.1", …]
        # ohne Titel-Anker bleibt: Modelle antworten gelegentlich in der
        # älteren Form, und ein Treffer ohne Anker ist besser als keiner.
        roh = m.get("items")
        if roh is None:
            roh = m.get("item_numbers")
        # A stray number or list among the items must not stop the run for all.
        roh = [e for e in roh if isinstance(e, (str, dict))] if isinstance(roh, list) else []
        nums = _ohne_strassenbenennungen(
            session, _ohne_sammelpunkte(session, _verifiziere_items(session, roh)))
        if 0 <= idx < len(topics) and nums:
            vorschlaege.append((idx, nums))

    ohne_vorlage = any(
        not auszuege.get((per_nr[n].template_number or "") if n in per_nr else "")
        for _idx, nums in vorschlaege for n in nums)
    kurzfassungen = _kurzfassungen(store, session) if ohne_vorlage else {}

    result: dict[int, list[str]] = {}
    for idx, nums in vorschlaege:
        if auszuege or kurzfassungen:
            nums = _pruefe_am_text(session, topics[idx], nums, auszuege, kurzfassungen, orte=orte)
        if nums:
            result[idx] = nums
    return result


_ANGEFUEHRT = re.compile(r'[„"“]([^„"“”]+)[“"”]')

#: Straßenbenennungen und Widmungen melden wir zu keinem Thema (Tims
#: Entscheidung 10.12.2026: „die sind echt nicht wichtig"). Sie stehen in
#: fast jedem Verkehrsausschuss und trafen über ihren Ort jedes
#: Stadtteil-Thema in der Nähe; eine Widmung ist nur die Formalie, mit der
#: eine fertige Straße öffentlich wird. Bewusst eng: Umbenennungen bleiben
#: (die der Mohrstraße war eine politische Debatte), ebenso Umwidmungen
#: („Umwidmung der Gaststraße zur Fußgängerzone"), Widmungsänderungen,
#: Entwidmungen und die Benennung von Ausschüssen und Mitgliedern.
_STRASSENBENENNUNG = re.compile(
    r"^\s*(Stra(ß|ss)enbenennung"
    r"|Benennung\s+(einer|von|eines|zweier)\s+(neuen\s+)?(Stra(ß|ss)en?\b|Platzes|Wege?s?\b)"
    r"|Widmung(en)?\b)",
    re.IGNORECASE)


def _ohne_strassenbenennungen(session: CouncilSession, nums: list[str]) -> list[str]:
    titel = {i.item_number: i.title for i in session.agenda_items}
    return [n for n in nums if not _STRASSENBENENNUNG.match(titel.get(n, ""))]


def _ortsangaben(store, session: CouncilSession) -> dict[str, list[str]]:
    """item_number → Stadtteile der Orte, die der Titel nennt.

    „Widmung der Straße Sylter Ring" sagt einem Sprachmodell nicht, dass das
    in Eversten liegt; die Ortsdaten des Bestands wissen es. Im Benchmark vom
    09.12.2026 (``eval/run_themen_echt.py``) war das die größte Gruppe
    verpasster Meldungen: Stadtteil-Themen, deren TOP nur eine Straße nennt.

    Dieselbe Ortserkennung wie für Beschlüsse, ohne Modell. Ein Stadtteil je
    Ort — der überwiegende (``council_locations.district``), nicht jeder, den
    eine lange Straße berührt; sonst schleppte die Alexanderstraße fünf
    Stadtteile in jedes Thema. Best-effort: ohne Ortsdaten gibt es keine
    Angabe, nie einen Fehler.
    """
    if store is None:
        return {}
    try:
        from .locations import extract_explicit_locations, location_slug

        je_punkt: dict[str, list[tuple[str, str]]] = {}
        for item in session.agenda_items:
            if item.is_public:
                je_punkt[item.item_number] = [
                    (location_slug(o["name"]), o["name"] if o["kind"] == "district" else "")
                    for o in extract_explicit_locations(item.title, source="title")]
                # Namen in Anführungszeichen („Alexanderheide“, "Alte Fleiwa"):
                # Die Ortserkennung findet nur Straßen- und Katalognamen, der
                # Ortsbestand kennt mehr. Ein unbekannter Name kostet nichts.
                je_punkt[item.item_number] += [
                    (location_slug(name), "") for name in _ANGEFUEHRT.findall(item.title)
                    if 3 <= len(name) <= 60]
        bereiche = store.location_main_districts(
            sorted({slug for orte in je_punkt.values() for slug, _ in orte if slug}))
    except Exception:  # noqa: BLE001 — Anreicherung ist Kür, nie Blocker
        return {}
    aus: dict[str, list[str]] = {}
    for nr, orte in je_punkt.items():
        namen: list[str] = []
        for slug, stadtteil in orte:
            for name in (stadtteil, bereiche.get(slug, "")):
                if name and name not in namen:
                    namen.append(name)
        if namen:
            aus[nr] = namen
    return aus


def _unterpunkte(session: CouncilSession) -> dict[str, list[str]]:
    """Oberpunkt → seine öffentlichen Unterpunkte ohne eigene Unterpunkte.

    „Ö 19" hat „Ö 19.1" und „Ö 19.2"; „Ö 190" gehört nicht dazu (der Punkt
    nach der Nummer trennt).
    """
    nummern = [i.item_number for i in session.agenda_items if i.is_public]
    hat_kinder = {n for n in nummern if any(m.startswith(n + ".") for m in nummern)}
    return {n: [m for m in nummern if m.startswith(n + ".") and m not in hat_kinder]
            for n in hat_kinder}


def _ohne_sammelpunkte(session: CouncilSession, nums: list[str]) -> list[str]:
    """Ein Oberpunkt mit Unterpunkten ist nie selbst der Treffer.

    Tims Befund 09.12.2026: „Entlastungsstraße Fliegerhorst kommt auf den
    Tisch" — gemeldet wurde nur „Ö 19 Anträge der Fraktionen, Gruppen, Rats-
    und Ausschussmitglieder". Das Modell hatte nach der alten Regel „Ö 19"
    neben „Ö 19.1" (Altlasten am Fliegerhorst) vorgeschlagen, die Prüfung am
    Vorlagentext verwarf „Ö 19.1" zu Recht — und der Oberpunkt, der keinen
    eigenen Text hat, blieb ungeprüft stehen. Im Benchmark (20 Sitzungen,
    ``eval/run_themen_echt.py``) waren 9 von 10 falschen Meldungen genau so
    entstanden.

    Deshalb: Ist ein Unterpunkt mit gewählt, fällt der Oberpunkt weg. Steht
    der Oberpunkt allein, tritt er an die Stelle seiner Unterpunkte — die
    prüft dann die zweite Stufe einzeln.
    """
    kinder = _unterpunkte(session)
    if not kinder:
        return nums
    gewaehlt = set(nums)
    aus: list[str] = []
    for n in nums:
        if n not in kinder:
            ziel = [n]
        elif gewaehlt.intersection(kinder[n]):
            ziel = []
        else:
            ziel = kinder[n]
        aus += [z for z in ziel if z not in aus]
    reihe = {i.item_number: pos for pos, i in enumerate(session.agenda_items)}
    return sorted(aus, key=lambda n: reihe.get(n, 0))


def _kurzfassungen(store, session: CouncilSession) -> dict[str, str]:
    """item_number → KI-Kurzfassung, für TOPs ohne Vorlage.

    Notfalls selbst erzeugt: Die Kurzfassungen entstehen sonst in
    `check_committees` — und zwar nur für Sitzungen, zu denen gerade jemand
    eine Gremien-Meldung bekommt. Genau die Sitzungen mit Themen-Treffer
    überspringt dieser Job aber („Themen-Treffer gewinnt"), sodass die
    Gegenprüfung ausgerechnet dort ohne Beleg dastünde, wo sie gebraucht wird.
    Der Aufruf kostet einen LLM-Call je Sitzung, wird gecacht und ist
    best-effort: Schlägt er fehl, bleibt es beim Titel-Urteil wie bisher.
    """
    if store is None:
        return {}
    try:
        vorhanden = store.agenda_summaries_for(session.ksinr)
        if vorhanden:
            return vorhanden
        from .committee_summary import summarize_agenda_items

        punkte = summarize_agenda_items(
            committee=session.committee, session_date=session.session_date,
            agenda_items=session.agenda_items)
        if not punkte:
            return {}
        store.save_item_summaries(session.ksinr, _agenda_hash(session.agenda_items), punkte)
        return {p["number"]: p["summary"] for p in punkte
                if p.get("number") and p.get("summary")}
    except Exception:  # noqa: BLE001 — Anreicherung ist Kür, nie Blocker
        return {}


def _pruefe_am_text(session: CouncilSession, topic: dict, nums: list[str],
                    auszuege: dict[str, str], kurzfassungen: dict[str, str],
                    orte: dict[str, list[str]] | None = None) -> list[str]:
    """Zweite Stufe: Kandidaten am Inhalt gegenprüfen, nicht nur am Titel.

    Beleg je Kandidat ist der Vorlagentext — und wo es keinen gibt, die
    KI-Kurzfassung des TOP. Der Zusatz ist der eigentliche Fix: Vorher konnte
    diese Stufe genau dort nicht greifen, wo der Titel das einzige Indiz war,
    und ließ jeden vorlagenlosen Punkt unbesehen durch. Genau so bekam „Ö 7
    Aktueller Planungsstand Spielplatz Eversten Holz" (Jugendhilfeausschuss
    19.08.2026, ohne Vorlage) die Marke „dein Thema · Wohnheim Tegelbusch"
    — und in derselben Sitzung, für ein anderes Konto, „Am Bahndamm".

    Ganz ohne Beleg (weder Vorlage noch Kurzfassung) bleibt es beim
    Titel-Urteil. Fällt der Aufruf aus, bleibt die Titel-Zuordnung stehen:
    Die Prüfung schärft, sie blockiert nie.
    """
    per_nr = {i.item_number: i for i in session.agenda_items}

    def beleg(n: str) -> tuple[str, str]:
        """(Etikett, Text) — Vorlage schlägt Kurzfassung, sie ist die Quelle."""
        item = per_nr.get(n)
        text = auszuege.get((item.template_number or "") if item else "")
        if text:
            return "Vorlage", text
        kurz = kurzfassungen.get(n) or ""
        return ("Kurzfassung", kurz) if kurz else ("", "")

    belege = {n: beleg(n) for n in nums}
    if not any(t for _label, t in belege.values()):
        return nums
    zeilen = []
    for n in nums:
        item = per_nr.get(n)
        label, text = belege[n]
        kopf = f"{n}: {item.title if item else n}"
        oben = per_nr.get(n.rsplit(".", 1)[0]) if "." in n else None
        if oben is not None:
            kopf += f"\n    (unter: {oben.title})"
        if (orte or {}).get(n):
            kopf += f"\n    Ort: {', '.join((orte or {})[n])}"
        zeilen.append(f"{kopf}\n    {label or 'Vorlage'}: {text or '—'}")
    try:
        answer = llm.chat_complete(
            model=MODEL, response_format={"type": "json_object"}, temperature=0,
            max_tokens=400, _geduld=True, _ersatz=llm.ersatz_fuer(MODEL),
            _feature="council_watcher",
            messages=[{"role": "user", "content": prompts.render(
                "council_watcher_check", thema=topic.get("name", ""),
                beschreibung=topic.get("description", ""), kandidaten="\n".join(zeilen))}],
        )
        roh = (answer.choices[0].message.content or "").strip()
        if roh.startswith("```"):
            roh = roh.strip("`")
            roh = roh[roh.find("{"):]
        behalten = json.loads(roh).get("hits", [])
    except Exception:  # noqa: BLE001 — Prüfung ist Schärfung, kein Blocker
        return nums
    erlaubt = {" ".join(str(x).split()).upper() for x in behalten}
    # Verworfen wird nur, wer einen Beleg HAT und ihn nicht besteht — ein Punkt
    # ohne jede Inhaltsangabe wurde nie geprüft und darf nicht stillschweigend
    # als widerlegt gelten.
    return [n for n in nums
            if " ".join(n.split()).upper() in erlaubt or not belege[n][1]]


def _falte_titel(text: str) -> str:
    t = str(text or "").lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        t = t.replace(a, b)
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def _verifiziere_items(session: CouncilSession, roh: list) -> list[str]:
    """LLM-Treffer gegen die echte Tagesordnung prüfen (Tims Befund 12.08.:
    Ö 14.6 trug das Fliegerhorst-Label, gemeint war Ö 14.7 — das Modell
    verrutscht bei Nummern-Listen gern um eins, und der Code glaubte ihm
    blind). Regeln: Die Nummer muss existieren; widerspricht der mitgelieferte
    Titel dem Item hinter der Nummer, gewinnt der EINDEUTIGE Titel-Treffer —
    Titel verdreht das Modell viel seltener als Nummern. Ist ein Treffer
    weder über Nummer noch Titel auflösbar, fällt er weg: lieber keine
    Markierung als eine falsche. Zurück kommen kanonische Nummern."""
    items = [i for i in session.agenda_items if i.is_public]
    per_nummer = {" ".join(str(i.item_number).split()).upper(): i for i in items}
    out: list[str] = []
    for eintrag in roh:
        if isinstance(eintrag, str):
            eintrag = {"number": eintrag}
        nummer = " ".join(str(eintrag.get("number") or "").split()).upper()
        title = _falte_titel(eintrag.get("title") or "")
        item = per_nummer.get(nummer)
        if item is None and nummer:
            # „14.7" ohne Ö/N-Präfix: nur übernehmen, wenn eindeutig.
            kandidaten = [i for i in items
                          if " ".join(str(i.item_number).split()).upper().split(" ", 1)[-1] == nummer]
            item = kandidaten[0] if len(kandidaten) == 1 else None
        if title:
            anker = title[:32]
            passt = item is not None and anker[:20] and anker[:20] in _falte_titel(item.title)
            if not passt:
                treffer = [i for i in items if anker and anker in _falte_titel(i.title)]
                item = treffer[0] if len(treffer) == 1 else (item if item and not treffer else None)
        if item is not None and item.item_number not in out:
            out.append(item.item_number)
    return out


def _datum(iso: str) -> str:
    """„2026-08-18" → „18. August"."""
    MONATE = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli",
              "August", "September", "Oktober", "November", "Dezember")
    teile = str(iso or "")[:10].split("-")
    if len(teile) != 3:
        return str(iso or "")
    try:
        return f"{int(teile[2])}. {MONATE[int(teile[1]) - 1]}"
    except (ValueError, IndexError):
        return iso


def _einzeilig(text: str, grenze: int = 90) -> str:
    """Für Betreff und Push-Titel: eine Zeile, kein Zeilenumbruch, gekappt.

    Themennamen kommen von Nutzer*innen. Ein Zeilenumbruch darin hat in einer
    Betreffzeile nichts zu suchen (Mail-Header sind zeilenbasiert), und ein
    Roman auch nicht — Mail-Programme und die Mitteilungszentrale schneiden
    sowieso ab, dann lieber kontrolliert und mit Auslassungszeichen.
    """
    sauber = " ".join(str(text or "").split())
    return sauber if len(sauber) <= grenze else sauber[: grenze - 1].rstrip() + "…"


def _titel_themen(namen: list[str]) -> str:
    """Subject of the plain fallback alert; the enriched one says more
    (``themen_mail.titel``)."""
    if len(namen) == 1:
        return f"„{_einzeilig(namen[0])}“ kommt auf den Tisch"
    if len(namen) == 2:
        return (f"„{_einzeilig(namen[0], 40)}“ und „{_einzeilig(namen[1], 40)}“ "
                f"kommen auf den Tisch")
    return f"{len(namen)} deiner Themen kommen auf den Tisch"


def _punkte_und_themen(session: CouncilSession, topic_matches: dict[int, list[str]],
                       topics: list[dict]) -> tuple[list[str], dict[str, list[str]]]:
    """The matched items once each, in agenda order, and the topics per item.

    Two topics that hit the same item used to put it into the mail twice.
    """
    je_punkt: dict[str, list[str]] = {}
    for topic_idx, nums in topic_matches.items():
        name = _einzeilig(str(topics[topic_idx].get("name") or ""), 40)
        for num in nums:
            namen = je_punkt.setdefault(num, [])
            if name and name not in namen:
                namen.append(name)
    folge = {i.item_number: n for n, i in enumerate(session.agenda_items)}
    nummern = sorted(je_punkt, key=lambda num: folge.get(num, len(folge)))
    return nummern, je_punkt


def _format_alert_basis(session: CouncilSession, topic_matches: dict[int, list[str]], topics: list[dict]) -> str:
    """Fallback N2 alert without store enrichment — identical to the original mail."""
    item_map = {i.item_number: i for i in session.agenda_items}
    zeilen = []
    for num in _punkte_und_themen(session, topic_matches, topics)[0]:
        item = item_map.get(num)
        title = _esc(item.title) if item else _esc(num)
        zeilen.append(f"<b>TOP {_esc(num)}</b> — {title}")

    wann = _datum(session.session_date)
    if session.session_time:
        wann += f", {_esc(session.session_time)} Uhr"
    kopf = (f"<p style='margin:0'>Auf der Tagesordnung von <b>{_esc(session.committee)}</b> "
            f"am {wann} steht etwas zu deinem Thema:</p>")
    return (
        kopf
        + digest_email.liste(zeilen)
        + digest_email.knopf(sitzung_href(session.ksinr), "Tagesordnung ansehen")
        + digest_email.nebenlink(session.url, "Im Ratsinformationssystem öffnen")
    )


def _n2_meldung(session: CouncilSession, topic_matches: dict[int, list[str]], topics: list[dict],
                store=None) -> tuple[str, str, str]:
    """N2 — dein Thema steht auf einer Tagesordnung: ``(title, body, push)``.

    Design 30a: das Ereignis berichten, nicht die App vorführen.

    Enrichment (card text, stations, stored arguments, glossary) is best
    effort: any failure falls back to ``_format_alert_basis`` and the plain
    title, so no alert is ever lost and the cron never stops.
    """
    item_numbers, je_punkt = _punkte_und_themen(session, topic_matches, topics)
    if store is not None:
        try:
            ctx = themen_mail.kontext_laden(session, item_numbers, store)
            for it in ctx.items:
                it.topics = je_punkt.get(it.item_number, [])
            return (themen_mail.titel(session, ctx), themen_mail.render_body(session, ctx),
                    themen_mail.push_kurz(session, item_numbers, ctx=ctx))
        except Exception:  # noqa: BLE001 — enrichment is best effort, never block an alert
            logger.exception("N2 enrichment failed for ksinr=%s — falling back to plain alert",
                             getattr(session, "ksinr", None))
    return (_titel_themen([str(topics[idx].get("name") or "") for idx in topic_matches]),
            _format_alert_basis(session, topic_matches, topics),
            themen_mail.push_kurz(session, item_numbers))


def _format_alert(session: CouncilSession, topic_matches: dict[int, list[str]], topics: list[dict],
                  store=None) -> str:
    """Only the body of ``_n2_meldung``."""
    return _n2_meldung(session, topic_matches, topics, store)[1]


def _esc(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _melden(ratslotse_store, owner: dict, art: str, title: str, html: str, url: str,
            deliver_message, push_text: str | None = None) -> None:
    """Eine Meldung abgeben — über die Warteschlange, wenn es sie gibt.

    Design 30a: Alle Anlässe laufen durch ``kern.notify``, sonst greifen die
    Grenzen (zwei am Tag, Nachtruhe) nicht. Ohne ``ratslotse_store`` — in Tests und
    bei Direktaufrufen — bleibt der bisherige Sofortversand, damit dieser Pfad
    weiter ohne Datenbank prüfbar ist.
    """
    if ratslotse_store is None:
        deliver_message(owner, html, email_subject=title, push_url=url,
                        push_text=push_text, anlass=art)
        return
    notify.einreihen(ratslotse_store, owner["owner_id"], art, title, html, url,
                     push_text=push_text)


#: Stand der Zuordnungs-Logik. Klassifiziert wird nur, wenn sich die
#: Tagesordnung seit dem letzten Lauf geändert hat — eine bessere Logik käme
#: bei schon zugeordneten Sitzungen sonst nie an, und falsche Treffer blieben
#: bis zur Sitzung stehen (Chip in der App, Vorabend-Mail). Steigt der Stand,
#: ordnet der nächste Lauf jede kommende Sitzung einmal neu zu; gemeldet wird
#: trotzdem nur einmal je Thema und Sitzung (``alert_already_sent``).
#: 2 = 09.12.2026, Sammelpunkte sind nie selbst ein Treffer.
#: 3 = 09.12.2026, Ortsangaben je TOP und Prüfregeln Ort/Vorhaben.
#: 4 = 10.12.2026, Straßenbenennungen nie, Ortsnamen in Anführungszeichen.
#: 5 = 10.12.2026, Widmungen nie.
ZUORDNUNG_STAND = 5


def _zuordnungs_stand(agenda_hash: str) -> str:
    return f"{agenda_hash}:z{ZUORDNUNG_STAND}"


def _agenda_hash(agenda_items) -> str:
    """Stabiler Fingerabdruck der Tagesordnung — ändert sich, sobald ein TOP
    hinzukommt, wegfällt oder umformuliert wird."""
    import hashlib

    payload = "\n".join(
        f"{i.item_number}\t{i.title}\t{i.template_number or ''}\t{int(i.is_public)}"
        for i in agenda_items
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def run_watcher(
    db_path: str | Path,
    owners: list[dict],
    months_ahead: int = 3,
    months_back: int = 3,
    ratslotse_store=None,
    stats: dict | None = None,
) -> list[str]:
    """
    Scrape upcoming sessions once, classify their agendas per owner, persist
    the matches (RL-902) and send alerts. Returns the alert messages sent.

    months_back: wie viele Monate der Kalenderlauf zusätzlich ZURÜCK liest, um
            Sitzungen nachzutragen, die er damals verpasst hat (0 schaltet den
            Nachlauf ab).
    owners: get_all_owner_digests()-Zeilen — je {owner_id, topics: [TopicRow],
            delivery_channel, email, push_tokens}.
    ratslotse_store: offener kern.store.Store für die Treffer-Persistenz; ohne ihn
            (Tests) wird klassifiziert und alarmiert, aber nichts gemerkt —
            dann läuft die Klassifikation beim nächsten Mal erneut.
    stats: optionales dict, in das der Lauf seine Kennzahlen schreibt (für die
            Cron-Übersicht im Admin-Panel).
    """
    from kern.delivery import deliver_message

    scraper = CouncilScraper()
    store = CouncilStore(db_path)

    print("Scanning council calendar…")
    session_ids, scheduled = scraper.upcoming_calendar(months_ahead=months_ahead)
    # Terminplan mitschreiben: Sitzungen ohne veröffentlichte Tagesordnung
    # haben noch keinen ksinr, sollen aber in der App schon sichtbar sein.
    store.replace_scheduled_sessions(scheduled)
    print(f"  Found {len(session_ids)} sessions with agenda, {len(scheduled)} scheduled dates")
    if stats is not None:
        stats["Sitzungen mit Tagesordnung"] = len(session_ids)
        stats["Termine im Kalender"] = len(scheduled)

    # Der Blick zurück (s. CouncilScraper.past_session_ids): Was der Lauf
    # damals verpasst hat, holt er hier nach — sonst bleibt es für immer weg,
    # weil das Vorwärtsfenster über den Monat hinweggezogen ist. Geholt wird
    # nur, was wir noch nicht kennen; im Regelfall ist das nichts und der
    # Nachlauf kostet drei Kalenderseiten.
    nachzuegler: list[int] = []
    try:
        rueckblick = scraper.past_session_ids(months_back=months_back)
        bekannt = store.known_session_ids(rueckblick)
        nachzuegler = [k for k in rueckblick if k not in bekannt]
    except Exception as exc:  # noqa: BLE001 — der Nachlauf darf den Lauf nie stoppen
        print(f"  ⚠️ Rückblick übersprungen: {exc}")
    if nachzuegler:
        print(f"  Nachtrag: {len(nachzuegler)} vergangene Sitzung(en) fehlten im Bestand")
    for ksinr in nachzuegler:
        session = scraper.fetch_session(ksinr)
        if session:
            store.save_session(session)
    if stats is not None:
        stats["Nachgetragene Sitzungen"] = len(nachzuegler)

    alerts_sent: list[str] = []

    for ksinr in session_ids:
        session = scraper.fetch_session(ksinr)
        if not session:
            continue

        store.save_session(session)

        # Nur kommende Sitzungen mit Tagesordnung sind für Themen relevant.
        if not session.is_future or not session.agenda_items:
            continue

        stand = _zuordnungs_stand(_agenda_hash(session.agenda_items))

        for owner in owners:
            # Je Nutzer*in klassifizieren — aber nur, wenn sich die
            # Tagesordnung seit ihrer letzten Klassifikation geändert hat.
            if ratslotse_store is not None:
                known = ratslotse_store.agenda_classified_hash(owner["owner_id"], ksinr)
                if known == stand:
                    continue

            topics = [
                {"id": t.id, "name": t.name, "description": t.description}
                for t in owner["topics"]
            ]

            matches: dict[int, list[str]] = {}
            if topics:
                print(f"  {session.session_date} {session.committee}: "
                      f"{len(session.agenda_items)} items → classifying for owner {owner['owner_id']}…")
                try:
                    matches = _classify_agenda(session, topics, store=store)
                except llm.BadRequestError as exc:
                    # Ein 400 hängt am Inhalt DIESER Anfrage, nicht am System:
                    # Die Themen-Namen/Beschreibungen der Nutzer*in landen im
                    # Prompt, und ein einzelner vergifteter Text (z. B. ein als
                    # Prompt-Injection getarnter Themenname) lässt den Provider-
                    # Content-Filter anschlagen. Ohne dieses Fangnetz reißt eine
                    # solche Nutzer*in den GANZEN Cron-Lauf für alle ab — ein
                    # DoS, den jedes Konto auslösen könnte. Also nur diese
                    # Nutzer*in bei dieser Sitzung überspringen und weitermachen.
                    if llm.is_content_filter(exc):
                        print(f"    ⚠️ Content-Filter für owner {owner['owner_id']} "
                              f"(möglicher Prompt-Injection-Versuch in einem Themennamen) "
                              f"— übersprungen.")
                        if stats is not None:
                            stats["Content-Filter übersprungen"] = \
                                stats.get("Content-Filter übersprungen", 0) + 1
                    else:
                        print(f"    ⚠️ Ungültige Klassifikations-Anfrage für owner "
                              f"{owner['owner_id']}: {exc} — übersprungen.")
                    # agenda_hash NICHT als klassifiziert merken: Sobald das
                    # Thema korrigiert oder gelöscht ist, versucht der nächste
                    # Lauf es neu, statt die Nutzer*in dauerhaft leer auszugehen.
                    continue
                except (llm.EmptyResponseError, UnusableAnswerError) as exc:
                    # Der Provider war auch nach den vier Anläufen in llm._create
                    # nicht lieferfähig. Dasselbe Fangnetz wie oben: Diese eine
                    # Zuordnung fällt aus, der Lauf geht weiter — sonst nimmt
                    # eine Modell-Störung dem GANZEN Cron-Lauf die Meldungen,
                    # inklusive der Sitzungen, die längst klassifiziert sind.
                    print(f"    ⚠️ Keine brauchbare Modell-Antwort für owner "
                          f"{owner['owner_id']}: {exc} — übersprungen, "
                          f"der nächste Lauf versucht es erneut.")
                    if stats is not None:
                        stats["Modell-Ausfälle übersprungen"] = \
                            stats.get("Modell-Ausfälle übersprungen", 0) + 1
                    # Auch hier: agenda_hash NICHT merken.
                    continue

                if ratslotse_store is not None:
                    ratslotse_store.replace_agenda_matches(
                        owner["owner_id"], ksinr, stand,
                        {topics[idx]["id"]: nums for idx, nums in matches.items()},
                        item_place.identities(vars(i) for i in session.agenda_items),
                    )

            # Ging für diese Sitzung schon die Gremien-Meldung (N1) raus, keine
            # zweite Meldung zur selben Tagesordnung. `check_committees` läuft
            # um 7 Uhr VOR diesem Lauf und sieht deshalb noch keinen
            # Themen-Treffer (`has_agenda_match` füllt erst dieser Lauf) — wer
            # das Gremium abonniert UND ein passendes Thema hat, bekam beides.
            # Die Treffer bleiben gespeichert (Chips in der App); nur die
            # Meldung entfällt, und die Marke verhindert sie auch später.
            # The hash alone proves nothing: check_committees keeps it for every
            # subscriber, also for those who switched N1 off (the default).
            n1_schon = (ratslotse_store is not None
                        and store.get_last_notified_hash(ksinr, owner["owner_id"]) is not None
                        and notify.gewuenscht(ratslotse_store, owner["owner_id"], notify.N1_TAGESORDNUNG))
            # One mail per session, not one per topic: in 60 days 152 of 272
            # topic alerts on prod came in groups for the same session from the
            # same run — up to eight mails that each opened with the same
            # committee and date and repeated the items two topics shared.
            neu: dict[int, list[str]] = {}
            for topic_idx, item_numbers in matches.items():
                topic_id = topics[topic_idx]["id"]
                if store.alert_already_sent(ksinr, topic_id):
                    continue
                if n1_schon:
                    store.mark_alert_sent(ksinr, topic_id)
                    if stats is not None:
                        stats["N2 entfällt (N1 ging schon)"] = \
                            stats.get("N2 entfällt (N1 ging schon)", 0) + 1
                    continue
                neu[topic_idx] = item_numbers
            if neu:
                namen = [topics[idx]["name"] for idx in neu]
                alle_punkte = _punkte_und_themen(session, neu, topics)[0]
                titel, msg, push = _n2_meldung(session, neu, topics, store=store)
                print(f"    Match: topics={namen!r} items={alle_punkte}")
                # Pfad, nicht session.url: Die App springt beim Antippen nur
                # bei einem /-Pfad (lib/push.ts) — mit der Ratsinfo-Adresse
                # passierte schlicht nichts. Die getroffenen TOPs gehen mit ins
                # Ziel: Die App klappt die Sitzung nicht nur auf, sondern
                # springt zu genau diesen Zeilen. Ohne das landete man am
                # Sitzungskopf und musste die Tagesordnung selbst suchen.
                _melden(ratslotse_store, owner, notify.N2_THEMA,
                        titel, msg,
                        sitzung_href(ksinr, alle_punkte), deliver_message,
                        push_text=push)
                alerts_sent.append(msg)
                for idx in neu:
                    store.mark_alert_sent(ksinr, topics[idx]["id"])

            # N1 (Design 30a): Tagesordnung in einem abonnierten Gremium.
            # Reiner Stringabgleich VOR jedem Sprachmodell — kein Token, keine
            # Kosten. Der Themen-Treffer gewinnt: Wer oben schon gehört hat,
            # welcher TOP ihn betrifft, braucht nicht zusätzlich die Meldung,
            # dass das Haus überhaupt tagt.

    if ratslotse_store is not None:
        item_place.follow_items(ratslotse_store, store)
    store.close()
    return alerts_sent
