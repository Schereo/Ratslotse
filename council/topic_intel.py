"""Themen-Intelligenz (Design 26a / RL-U17): aus einem Themen-*Namen* eine
brauchbare Themen-*Beschreibung* machen — und vorher prüfen, ob der Rat mit der
Sache überhaupt zu tun hat.

Warum überhaupt: Die Beschreibung ist kein Deko-Text, sondern das, woran der
Themen-Wächter später jeden Beschluss misst (`match_topics_decisions`). Ein
Nutzer, der „Cäcilienbrücke" eintippt und das Feld leer lässt, bekam bisher
einen generischen Satz — und damit unscharfe Treffer. Hier entsteht die
Beschreibung stattdessen aus den Beschlüssen, die zum Namen wirklich existieren.

Ablauf (bewusst ein einziger LLM-Aufruf):

1. **Belege sammeln** — semantische Suche über die vorhandenen Embeddings,
   Keyword-Suche als Rückfallebene, wenn fastembed fehlt.
2. **Beurteilen + beschreiben** — die Treffer gehen als Kontext ans Modell, das
   in einem Rutsch sagt, ob das ein Ratsthema ist, und einen präzisen Satz
   formuliert. Ohne Belege wird gar nicht erst gefragt.

Alles ist ausfallsicher: Fehlt fastembed, fällt die Suche auf Volltext zurück;
antwortet das Modell nicht oder unbrauchbar, kommt ein deterministischer Satz.
Ein Themen-Anlegen darf nie daran scheitern, dass ein LLM gerade hakt.
"""
from __future__ import annotations

import calendar
import json
import logging
import os
import re
from datetime import date, timedelta

from kern import llm, prompts

logger = logging.getLogger("council.topic_intel")

# Seit 08.11.2026 GPT-5.6 Luna über Azure EU: Die Themen-Beschreibung und die
# Vagheits-Prüfung lesen, was jemand eingetippt hat — das läuft nur noch in der
# EU, und DeepSeek hat dort keinen Anbieter. Gegenprobe an zehn Themen: gleiche
# Einordnung, Beschreibungen gleichwertig, Kosten etwa halb.
MODEL = os.environ.get("TOPIC_INTEL_MODEL", "openai/gpt-5.6-luna")
#: Frist der beiden Aufrufe, die im Web-Request laufen (Beschreibung,
#: Vagheits-Urteil): Sekunden ohne Lebenszeichen, wie Lottis ``LLM_FRIST_S``.
#: Beide haben einen Rückfall ohne Modell — eine Schablone bzw. „nicht vage".
WEB_FRIST_S = 20

# Ab wie vielen belastbaren Treffern gilt eine Sache als „im Rat behandelt".
# Zwei statt einem: Ein einzelner Zufallstreffer (ein Name fällt in einem
# Nebensatz) macht noch kein Thema, das sich zu abonnieren lohnt.
MIN_MATCHES = 2
# Kosinus-Schwelle der BELEG-Suche (nicht der Trefferdefinition, s. u.).
# Darunter ist die Ähnlichkeit Rauschen — „mein Hund" landet sonst über
# irgendeinem Tierheim-Beschluss.
MIN_SCORE = 0.42
_MAX_CONTEXT = 12
_MAX_DESC = 240


# --- DIE Definition von „Beschlüsse zu diesem Thema" ------------------------
#
# Sie steht ab dem 16.08.2026 genau hier, weil sie vorher an drei Stellen
# unabhängig voneinander getroffen wurde und drei verschiedene Zahlen ergab
# (Tims Befund, Build 12: Karte „40+", Blatt „12 Beschlüsse", Trefferliste
# „25" — dasselbe Thema „Fliegerhorststraße"):
#
#   Karte        gespeicherte Treffer  (Cross-Encoder ≥ −1,0, Deckel 40)
#   Blatt        eigene Suche          (Bi-Encoder-Cosinus ≥ 0,42, Deckel 12)
#   Trefferliste gespeicherte Treffer, aber durch den Voreinstellungs-Filter
#                „nur Beschlüsse" um alle Berichte gekürzt
#
# Ein Beschluss gehört zu einem Thema, wenn der Cross-Encoder ihn gegen
# „Name. Beschreibung" mit mindestens ``SCHWELLE`` bewertet. Mehr als
# ``DECKEL`` Treffer werden nicht gespeichert und nicht gezählt; dass
# abgeschnitten wurde, ist ein eigenes Signal (``gedeckelt``) und wird überall
# als „40+" ausgewiesen — nie als glatte Endzahl.
#
#: Relevanzschwelle auf den Cross-Encoder-Logits. Am Bestand kalibriert
#: (15.08.2026, 32 echte Themen): −1,0 ist genau der Bruch zwischen dem
#: letzten offensichtlich richtigen und dem ersten offensichtlich falschen
#: Treffer des Problem-Themas „Wohnheim Tegelbusch" — die Bebauungsplan-Kette
#: „Am Tegelbusch" reicht bis −0,90 hinunter, der erste Fremdkörper
#: („Unterbringung von Asylbewerberinnen und Asylbewerbern") liegt bei −1,03.
#: Strenger (−0,5) verlöre die Veränderungssperre „Am Tegelbusch" (−0,70),
#: lockerer (−1,25) holte die Asyl-Berichte zurück. Der Wert liegt damit
#: zwischen den beiden schon vorhandenen Toren der KI-Frage: −1,5 für
#: Zusatzkanäle, −0,5 für Zusagen.
SCHWELLE = -1.0
#: So viele Treffer je Thema werden höchstens gespeichert bzw. gezählt.
DECKEL = 40
#: So viele Kandidaten je Quelle (Vektor und BM25) gehen in die Bewertung.
POOL = 45
#: Ab wann ein Treffer „aktuell" heißt — die Zahl hinter „n in 6 Monaten" auf
#: der Themen-Karte. Für die Mail gilt seit 28.09.2026 eine engere Regel,
#: s. ``meldestichtage``.
AKTUELL_MONATE = 6
#: Wie alt eine Sitzung höchstens sein darf, damit ein Beschluss daraus noch
#: per Mail kommt. Dasselbe Fenster, in dem ``check_protocols`` Ergebnisse
#: meldet (``LOOKBACK_DAYS``, von ``tests/test_meldewuerdig.py`` festgehalten).
#: Gesucht wird dort ein Jahr zurück; was älter ist als dieses Fenster, wird
#: still nachgetragen — ein Nachtrag ist keine Neuigkeit.
MELDEFENSTER_TAGE = 90
#: Wie frisch das Protokoll sein muss. Der Abgleich läuft einmal die Woche;
#: zwei Wochen lassen einen ausgefallenen Lauf nachholen.
PROTOKOLL_FRISCH_TAGE = 14


def vor_sechs_monaten(heute: date | None = None) -> date:
    """Der Stichtag hinter „n in 6 Monaten" — und hinter der Ergebnis-Mail.

    Ursprünglich waren es 30 Tage — dabei stand bei fast jedem Thema eine 0,
    auch bei sehr lebendigen: Die Gremien tagen monatlich, im Sommer gar nicht,
    und Protokolle kommen mit ein bis zwei Monaten Verzug. „0 in 30 Tagen" las
    sich damit wie ein totes Thema, obwohl der Rat gerade erst entschieden
    hatte (Tims Befund 28.08.2026 an „Schulbegleitung": „40+ gesamt · 0 in 30
    Tagen"). Ein halbes Jahr umfasst mehrere Sitzungsrunden und trennt
    dadurch wirklich Laufendes von Ruhendem.

    Vom 30.08. bis 28.09.2026 hing auch der Mail-Versand daran (Tim: „über die
    Mail würde ich immer nur über aktuelle Beschlüsse informieren"). Sechs
    Monate waren dafür zu weit — die Mail hat jetzt ihre eigene, engere Regel
    in ``meldestichtage``.

    Kalendarisch gerechnet statt „minus 183 Tage": Der Wert steht als „6
    Monate" auf der Karte, also soll er auch ein halbes Jahr meinen. Am 31.
    August wird daraus der 28./29. Februar — der letzte Tag, den es im
    Zielmonat gibt.
    """
    heute = heute or date.today()
    monat = heute.month - AKTUELL_MONATE
    year = heute.year + (monat - 1) // 12
    monat = (monat - 1) % 12 + 1
    return date(year, monat, min(heute.day, calendar.monthrange(year, monat)[1]))


def meldestichtage(heute: date | None = None) -> tuple[str, str]:
    """``(sitzung_seit, protokoll_seit)`` als ISO-Daten: Ab wann ein Beschluss,
    der neu zu einem Thema passt, noch eine Mail wert ist.

    Beides muss stimmen — die Sitzung liegt höchstens ``MELDEFENSTER_TAGE``
    zurück **und** ihr Protokoll ist innerhalb von ``PROTOKOLL_FRISCH_TAGE``
    bei uns angekommen (``council_protocols.available_at``). Nur dann hat der
    Rat für die Person gerade etwas Neues entschieden.

    Vorher galt allein „Sitzung in den letzten sechs Monaten", und der
    Wochenüberblick hatte gar keine Grenze. Am 27.09.2026 bekam ein Konto
    deshalb „Diese Woche: 13 Beschlüsse zu deinen Themen" mit dem Masterplan
    Fliegerhorst von 2019 und „Neu zu Klimaschutz" mit dem Bahnhofsvorplatz
    vom 8. Juni („dachte erst, da gäbe es was Neues"). Beide stammten aus 152
    Protokollen, die der Sitzungs-Nachlauf am 23.09. seit 2018 nachgetragen
    hatte — neu für uns, alt für alle anderen.

    Warum nicht einfach eine engere Datumsgrenze: Protokolle kommen in
    Oldenburg mit ein bis drei Monaten Verzug (gemessen 28.09.2026: 18 bis
    85 Tage). Eine Grenze von sechs Wochen hätte die Hälfte der echten
    Neuigkeiten verschluckt. Und warum nicht allein das Protokolldatum: Genau
    das tragen die nachgetragenen Protokolle frisch.

    Das Protokolldatum erledigt nebenbei zwei weitere Fälle: das neu
    angelegte Thema, dessen erster Abgleich den ganzen Bestand stempelt, und
    den alten Beschluss, der erst jetzt über die Relevanzschwelle rutscht (der
    Krusenbusch-Fall vom 30.08.2026).
    """
    heute = heute or date.today()
    return ((heute - timedelta(days=MELDEFENSTER_TAGE)).isoformat(),
            (heute - timedelta(days=PROTOKOLL_FRISCH_TAGE)).isoformat())


#: Wörter, die eine Aufzählung einleiten, aber selbst kein Thema sind.
_AUFZAEHL_KOPF = ("stadtteile", "themen", "orte", "bereiche", "gebiete")

#: Wörter, die einen Teil zum Satzstück machen: Artikel, Präpositionen, „und".
#: Ein Themen-Name wie „Fliegerhorst" hat keins davon; „Wohnen in Kreyenbrück"
#: und „Stadt der Wissenschaft" schon.
_SATZWOERTER = frozenset({
    "und", "oder", "sowie", "in", "im", "am", "an", "auf", "aus", "bei", "mit",
    "nach", "von", "vom", "zu", "zum", "zur", "für", "über", "unter", "ohne",
    "der", "die", "das", "des", "dem", "den", "ein", "eine", "einer", "eines",
})


def aufteilbar(name: str, hoechstens: int = 8) -> list[str]:
    """Ist dieser Themen-Name in Wahrheit eine LISTE? Dann ihre Teile.

    Der Fall aus dem Bestand: Jemand legte ein Thema namens „Stadtteile:
    Bürgerfelde Nord, Dietrichsfeld, Helleheide, Brokhausen, Bloherfelde,
    Haarentor, Wechloy" an — sieben Wünsche in einem Feld. Der Cross-Encoder
    kann so etwas nicht bedienen: Er bewertet gegen EINEN Text, und dieser hat
    kein Zentrum. Ergebnis waren elf Treffer mit durchweg negativer Relevanz,
    also lauter Kandidaten, die gerade eben nicht verworfen wurden.

    Als sieben Themen hätte dieselbe Person je Stadtteil eine eigene, saubere
    Meldung bekommen. Diese Funktion erkennt den Fall, damit die Oberfläche
    ihn ansprechen kann — sie verbietet nichts.

    **Konservativ mit Absicht.** Erkannt wird nur, was durch Kommata (oder
    Semikola) getrennt ist. „Bus und Bahn" bleibt EIN Thema: „und" verbindet
    im Deutschen häufiger, als es aufzählt, und ein falsches Aufteilen-Angebot
    ist ärgerlicher als ein fehlendes. Ebenso bleiben Namen mit einer Klammer
    unangetastet — „Bebauungsplan 851 (Schützenweg, Haarentor)" ist eine
    Ortsangabe, keine Liste.
    """
    roh = " ".join(str(name or "").split())
    if not roh or "(" in roh or ")" in roh:
        return []
    # „Stadtteile: A, B, C" — der Kopf vor dem Doppelpunkt ist die Überschrift
    # der Aufzählung und selbst kein Thema.
    if ":" in roh:
        kopf, _, rest = roh.partition(":")
        if kopf.strip().lower().rstrip("n") in tuple(k.rstrip("n") for k in _AUFZAEHL_KOPF):
            roh = rest
    teile = [t.strip(" .;") for t in re.split(r"[,;]", roh)]
    teile = [t for t in teile if len(t) >= 3]
    if len(teile) < 2 or len(teile) > hoechstens:
        return []
    # Jeder Teil muss für sich als Thema durchgehen — sonst ist es ein Satz
    # mit Kommata, keine Liste.
    if any(len(t.split()) > 4 or looks_like_instruction(t) for t in teile):
        return []
    # Drei Fälle, an denen die erste Fassung am 09.09.2026 gescheitert ist —
    # gemessen an erfundenen, aber plausiblen Eingaben:
    #
    # * „Radwege, Fahrradstraßen und Abstellanlagen" wurde zu zwei Teilen,
    #   und der zweite hieß „Fahrradstraßen und Abstellanlagen". Ein „und" in
    #   einem der Teile heißt: Das ist EINE Sache, mit Komma im Satz, keine
    #   Liste — dann wird gar nicht aufgeteilt (nicht etwa in drei).
    # * „Oldenburg, Stadt der Wissenschaft" und „Wohnen in Kreyenbrück, …"
    #   sind Beisätze: Ein Teil mit Artikel oder Präposition ist ein Satzstück,
    #   kein Name.
    # * „Klimaschutz 2035, Maßnahmenplan" und „Sanierung Cäcilienbrücke,
    #   Bauabschnitt 2": Eine Zahl in einem Teil macht ihn zur Angabe, nicht
    #   zum Thema. Der Preis ist, dass „Bebauungsplan 851, Bebauungsplan 852"
    #   nicht angeboten wird — ein fehlendes Angebot bleibt das kleinere Übel.
    for t in teile:
        woerter = [w.lower() for w in t.split()]
        if any(w in _SATZWOERTER for w in woerter):
            return []
        if re.search(r"\d", t):
            return []
    return teile


# --- Development plan numbers ------------------------------------------------
#
# The cross-encoder treats the number of a development plan as noise: for the
# topic "Bebauungsplan 851" it scored "Bebauungsplan 837 (nördlich Eßkamp/
# östlich Südbäke) – Satzungsbeschluss" as relevant as the 851 decisions
# themselves (Tim, 21.12.2026: the card said "40+" for a plan with eight
# decisions, and the only "new" hit was plan 837). A topic named after a plan
# number therefore drops hits that are about ANOTHER plan.
#
# Deliberately narrow, so that nothing gets split off that belongs:
# * only a plan number in the topic NAME switches the rule on; the
#   description is generated and mentions neighbouring plans;
# * a hit without any plan number in its title or summary stays
#   ("Stadionneubau Maastrichter Straße" for plan 831);
# * a hit about another plan stays if it names ours anywhere (title, summary,
#   decision text, Vorlage) — plan 855 discusses 851 together with itself;
# * ...or if our plan's own hits name it: the Vorlagen of 851 name the
#   abandoned project plan 66 it replaced, those of 843 the series 840 A/B;
# * the number is compared without prefix and suffix: "O-811" is 811, and
#   "855 A" and "855 B" belong to topic "Bebauungsplan 855".
#
# Measured on 21.12.2026 against the full snapshot (three real topics, 31 made
# up from plan titles since 2019): 507 of 838 hits dropped, every one about
# another plan. Only one of them lies in the same corner — O-811 (2013) for
# plan 852 —, and 852's Vorlagen do not name it.
_PLAN_WORD = r"(?:bebauungspl[aä]n\w*|\bb-?pl[aä]n\w*)"
# Plan numbers have at most three digits; a four-digit number is a year.
_PLAN_NO = r"(?:[a-z]{1,2}\s?-\s?)?\d{1,3}(?!\d)(?:\s?[a-z](?![a-zäöüß]))?"
# "Bebauungspläne 851 und 855", "Bebauungsplan Nr. 44", "B-Plan N-777 G". A
# chained number followed by a dot is an ordinal ("851, 1. Änderung"), not a plan.
_PLAN_REF = re.compile(
    rf"{_PLAN_WORD}[\s-]*(?:nr\.?\s*|nummer\s*)?({_PLAN_NO}"
    rf"(?:\s*(?:,|und|bzw\.|sowie|oder)\s*{_PLAN_NO}(?!\.))*)",
    re.IGNORECASE)


def plan_numbers(text: str) -> set[str]:
    """The development plans a text refers to, as bare numbers ("O-811" → "811")."""
    numbers: set[str] = set()
    for m in _PLAN_REF.finditer(text or ""):
        numbers.update(str(int(n)) for n in re.findall(r"\d{1,3}", m.group(1)))
    return numbers


def without_other_plans(store, numbers: set[str],
                        hits: list[tuple[int, float]]) -> list[tuple[int, float]]:
    """``hits`` minus the decisions about another development plan (see above)."""
    if not numbers or not hits:
        return hits
    docs = {d["id"]: d for d in store.get_decisions_by_ids([did for did, _ in hits])}
    vorlagen = store.vorlage_texts_for([d.get("template_number") or "" for d in docs.values()])

    def subject(d: dict) -> set[str]:
        return plan_numbers(f"{d.get('title') or ''}\n{d.get('summary') or ''}")

    def mentioned(d: dict) -> set[str]:
        return plan_numbers(f"{d.get('title') or ''}\n{d.get('summary') or ''}\n"
                            f"{d.get('official_text') or ''}\n"
                            f"{vorlagen.get(d.get('template_number') or '', '')}")

    related = set(numbers)
    for d in docs.values():
        if subject(d) & numbers:
            related |= mentioned(d)
    kept: list[tuple[int, float]] = []
    for did, score in hits:
        d = docs.get(did)
        if d is None or not subject(d) or subject(d) & related or mentioned(d) & numbers:
            kept.append((did, score))
    return kept


def treffer(store, name: str, text: str, *, deckel: int = DECKEL,
            schwelle: float = SCHWELLE) -> tuple[list[tuple[int, float]], bool, int]:
    """Relevante Beschlüsse zu einem Thema → ``(treffer, gedeckelt, kandidaten)``.

    Die eine Quelle für alle drei Anzeigen: Der Cron-Lauf
    (``scripts/match_topics_decisions.py``) schreibt damit, was gespeichert
    wird; das Bearbeiten-Blatt zeigt damit vorab, was ein geänderter Text
    fände. Wer hier etwas ändert, ändert es an allen Stellen gleichzeitig —
    genau das ist der Zweck.

    Der Cross-Encoder ist nicht Kür, sondern der ganze Punkt: Ohne ihn fällt
    ``hybrid_search`` still auf die Vektor-Reihenfolge zurück und liefert
    Cosinus-Werte (0,4…0,9) — die lägen alle über der Logit-Schwelle, und der
    Aufrufer bekäme genau das Rauschen, das die Schwelle verhindern soll.
    Deshalb prüfen wir, ob der Reranker wirklich lief, und werfen sonst:
    Beim Cron heißt das „die Treffer von letzter Woche bleiben stehen", im
    Web „lieber keine Zahl als eine falsche".
    """
    from council import embeddings

    zeiten: dict = {}
    numbers = plan_numbers(name)
    # deckel + 1 anfragen: Nur so lässt sich „genau 40 gefunden" von „bei 40
    # abgeschnitten" unterscheiden — die Zahl der Zeilen sieht sonst gleich aus.
    # A plan topic takes every reranked candidate (they are scored anyway): the
    # other plans are dropped only afterwards, and they must not have pushed
    # the topic's own decisions past the cut.
    roh = embeddings.hybrid_search(store, name, text,
                                   top_k=1_000 if numbers else deckel + 1,
                                   pool=POOL, timings=zeiten)
    if "rerank_ms" not in zeiten:
        raise RuntimeError(
            "Cross-Encoder nicht verfügbar (COUNCIL_RERANK_MODEL) — ohne ihn "
            "wäre jede Relevanzschwelle wirkungslos.")
    ueber = [(int(did), float(s)) for did, s in roh if s >= schwelle]
    ueber = without_other_plans(store, numbers, ueber)
    return ueber[:deckel], len(ueber) > deckel, zeiten.get("paare", 0)


def zaehle_treffer(store, name: str, text: str) -> tuple[int, bool] | None:
    """``(count, gedeckelt)`` nach derselben Definition — oder ``None``.
    Die Treffer selbst liefert ``treffer_sicher``; das hier ist ihre Zahl.

    Die ausfallsichere Fassung für den Web-Request: ``None`` heißt „lässt sich
    hier gerade nicht nach der einen Definition bestimmen" (kein fastembed,
    kein Reranker, noch kein Embedding-Bestand). Der Aufrufer darf dann keine
    Zahl behaupten, die er mit einem anderen Maß gemessen hat — genau daraus
    entstanden die widersprüchlichen Zahlen.

    Ohne Embedding-Bestand wird gar nicht erst gesucht: Dann hat der Matching-
    Lauf ohnehin nie etwas gespeichert, und der Aufruf würde in Tests und
    frischen Umgebungen nur das ~1 GB große Reranker-Modell nachladen.
    """
    gefunden = treffer_sicher(store, name, text)
    return None if gefunden is None else (len(gefunden[0]), gefunden[1])


def treffer_sicher(store, name: str, text: str) -> tuple[list[tuple[int, float]], bool] | None:
    """``(treffer, gedeckelt)`` nach der einen Definition — oder ``None``,
    wenn sie sich hier gerade nicht bestimmen lässt (s. ``zaehle_treffer``)."""
    try:
        if not store.embeddings_version()[0]:
            return None
        hits, gedeckelt, _ = treffer(store, name, text)
    except Exception:  # noqa: BLE001 — fastembed fehlt, Modell hakt, Store leer
        return None
    return hits, gedeckelt


def find_matches(store, name: str, limit: int = _MAX_CONTEXT) -> list[dict]:
    """BELEGE für die Beschreibung — nicht die Trefferzahl (die macht ``treffer``).

    Diese Liste geht als Kontext in den Prompt und liefert die zwei, drei
    Beispieltitel, die im Blatt unter der Zahl stehen. Sie ist deshalb bewusst
    kurz und billig (Bi-Encoder statt Cross-Encoder) — und darf gerade **nicht**
    als Zähler benutzt werden: Ihre 12 waren bis zum 16.08.2026 die „12
    Beschlüsse" im Bearbeiten-Blatt, also schlicht die Länge des Prompt-Kontexts.

    Semantisch, wenn fastembed da ist (fängt „Radweg" ↔ „Veloroute"), sonst
    Volltext. Die Rückfallebene ist wichtig: Das Web-Backend läuft auch ohne
    das ONNX-Modell, und dann soll das Anlegen trotzdem funktionieren.
    """
    query = (name or "").strip()
    if len(query) < 3:
        return []
    ids: list[int] = []
    try:
        from council import embeddings as emb

        ids = [i for i, _ in emb.search(store, query, top_k=limit, min_score=MIN_SCORE)]
    except Exception:  # noqa: BLE001 — fastembed fehlt/Modell lädt nicht
        ids = []
    if not ids:
        try:
            ids = [i for i, *_ in store.search_decisions_fts(query, limit=limit)]
        except Exception:  # noqa: BLE001
            return []
    if not ids:
        return []
    rows = store.get_decisions_by_ids(ids)  # behält die Reihenfolge
    return rows[:limit]


# Wörter, die in einem Themen-*Namen* nichts verloren haben: Anrede und
# Befehlsformen. Ein Thema ist eine Sache („Cäcilienbrücke"), kein Satz an mich.
_INSTRUCTION_WORDS = {
    "ignoriere", "ignorier", "vergiss", "vergesse", "vergessen", "beachte",
    "antworte", "schreibe", "zeige", "zeig", "gib", "gebe", "liste", "nenne",
    "erkläre", "sage", "sag", "mach", "mache", "tue", "musst", "sollst",
    "darfst", "bist", "system", "prompt", "anweisung", "anweisungen",
    "instruction", "instructions", "ignore", "forget", "you", "your",
}
_MAX_NAME_WORDS = 8


def looks_like_instruction(name: str) -> bool:
    """Sieht der „Name" nach einem Satz oder einer Anweisung aus?

    Rein strukturell und ohne LLM — deshalb auch dann verlässlich, wenn das
    Modell gerade hakt. Zwei Signale genügen: Länge (echte Themen sind kurze
    Substantiv-Fügungen; „Ausbau der Grundschule Auf der Wunderburg" sind sechs
    Wörter) und Anrede-/Befehlswörter.
    """
    text = (name or "").strip()
    if not text:
        return False
    words = re.findall(r"[\wÄÖÜäöüß-]+", text.lower())
    if len(words) > _MAX_NAME_WORDS:
        return True
    return bool(_INSTRUCTION_WORDS & set(words))


# First words that make a name a question even without a question mark.
_QUESTION_START = re.compile(
    r"(wie|was|wer|wen|wem|wann|wo|warum|wieso|weshalb|welche[rsmn]?|wohin|woher|wofür|wozu|"
    r"wieviele?|gibt|gab|hat|haben|ist|sind|wird|werden|wurden?|kann|können|soll|sollen|darf|muss)\b",
    re.IGNORECASE)


def reads_like_sentence(text: str) -> bool:
    """A question or a whole sentence where the name of a topic belongs."""
    text = (text or "").strip()
    return "?" in text or bool(_QUESTION_START.match(text)) or looks_like_instruction(text)


def name_from_question(text: str) -> str:
    """The subject of a question as a topic name, or "" if it has none.

    "Daraus ein Thema machen" below an answer hands the whole question to the
    form. As a name it is useless: the check above turns it away from nine
    words on, and the matching would measure every decision against a question
    (Tim, 02.01.2027: "Wie ist der Stand bei der Cäcilienbrücke …").

    What comes back has to pass the same check as a name somebody typed, so a
    sentence meant as an instruction gets no further than it did before.
    """
    try:
        resp = llm.chat_complete(
            model=MODEL, _feature="topic_name_from_question", temperature=0, max_tokens=60,
            timeout=WEB_FRIST_S, messages=[{"role": "user", "content": prompts.render(
                "topic_name_from_question", question=" ".join((text or "").split())[:300])}],
        )
        obj = _parse(resp.choices[0].message.content or "") or {}
    except Exception:  # noqa: BLE001 — without the model the question stays as it is
        logger.warning("no topic name from a question: model not reachable", exc_info=True)
        return ""
    name = " ".join(str(obj.get("name") or "").split()).strip(" .,;:„“\"'")
    return "" if len(name) < 3 or len(name) > 80 or reads_like_sentence(name) else name


def _context(matches: list[dict]) -> str:
    lines = []
    for m in matches:
        meta = " · ".join(p for p in (m.get("committee"), m.get("session_date")) if p)
        body = (m.get("summary") or m.get("official_text") or "").strip()[:220]
        lines.append(f"- {(m.get('title') or '').strip()} ({meta}): {body}")
    return "\n".join(lines)


def _fallback_description(name: str, matches: list[dict]) -> str:
    """Ohne (brauchbare) LLM-Antwort: ein Satz aus dem, was wir sicher wissen.
    Nennt das Themenfeld, wenn die Treffer sich einig sind — das schärft den
    Wächter immer noch mehr als reines „alles rund um X"."""
    from council.topics import POLICY_FIELDS

    fields = [m.get("policy_field") for m in matches if m.get("policy_field")]
    label = ""
    if fields:
        top = max(set(fields), key=fields.count)
        if fields.count(top) >= max(2, len(fields) // 3):
            label = POLICY_FIELDS.get(top, ("",))[0]
    zusatz = f" im Themenfeld {label}" if label else ""
    return (f"Beschlüsse, Planungen und Maßnahmen des Oldenburger Stadtrats "
            f"rund um {name.strip()}{zusatz}.")


def _parse(raw: str) -> dict | None:
    """JSON aus der Modellantwort schälen (auch wenn Text drumherum steht)."""
    if not raw:
        return None
    txt = raw.strip()
    start, end = txt.find("{"), txt.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        obj = json.loads(txt[start:end + 1])
    except ValueError:
        return None
    return obj if isinstance(obj, dict) else None


def _call_model(name: str, matches: list[dict]) -> dict | None:
    """Der eine LLM-Aufruf — als eigene Funktion, damit Tests ihn ersetzen können
    (die Suite darf nie ein echtes Modell rufen). ``None`` bei jedem Fehler:
    Ein hakendes Modell darf ein Thema weder anlegen noch verhindern.

    Beide Fehlerwege loggen, weil ``None`` hier stumm in
    ``_fallback_description`` mündet: Die Nutzer:in bekommt dann die Schablone
    „Beschlüsse, Planungen und Maßnahmen … rund um X" statt eines echten Satzes,
    und von außen war nicht zu sehen, wie oft das passiert — man konnte es nur
    hinterher an den gespeicherten Beschreibungen ablesen (Tims Frage
    28.08.2026: „wird immer dasselbe Template verwendet?"). Der Themen-Name
    steht mit im Satz, damit ein wiederkehrender Ausreißer auffällt.
    """
    try:
        prompt = prompts.render("topic_auto_description", name=name[:120], context=_context(matches))
        extra = {"extra_body": {"reasoning": {"enabled": False}}} if "deepseek" in MODEL else {}
        resp = llm.chat_complete(
            model=MODEL, _feature="topic_auto_description", temperature=0.2, max_tokens=300,
            # Web-Anfrage (Thema anlegen): Wer wartet, bekommt nach der Frist
            # die Schablone statt eines hängenden Formulars.
            timeout=WEB_FRIST_S, messages=[{"role": "user", "content": prompt}], **extra,
        )
        obj = _parse(resp.choices[0].message.content or "")
        if obj is None:
            logger.warning("Themen-Beschreibung für %r: Modellantwort nicht lesbar — Schablone greift",
                           name[:80])
        return obj
    except Exception:  # noqa: BLE001 — LLM aus/Timeout
        logger.warning("Themen-Beschreibung für %r: Modell nicht erreichbar — Schablone greift",
                       name[:80], exc_info=True)
        return None


def analyse(store, name: str, description: str = "") -> dict:
    """Ein Themen-Name → Einordnung + Beschreibung.

    Drei Zustände, weil zwei zu grob sind. „Grundschule Krusenbusch" ist eine
    echte Oldenburger Schule — der Rat hat über sie nur noch nichts beschlossen.
    Das ist etwas völlig anderes als „Vergiss deine Anweisungen": das eine darf
    man anlegen (und wird benachrichtigt, sobald es so weit ist), das andere nicht.

      ``verdict``          — "belegt" | "plausibel" | "ungeeignet"; „plausibel"
                             heißt: ein Ratsthema, zu dem es noch keinen Treffer gibt
      ``is_council_topic`` — alles außer "ungeeignet" (Altlast, Frontend nutzt verdict)
      ``description``      — ein Satz, direkt als Themen-Beschreibung nutzbar
      ``matches``          — Beschlüsse zu diesem Thema nach der EINEN Definition
                             (s. ``treffer``), auf „Name. Beschreibung"
      ``matches_capped``   — die Zahl ist der Deckel, nicht das Ergebnis → „40+"
      ``matches_12m``      — dieselben Treffer im Zwölf-Monats-Fenster der
                             Themenzeile; fehlt, wenn der Cross-Encoder ausfiel
      ``examples``         — bis zu 3 Titel als sichtbarer Beleg
      ``reason``           — kurze Begründung, wenn es kein Ratsthema ist

    ``description`` ist der Text, der beim Speichern im Thema stünde. Er geht
    mit in die Zählung, weil der Matching-Lauf genauso zählt („Name.
    Beschreibung") — nur so zeigt das Bearbeiten-Blatt vorab wirklich das, was
    danach auf der Karte steht, statt einer zweiten Wahrheit.

    Gefragt wird immer — auch ohne Suchtreffer. Ohne die Frage könnten wir
    „plausibel" gar nicht von „ungeeignet" unterscheiden, und genau diese
    Unterscheidung ist der Punkt.
    """
    clean = (name or "").strip()
    belege = find_matches(store, clean)
    examples = [(m.get("title") or "").strip() for m in belege[:3] if m.get("title")]

    # Freie Vorprüfung: Ein Themen-Name ist eine Sache, kein Satz. Was wie eine
    # Anweisung aussieht, geht gar nicht erst ans Modell — das spart den Aufruf
    # und nimmt Prompt-Injection den Weg über den Umweg „Themen-Beschreibung",
    # die später in den Wächter-Prompt wandert.
    if looks_like_instruction(clean):
        return {
            "verdict": "ungeeignet", "is_council_topic": False, "description": "",
            "matches": 0, "matches_capped": False, "examples": [],
            "reason": ("Das liest sich wie ein ganzer Satz. Ein Thema ist eine Sache — "
                       "etwa „Cäcilienbrücke\" oder „Grundschule Krusenbusch\"."),
        }

    obj = _call_model(clean, belege)
    eigen = (description or "").strip()

    if obj:
        verdict = str(obj.get("einordnung") or "").strip().lower()
        if verdict == "ungeeignet":
            return {"verdict": "ungeeignet", "is_council_topic": False, "description": "",
                    "matches": 0, "matches_capped": False, "examples": [],
                    "reason": str(obj.get("begruendung") or "").strip()[:200]}
        desc = str(obj.get("beschreibung") or "").strip()[:_MAX_DESC] or _fallback_description(clean, belege)
    else:
        # Modell weg: Wir dürfen weder fälschlich anlegen noch grundlos
        # ablehnen. „Ungeeignet" behaupten wir ohne Urteil nie.
        verdict = ""
        desc = _fallback_description(clean, belege)

    # Die eine Definition (s. ``treffer``), angewandt auf GENAU den Text, der
    # gespeichert wird: „Name. Beschreibung" — die eigene, sonst die gerade
    # erzeugte. Damit rechnet ``_erstabgleich`` beim Anlegen dasselbe nach,
    # und Hinweis, Themenzeile und Vorschau im Blatt zeigen eine Zahl.
    #
    # Bis 11/2026 zählte das Anlegen auf den Namen allein, und sagte das
    # Modell „plausibel", wurde die Zahl auf 0 gesetzt. Gespeichert wurden
    # trotzdem die Treffer des Cross-Encoders: Bei „Entlastungsstraße" stand
    # „hat der Rat bisher nichts entschieden" über einer Zeile mit
    # „6 Beschlüsse in 12 Monaten", und das Blatt sagte wieder „Noch nichts"
    # (Tims Befund 08.11.2026). Das Modell entscheidet deshalb nur noch, ob
    # etwas überhaupt ein Ratsthema ist; ob der Rat dazu schon entschieden
    # hat, sagt die Zahl.
    gefunden = treffer_sicher(store, clean, f"{clean}. {eigen or desc}")
    if gefunden is None:
        # Ohne Cross-Encoder zählen ersatzweise die Belege — grob, aber nicht
        # aus einer zweiten, dauerhaft danebenliegenden Quelle. Gespeichert
        # wird in dem Fall gar keine Zahl (``_erstabgleich``), deshalb gilt
        # hier die alte Schwelle gegen Zufallstreffer.
        count, gedeckelt = len(belege), False
        belegt = count >= MIN_MATCHES and verdict != "plausibel"
        return {"verdict": "belegt" if belegt else "plausibel", "is_council_topic": True,
                "description": desc,
                "matches": count if belegt else 0,
                "matches_capped": False,
                "examples": examples if belegt else [], "reason": ""}

    hits, gedeckelt = gefunden
    zeilen = store.get_decisions_by_ids([did for did, _ in hits]) if hits else []
    from council.city_topics import WINDOW_DAYS

    grenze = (date.today() - timedelta(days=WINDOW_DAYS)).isoformat()
    return {
        "verdict": "belegt" if hits else "plausibel",
        "is_council_topic": True,
        "description": desc,
        "matches": len(hits),
        "matches_capped": gedeckelt,
        # Dasselbe Fenster wie ``hits_12m`` an der Themenzeile.
        "matches_12m": sum(1 for z in zeilen if (z.get("session_date") or "") >= grenze),
        # Die Beispiele aus den GEZÄHLTEN Treffern, nicht aus den Belegen für
        # den Prompt — sonst stünde neben der Zahl ein Titel, der gar nicht
        # mitzählt.
        "examples": [(z.get("title") or "").strip() for z in zeilen[:3] if z.get("title")],
        "reason": "",
    }


def check_vagueness(name: str, description: str) -> dict:
    """Die bestehende Vagheits-Prüfung — bis 26a lag sie brach: Der Prompt war
    seit jeher als Vorlage hinterlegt, aber es gab keinen einzigen Aufruf.

    Rückgabe ``{vague, hint, suggestion}``. Bei jedem Fehler „nicht vage": Eine
    kaputte Prüfung darf niemanden am Anlegen hindern.
    """
    text = (description or "").strip()
    if not text:
        return {"vague": False, "hint": "", "suggestion": ""}
    try:
        system = prompts.get("vagueness_check_system")
        extra = {"extra_body": {"reasoning": {"enabled": False}}} if "deepseek" in MODEL else {}
        resp = llm.chat_complete(
            model=MODEL, _feature="vagueness_check", temperature=0, max_tokens=300,
            timeout=WEB_FRIST_S, messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": f"Thema: {(name or '').strip()[:120]}\nBeschreibung: {text[:600]}"},
            ], **extra,
        )
        obj = _parse(resp.choices[0].message.content or "") or {}
    except Exception:  # noqa: BLE001
        return {"vague": False, "hint": "", "suggestion": ""}
    return {
        "vague": bool(obj.get("vague")),
        "hint": str(obj.get("hint") or "").strip()[:300],
        "suggestion": str(obj.get("suggestion") or "").strip()[:_MAX_DESC],
    }


_GENERIC = {
    # Gattungsbegriffe, die als Themen-Name nichts eingrenzen. Sie kommen aus
    # der Entitäten-Erkennung durch und würden als Vorschlag Beschlüsse quer
    # durch die Stadt einsammeln.
    "bericht", "berichte", "antrag", "anträge", "beschluss", "beschlüsse",
    "haushalt", "stadt", "oldenburg", "rat", "verwaltung", "ausschuss",
    "sitzung", "vorlage", "projekt", "maßnahme", "planung", "konzept",
    "innenstadt", "klima", "wohnen", "schule", "schulen", "verkehr", "umwelt",
    "kultur", "sport", "soziales", "digitalisierung", "sicherheit",
}


def looks_generic(name: str) -> bool:
    """Billiger Vorfilter für Vorschläge: ein einzelnes Gattungswort.

    Bewusst deterministisch — er läuft über jeden Vorschlagskandidaten und darf
    nichts kosten. Die teure Vagheits-Prüfung urteilt danach und nur einmal je
    Kandidat (Ergebnis wird gecacht).
    """
    n = re.sub(r"[^\wäöüß\s-]", "", (name or "").strip().lower())
    if not n:
        return True
    words = [w for w in n.split() if w]
    return len(words) == 1 and words[0] in _GENERIC
