"""Die Selbstauskunft von „Frag den Rat“ (``qa.ausserhalb_block``).

Fragt jemand nach Ratslotse selbst, bekommt das Modell Betreiber, Kontakt und
die Aussagen aus dem Impressum. Springt der Block bei einer Ratsfrage an,
erzählt die Antwort plötzlich von Tim Sigl statt vom Stadion — das wäre
fatal (Tim, 08.12.2026). Deshalb beide Richtungen, und die echten Fragen aus
der Eval als Gegenprobe: Keine davon fragt nach Ratslotse.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from council import qa
from kern.kontakt import BETREIBER_NAME, KONTAKT_EMAIL

WURZEL = Path(__file__).resolve().parents[1]

#: Fragen an Ratslotse selbst — darunter die echte vom 07.12.2026, die den
#: Block ausgelöst hat („wie viel hat deine entstehung gekostet“).
SELBST = [
    "wie viel hat deine entstehung gekostet",
    "wie viel kostet der ratslotse?",
    "Was kostet Ratslotse?",
    "Ist Ratslotse kostenlos?",
    "Wer steckt hinter Ratslotse?",
    "Wer betreibt Ratslotse?",
    "Wer hat dich gebaut?",
    "Wer hat Ratslotse entwickelt?",
    "Wer bist du?",
    "Was ist Ratslotse eigentlich?",
    "Wem gehört Ratslotse?",
    "Ist Ratslotse ein offizielles Angebot der Stadt?",
    "Bist du von der Stadt?",
    "Gehört Ratslotse zur Stadt Oldenburg?",
    "Bezahlt die Stadt den Ratslotsen?",
    "Wie kann ich Ratslotse kontaktieren?",
    "Wie erreiche ich die Macher von Ratslotse?",
    "Gibt es eine E-Mail-Adresse von Ratslotse?",
    "Woher hast du deine Daten?",
    "Woher bekommt Ratslotse die Informationen?",
    "Was macht Ratslotse mit meinen Daten?",
    "Speicherst du meine Fragen?",
    "Wer finanziert dich?",
    "Wer sind deine Entwickler?",
]

#: Ratsfragen mit denselben Wörtern — Kosten, Betreiber, Stadt, Daten,
#: Kontakt, „du“ als Anrede. Keine davon darf die Selbstauskunft auslösen.
RAT = [
    "Was kostet das neue Stadion?",
    "Wie viel hat die Sanierung der Stadtbibliothek gekostet?",
    "Wer betreibt das Hallenbad?",
    "Wer steckt hinter dem Antrag zur Fahrradstraße?",
    "Wer hat das Ratsinformationssystem entwickelt?",
    "Ist der Haushalt 2027 schon beschlossen?",
    "Was hat die Stadt zum Datenschutz an Schulen beschlossen?",
    "Was macht die Stadt mit meinen Daten im Bürgerbüro?",
    "Woher kommen die Daten zur Luftqualität?",
    "Wie erreiche ich den Betreiber des Hallenbads?",
    "Wie erreiche ich die Stadtverwaltung?",
    "Kannst du mir sagen, was der Rat zum Stadion beschlossen hat?",
    "Hast du schon die neue Tagesordnung vom Finanzausschuss?",
    "Ratslotse, was hat der Rat zur Cäcilienbrücke beschlossen?",
    "Ist die Kita-Betreuung kostenlos?",
    "Wer finanziert den Stadionneubau?",
    "Was ist ein Bebauungsplan?",
    "Wer ist Oberbürgermeister?",
    "Gehört das Stadion der Stadt?",
    "Wie funktioniert die Bürgerbeteiligung beim Haushalt?",
]


def _ist_selbstauskunft(frage: str) -> bool:
    return "ZU RATSLOTSE SELBST" in qa.ausserhalb_block(frage)


@pytest.mark.parametrize("frage", SELBST)
def test_fragen_an_ratslotse_bekommen_die_selbstauskunft(frage):
    assert _ist_selbstauskunft(frage), f"keine Selbstauskunft bei: {frage!r}"


@pytest.mark.parametrize("frage", RAT)
def test_ratsfragen_bekommen_sie_nicht(frage):
    assert not _ist_selbstauskunft(frage), f"Selbstauskunft bei einer Ratsfrage: {frage!r}"


def test_keine_eval_frage_loest_sie_aus():
    """Die echten Fragen der Eval fragen nie nach Ratslotse — jede, die den
    Block auslöst, ist eine Fehlauslösung."""
    fragen = []
    for name in ("cases_qa.json", "cases_qa_routing.json", "cases_fakten_rat.json",
                 "cases_deep_gold.json"):
        daten = json.loads((WURZEL / "eval" / name).read_text(encoding="utf-8"))
        eintraege = daten if isinstance(daten, list) else daten.get("cases") or []
        fragen += [e.get("question") or e.get("frage") for e in eintraege
                   if e.get("question") or e.get("frage")]
    assert len(fragen) > 100, "Eval-Fragen nicht gefunden — Dateiformat geändert?"
    falsch = [f for f in fragen if _ist_selbstauskunft(f)]
    assert not falsch, f"Selbstauskunft bei Eval-Fragen: {falsch}"


def test_der_text_nennt_betreiber_und_kontakt():
    text = qa.ausserhalb_block("Wer steckt hinter Ratslotse?")
    assert BETREIBER_NAME in text and KONTAKT_EMAIL in text
    assert "ratslotse.de/impressum" in text
