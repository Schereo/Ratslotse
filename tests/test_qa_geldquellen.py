"""Welche Haushalts-Quelle zieht welche Frage? — der Messkorpus.

Tims Auftrag im Wortlaut: „bitte auch mit Tests ob die richtigen APIs auch bei
den entsprechenden Fragen angesprochen werden, auch gucken wie genau die Frage
formuliert sein muss damit die richtigen Daten dazugeholt werden."

Gemessen wird deshalb nicht, ob eine Antwort plausibel klingt, sondern welche
**Store-Methoden** eine Frage tatsächlich aufruft. Der Korpus unten ist die
Messtabelle; ``_MessStore`` protokolliert jeden Zugriff, und die
Formulierungs-Varianten prüfen, wie robust die Erkennung gegen Umformulierung
ist.

OHNE LLM-CALL. Die Suite läuft in der CI ohne API-Schlüssel (conftest.py killt
ihn bewusst), und der Fragetyp ist hier deshalb ein *Eingabewert*, kein
Messwert: ``geld_facetten`` ist genau deshalb deterministisch am Fragewortlaut
gebaut. Die Klassifikation selbst — sagt das Analyse-Modell zu „Was kostet die
Feuerwehr?" wirklich ``geld``? — prüft der manuell startbare Lauf am Dateiende::

    OPENROUTER_API_KEY=… .venv/bin/python tests/test_qa_geldquellen.py

Er ist bewusst KEIN Test: ein LLM-Call gehört nicht in eine Suite, die bei
jedem Push läuft.
"""
import pytest

from council import geld, qa
from council.store import CouncilStore


# ---------------------------------------------------------------------------
# Der Korpus
# ---------------------------------------------------------------------------
# Je Fall: Frage, Fragetyp (wie ihn die LLM-Analyse liefern würde) und die
# Quellen, die geladen werden SOLLEN. Die Namen sind die Facetten aus
# ``qa.GELD_FACETTEN``; welche Store-Methode dahintersteht, steht in
# ``ERWARTETE_METHODEN`` weiter unten — und wird mitgeprüft, damit eine
# umbenannte Methode hier auffliegt statt still nichts mehr zu laden.

KORPUS: list[tuple[str, str, set[str]]] = [
    # --- Tims sechs Pflichtfragen ------------------------------------------
    # „Was kostet X?" ist die Frage der Produktebene: dort steht eine Aufgabe
    # mit ihren Kosten. Der Teilhaushalt (plan) trägt die grobe Summe dazu.
    # Seit 09/2026 wird auch der Ansatz GEFRAGT (Posten-Ebene: „Personal" →
    # Personalaufwendungen); in den Kontext kommt er nur bei einem Treffer im
    # Fragewortlaut — s. test_qa_posten.py und die Stadion-Regression unten.
    ("Was kostet die Feuerwehr?", "money", {"accounts", "plan", "produkte", "ansatz"}),
    # Dieselbe Frage als KOMPOSITUM. `\bkost` trifft nur „kostet"/„Kosten" am
    # Wortanfang; „Personalkosten", „Baukosten", „Betriebskosten" gingen bis
    # zum 17.08. leer aus — gemessen, nicht vermutet. Die Endung `kosten\b`
    # fängt sie. Beim Personal kommt der Stellenplan dazu, und das ist die
    # bessere Antwort: Personalausgaben ohne die Stellen dahinter sind eine
    # Zahl ohne Erklärung.
    ("Wie hoch sind die Personalkosten?", "money", {"accounts", "plan", "produkte", "stellenplan", "ansatz"}),
    ("Was sind die Baukosten der Schule?", "money", {"accounts", "plan", "produkte", "ansatz"}),
    # Plan gegen Ist — das kann NUR der Jahresabschluss beantworten.
    # `kassensicht` kommt seit 08/2026 mit jedem `ist` mit: Für 2024 weist die
    # Ergebnisrechnung einen Überschuss aus und die Finanzrechnung einen
    # Fehlbetrag an Finanzmitteln. Wer nur eine der beiden nennt, sagt die
    # halbe Wahrheit — und zwar je nach Zufall die optimistische oder die
    # pessimistische Hälfte.
    ("Hat die Stadt 2024 mehr ausgegeben als geplant?", "money",
     {"accounts", "plan", "ist", "kassensicht"}),
    # Das „Warum" steht in den Erläuterungen; die Steuer-Ist-Zahlen und der
    # NFAG-Dämpfer gehören dazu, sonst klingt jede Mehreinnahme nach Gewinn.
    ("Warum kam so viel mehr Gewerbesteuer rein?", "money",
     {"accounts", "gruende", "ist", "taxes", "ausgleich", "kassensicht"}),
    # Präzise und allein: eine Prüfbericht-Frage will keinen Haushaltsplan.
    ("Was hat das Rechnungsprüfungsamt beanstandet?", "topic", {"pruefung"}),
    # „Insgesamt" ist das Stichwort für den Konzern: der Kernhaushalt
    # antwortet mit 799 Mio., der Gesamtabschluss mit 1.242 Mio.
    ("Was kostet die Stadt insgesamt?", "money", {"accounts", "plan", "produkte", "konzern", "ansatz"}),
    # Keine Betragsfrage — eine Rechtsfrage. Nur die Produktebene führt die
    # Auftragsgrundlage je Aufgabe.
    ("Muss die Stadt das Theater betreiben?", "topic", {"accounts", "produkte"}),
    ("Warum steigen die Abfallgebühren?", "topic", {"accounts", "fees", "fee_rates"}),
    ("Wie hoch ist die Straßenreinigungsgebühr?", "money", {"accounts", "fees", "fee_rates"}),
    ("Wie werden die Müllgebühren berechnet?", "topic", {"accounts", "fees", "fee_rates"}),

    # --- Weitere echte Fragen ----------------------------------------------
    ("Wie viel gibt Oldenburg für Soziales aus?", "money", {"accounts", "plan", "produkte", "ansatz"}),
    ("Wie hoch ist der Hebesatz der Grundsteuer?", "money",
     {"accounts", "taxes", "ausgleich", "tax_rates"}),
    ("Wie steht Oldenburg im Vergleich zu Osnabrück da?", "money", {"vergleich"}),
    # Seit 11/2026 wird dabei auch das Haushaltssicherungskonzept GEFRAGT: Es
    # ist die Liste dessen, was die Verwaltung tatsächlich streichen will. In
    # den Kontext kommt es nur mit einer Maßnahme, die das Stichwort der
    # Frage nennt (tests/test_geld_sicherung.py).
    ("Welche Aufgaben könnte die Stadt streichen?", "topic", {"accounts", "produkte", "sicherung"}),
    # „Steuereinnahmen" trägt „einnahm" und zieht damit auch die Plan-Seite —
    # gewollt: Die Antwort kann Ist und Ansatz nebeneinanderstellen.
    ("Wie hoch waren die Steuereinnahmen?", "money",
     {"accounts", "plan", "ansatz", "taxes", "ausgleich"}),

    # --- Die vier Schichten, die die KI-Frage bis 17.08. nicht kannte -------
    # Vorher zog jede dieser Fragen die falsche Quelle oder gar keine; die
    # Messung dazu steht im Kopf von `test_neue_facetten_ziehen_allein`.
    #
    # Schulden sind ein BESTAND. Vorher: {"plan"} — der Ergebnishaushalt, in
    # dem der Schuldenstand nicht vorkommt.
    ("Wie viel Schulden hat Oldenburg?", "money", {"schulden"}),
    # Der ANDERE Haushalt. Vorher: {} bzw. {"plan"}.
    #
    # Seit 17.08. IMMER BEIDE: `investitionen` ist der Plan aus dem
    # Haushaltsplan, `gebaut` das Ist aus dem Statistischen Jahrbuch. Die
    # Frage sagt fast nie, welches von beidem gemeint ist — und die Regel
    # „nie voneinander abziehen" hinge an einer Zahl, die gar nicht im
    # Kontext steht, wenn nur eine der beiden käme.
    ("Was wird gebaut?", "topic", {"investitionen", "gebaut", "measures"}),
    ("Wie viel investiert die Stadt?", "money",
     {"investitionen", "gebaut", "measures"}),
    # Stellen statt Euro. Vorher: {} — Personalfragen bekamen Aufwendungen.
    ("Wie viele Stellen sind unbesetzt?", "topic", {"stellenplan"}),
    ("Wie viele Mitarbeiter hat die Stadt?", "topic", {"stellenplan"}),
    # Die Änderungslisten. Vorher: {"plan", "ansatz"} — die Plan-Zahlen des
    # Haushalts, aber kein Wort darüber, wer ihn ändern wollte.
    ("Wer wollte den Haushalt ändern?", "topic", {"accounts", "plan", "ansatz", "antraege", "amendments"}),
    ("Welche Änderungslisten gab es zum Haushalt 2026?", "topic",
     {"accounts", "plan", "ansatz", "antraege", "amendments"}),

    # --- Negativfälle -------------------------------------------------------
    # Ohne diese Zeilen optimiert man auf „lädt immer alles" und überflutet
    # den Kontext. Jede Frage hier muss GAR KEINE Haushaltsquelle ziehen.
    ("Wie ist der Stand beim Stadion?", "history", set()),
    ("Was wurde zum Stadion beschlossen?", "topic", set()),
    ("Wer stimmte gegen den Stadionumbau?", "party", set()),
    ("Wie lief die Debatte um das Stadion?", "history", set()),
    ("Was ist am Fliegerhorst geplant?", "topic", set()),
    ("Was wurde zum Radweg an der Donnerschweer Straße beschlossen?", "topic", set()),
    ("Wann tagt der Rat das nächste Mal?", "topic", set()),
    ("Was sagte die SPD zum Klimaschutz?", "party", set()),
    ("Was sagte die SPD zum Stadionneubau?", "party", set()),
    ("Wie hat sich die Diskussion um den Stadionneubau entwickelt?", "history", set()),
    # „Was ist die GSG?" stand hier, solange es keine Quelle gab, die es
    # beantwortet — die Frage zog vorher den Ergebnishaushalt, in dem die GSG
    # nicht vorkommt. Seit 09/2026 gibt es den Beteiligungsbericht als eigene
    # Facette (`council/geld/companies.py`), und der IST die Antwort:
    # Wohnungsgesellschaft, wem sie gehört, was sie erwirtschaftet.
    ("Was ist die GSG?", "topic", {"companies"}),
    ("Wer ist im Verwaltungsausschuss?", "topic", set()),
    # Die Gegenprobe zu den vier Neuzugängen: Wörter, die ihnen nahekommen,
    # ohne sie zu meinen. „Anträge stellen" ist das Verb, keine Planstelle;
    # „Debatte" ohne Haushalts-Anker ist kein Haushaltsstreit.
    ("Wie viele Anträge stellen die Fraktionen?", "topic", set()),
    ("Wer stellte den Antrag zum Radweg?", "topic", set()),
    ("Was wurde zum Müllkonzept beschlossen?", "topic", set()),

    # --- Die fünfzehn Goldfragen der Jahresabschluss-Schichten (08/2026) ----
    # Bilanz, Kassensicht, Nachbewilligungen, Kennzahlen und die drei
    # Schuldenzahlen kamen mit den Parsern dieser Runde dazu. Ohne diese
    # Fälle beantwortet die KI-Frage sie aus dem Ergebnishaushalt — also mit
    # Zahlen, in denen keine davon vorkommt.

    # 1–3: Die Bilanz. Ein STICHTAG, kein Jahr — und deshalb bewusst ohne
    # `plan`: Wer nach dem Vermögen fragt, soll keine Jahresausgabe daneben
    # bekommen, die sich damit nicht verrechnen lässt.
    ("Wie hoch ist das Eigenkapital der Stadt Oldenburg?", "money", {"bilanz"}),
    ("Was besitzt die Stadt eigentlich?", "money", {"bilanz", "assets"}),
    ("Wie viel hat die Stadt für Pensionen zurückgestellt?", "money", {"bilanz"}),

    # 4–5: Die Kassensicht. Sie kommt auch ungefragt mit, sobald es um das Ist
    # geht — 2024 weist die Ergebnisrechnung einen Überschuss aus und die
    # Finanzrechnung einen Fehlbetrag, und nur beide zusammen sind ehrlich.
    ("Wie viel Geld ist 2024 tatsächlich geflossen?", "money", {"accounts", "kassensicht"}),
    ("Wie hoch waren die liquiden Mittel am Jahresende?", "money",
     {"bilanz", "kassensicht"}),   # „liquide" trifft beide Quellen — richtig so

    # 6–7: Nachbewilligungen. Geld außerhalb des beschlossenen Haushalts.
    ("Was wurde 2024 nachbewilligt?", "money", {"supplementary_approvals", "approvals"}),
    ("Wie viel wurde überplanmäßig bewilligt?", "money", {"supplementary_approvals", "approvals"}),

    # 8–10: Die Kennzahlen. Die einzige Quelle, die ihre Formeln mitliefert —
    # „Eigenkapitalquote" zieht zusätzlich die Bilanz, aus der sie stammt.
    ("Wie hoch ist die Eigenkapitalquote?", "money", {"bilanz", "indicators"}),
    ("Wie hat sich die Steuerquote entwickelt?", "money",
     {"accounts", "indicators", "taxes", "ausgleich"}),
    ("Welche Kennzahlen nennt die Stadt zu ihrem Abschluss?", "money",
     {"indicators"}),

    # 11–13: Die Bürgschaften — 220,3 Mio. €, die in keiner Schuldenreihe
    # stehen. Sie hängen an der Schulden-Facette, weil sie nur neben den
    # Schulden einen Sinn ergeben.
    ("Wofür bürgt die Stadt Oldenburg?", "money", {"schulden"}),
    ("Wie hoch ist der Bürgschaftsbestand?", "money", {"schulden"}),
    ("Welche Eventualverbindlichkeiten hat die Stadt?", "money", {"schulden"}),

    # 14–15: Die Gegenprobe. Beide Fragen klingen nach Haushalt und sind
    # keiner — „Bürgerbegehren" und „Oldenburg" haben beide „burg" im Wort,
    # und genau daran ist das erste Bürgschafts-Muster gescheitert.
    ("Wie ist der Stand beim Bürgerbegehren zum Schloss?", "topic", set()),
    ("Wie viele Bürgerinnen und Bürger hat Oldenburg?", "topic", set()),

    # --- Der Entwurf und die Haushaltssicherung (11/2026) -------------------
    # Bis dahin bekam „Wie hoch ist das Defizit im Haushalt 2027?" Vollzug
    # 2026 und Abschluss 2025, aber nicht die Zahl des Entwurfs; „Reicht die
    # Rücklage der Stadt noch?" bekam gar keinen Baustein.
    ("Wie hoch ist das Defizit im Haushalt 2027?", "money",
     {"accounts", "ansatz", "entwurf", "execution", "ist", "kassensicht", "plan"}),
    ("Warum fehlt der Stadt 2027 so viel Geld?", "money", {"accounts", "entwurf"}),
    ("Reicht die Rücklage der Stadt noch?", "topic", {"sicherung"}),
    ("Muss Oldenburg in die Haushaltssicherung?", "topic",
     {"accounts", "ansatz", "plan", "produkte", "sicherung"}),
    # Eine einzelne Maßnahme: Die Steuer-Quellen kommen, das Konzept dazu.
    ("Wird die Grundsteuer erhöht?", "money",
     {"accounts", "taxes", "ausgleich", "tax_rates", "sicherung"}),
    # Die Gegenprobe: „gestrichen" ohne Geldbezug ist Farbe, kein Sparen.
    ("Wurde die Fassade des Rathauses gestrichen?", "topic", set()),
]

#: Welche Store-Methode eine Facette anfasst. Die zweite Hälfte der Messung:
#: „richtige Quelle" heißt richtige Facette UND richtiger Datenzugriff.
ERWARTETE_METHODEN = {
    "fees": "gebuehren_fuer_begriffe",
    "plan": "haushalt_fuer_begriffe",
    "ansatz": "ansatz_fuer_begriffe",
    "ist": "result_actual_for_terms",
    "gruende": "abweichungsgruende_fuer_begriffe",
    "pruefung": "pruefberichte_fuer_begriffe",
    "produkte": "produkte_fuer_begriffe",
    "taxes": "steuern_fuer_begriffe",
    "ausgleich": "steuerkraft_kontext",
    "konzern": "konzern_kontext",
    "vergleich": "staedtevergleich_kontext",
    "schulden": "schulden_kontext",
    "investitionen": "investitionen_fuer_begriffe",
    "gebaut": "investitionen_ist_kontext",
    "stellenplan": "stellenplan_kontext",
    "antraege": "haushaltsantraege_kontext",
    "bilanz": "bilanz_kontext",
    "kassensicht": "kassensicht_kontext",
    "supplementary_approvals": "nachbewilligungen_kontext",
    "indicators": "kennzahlen_kontext",
    # Die Modul-Facetten für die letzten vier Tabellen ohne Zugang (09/2026).
    "fee_rates": "fee_rates_context",
    "assets": "assets_context",
    "approvals": "approvals_context",
    "population": "population_context",
    "schools": "schools_context",
}


class _MessStore:
    """Store-Attrappe, die jeden Zugriff protokolliert.

    Liefert absichtlich leere Ergebnisse: Gemessen wird, WAS gefragt wird —
    nicht, was zufällig in einer Test-Datenbank steht. Die Inhalte prüfen die
    Bausteine-Tests weiter unten an einer echten (tmp_path-)Datenbank."""

    def __init__(self, steuern_treffer: bool = False):
        self.aufrufe: list[str] = []
        self._steuern_treffer = steuern_treffer

    def _merken(self, name, value):
        self.aufrufe.append(name)
        return value

    def __getattr__(self, name):
        # Die Modul-Facetten (council/geld/) — ihre Methoden heißen im
        # Register; alles andere bleibt ein AttributeError wie zuvor.
        if name in geld.METHODEN.values():
            return lambda *a, **k: self._merken(name, None)
        raise AttributeError(name)

    def bilanz_kontext(self, **kw):
        return self._merken("bilanz_kontext", None)

    def gebuehren_fuer_begriffe(self, b, limit_jahre=4, **kw):
        return self._merken("gebuehren_fuer_begriffe", None)

    def kassensicht_kontext(self, **kw):
        return self._merken("kassensicht_kontext", None)

    def nachbewilligungen_kontext(self, year=None, **kw):
        return self._merken("nachbewilligungen_kontext", None)

    def kennzahlen_kontext(self, limit=13, **kw):
        return self._merken("kennzahlen_kontext", None)

    def haushalt_fuer_begriffe(self, b, limit=3, **kw):
        return self._merken("haushalt_fuer_begriffe", [])

    def ansatz_fuer_begriffe(self, b, limit=4, **kw):
        return self._merken("ansatz_fuer_begriffe", None)

    def steuern_fuer_begriffe(self, b, **kw):
        return self._merken(
            "steuern_fuer_begriffe",
            [{"art": "total", "year": 2025, "amount": 1.0}] if self._steuern_treffer else [])

    def steuerkraft_kontext(self, **kw):
        return self._merken("steuerkraft_kontext", None)

    def result_actual_for_terms(self, b, limit=2, **kw):
        return self._merken("result_actual_for_terms", None)

    def abweichungsgruende_fuer_begriffe(self, b, limit=3, **kw):
        return self._merken("abweichungsgruende_fuer_begriffe", [])

    def pruefberichte_fuer_begriffe(self, b, limit=4, **kw):
        return self._merken("pruefberichte_fuer_begriffe", None)

    def produkte_fuer_begriffe(self, b, limit=4, **kw):
        return self._merken("produkte_fuer_begriffe", None)

    def konzern_kontext(self, **kw):
        return self._merken("konzern_kontext", None)

    def staedtevergleich_kontext(self, series="tax_capacity", **kw):
        return self._merken("staedtevergleich_kontext", None)

    def schulden_kontext(self, **kw):
        return self._merken("schulden_kontext", None)

    def investitionen_fuer_begriffe(self, b, limit=3, **kw):
        return self._merken("investitionen_fuer_begriffe", None)

    def investitionen_ist_kontext(self, **kw):
        return self._merken("investitionen_ist_kontext", None)

    def stellenplan_kontext(self, budget_year=None, **kw):
        return self._merken("stellenplan_kontext", None)

    def haushaltsantraege_kontext(self, year=None, limit=8, **kw):
        self.jahr_argument = year
        return self._merken("haushaltsantraege_kontext", None)


# ---------------------------------------------------------------------------
# 1. Die Messtabelle
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("question,typ,erwartet", KORPUS,
                         ids=[f"{k[0][:44]}" for k in KORPUS])
def test_korpus_zieht_die_richtigen_quellen(question, typ, erwartet):
    """Erkennung: zieht diese Frage genau die Quellen, die sie beantworten?"""
    assert qa.geld_facetten(question, typ) == erwartet


@pytest.mark.parametrize("question,typ,erwartet", KORPUS,
                         ids=[f"{k[0][:44]}" for k in KORPUS])
def test_korpus_ruft_die_richtigen_store_methoden(question, typ, erwartet):
    """Verdrahtung: wird zu jeder erkannten Facette auch wirklich die
    zugehörige Store-Methode aufgerufen — und keine andere?

    Der Test, der bei einem Umbau als Erster ausschlägt: Eine Facette, die
    zwar erkannt wird, deren Abfrage aber niemand mehr auslöst, sähe an
    ``geld_facetten`` allein völlig gesund aus."""
    store = _MessStore()
    kontext = qa.geld_kontext(store, question, "Suchbegriffe der Expansion", typ)
    assert set(kontext["facets"]) == erwartet
    erwartete_calls = {{**ERWARTETE_METHODEN, **geld.METHODEN}[f] for f in erwartet}
    # `steuerkraft_kontext` läuft nur bei echtem Steuer-Treffer oder bei
    # ausdrücklicher NFAG-Frage — der Attrappen-Store liefert keinen Treffer.
    if "ausgleich" in erwartet and "steuerkraft_kontext" not in set(store.aufrufe):
        erwartete_calls.discard("steuerkraft_kontext")
    assert set(store.aufrufe) == erwartete_calls


def test_negativfaelle_fassen_die_datenbank_nicht_an():
    """Der wichtigste Test des Korpus: Eine Frage ohne Geld-Bezug darf keine
    einzige Haushalts-Abfrage auslösen.

    Ohne ihn optimiert man auf „lädt immer alles" — der Kontext ist knapp, und
    jede geladene Quelle verdrängt Beschlüsse, nach denen gefragt wurde."""
    for question, typ, erwartet in KORPUS:
        if erwartet:
            continue
        store = _MessStore()
        kontext = qa.geld_kontext(store, question, "Stadion Neubau Finanzierung Kosten", typ)
        assert store.aufrufe == [], f"{question} fasste {store.aufrufe} an"
        assert qa.geld_block(kontext) == ""
        assert qa.geld_regeln(kontext) == ""


def test_expansion_darf_die_facetten_nicht_verschieben():
    """Der Wortlaut entscheidet, OB eine Quelle gefragt wird — nicht die
    Query-Expansion.

    Das ist keine Kosmetik: Der Analyse-Prompt verlangt ausdrücklich eine
    Umformulierung „aus anderem Blickwinkel — z. B. die Sachstands-Frage
    zusätzlich als Finanzierungs-Frage". Wer die Facetten an den expandierten
    Begriffen festmacht, zieht damit den halben Haushalt in jede
    Stadion-Frage."""
    store = _MessStore()
    qa.geld_kontext(store, "Wie ist der Stand beim Stadion?",
                    "Stadion Neubau Kosten Haushalt Finanzierung Zuschuss", "verlauf")
    assert store.aufrufe == []


STADION_FRAGEN = [
    "Wie ist der Stand beim Stadion?",
    "Was wurde zum Stadion beschlossen?",
    "Wer stimmte gegen den Stadionumbau?",
    "Wie lief die Debatte um das Stadion?",
    "Wie geht es mit dem Stadion weiter?",
    "Was kostete der Stadionumbau?",
]


@pytest.mark.parametrize("question", STADION_FRAGEN)
def test_stadion_regression(question, tmp_path):
    """Tims stehende Direktive: Jede Verbesserung an der Suche wird an den
    Stadion-Fragen geprüft.

    Für diese Runde heißt das: Der Antwort-Prompt einer Stadion-Frage darf
    keine Haushaltszahl enthalten. Fünf der sechs Fragen ziehen gar keine
    Quelle; „Was kostete der Stadionumbau?" fragt zwar nach Kosten und
    befragt deshalb die Produkt- und Plan-Ebene — findet dort aber nichts
    (ein Stadionumbau ist weder ein Produkt noch ein Teilhaushalt) und
    schreibt folglich kein Zeichen in den Prompt. Genau so ist es gebaut:
    Die Facette entscheidet, ob GEFRAGT wird, die Quelle, ob etwas
    ZURÜCKKOMMT."""
    store = _befuellter_store(tmp_path)
    kontext = qa.geld_kontext(store, question, "Stadion Neubau Finanzierung Kosten", "topic")
    assert qa.geld_block(kontext) == "", sorted(kontext["facets"])
    messages, _ = qa._answer_messages(
        question, [{"id": 5, "title": "Stadion Marschweg", "official_text": "Zugestimmt.",
                 "amount_eur": 4_200_000}], typ="topic", geld=kontext)
    prompt = messages[0]["content"]
    assert "Volumen: 4.200.000 €" in prompt          # der Beschluss-Betrag bleibt
    for kopf in ("STADTHAUSHALT", "GEPLANT UND TATSÄCHLICH", "RECHNUNGSPRÜFUNGSAMT",
                 "DER KONZERN STADT", "AUFGABEN DER STADT", "HAUSHALTSANSATZ"):
        assert kopf not in prompt, kopf
    store.close()


# ---------------------------------------------------------------------------
# 1b. Die vier Schichten der 17.08.-Runde
# ---------------------------------------------------------------------------
# Gemessen vor dem Umbau: 0 von 20 dieser Fragen zog ihre Quelle. Vier davon
# zogen eine FALSCHE — „Wie viel Schulden hat Oldenburg?" bekam den
# Ergebnishaushalt, in dem der Schuldenstand gar nicht vorkommt. Nach dem
# Umbau: 20 von 20, und jede allein (s. den Test darunter).

NEUE_FACETTEN = [
    ("schulden", [
        "Wie viel Schulden hat Oldenburg?",
        "Wie hoch sind die Schulden der Stadt?",
        "Wie hat sich der Schuldenstand entwickelt?",
        "Wie viele Schulden hat die Stadt pro Kopf?",
        "Ist Oldenburg verschuldet?",
    ]),
    ("investitionen", [
        "Was wird gebaut?",
        "Wie viel investiert die Stadt?",
        "Was sind die größten Investitionen?",
        "Wie hoch ist das Investitionsvolumen?",
        "Was will die Stadt bauen und kaufen?",
    ]),
    ("stellenplan", [
        "Wie viele Stellen sind unbesetzt?",
        "Wie viele Stellen hat die Stadtverwaltung?",
        "Wie viele Mitarbeiter hat die Stadt?",
        "Wie hoch ist der Besetzungsgrad im Stellenplan?",
        "Sucht die Stadt Personal?",
    ]),
    ("antraege", [
        "Wer wollte den Haushalt ändern?",
        "Welche Änderungslisten gab es zum Haushalt?",
        "Wer hat Änderungsanträge zum Haushalt gestellt?",
        "Wie umstritten war der Haushalt 2026?",
        "Kam die CDU mit ihren Haushaltsanträgen durch?",
    ]),
]


@pytest.mark.parametrize("facette,fragen", NEUE_FACETTEN, ids=[f[0] for f in NEUE_FACETTEN])
def test_neue_facetten_werden_erkannt(facette, fragen):
    """Fünf Formulierungen je Schicht — alle müssen ihre Quelle ziehen."""
    for question in fragen:
        gefunden = qa.geld_facetten(question, "topic")
        assert facette in gefunden, f"„{question}“ → {sorted(gefunden)}"


@pytest.mark.parametrize("facette,fragen", NEUE_FACETTEN, ids=[f[0] for f in NEUE_FACETTEN])
def test_neue_facetten_ziehen_sich_nicht_gegenseitig(facette, fragen):
    """Die Gegenrichtung, und sie ist der wichtigere Teil der Messung.

    Zu viele Bausteine sind so schädlich wie zu wenige: Eine Schuldenfrage,
    die den Stellenplan mitzieht, verbraucht Kontext für etwas, wonach
    niemand gefragt hat — und stellt dem Modell zwei Zahlenwerke nebeneinander,
    die es dann in Beziehung setzt.

    Die drei Bestands-Schichten stehen für sich allein. `antraege` ist die
    Ausnahme und darf `plan`/`ansatz` mitbringen: „Wer wollte den Haushalt
    ändern?" trägt „Haushalt" im Wortlaut, und die Plan-Zahlen sind dort der
    Gegenstand des Streits, nicht Beiwerk.
    """
    # `accounts` (die Kontenebene) fragt bei jeder Geldfrage mit und liefert
    # nur bei einem Kontennamen im Wortlaut etwas — „Haushalt" ist keiner.
    zusatz = {"antraege": {"plan", "ansatz", "amendments", "accounts"},
              # Plan und Ist derselben Frage — sie MÜSSEN zusammen kommen,
              # sonst hinge die Regel „nie voneinander abziehen" an einer
              # Zahl, die nicht im Kontext steht (council/qa.py).
              # `measures` ist die Ebene DARUNTER (einzelne Vorhaben) und
              # dockt an `investitionen` an — ohne benanntes Vorhaben
              # liefert es nichts.
              "investitionen": {"gebaut", "measures"}}
    erlaubt = {facette} | zusatz.get(facette, set())
    for question in fragen:
        gefunden = qa.geld_facetten(question, "topic")
        fremde = gefunden - erlaubt
        assert not fremde, f"„{question}“ zieht zusätzlich {sorted(fremde)}"


def test_schuldenfrage_zieht_weder_plan_noch_stellenplan():
    """Der namentlich benannte Befund: „Wie viel Schulden hat Oldenburg?" wurde
    vom Ergebnishaushalt beantwortet — der falschen Quelle.

    Schulden sind ein Bestand am Stichtag. Weder `plan` (Teilhaushalte) noch
    `ansatz` (Gesamtergebnishaushalt) führen sie; beide zu laden hieße, dem
    Modell Jahresbeträge neben einen Bestand zu legen."""
    f = qa.geld_facetten("Wie viel Schulden hat Oldenburg?", "money")
    assert f == {"schulden"}
    assert "plan" not in f and "budget" not in f and "stellenplan" not in f


def test_investitionsfrage_zieht_nicht_den_ergebnishaushalt():
    """Im Ergebnishaushalt steht keine einzige Investition.

    Sie zieht den Finanzhaushalt — und zwar in beiden Fassungen: den Plan
    aus dem Haushaltsplan und das Ist aus dem Statistischen Jahrbuch."""
    f = qa.geld_facetten("Wie viel investiert die Stadt?", "money")
    assert f == {"investitionen", "gebaut", "measures"}
    assert "plan" not in f and "ansatz" not in f


def test_stellen_als_verb_zieht_den_stellenplan_nicht():
    """„Anträge stellen" ist das Verb, keine Planstelle.

    Ohne diese Unterscheidung hinge der ganze Stellenplan an einem der
    häufigsten deutschen Verben."""
    assert qa.geld_facetten("Wie viele Anträge stellen die Fraktionen?", "topic") == set()
    assert qa.geld_facetten("Wer stellte den Antrag zum Radweg?", "topic") == set()
    # Die echte Zählfrage bleibt erkannt.
    assert "stellenplan" in qa.geld_facetten("Wie viele Stellen hat die Stadt?", "topic")


def test_debatte_ohne_haushalt_ist_kein_haushaltsstreit():
    """`antraege` braucht einen Haushalts-Anker; „Debatte" allein reicht nicht."""
    assert "antraege" not in qa.geld_facetten("Wie lief die Debatte um das Stadion?", "history")
    assert "antraege" in qa.geld_facetten("Wie lief die Haushaltsdebatte?", "topic")


def test_jahrgang_aus_der_frage_geht_an_die_aenderungslisten():
    """„Wer wollte den Haushalt 2024 ändern?" meint 2024, nicht den jüngsten
    Jahrgang — und das Jahr kommt aus der FRAGE, nicht aus den expandierten
    Begriffen (die streuen Jahreszahlen ein, die niemand getippt hat)."""
    assert qa.haushaltsjahr("Wer wollte den Haushalt 2024 ändern?") == 2024
    assert qa.haushaltsjahr("Wer wollte den Haushalt ändern?") is None
    store = _MessStore()
    qa.geld_kontext(store, "Wer wollte den Haushalt 2024 ändern?", "Haushalt 2026 Etat", "topic")
    assert store.jahr_argument == 2024
    store = _MessStore()
    qa.geld_kontext(store, "Wer wollte den Haushalt ändern?", "Haushalt 2026 Etat", "topic")
    assert store.jahr_argument is None


def test_typ_geld_bleibt_das_auffangnetz():
    """Rückwärtskompatibilität: Sagt das Modell ``geld`` und trifft kein
    Muster, kommen die Plan-Zahlen — genau wie vor dieser Runde."""
    assert qa.geld_facetten("Wie hoch fiel das aus?", "money") == {"plan"}
    assert qa.geld_facetten("Wie hoch fiel das aus?", "topic") == set()


# ---------------------------------------------------------------------------
# 2. Formulierungs-Varianten
# ---------------------------------------------------------------------------
# „auch gucken wie genau die Frage formuliert sein muss" — hier steht die
# Antwort. Fällt eine Variante durch, ist genau das der Befund.

VARIANTEN = [
    ("Kosten einer Aufgabe",
     ["Was kostet die Feuerwehr?",
      "Wie teuer ist die Feuerwehr?",
      "Feuerwehr Kosten",
      "Was gibt die Stadt für die Feuerwehr aus?",
      "Wie viel gibt Oldenburg für die Feuerwehr aus?"],
     {"plan", "produkte", "ansatz", "accounts"}),
    ("Plan gegen Ist",
     ["Hat die Stadt 2024 mehr ausgegeben als geplant?",
      "Wurde der Haushalt 2024 eingehalten?",
      "Was ist aus dem Haushaltsplan tatsächlich geworden?",
      "Wie hoch war das Defizit im Jahresabschluss?"],
     None),  # None = „mindestens `ist`", der Rest darf variieren
    ("Prüfbericht",
     ["Was hat das Rechnungsprüfungsamt beanstandet?",
      "Welche Beanstandungen gab es?",
      "Was steht im Schlussbericht des Rechnungsprüfungsamts?",
      "Was hat der Rechnungsprüfer gerügt?"],
     None),
    ("Pflichtaufgabe",
     ["Muss die Stadt das Theater betreiben?",
      "Ist das Theater eine Pflichtaufgabe?",
      "Welche Rechtsgrundlage hat das Theater?",
      "Könnte die Stadt das Theater streichen?"],
     None),
]


@pytest.mark.parametrize("name,fragen,erwartet", VARIANTEN, ids=[v[0] for v in VARIANTEN])
def test_umformulierungen_landen_bei_derselben_quelle(name, fragen, erwartet):
    """Dieselbe Frage, vier Formulierungen — dieselben Quellen.

    Die Erkennung darf nicht an der Wortwahl hängen: Wer „Wie teuer ist die
    Feuerwehr?" tippt, bekommt sonst eine andere Antwortgrundlage als wer
    „Feuerwehr Kosten" tippt, und niemand sähe warum."""
    leitfacette = {"Kosten einer Aufgabe": "produkte", "Plan gegen Ist": "ist",
                   "Prüfbericht": "pruefung", "Pflichtaufgabe": "produkte"}[name]
    for question in fragen:
        f = qa.geld_facetten(question, "topic")
        assert leitfacette in f, f"„{question}“ verfehlt die Quelle {leitfacette} (fand {sorted(f)})"
        if erwartet is not None:
            assert f == erwartet, f"„{question}“ → {sorted(f)}"


# ---------------------------------------------------------------------------
# 3. Die Bausteine: Inhalt, Beleg, Jahr
# ---------------------------------------------------------------------------

def _befuellter_store(tmp_path) -> CouncilStore:
    """Eine kleine, aber echte Haushalts-Datenbank — Zahlen im Zuschnitt des
    Prod-Bestands, damit die Zeichen-Messung unten etwas aussagt."""
    store = CouncilStore(tmp_path / "c.sqlite")
    with store._conn:
        store._conn.execute(
            "INSERT INTO council_provenance (id, key, kind, label, url, citation, "
            " page, probe, as_of, fetched_at) VALUES "
            "(1, 'k1', 'ris', 'Jahresabschluss 2024', 'https://example.org/ja2024', "
            " 'Abschnitt 6.2 Ergebnisrechnung', 41, 'sub_budget_sum_check', '31.12.2024', '2026-08-16')")
        store._conn.execute(
            "INSERT INTO council_provenance (id, key, kind, label, url, citation, "
            " probe, as_of, fetched_at) VALUES "
            "(2, 'k2', 'ris', 'Schlussbericht RPA 2023', 'https://example.org/rpa', "
            " 'Randmarken des Berichts', 'randmarkenprobe', '2023', '2026-08-16')")
        # Ergebnisrechnung: Gesamt + ein Teilhaushalt, je Erträge (12)/Aufwendungen (20)
        for sub_budget, name, e_plan, e_ist, a_plan, a_ist in [
                (None, None, 760_000_000.0, 781_400_000.0, 799_000_000.0, 812_300_000.0),
                (5, "Soziales und Jugend", 90_000_000.0, 93_100_000.0,
                 240_000_000.0, 251_900_000.0)]:
            store._conn.execute(
                "INSERT INTO council_income_statement (year, sub_budget_no, sub_budget_name, nr, label, "
                " budgeted, plan, plan_kind, result, deviation, is_total, fetched_at, herkunft_id) "
                "VALUES (2024,?,?,12,'Summe ordentliche Erträge',?,?,'ansatz',?,0,1,'',1)",
                (sub_budget, name, e_plan, e_plan, e_ist))
            store._conn.execute(
                "INSERT INTO council_income_statement (year, sub_budget_no, sub_budget_name, nr, label, "
                " budgeted, plan, plan_kind, result, deviation, is_total, fetched_at, herkunft_id) "
                "VALUES (2024,?,?,20,'Summe ordentliche Aufwendungen',?,?,'ansatz',?,0,1,'',1)",
                (sub_budget, name, a_plan, a_plan, a_ist))
        store._conn.execute(
            "INSERT INTO council_variance_reasons (year, nr, label, delta_meur, "
            " percent, text, fetched_at, herkunft_id) VALUES "
            "(2024, 1, 'Steuern und ähnliche Abgaben', 21.4, 5.2, "
            " 'Die Mehrerträge beruhen im Wesentlichen auf Nachveranlagungen bei der "
            "Gewerbesteuer aus Vorjahren.', '', 1)")
        store._conn.execute(
            "INSERT INTO council_audit_reports (year, seq, mark, mark_name, text_number, "
            " section, chain, page, text, fetched_at, herkunft_id) VALUES "
            "(2023, 1, 'WB', 'Wiederholte Beanstandung', '4.5.2', 'Vergabewesen', 'verg', 87, "
            " 'Die Dokumentation der Vergabeentscheidungen ist erneut unvollständig.', '', 2)")
        store._conn.execute(
            "INSERT INTO council_audit_reports (year, seq, mark, mark_name, text_number, "
            " section, page, text, fetched_at, herkunft_id) VALUES "
            "(2023, 2, 'H', 'Hinweis', '5.1', 'Anlagenbuchhaltung', 91, "
            " 'Es wird angeregt, die Nutzungsdauern zu überprüfen.', '', 2)")
        store._conn.execute(
            "INSERT INTO council_products (year, product_no, product_name, office, revenues, "
            " expenses, result, short_description, legal_basis, controllability, "
            " fetched_at, herkunft_id) VALUES "
            "(2023, 'P12.126001', 'Brandschutz und Feuerwehr', 'Amt für Brandschutz', "
            " 1200000, 23400000, -22200000, 'Abwehrender Brandschutz und Hilfeleistung.', "
            " '§ 2 NBrandSchG', 'niedrig', '', 1)")
        store._conn.execute(
            "INSERT INTO council_products (year, product_no, product_name, office, revenues, "
            " expenses, result, legal_basis, controllability, fetched_at, "
            " herkunft_id) VALUES "
            "(2023, 'P26.262001', 'Theater und Konzerte', 'Kulturamt', 300000, 9800000, "
            " -9500000, 'Freiwillige Leistung der Stadt', 'hoch', '', 1)")
        store._conn.executemany(
            "INSERT INTO council_group_items (year, nr, label, role, amount, "
            " is_total, fetched_at, herkunft_id) VALUES (2024,?,?,?,?,1,'',1)",
            [(13, 'Summe ordentliche Erträge', 'revenues_total', 1_238_000_000.0),
             (21, 'Summe ordentliche Aufwendungen', 'expenses_total', 1_242_000_000.0)])
        store._conn.executemany(
            "INSERT INTO council_group_entities (year, kind, entity_key, entity, "
            " amount_keur, fetched_at, herkunft_id) VALUES (2024,'expenses',?,?,?,'',1)",
            [("stadt", "Stadt Oldenburg (Kernverwaltung)", 812_300.0),
             ("klinikum", "Klinikum Oldenburg AöR", 390_000.0),
             ("konsolidierung", "Konsolidierung", -120_000.0)])
        store._conn.executemany(
            "INSERT INTO council_city_comparison (series, year, key, city, indicator, "
            " value, unit, herkunft_id, fetched_at) VALUES "
            "('tax_capacity',2024,?,?,'Steuerkraftmesszahl je Einwohner',?,'EUR',1,'')",
            [("03403", "Oldenburg", 1834.0), ("03404", "Osnabrück", 1712.0),
             ("03401", "Delmenhorst", 1104.0)])
        store._conn.executemany(
            "INSERT INTO council_income_budget (plan_budget_year, year, kind, nr, label, "
            " amount, is_total, fetched_at, herkunft_id) VALUES (2026,2026,'budget',?,?,?,?,'',1)",
            [(1, "Steuern und ähnliche Abgaben", 430_000_000.0, 0),
             (12, "Summe ordentliche Erträge", 812_000_000.0, 1),
             (20, "Summe ordentliche Aufwendungen", 846_000_000.0, 1)])
        # Finanzplanungsjahr desselben Dokuments — darf NIE in den Kontext.
        # Der Betrag als Parameter, nicht als Literal: Pythons
        # Unterstrich-Schreibweise (999_000_000.0) ist KEIN SQL. Neuere
        # SQLite-Versionen schlucken sie klaglos, die der CI nicht — lokal
        # grün, in der CI 17 Fehler (16.08.).
        store._conn.execute(
            "INSERT INTO council_income_budget (plan_budget_year, year, kind, nr, label, "
            " amount, is_total, fetched_at, herkunft_id) "
            "VALUES (2026, 2029, 'financial_plan', 12, 'Summe ordentliche Erträge', "
            " ?, 1, '', 1)", (999_000_000.0,))
        store._conn.execute(
            "INSERT INTO council_budget (year, area, revenues, expenses, result, "
            " is_total, fetched_at) VALUES "
            "(2026, 'Brandschutz und Rettungsdienst', 2000000, 31000000, -29000000, 0, '')")
        # --- Die vier Schichten der 17.08.-Runde ---------------------------
        # Schulden: Reihenanfang, Höchststand, Vorjahr, jüngstes Jahr. Vier
        # Zeilen reichen — der Baustein zeigt genau diese vier Bezugspunkte.
        store._conn.executemany(
            "INSERT INTO council_debt (year, credit_market, special_funds, "
            " public_authorities, municipal_enterprises, total, per_capita, "
            " revised, herkunft_id, fetched_at) VALUES (?,?,?,?,?,?,?,0,3,'')",
            [(1995, None, None, None, None, 198_000_000.0, 1_420.0),
             (2013, None, None, None, None, 512_400_000.0, 3_180.0),
             (2024, 214_000_000.0, 1_200_000.0, 8_600_000.0, 109_000_000.0,
              332_800_000.0, 1_910.0),
             (2025, 219_400_000.0, 1_100_000.0, 8_300_000.0, 108_600_000.0,
              337_400_000.0, 1_932.0)])
        # Investitionen: Summenzeile, drei Teilhaushalte und die Bezugsgröße
        # `finanzhaushalt` — die darf NICHT im Kontext landen (ungeprüft).
        store._conn.executemany(
            "INSERT INTO council_investments (year, level, sub_budget_no, label, "
            " inflows, outflows, herkunft_id, fetched_at) VALUES (2026,?,?,?,?,?,4,'')",
            [("investments", 0, "Summe Investitionstätigkeit", 22_300_000.0, 80_800_000.0),
             ("sub_budget", 4, "Schule und Sport", 6_100_000.0, 24_600_000.0),
             ("sub_budget", 7, "Verkehr und Straßenbau", 3_400_000.0, 10_500_000.0),
             ("sub_budget", 9, "Feuerwehr", 200_000.0, 3_900_000.0),
             ("financial_budget", 0, "Gesamtbetrag des Finanzhaushaltes",
              871_000_000.0, 903_000_000.0)])
        # Stellenplan: beide Teile, nur die Gesamtzeilen. besetzt +
        # nicht_besetzt = stellen_vorjahr (die Besetzungsprobe des Plans).
        store._conn.executemany(
            "INSERT INTO council_staff_plan (budget_year, part, row_no, kind, label, "
            " positions_planned, positions_prior_year, filled, vacant, as_of_date, "
            " herkunft_id, fetched_at) VALUES (2026,?,0,'total',?,?,?,?,?,'30.06.2025',?,'')",
            [("A", "Gesamt Teil A", 815.50, 802.00, 761.25, 40.75, 5),
             ("B", "Gesamt Teil B", 1_702.25, 1_688.50, 1_579.00, 109.50, 6)])
        # Der Streit ums Geld: eine Runde zum Haushalt 2026 mit zwei
        # Stationen. Die Titel sind die echten Anker (`_STREIT_SATZUNG`,
        # `_STREIT_SAMMEL`) — an ihnen hängt die ganze Erkennung.
        store._conn.executemany(
            "INSERT INTO council_sessions (ksinr, committee, session_date, session_time, "
            " location, fetched_at) VALUES (?,?,?,'16:00','Rathaus','')",
            [(9001, "Ausschuss für Finanzen und Beteiligungen", "2026-02-10"),
             (9002, "Rat", "2026-02-23")])
        eintraege = []
        for ksinr, top in ((9001, "6"), (9002, "7")):
            eintraege.append((ksinr, 0, "decision", top, "Haushalt 2026", None, None))
            eintraege.append((ksinr, 1, "decision", f"{top}.9",
                              "Haushaltssatzung und Haushaltsplan 2026",
                              "accepted", "majority"))
        for ksinr, top, lauf in ((9001, "6", 10), (9002, "7", 10)):
            listen = [
                ("Änderungsliste Verwaltung I zum Ergebnishaushalt", "accepted"),
                ("Änderungsliste der CDU-Fraktion zum Ergebnishaushalt", "rejected"),
                ("Änderungsliste der CDU-Fraktion zum Finanzhaushalt", "rejected"),
                ("Änderungsliste der Fraktionen SPD und Bündnis 90/Die Grünen "
                 "zum Ergebnishaushalt", "accepted"),
                ("Änderungsliste der Gruppe FDP/Volt zum Ergebnishaushalt", "rejected"),
                ("So geänderter Ergebnishaushalt einschließlich der Änderungslisten",
                 "accepted"),
            ]
            for i, (title, result) in enumerate(listen):
                eintraege.append((ksinr, lauf + i, "subvote", f"{top}.{i + 1}",
                                  title, result, "majority"))
        store._conn.executemany(
            "INSERT INTO council_decisions (ksinr, position, kind, item_number, title, "
            " outcome, vote) VALUES (?,?,?,?,?,?,?)", eintraege)
        store._conn.executemany(
            "INSERT INTO council_provenance (id, key, kind, label, url, citation, "
            " probe, as_of, fetched_at) VALUES (?,?,'ris',?,?,?,?,?,'2026-08-17')",
            [(3, "k3", "Statistisches Jahrbuch, Tabelle 1108",
              "https://example.org/1108", "Tabelle 1108", "prokopfprobe", "2025"),
             (4, "k4", "Haushaltsplan 2026, Finanzhaushalt",
              "https://example.org/hh2026", "Gesamtfinanzhaushalt", "sub_budget_sum_check", "2026"),
             (5, "k5", "Haushaltsplan 2026, Stellenplan Teil A",
              "https://example.org/sp-a", "Anlage 21", "besetzungsprobe", "30.06.2025"),
             (6, "k6", "Haushaltsplan 2026, Stellenplan Teil B",
              "https://example.org/sp-b", "Anlage 22", "besetzungsprobe", "30.06.2025"),
             (7, "k7", "Gebührenbedarfsberechnung Abfall 2026",
              "https://example.org/fees", "Anlagen 1 und 2",
              "gebuehren_kaskade,gebuehren_division", "2026")])
        store._conn.executemany(
            "INSERT INTO council_fees (year, area, area_name, "
            "cost_calculation, deductions, costs_to_cover, reference_quantity, "
            "reference_unit, fee, fee_proposed, template_number, probes, "
            "herkunft_id, fetched_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,7,'')",
            [(2025, "waste_treatment", "Abfallbehandlungsanlagen", 18_000_000.0,
              -2_000_000.0, 16_000_000.0, 114_475.0, "Mg", 139.772, 139.70,
              "24/0999", "gebuehren_kaskade,gebuehren_division"),
             (2026, "waste_treatment", "Abfallbehandlungsanlagen", 19_000_000.0,
              -1_500_000.0, 17_500_000.0, 115_733.0, "Mg", 151.214, 151.21,
              "25/0999", "gebuehren_kaskade,gebuehren_division"),
             (2026, "waste_collection", "Abfallsammlung", 12_000_000.0,
              -1_000_000.0, 11_000_000.0, None, None, None, None,
              "25/0999", "fee_cascade")])
    return store


def test_gebuehrenquelle_filtert_bereiche_und_traegt_belege(tmp_path):
    store = _befuellter_store(tmp_path)
    g = store.gebuehren_fuer_begriffe(["Müllgebühren"])
    assert [x["area"] for x in g["bereiche"]] == [
        "waste_treatment", "waste_collection"]
    assert [r["year"] for r in g["bereiche"][0]["werte"]] == [2026, 2025]
    text = qa._gebuehren_block(g)
    assert "151,214 € je Mg" in text and "Gebührenvorschlag 151,21 €" in text
    assert "Grundgebühr und volumenabhängige Gebühr" in text
    assert "Gebührenbedarfsberechnung Abfall 2026" in text
    assert "nicht automatisch der endgültig beschlossene Gebührensatz" in text
    assert "WARUM" in text and "NIE mit [id]" in text
    assert store.gebuehren_fuer_begriffe(["Radweg"]) is None
    store.close()


def test_ist_block_nennt_jahr_plan_ist_und_beleg(tmp_path):
    store = _befuellter_store(tmp_path)
    ist = store.result_actual_for_terms(["Soziales", "Jugend"])
    text = qa._ist_block(ist)
    assert ist["year"] == 2024
    assert "812.300.000" in text and "799.000.000" in text   # Ist und Plan
    assert "Soziales und Jugend" in text                      # Teilhaushalt getroffen
    assert "Jahresabschluss 2024" in text and "Abschnitt 6.2" in text  # Beleg
    assert "S. 41" in text and "Stand 31.12.2024" in text
    assert "ABGERECHNETE Zahlen, nicht der Haushaltsplan" in text
    assert "[id]" in text  # die Nie-mit-[id]-Regel steht drin
    assert qa._ist_block(None) == ""
    store.close()


def test_abweichungsgrund_findet_die_steuerzeile_ueber_den_wortstamm(tmp_path):
    """Der Fall, an dem eine naive Suche scheitert: „Gewerbesteuer" und
    „Steuern und ähnliche Abgaben" haben kein gemeinsames Wort und in der
    einen Richtung auch keine gemeinsame Teilzeichenkette."""
    store = _befuellter_store(tmp_path)
    treffer = store.abweichungsgruende_fuer_begriffe(["Gewerbesteuer", "Mehreinnahmen"])
    assert treffer and treffer[0]["label"] == "Steuern und ähnliche Abgaben"
    text = qa._gruende_block(treffer)
    # Mit Dezimalkomma: „+21.4 Mio" las die Fakten-Eval als 214 Mio. €.
    assert "Nachveranlagungen" in text and "+21,4 Mio. €" in text
    # Es ist die Begründung der VERWALTUNG, keine Feststellung von uns.
    assert "Die Verwaltung begründet" in text
    store.close()


def test_pruefung_block_fuehrt_wiederholte_beanstandung_zuerst(tmp_path):
    store = _befuellter_store(tmp_path)
    p = store.pruefberichte_fuer_begriffe(["Haushalt"])   # kein Treffer → Rangfolge
    assert p["feststellungen"][0]["mark"] == "WB"
    text = qa._pruefung_block(p)
    assert "Wiederholte Beanstandung" in text and "Textziffer 4.5.2" in text
    assert "S. 87" in text
    assert "2023" in text and "total 2 Feststellungen" in text
    assert "AUSWAHL" in text
    store.close()


def test_produkte_block_traegt_rechtsgrundlage_und_spielraum(tmp_path):
    """Die Antwort auf „Muss die Stadt das Theater betreiben?" — sie steht in
    keinem Beschluss und in keiner Haushaltszeile, nur hier."""
    store = _befuellter_store(tmp_path)
    p = store.produkte_fuer_begriffe(["Theater"])
    text = qa._produkte_block(p)
    assert "Theater und Konzerte" in text and "Kulturamt" in text
    assert "Freiwillige Leistung der Stadt" in text
    assert "Spielraum der Stadt (Selbstauskunft des Plans): hoch" in text
    assert "kein Rechtsgutachten" in text
    assert "2023" in text  # das Jahr, in dem die Produktebene endet
    # Feuerwehr über das Amt gefunden, mit gesetzlicher Grundlage.
    assert "§ 2 NBrandSchG" in qa._produkte_block(
        store.produkte_fuer_begriffe(["Feuerwehr", "Brandschutz"]))
    assert store.produkte_fuer_begriffe(["Straßenbahn"]) is None
    store.close()


def test_konzern_block_stellt_kern_und_konzern_nebeneinander(tmp_path):
    store = _befuellter_store(tmp_path)
    k = store.konzern_kontext()
    text = qa._konzern_block(k)
    assert "1.242.000.000" in text          # Konzern
    assert "812.300.000" in text            # Kernverwaltung aus dem Abschluss
    assert "Klinikum Oldenburg AöR" in text
    assert "Konsolidierung" not in text     # die Verrechnungszeile ist kein Träger
    assert "NICHT verrechenbar" in text
    store.close()


def test_vergleich_block_bringt_alle_staedte_der_reihe(tmp_path):
    store = _befuellter_store(tmp_path)
    v = store.staedtevergleich_kontext()
    text = qa._vergleich_block(v)
    # Jede Stadt trägt das Jahr selbst (Gliederungs-Regel, s. `_vergleich_kennzahl_zeilen`).
    assert "Oldenburg 2024: 1.834 EUR" in text and "Delmenhorst 2024: 1.104 EUR" in text
    assert "Steuerkraftmesszahl je Einwohner" in text and "2024" in text
    store.close()


def test_ansatz_block_laesst_die_finanzplanung_draussen(tmp_path):
    """§-8-NKomVG-Vorausschau ist kein beschlossener Haushalt. Stünde sie im
    Kontext, böte der Prompt dem Modell einen Plan für 2029 an, den nie
    jemand aufgestellt hat."""
    store = _befuellter_store(tmp_path)
    a = store.ansatz_fuer_begriffe(["Steuern"])
    text = qa._ansatz_block(a)
    assert a["year"] == 2026
    assert "430.000.000" in text
    assert "999.000.000" not in text
    assert "2029" not in text
    store.close()


def test_schulden_block_traegt_die_abgrenzung_woertlich(tmp_path):
    """Die Abgrenzung ist an dieser Zahl keine Fußnote, sondern ihre Bedeutung:
    „Schulden der Stadt" heißen zwei Zahlen, die sich um ein Vielfaches
    unterscheiden. Der Wortlaut kommt aus ``council.schulden.ABGRENZUNG`` —
    eine zweite Formulierung daneben wäre eine dritte Zahl."""
    from council import schulden

    store = _befuellter_store(tmp_path)
    s = store.schulden_kontext()
    text = qa._schulden_block(s)
    assert s["year"] == 2025
    assert "337.400.000" in text and "1.932 €" in text        # Stand und Pro-Kopf
    assert "332.800.000" in text                              # das Jahr davor
    assert "Jahresende 2013: 512.400.000" in text             # Höchststand der Reihe
    assert "Reihe seit 1995" in text
    # Die Aufteilung steht unter IHREM Jahr, nicht unter dem Vorjahr oder
    # dem Höchststand (Faktencheck 23.09.2026) — und jede Zeile nennt es.
    kopf = text.index("Schuldenstand am Jahresende 2025")
    assert kopf < text.index("davon Schulden aus Kreditmarktmitteln 2025: 219.400.000")
    assert text.index("davon Schulden aus Kreditmarktmitteln 2025") < text.index("Ein Jahr davor (2024)")
    assert schulden.ABGRENZUNG in text                        # wörtlich, nicht nachgebaut
    assert "Eigenbetriebe" in text and "Klinikum" in text
    # Die Bestands-Regel steht ausdrücklich drin — sonst wird die Zahl als
    # Jahresbetrag gelesen und gegen den Haushalt gerechnet.
    assert "BESTAND am Stichtag" in text and "nie mit Aufwendungen" in text
    assert "[id]" in text
    assert "Tabelle 1108" in text                             # Beleg
    assert qa._schulden_block(None) == ""
    store.close()


def test_investitionen_block_warnt_vor_dem_zweiten_haushalt(tmp_path):
    """Zwei Millionenbeträge im selben Kontext, die nichts miteinander zu tun
    haben, addiert ein Sprachmodell bereitwillig. Ohne die Warnung wäre der
    Baustein schädlicher als sein Fehlen."""
    store = _befuellter_store(tmp_path)
    i = store.investitionen_fuer_begriffe(["Schule", "Sport"])
    text = qa._investitionen_block(i)
    assert i["year"] == 2026
    assert "80.800.000" in text                        # Summenzeile der Datei
    assert "Schule und Sport" in text                  # der getroffene Teilhaushalt
    assert "ZWEI HAUSHALTE, NICHT EINER" in text
    assert "keine einzige Investition" in text and "Abschreibung" in text
    assert "nie addieren" in text
    assert "KEIN einzelnes Vorhaben" in text           # sagt nicht, welche Straße
    # Der Gesamtbetrag des Finanzhaushaltes ist von keiner Probe gedeckt und
    # steht deshalb bewusst NICHT im Prompt — er läge dort neben geprüften
    # Zahlen und sähe aus wie eine von ihnen.
    assert "903.000.000" not in text and "Gesamtbetrag des Finanzhaushaltes" not in text
    assert qa._investitionen_block(None) == ""
    store.close()


def test_investitionen_kommen_vollstaendig_und_nach_betrag(tmp_path):
    """Faktencheck 23.09.2026: „Wofür gibt die Stadt bei den Investitionen am
    meisten aus?“ traf über „Stadt“ nur „Stadtplanung“ (4,3 Mio. €); der
    größte Teilhaushalt (36,8 Mio. €) fehlte. Jetzt kommen alle, das Größte
    zuerst — egal, welches Wort die Frage trifft."""
    store = _befuellter_store(tmp_path)
    for begriffe in (["Feuerwehr"], ["Stadt", "am", "meisten"], []):
        text = qa._investitionen_block(store.investitionen_fuer_begriffe(begriffe))
        pos = [text.index(f"davon {name} (2026)") for name in
               ("Schule und Sport", "Verkehr und Straßenbau", "Feuerwehr")]
        assert pos == sorted(pos), begriffe
    store.close()


def test_stellenplan_block_bindet_die_besetzung_an_das_vorjahr(tmp_path):
    """`Stellen − besetzt` ist die Rechnung, die einem Modell am nächsten
    liegt und die in keinem Dokument steht: Sie mischt zwei Stichtage.

    815,50 − 761,25 wären 54,25 „unbesetzte" Stellen. Im Plan stehen 40,75 —
    weil sich die Besetzung auf die 802,00 Stellen des Vorjahres bezieht."""
    store = _befuellter_store(tmp_path)
    s = store.stellenplan_kontext()
    text = qa._stellenplan_block(s)
    assert s["budget_year"] == 2026 and s["as_of_date"] == "30.06.2025"
    assert "815,50 Stellen im Haushaltsjahr 2026" in text
    assert "Im Vorjahr waren es 802,00 Stellen" in text
    assert "761,25 besetzt und 40,75 nicht besetzt" in text
    assert "54,25" not in text                      # die verbotene Differenz
    assert "VORJAHRESSPALTE, Stichtag 30.06.2025" in text
    assert "minus besetzt" in text and "mischt zwei Stichtage" in text
    assert "Beamtinnen und Beamte" in text and "Arbeitnehmerinnen" in text
    # Stellen sind keine Köpfe, und es ist nur die Kernverwaltung.
    assert "keine Köpfe" in text and "Kernverwaltung" in text
    assert "addiere die Teile nicht" in text
    assert not s["fehlend"]
    assert qa._stellenplan_block(None) == ""
    store.close()


def test_stellenplan_nennt_den_fehlenden_teil(tmp_path):
    """Ein Jahrgang mit nur einem Teil sähe sonst wie ein ganzer aus — und
    eine Antwort, die dann „815 Stellen" sagt, unterschlägt 1.700."""
    store = _befuellter_store(tmp_path)
    with store._conn:
        store._conn.execute("DELETE FROM council_staff_plan WHERE part = 'B'")
    text = qa._stellenplan_block(store.stellenplan_kontext())
    assert "NICHT im Bestand: der Teil für Arbeitnehmerinnen und Arbeitnehmer" in text
    assert "nicht der ganze Stellenplan" in text
    store.close()


def test_antraege_block_sagt_wer_und_zieht_die_grenze(tmp_path):
    """Wer wollte ändern und kam durch — und der ausdrückliche Satz, dass der
    INHALT der Listen nicht im Bestand ist.

    Ohne ihn füllt das Modell die Lücke mit Plausiblem: „Die CDU wollte bei
    den Sozialausgaben kürzen" steht nirgends und ließe sich auch nicht
    widerlegen."""
    store = _befuellter_store(tmp_path)
    a = store.haushaltsantraege_kontext()
    text = qa._antraege_block(a)
    assert a["year"] == 2026
    # Beide Stationen: Der Ausschuss stimmt über dieselben Listen ab wie der
    # Rat, oft mit anderem Ergebnis.
    assert "Ausschuss für Finanzen und Beteiligungen" in text and "Rat," in text
    assert "CDU: 2 — davon 0 angenommen, 2 abgelehnt" in text
    # Gemeinsame Listen zählen für BEIDE Fraktionen, nicht für die erstgenannte.
    assert "SPD: 1" in text and "Grüne: 1" in text
    assert "FDP/Volt: 1" in text
    # Die Verwaltungsliste ist kein Fraktionsantrag.
    assert "1 der Verwaltung" in text and "kein Fraktionsantrag" in text
    # Die Schlussabstimmung über die Sache selbst.
    assert "Schlussabstimmung über die Haushaltssatzung: angenommen" in text
    # Und die Grenze der Quelle.
    assert "WER etwas ändern" in text and "nicht WAS genau" in text
    assert "erfinde" in text and "nicht als Text vor" in text
    assert "nicht\naddierbar" in text
    # „So geänderter Ergebnishaushalt …" ist die Sammelabstimmung, kein Antrag.
    assert "So geänderter" not in text
    assert qa._antraege_block(None) == ""
    store.close()


def test_antraege_folgen_dem_jahrgang_aus_der_frage(tmp_path):
    """Das Haushaltsjahr ist nicht das Sitzungsjahr — und ein Jahrgang, den es
    nicht gibt, fällt auf den jüngsten zurück statt ins Leere."""
    store = _befuellter_store(tmp_path)
    assert store.haushaltsantraege_kontext(2026)["year"] == 2026
    assert store.haushaltsantraege_kontext(1999)["year"] == 2026
    store.close()


def test_leere_datenbank_liefert_leere_bausteine(tmp_path):
    """Eine frische Datenbank ohne Ingest-Lauf darf die Antwort nicht kosten.

    Auf Prod ist das der Normalfall und kein Randfall: Der Haushalts-Bereich
    steht dort hinter dem Umgebungs-Gate, die Tabellen entstehen leer und
    bleiben es. Jede der vierzehn Quellen muss das aushalten — deshalb hier
    zwei Fragen, die zusammen alle vier Neuzugänge ziehen."""
    store = CouncilStore(tmp_path / "leer.sqlite")
    for question in ("Was kostet die Stadt insgesamt?",
                  "Wie viel Schulden hat Oldenburg, was wird gebaut, wie viele "
                  "Stellen sind unbesetzt und wer wollte den Haushalt ändern?"):
        kontext = qa.geld_kontext(store, question, "", "money")
        assert qa.geld_block(kontext) == "", question
        assert qa.geld_regeln(kontext) == "", question
    store.close()


# ---------------------------------------------------------------------------
# 4. Das Zeichenbudget
# ---------------------------------------------------------------------------

def test_voller_geld_kontext_bleibt_im_budget(tmp_path):
    """Was kostet ein voller Geld-Kontext an Platz im Prompt?

    Der Kontext ist knapp: Neben den Geld-Bausteinen stehen dort bis zu 20
    Beschlüsse à ~600 Zeichen, Debatten, Presse und Steckbriefe. Dieser Test
    ist die laufende Messung — reißt der Deckel, fällt er auf."""
    store = _befuellter_store(tmp_path)
    # Eine Frage, die acht der zehn Quellen zieht — mehr geht in einem Satz
    # kaum, ohne ihn zu erfinden.
    kontext = qa.geld_kontext(
        store, "Warum kostet die Stadt total mehr als geplant, was hat das "
               "Rechnungsprüfungsamt dazu beanstandet, wie sehen die Erträge im "
               "Haushalt aus und wie ist das im Vergleich zu Osnabrück?",
        "Haushalt Soziales Theater Feuerwehr Steuern", "money")
    text = qa.geld_block(kontext)
    assert len(kontext["facets"]) >= 8, sorted(kontext["facets"])
    assert len(text) <= qa.GELD_MAX_CHARS, f"{len(text)} Zeichen"
    # Und er ist auch nicht leer — sonst misst der Deckel nichts.
    assert len(text) > 1500, f"nur {len(text)} Zeichen"
    store.close()


#: Obergrenze je NEUEM Baustein, gemessen am 17.08. an einer Datenbank im
#: Zuschnitt des Prod-Bestands (die Werte in Klammern sind die Messung):
#:
#:     schulden       1.046   stellenplan    1.044
#:     investitionen    955   antraege       1.379
#:
#: Die Grenzen liegen bewusst knapp darüber. Sie sind keine Willkür, sondern
#: die Antwort auf Tims Frage „wie viel brauchen die neuen Bausteine wirklich,
#: BEVOR Du sie alle zuschaltest": Zusammen sind es rund 4.400 Zeichen — das
#: ganze Budget. Sie feuern nur nie zusammen (s. die Gegenrichtungs-Tests
#: oben), und genau deshalb blieb der Deckel bis 09/2026 bei 4.500 (seit den
#: neun Modul-Facetten 6.500 — Begründung an `GELD_MAX_CHARS`).
NEUE_BAUSTEIN_GRENZEN = {
    "schulden": 1200,
    "stellenplan": 1200,
    "investitionen": 1100,
    "antraege": 1600,
}


@pytest.mark.parametrize("facette,grenze", sorted(NEUE_BAUSTEIN_GRENZEN.items()))
def test_neuer_baustein_bleibt_in_seiner_groesse(facette, grenze, tmp_path):
    """Jeder neue Baustein einzeln vermessen — wächst einer davon, fällt es
    hier auf und nicht erst, wenn er im Prompt die Beschlüsse verdrängt."""
    store = _befuellter_store(tmp_path)
    question = {"schulden": "Wie viel Schulden hat Oldenburg?",
             "stellenplan": "Wie viele Stellen sind unbesetzt?",
             "investitionen": "Was wird gebaut?",
             "antraege": "Welche Änderungslisten gab es zum Haushalt 2026?"}[facette]
    kontext = qa.geld_kontext(store, question, question, "topic")
    key, bauer = qa._GELD_BAUSTEINE[facette]
    text = bauer(kontext.get(key))
    assert text, f"{facette} liefert nichts — Fixture verrutscht?"
    assert len(text) <= grenze, f"{facette}: {len(text)} Zeichen (Grenze {grenze})"
    store.close()


def test_echte_fragen_bleiben_weit_unter_dem_deckel(tmp_path):
    """Die Messung, die zählt: nicht der Vollausschlag, sondern was echte
    Fragen wirklich kosten.

    Gemessen am 17.08.: 616–1.755 Zeichen. Der Deckel bei 4.500 ist damit für
    den Normalfall keine Fessel — er greift erst bei Fragen, die ein halbes
    Dutzend Quellen auf einmal ziehen, und genau dafür ist er da."""
    store = _befuellter_store(tmp_path)
    for question in ["Wie viel Schulden hat Oldenburg?",
                  "Was wird gebaut?",
                  "Wie viele Stellen sind unbesetzt?",
                  "Wer wollte den Haushalt 2026 ändern?",
                  "Wie viel gibt die Stadt für Personal aus?",
                  "Was kostet die Feuerwehr?",
                  "Warum kam so viel mehr Gewerbesteuer rein?"]:
        kontext = qa.geld_kontext(store, question, question, "topic")
        laenge = len(qa.geld_block(kontext))
        assert 0 < laenge <= 2200, f"„{question}“: {laenge} Zeichen"
    store.close()


def test_die_neuen_facetten_verdraengen_die_alten_nicht_komplett(tmp_path):
    """Der Grund, warum `antraege` nicht vorn in GELD_FACETTEN steht.

    Zieht eine Frage alles, füllen allein die vier Neuzugänge das Budget
    (gemessen: 4.344 von 4.500 Zeichen) — mit ihnen an den ersten vier
    Plätzen blieb von den zehn älteren Quellen keine einzige übrig. Der
    Jahresabschluss aus einer Frage zu werfen, die ausdrücklich nach ihm
    fragt, wäre kein Zeichensparen, sondern ein Datenverlust."""
    store = _befuellter_store(tmp_path)
    kontext = qa.geld_kontext(
        store, "Warum kostet die Stadt total mehr als geplant, wie viele "
               "Schulden hat sie, was wird gebaut, wie viele Stellen sind "
               "unbesetzt, was hat das Rechnungsprüfungsamt beanstandet und wie "
               "ist das im Vergleich zu Osnabrück?",
        "Haushalt Soziales Theater Feuerwehr Steuern Schule", "money")
    text = qa.geld_block(kontext)
    assert len(kontext["facets"]) >= 10, sorted(kontext["facets"])
    assert len(text) <= qa.GELD_MAX_CHARS
    # Die drei neuen Bestands-Quellen sind drin …
    for kopf in ("SCHULDENSTAND", "STELLENPLAN", "INVESTITIONEN"):
        assert kopf in text, kopf
    # … und mindestens zwei der älteren haben es ebenfalls geschafft.
    alt = sum(1 for kopf in ("GEPLANT UND TATSÄCHLICH", "WARUM DER PLAN NICHT AUFGING",
                             "RECHNUNGSPRÜFUNGSAMT", "AUFGABEN DER STADT")
              if kopf in text)
    assert alt >= 2, f"nur {alt} der älteren Quellen überlebten den Deckel"
    store.close()


def test_budget_kappt_ganze_bausteine_statt_saetze(tmp_path):
    """Reißt das Budget, fallen die HINTEREN Facetten weg — nicht alle in der
    Mitte. Ein halb abgeschnittener Prüfbericht wäre schlimmer als keiner."""
    store = _befuellter_store(tmp_path)
    kontext = qa.geld_kontext(store, "Warum gibt die Stadt total mehr aus als "
                                     "geplant und was wurde beanstandet?",
                              "Haushalt Steuern Soziales", "money")
    voll = qa.geld_block(kontext)
    alt = qa.GELD_MAX_CHARS
    try:
        qa.GELD_MAX_CHARS = 400
        knapp = qa.geld_block(kontext)
    finally:
        qa.GELD_MAX_CHARS = alt
    assert 0 < len(knapp) < len(voll)
    # Was drin ist, ist ganz drin: der Baustein endet mit seiner letzten Zeile.
    assert knapp.endswith("\n")
    assert voll.startswith(knapp[:200])
    store.close()


# ---------------------------------------------------------------------------
# 5. Der Weg in den Prompt
# ---------------------------------------------------------------------------

def test_haushaltsregeln_haengen_am_kontext_nicht_am_fragetyp(tmp_path):
    """Der Kern der Entscheidung, ``geld`` NICHT aufzuteilen: „Was hat das
    Rechnungsprüfungsamt beanstandet?" ist für das Analyse-Modell mit gutem
    Grund ``thema`` — die Regeln müssen trotzdem im Prompt stehen."""
    store = _befuellter_store(tmp_path)
    kontext = qa.geld_kontext(store, "Was hat das Rechnungsprüfungsamt beanstandet?",
                              "Prüfbericht Beanstandung", "thema")
    messages, _ = qa._answer_messages(
        "Was hat das Rechnungsprüfungsamt beanstandet?",
        [{"id": 1, "title": "T", "official_text": "B"}], typ="topic", geld=kontext)
    prompt = messages[0]["content"]
    assert "RECHNUNGSPRÜFUNGSAMT" in prompt
    assert "JAHR IMMER NENNEN" in prompt and "PLAN IST NICHT IST" in prompt
    # Die Beschluss-Betrags-Regel gehört hier NICHT hin.
    assert "als „Volumen: …“ markiert" not in prompt
    store.close()


def test_geldregeln_treten_bei_punktfragen_zurueck(tmp_path):
    """Punktfrage („Wie hoch war X?") — die Kürze-Regel gewinnt, es bleibt die
    Pflicht, Jahr und Quelle zu nennen."""
    store = _befuellter_store(tmp_path)
    kontext = qa.geld_kontext(store, "Was kostet die Feuerwehr?", "Feuerwehr Brandschutz", "money")
    messages, _ = qa._answer_messages("Was kostet die Feuerwehr?", [], typ="money",
                                      geld=kontext, eng=True)
    prompt = messages[0]["content"]
    assert "DIESE FRAGE IST ENG GESTELLT" in prompt
    assert "JAHR IMMER NENNEN" not in prompt
    assert "laut Jahresabschluss 2024" in prompt   # die kurze Belegregel
    store.close()


def test_alter_aufrufweg_bleibt_unveraendert():
    """Der Einzelweg haushalt=/steuern=/steuerkraft= bleibt bestehen.

    Die Deep-Research-Pipeline benutzt ihn seit dem 17.08. nicht mehr (sie
    ruft ``geld_kontext`` wie ``/ask``), aber der Parameter-Weg bleibt: Er ist
    die Rückfallebene für Aufrufer außerhalb des Routers, und ein stiller
    Verhaltenswechsel wäre der schlechtere Weg, ihn abzuräumen."""
    zeilen = [{"year": 2026, "area": "Verkehr und Straßenbau",
               "expenses": 46194645.0, "revenues": 17510637.0}]
    messages, _ = qa._answer_messages("Was kostet der Verkehr?", [], typ="money",
                                      haushalt=zeilen)
    assert "STADTHAUSHALT" in messages[0]["content"]
    assert "46.194.645" in messages[0]["content"]


def test_deep_research_bekommt_denselben_geld_kontext(tmp_path):
    """Die „Gründliche Recherche" hing am Stand von vor der Facetten-Runde:
    drei fest verdrahtete Store-Aufrufe, also weder Schulden noch
    Investitionen, Stellenplan oder Änderungslisten.

    Geprüft wird beides — dass der lange Bericht die neuen Quellen jetzt sieht
    UND dass er die vier Haushalts-Regeln dazu bekommt. Die hingen bis dahin
    allein am Antwort-Prompt von ``/ask``; der Bericht bekam die Beträge ohne
    die Anweisung, Jahr und Quelle zu nennen."""
    store = _befuellter_store(tmp_path)
    kontext = qa.geld_kontext(store, "Wie viel Schulden hat Oldenburg?",
                              "Schulden Kredite", "thema")
    zusatz = qa.geld_regeln(kontext) + qa.geld_block(kontext)
    assert "SCHULDENSTAND" in zusatz
    assert "JAHR IMMER NENNEN" in zusatz and "PLAN IST NICHT IST" in zusatz
    # Die Regeln stehen VOR den Zahlen — ihr eigener Wortlaut verweist auf
    # „eigene Abschnitte unten".
    assert zusatz.index("eigene Abschnitte unten") < zusatz.index("SCHULDENSTAND")
    store.close()


def test_deepresearch_ruft_geld_kontext_statt_einzelquellen():
    """Der Verdrahtungstest: Ruft ``app/deepresearch.py`` wirklich die
    gebündelte Quelle — oder hängt es wieder an Einzelaufrufen?

    Am Quelltext gemessen und nicht an einem Lauf: Die Pipeline braucht einen
    Job, einen Thread und eine Datenbank, und der Befund („es fragt die
    falsche Stelle") steht schon in der Zeile."""
    from pathlib import Path

    source = (Path(__file__).resolve().parents[1] / "web" / "backend" / "app"
              / "deepresearch.py").read_text(encoding="utf-8")
    assert "qa.geld_kontext(" in source
    for alt in ("store.haushalt_fuer_begriffe", "store.steuern_fuer_begriffe",
                "store.steuerkraft_kontext"):
        assert alt not in source, f"{alt} hängt noch am alten Einzelweg"


def test_facetten_stehen_im_kontext_zum_mitloggen():
    store = _MessStore()
    kontext = qa.geld_kontext(store, "Was kostet die Feuerwehr?", "Feuerwehr", "money")
    assert kontext["facets"] == sorted({"plan", "produkte", "ansatz", "accounts"})


def test_alle_facetten_haben_baustein_und_methode():
    """Wer eine Facette hinzufügt, ohne sie zu verdrahten, fliegt hier auf.

    Die Modul-Facetten (council/geld/) bringen Methode und Baustein selbst
    mit; ihre Namen stehen deshalb nicht in ``ERWARTETE_METHODEN``, sondern
    kommen aus dem Register."""
    alle = {**ERWARTETE_METHODEN, **geld.METHODEN}
    assert set(qa.GELD_FACETTEN) == set(qa._GELD_BAUSTEINE)
    assert set(qa.GELD_FACETTEN) == set(alle)
    for methode in alle.values():
        assert callable(getattr(CouncilStore, methode)), methode
        assert hasattr(_MessStore(), methode), methode


def test_wortstamm_faltet_umlaute_und_kappt():
    assert CouncilStore._stamm("Gewerbesteuer") == "gewerb"
    assert CouncilStore._stamm("Steuern") == "steuer"
    assert CouncilStore._trifft("Steuern und ähnliche Abgaben", ["Gewerbesteuer"]) == 1
    assert CouncilStore._trifft("Brandschutz und Feuerwehr", ["Feuerwehr", "Brandschutz"]) == 2
    assert CouncilStore._trifft("Verkehr und Straßenbau", ["Kita"]) == 0
    assert CouncilStore._trifft(None, ["Kita"]) == 0
    # Zu kurze Begriffe zählen nicht — „aus", „für" träfen sonst überall.
    assert CouncilStore._trifft("Aus dem Ausschuss", ["aus"]) == 0


# ===========================================================================
# Manuell startbarer Lauf: stimmt die LLM-Klassifikation?
# ===========================================================================
# Kein Test — ein Messlauf. Braucht OPENROUTER_API_KEY und kostet echte
# Calls; deshalb steht er hier unten und nicht in der Suite:
#
#     OPENROUTER_API_KEY=… .venv/bin/python tests/test_qa_geldquellen.py
#
# Er beantwortet die eine Frage, die der Korpus oben bewusst NICHT stellt:
# Welchen Fragetyp liefert `analyse_query` wirklich? Wichtig ist dabei die
# letzte Spalte — sie zeigt, dass die Quellen auch dann stimmen, wenn das
# Modell einen anderen Typ nennt als erwartet. Genau dafür hängen die
# Facetten am Wortlaut und nicht am Typ.

def _messlauf() -> int:
    import os

    if not os.environ.get("OPENROUTER_API_KEY"):
        print("Kein OPENROUTER_API_KEY — der Lauf braucht echte LLM-Calls.")
        return 2
    kopf = f"{'Frage':52} {'Typ (LLM)':12} {'erwartet':10} Quellen"
    print(kopf)
    print("-" * len(kopf))
    abweichungen = 0
    for question, erwartet_typ, erwartete_facetten in KORPUS:
        analyse = qa.analyse_query(question)
        typ = analyse["kind"]
        facetten = qa.geld_facetten(analyse["question"], typ)
        passt = facetten == erwartete_facetten
        abweichungen += 0 if passt else 1
        print(f"{question[:52]:52} {typ:12} {erwartet_typ:10} "
              f"{'OK ' if passt else 'ABW'} {sorted(facetten)}")
    print(f"\n{len(KORPUS) - abweichungen}/{len(KORPUS)} Fälle mit den erwarteten Quellen.")
    return 1 if abweichungen else 0


if __name__ == "__main__":  # pragma: no cover — manueller Lauf
    import sys

    sys.exit(_messlauf())


def test_schuldenblock_nennt_alle_drei_abgrenzungen(tmp_path):
    """„Wie hoch sind die Schulden?" hat drei richtige Antworten.

    43,7 Mio. € (Kernhaushalt), 294,9 Mio. € (Rechtsträger mit Eigenbetrieben)
    und 740,3 Mio. € (Konzern mit Beteiligungen) — dieselbe Frage, dreimal
    anders abgegrenzt, ein Unterschied vom Siebzehnfachen. Bis zum 18.08.2026
    kannte der Baustein nur die mittlere; welche Zahl in der Antwort landete,
    entschied damit die Facette und nicht die Frage.

    Der Test hält außerdem die SPALTENNAMEN fest. Beide Abfragen stehen hinter
    einem `except sqlite3.OperationalError` — ein Tippfehler im Spaltennamen
    fiele sonst nie auf, sondern ließe die Zahl einfach weg (genau so passiert:
    `amount` statt `total`).
    """
    from council import qa
    from council.store import CouncilStore

    store = CouncilStore(str(tmp_path / "c.sqlite"))
    c = store._conn                                       # noqa: SLF001
    c.execute("INSERT INTO council_debt (year, total, per_capita, fetched_at) "
              "VALUES (2024, 294851000, 1673, '2026-08-18')")
    c.execute("INSERT INTO council_balance_sheet (year, role, page, level, label, value, "
              " fetched_at) VALUES (2024, 'financial_liabilities', 'passiva', 2, 'Geldschulden', "
              " 43690972, '2026-08-18')")
    c.execute("INSERT INTO council_integrated_debt (year, ars, total, probes, "
              " fetched_at) VALUES (2024, '03403000', 740300000, '', '2026-08-18')")
    c.execute("INSERT INTO council_buergschaften (year, balance, exact, out_next_year, "
              " source, probes, fetched_at) "
              "VALUES (2024, 220300000, 1, 0, 'jahresabschluss', '', '2026-08-18')")
    c.commit()

    k = store.schulden_kontext()
    arten = {w["art"]: w["amount"] for w in k["weitere"]}
    assert arten["Kernhaushalt (nur Geldschulden)"] == 43_690_972
    assert arten["Konzern Stadt (anteilig, mit Beteiligungen)"] == 740_300_000
    assert k["buergschaften"]["balance"] == 220_300_000

    text = qa._schulden_block(k)
    for amount in ("294.851.000", "43.690.972", "740.300.000", "220.300.000"):
        assert amount in text, amount
    # Und die Regel, ohne die drei Zahlen nebeneinander gefährlich sind.
    assert "NIE addieren" in text
    assert "KEINE Schuld" in text


def test_buergschaftsfragen_ziehen_die_schuldenquelle_ohne_oldenburg_zu_fangen():
    """„Wofür bürgt die Stadt?" — und „Oldenburg" enthält „burg".

    Die 220,3 Mio. €, für die die Stadt geradesteht, stehen in keiner der drei
    Schuldenreihen; ohne diese Wörter beantwortete die KI-Frage die Frage mit
    dem Ergebnishaushalt.

    Der Test hält vor allem die zwei Fallen fest, in die ein kurzes Muster
    läuft. `b[üu]rg` schlägt bei **Oldenburg** an — also bei fast jeder Frage
    dieses Projekts. Und weil `_falte` „ü" zu „ue" macht, beginnt
    „buergerinnen" genauso wie „buergschaft"; ein negativer Vorgriff auf „er"
    sperrt zwar die Bürger*innen aus, lässt „oldenburg" aber durch.
    """
    from council import qa

    for question in ("Wofür bürgt die Stadt Oldenburg?",
                  "Wie hoch ist der Bürgschaftsbestand?",
                  "Für welche Kredite hat die Stadt sich verbürgt?",
                  "Welche Eventualverbindlichkeiten hat die Stadt?"):
        assert "schulden" in qa.geld_facetten(question), question

    for question in ("Wie viele Bürgerinnen und Bürger hat Oldenburg?",
                  "Wie ist der Stand beim Bürgerbegehren?",
                  "Was ist in Oldenburg mit dem Stadion?",
                  "Wie viele Einwohner hat Oldenburg?"):
        assert "schulden" not in qa.geld_facetten(question), question


def test_geld_grafik_liefert_rohreihen_aus_dem_store(tmp_path):
    """Die Grafik im Chat: Daten aus dem Store, nie vom Modell.

    Drei Zusicherungen. Erstens kommt zur Schulden-Frage die volle Reihe —
    nicht nur die zwei Stichtage, die der Prompt-Baustein nennt. Zweitens
    gewinnt bei „Schulden und Steuern" die Schulden-Reihe: höchstens EINE
    Grafik je Antwort, zwei wären ein Dashboard. Drittens kommt ohne Daten
    ``None`` — auf Prod sind die Tabellen leer, und die Antwort sieht aus wie
    bisher; das Gate erledigt sich über die Daten.
    """
    from council import qa
    from council.store import CouncilStore

    store = CouncilStore(str(tmp_path / "c.sqlite"))
    c = store._conn                                       # noqa: SLF001
    for year, amount in ((1995, 190_000_000), (2024, 294_851_000), (2025, 336_994_000)):
        c.execute("INSERT INTO council_debt (year, total, fetched_at) "
                  "VALUES (?, ?, '2026-08-18')", (year, amount))
    for year, amount in ((1998, 80_000_000), (2025, 222_100_000)):
        c.execute("INSERT INTO council_taxes (year, kind, amount, fetched_at) "
                  "VALUES (?, 'Gewerbesteuer (-umlage)', ?, '2026-08-18')",
                  (year, amount))
    c.commit()

    geld = qa.geld_kontext(store, "Wie hoch sind die Schulden der Stadt?")
    g = qa.geld_grafik(store, geld)
    assert g and g["kind"] == "schulden"
    assert [p["year"] for p in g["series"]] == [1995, 2024, 2025]
    assert g["series"][-1]["value"] == 337.0            # Mio, gerundet
    assert g["unit"] == "Mio. €"
    assert g["note"], "Die Abgrenzung reist mit der Grafik"

    geld = qa.geld_kontext(store, "Wie hoch sind Schulden und Gewerbesteuer?")
    g = qa.geld_grafik(store, geld)
    assert g and g["kind"] == "schulden", "Bei beiden gewinnt der Bestand"

    geld = qa.geld_kontext(store, "Wie hat sich die Gewerbesteuer entwickelt?")
    g = qa.geld_grafik(store, geld)
    assert g and g["kind"] == "taxes"
    assert g["series"][-1]["value"] == 222.1

    leer = CouncilStore(str(tmp_path / "leer.sqlite"))
    geld = qa.geld_kontext(leer, "Wie hoch sind die Schulden der Stadt?")
    assert qa.geld_grafik(leer, geld) is None

    geld = qa.geld_kontext(store, "Was kostet die Feuerwehr?")
    assert qa.geld_grafik(store, geld) is None


def test_grafik_pruefung_am_share_snapshot():
    """Der Share-Snapshot ist öffentlich — die Grafik wird deshalb geprüft.

    `grafik` kommt als loses dict vom Client. Ungeprüft übernommen könnte
    dort beliebiger Inhalt landen und über die öffentliche Share-Seite
    ausgeliefert werden. Die Prüfung lässt nur durch, was eine Grafik aus
    `geld_grafik` sein kann: feste Felder, feste Typen, begrenzte Längen.
    """
    import sys
    sys.path.insert(0, "web/backend")
    from app.routers.council import _grafik_pruefen

    gut = {"kind": "schulden", "title": "Schuldenstand", "unit": "Mio. €",
           "nachkomma": 1, "series": [{"year": 1995, "value": 190.0},
                                     {"year": 2025, "value": 337.0}],
           "note": "Stadt als Rechtsträger", "source": "Jahrbuch 1108"}
    geprueft = _grafik_pruefen(gut)
    assert geprueft and geprueft["series"] == gut["series"]

    # Fremde Felder fallen weg, statt ausgeliefert zu werden.
    assert "boese" not in (_grafik_pruefen({**gut, "boese": "<script>"}) or {})
    # Kaputte Reihen: lieber keine Grafik als eine erfundene.
    assert _grafik_pruefen({**gut, "series": [{"year": "x", "value": 1}]}) is None
    assert _grafik_pruefen({**gut, "series": [{"year": 2025, "value": 337.0}]}) is None
    assert _grafik_pruefen("kein dict") is None
    assert _grafik_pruefen(None) is None
    # Längen werden gekappt — der Snapshot ist kein Blob-Speicher.
    lang = _grafik_pruefen({**gut, "title": "x" * 999})
    assert lang and len(lang["title"]) == 120

    # Der „Mehr dazu"-Link: NUR relative Ziele in den Haushalts-Bereich.
    # Der Snapshot ist öffentlich — ein durchgereichtes href wäre sonst ein
    # Link-Baukasten für beliebige Ziele unter unserem Absender.
    mit = _grafik_pruefen({**gut, "mehr": {"href": "/haushalt/schulden",
                                           "label": "Wie viel Schulden?"}})
    assert mit and mit["mehr"]["href"] == "/haushalt/schulden"
    for boese in ("https://boese.example", "//boese.example", "/logout",
                  "javascript:alert(1)"):
        geprueft = _grafik_pruefen({**gut, "mehr": {"href": boese, "label": "x"}})
        assert geprueft and geprueft["mehr"] is None, boese
