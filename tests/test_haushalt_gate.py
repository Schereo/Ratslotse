"""Wächter über den Haushalts-Bereich, seit 12/2026 öffentlich.

Bis dahin hing er an einem Gate: bis 09/2026 an der Umgebung (auf Prod ein
404), danach am Recht ``budget``. Seit Tims Entscheidung vom 04.12.2026 ist er
wie Beschlüsse und Sitzungen auch ohne Konto lesbar.

Öffentlich ist eine Seite aber nur, wenn ZWEI Stellen zusammenpassen: die
offenen Endpunkte (``tests/test_endpunkt_schutz.py``) und die Liste
``web/frontend/lib/public-routes.ts`` — ohne Eintrag dort leitet die App-Hülle
einen Besuch ohne Konto zur Anmeldung um, und der Link aus der App landete
genau dort. Diese Datei hält deshalb fest:

1. Jede Seite unter app/(app)/haushalt/ steht in der Liste — und umgekehrt.
2. Kein Gate von früher steht noch herum.
3. Die Geld-Bausteine der KI-Frage bleiben bei leeren Tabellen still leer —
   eine Umgebung ohne Haushalts-Ingest hat die Tabellen leer.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

FRONTEND = Path(__file__).resolve().parents[1] / "web" / "frontend"
BEREICH = FRONTEND / "app" / "(app)" / "haushalt"


def _seiten() -> set[str]:
    """Die Routen aller Seiten des Bereichs — Routengruppen wie ``(uebersicht)``
    gehören nicht zur Adresse."""
    aus = set()
    for page in BEREICH.rglob("page.tsx"):
        teile = [t for t in page.parent.relative_to(BEREICH).parts
                 if not (t.startswith("(") and t.endswith(")"))]
        aus.add("/".join(["/haushalt", *teile]))
    return aus


def _oeffentlich() -> set[str]:
    quelle = (FRONTEND / "lib" / "public-routes.ts").read_text(encoding="utf-8")
    liste = quelle[quelle.index("OEFFENTLICHE_PFADE = ["):quelle.index("] as const")]
    return set(re.findall(r'"(/haushalt[^"]*)"', liste))


def test_jede_haushalts_seite_ist_ohne_konto_lesbar():
    """Beide Richtungen, wie jeder Wächter hier.

    Fehlt eine Seite in der Liste, sieht ein Besuch ohne Konto die Anmeldung
    statt der Zahlen. Steht eine in der Liste, die es nicht gibt, ist sie ein
    Tippfehler oder ein Rest.
    """
    seiten = _seiten()
    assert len(seiten) >= 13, f"nur {len(seiten)} Seiten gefunden — Fund verschoben?"
    liste = _oeffentlich()
    fehlt = sorted(seiten - liste)
    assert not fehlt, (
        f"Diese Haushalts-Seiten fehlen in OEFFENTLICHE_PFADE "
        f"(web/frontend/lib/public-routes.ts): {fehlt}")
    zuviel = sorted(liste - seiten)
    assert not zuviel, f"In OEFFENTLICHE_PFADE, aber keine Seite: {zuviel}"


def test_kein_gate_mehr_am_haushalt():
    """Die alten Gates sind weg, nicht bloß umgangen — ein Rest davon sperrte
    die nächste Seite still wieder zu."""
    assert not (FRONTEND / "lib" / "haushalt-frei.ts").exists()
    reste = [str(p.relative_to(FRONTEND))
             for p in list((FRONTEND / "app").rglob("*.tsx"))
             + list((FRONTEND / "components").rglob("*.tsx"))
             + list((FRONTEND / "lib").rglob("*.ts"))
             if re.search(r"HAUSHALT_FREI|darfHaushalt", p.read_text(encoding="utf-8"))]
    assert not reste, f"Reste eines Haushalts-Gates: {reste}"
    assert "notFound" not in (BEREICH / "layout.tsx").read_text(encoding="utf-8")


def _alle_bausteine():
    """Jede Kontext-Bausteinfunktion in qa.py, aus dem Quelltext gelesen.

    Bewusst nicht als Liste von Namen: Die erste Fassung zählte drei Bausteine
    auf und versprach im selben Atemzug, „den vierten" zu fangen. Als sie
    geschrieben wurde, gab es fünf; inzwischen sind es sechzehn, und keiner der
    dreizehn neuen war je geprüft. Wer eine Prüfung an eine Aufzählung bindet,
    prüft ab dem nächsten Commit die Vergangenheit.
    """
    from council import qa

    source = Path(qa.__file__).read_text(encoding="utf-8")
    gefunden = set(re.findall(r"^def (_\w+_block)\(", source, re.M))
    return sorted(gefunden - AUSNAHMEN)


#: Bausteine, die ohne Daten absichtlich Text liefern — geprüft, nicht geraten.
#:
#: ``_bisher_block`` ist der einzige: Er reicht keine Daten durch, sondern eine
#: Anweisung ans Modell. Liegt keine frühere Antwort vor (ältere App-Versionen
#: schicken das Feld nicht mit), sagt er das ausdrücklich — sonst hantierte das
#: Modell mit einem leeren Zitat-Block. Wer hier etwas einträgt, muss denselben
#: Nachweis führen: Der Text ist Anweisung, nicht Inhalt.
AUSNAHMEN = {"_bisher_block"}


def test_die_bausteinliste_ist_nicht_leer():
    """Sicherung gegen den stillen Ausfall: Findet der Regex nichts, liefe die
    Prüfung darunter über eine leere Liste und wäre grün, ohne etwas zu tun."""
    assert len(_alle_bausteine()) >= 10


@pytest.mark.parametrize("baustein", _alle_bausteine())
def test_bausteine_bleiben_bei_leeren_daten_still(baustein):
    """Ohne Daten kein Text — für jeden Baustein, nicht nur die Geld-Bausteine.

    In einer Umgebung ohne Haushalts-Ingest sind die Tabellen leer, und auch
    sonst kann jede Quelle einmal nichts liefern. Ein Baustein, der daraus eine
    Überschrift ohne Inhalt oder eine Zeile aus „–" macht, verschlechtert die
    Antwort, statt sie zu ergänzen.
    """
    from council import qa

    fn = getattr(qa, baustein)
    assert fn(None) == "", f"{baustein}(None) liefert Text statt Leerstring"


def test_jede_geld_quelle_wird_abgesichert_abgefragt():
    """Die Abfragen selbst dürfen die Antwort nie blockieren.

    Existiert eine der Haushalts-Tabellen nicht, darf die KI-Frage trotzdem
    nicht ausfallen.

    Die erste Fassung dieses Tests suchte die Aufrufe im Router und ihr
    ``try:`` davor. Das war zu eng an einer Struktur festgemacht: #543 hat sie
    nach ``qa.geld_kontext`` gebündelt, wo jede Quelle in ``_sicher(...)``
    steht — die Absicherung blieb, der Test fiel trotzdem. Er prüft jetzt die
    Eigenschaft statt den Ort.
    """
    from council import qa

    source = (Path(__file__).resolve().parents[1] / "council" / "qa.py").read_text(encoding="utf-8")
    körper = source[source.index("def geld_kontext("):]
    körper = körper[:körper.index("\ndef ", 1)]

    ungeschützt = [
        row.strip()
        for row in körper.splitlines()
        if "store." in row and "_sicher(" not in row and not row.strip().startswith("#")
    ]
    assert not ungeschützt, (
        "Store-Abfrage in geld_kontext() ohne _sicher() — bei fehlender Tabelle "
        f"fällt die ganze Antwort aus: {ungeschützt}")

    # Und der Wrapper tut, was sein Name sagt.
    assert qa._sicher(lambda: 1 / 0, standard=[]) == []
