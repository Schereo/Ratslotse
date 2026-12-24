#!/usr/bin/env python3
"""Versionsschnitt: Changelog-Fragmente einsammeln und in ``CHANGELOG.md`` gießen.

**Warum es das gibt.** Bis 08/2026 trug jeder nutzerrelevante PR seinen Eintrag
direkt unter ``## [Unreleased]`` ein — also alle PRs in dieselben zwei, drei
Zeilen. Bei parallelen Zweigen kollidierte damit *jeder* Merge an derselben
Stelle; an einem einzigen Tag kostete das über zehn Konfliktauflösungen. Dazu
kam ein zweiter Ärger: Die PR-Nummer steht erst fest, wenn der PR existiert —
geraten wurde sie prompt zweimal falsch.

Seitdem legt jeder PR **eine eigene Datei** unter ``changelog.d/`` an. Zwei
Zweige berühren nie dieselbe Datei, also kollidiert nichts mehr, und die Nummer
lässt sich weglassen: Dieses Skript holt sie beim Schnitt aus der Git-Historie
nach (der Squash-Commit, der die Datei angelegt hat, trägt sie im Titel).

**Format eines Fragments** (``changelog.d/<slug>.md``)::

    ---
    kategorie: hinzugefuegt
    ---

    **Kernsatz fett.** Danach der Fließtext, deutsch, im Stil des Changelogs —
    ohne PR-Nummer, die kommt hier her.

Erlaubte Kategorien: ``hinzugefuegt``, ``geaendert``, ``behoben`` (die
Schreibweisen mit Umlaut werden ebenfalls gelesen).

**Wirkung** (seit 07.12.2026, Tims Vorgabe: jedes Feature bekommt eine
Messung, ob es sinnvoll ist). Ein Fragment der Kategorien ``hinzugefuegt``
und ``geaendert`` nennt, woran wir merken, ob es wirkt::

    wirkung: zustellweg-frage          # ein Schlüssel aus kern/wirkung.py
    wirkung: keine — reine Textkorrektur, nichts zu messen

``--pruefen`` (und damit ``pruefe.py`` und der pre-push-Hook) weist ein
Fragment ohne diese Zeile ab, ebenso einen unbekannten Schlüssel. Ausgenommen
sind nur die Fragmente, die es vor der Regel schon gab
(``changelog.d/_ohne_wirkung.txt``).

**Keine Überschrift im Fragment.** Der Text wird zu *einem* Listenpunkt
zusammengezogen; ein ``### …`` darin landet mitten im Satz. Genau so steht #816
im Changelog: „- ### Kurzfassungen: … Die Tragweite-Gründe …". Mehrere Absätze
sind dagegen in Ordnung — sie werden zu einem Fließtext verbunden.

**Aufruf beim Versionsschnitt** (im Release-PR ``dev`` → ``main``)::

    .venv/bin/python scripts/changelog_schnitt.py 1.13.0 --trocken   # anschauen
    .venv/bin/python scripts/changelog_schnitt.py 1.13.0             # schreiben

Danach, **nach dem Merge des Release-PRs**, den Tag setzen und daraus das
GitHub-Release machen::

    git tag -a v1.13.0 -m 'Ratslotse 1.13.0' && git push origin v1.13.0
    .venv/bin/python scripts/changelog_schnitt.py 1.13.0 --release \\
        --titel 'v1.13.0 — Belege bis zur Protokollseite'

Der zweite Schritt war bis 09/2026 Handarbeit und fiel deshalb dreimal aus:
v1.14.0, v1.15.0 und v2.0.0 lagen als Tags bei GitHub, ohne dass ein Release
daraus wurde — die Release-Seite zeigte wochenlang v1.13.2 als „Latest".
``--release`` liest den fertigen Abschnitt aus ``CHANGELOG.md``, prüft, dass
der Tag beim Fernarchiv liegt und das Release noch nicht existiert, und legt es
über ``gh`` an. Ist der Abschnitt zu lang für GitHub (125.000 Zeichen), gehen
nur die Kernsätze samt Verweis auf den vollen Text raus. ``--latest`` bekommt
das Release nur, wenn seine Version im Changelog obenauf steht: Ein
nachgereichtes Release für einen alten Tag darf den aktuellen Stand nicht
verdrängen.

Das Skript kommt mit **beiden** Wegen zurecht: Was jemand von Hand unter
``## [Unreleased]`` eingetragen hat, bleibt erhalten und wandert unverändert
mit unter die neue Version — die Fragmente werden lediglich in die passenden
Abschnitte einsortiert. Der Rest des Blocks (auch auskommentierte Entwürfe)
wird **nicht** neu formatiert, sondern wortgetreu übernommen.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tempfile
import textwrap
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
# `--highlights` liest MAX_HIGHLIGHTS aus kern/releases.py — dafür muss die
# Repo-Wurzel im Pfad stehen, wenn das Skript direkt aufgerufen wird.
sys.path.insert(0, str(WURZEL))

# Kategorie-Kürzel im Frontmatter → Abschnitts-Überschrift im Changelog.
KATEGORIEN = {
    "hinzugefuegt": "Hinzugefügt",
    "geaendert": "Geändert",
    "behoben": "Behoben",
}
# Umlaut-Schreibweisen nehmen wir beim Lesen mit; dokumentiert ist die ASCII-Form,
# weil sie sich als Wert im Frontmatter nicht vertippen lässt.
ALIASE = {"hinzugefügt": "hinzugefuegt", "geändert": "geaendert"}

# Reihenfolge neu angelegter Abschnitte. Vorhandene Abschnitte behalten ihre.
REIHENFOLGE = ["Hinzugefügt", "Geändert", "Behoben"]

FRONTMATTER = re.compile(r"\A---[ \t]*\r?\n(.*?)\r?\n---[ \t]*\r?\n(.*)\Z", re.S)
SCHLUESSEL = re.compile(r"^[ \t]*([A-Za-zäöüß_]+)[ \t]*:[ \t]*(.*?)[ \t]*$")
PR_NUMMER = re.compile(r"\(#(\d+)\)")

#: Kategorien, deren Fragment eine ``wirkung:``-Zeile braucht. Eine
#: Fehlerbehebung hat ihr Ziel, wenn der Fehler weg ist.
WIRKUNG_PFLICHT = frozenset({"hinzugefuegt", "geaendert"})
#: Ein begründetes Nein: „keine — …“, „keine: …“ oder „keine, …“ mit Grund.
WIRKUNG_KEINE = re.compile(r"^keine\s*[—–:,-]\s*(\S.{8,})$", re.I)
#: Fragmente, die es vor der Wirkungs-Regel schon gab (07.12.2026), eins je
#: Zeile. Eine Datei statt einer Konstante, weil der Schnitt die ausgelieferten
#: Namen dort selbst streicht — die Liste wird so von allein kürzer.
OHNE_WIRKUNG_DATEI = "_ohne_wirkung.txt"


def ohne_wirkung_alt(verzeichnis: Path) -> list[str]:
    """Die Namen aus ``OHNE_WIRKUNG_DATEI`` (Kommentare und Leerzeilen weg)."""
    pfad = verzeichnis / OHNE_WIRKUNG_DATEI
    if not pfad.exists():
        return []
    return [z.strip() for z in pfad.read_text(encoding="utf-8").splitlines()
            if z.strip() and not z.lstrip().startswith("#")]


def ohne_wirkung_streichen(verzeichnis: Path, namen: set[str]) -> None:
    """Ausgelieferte Fragmente aus der Altbestandsliste nehmen."""
    pfad = verzeichnis / OHNE_WIRKUNG_DATEI
    if not pfad.exists() or not namen:
        return
    zeilen = pfad.read_text(encoding="utf-8").splitlines(keepends=True)
    pfad.write_text("".join(z for z in zeilen if z.strip() not in namen), encoding="utf-8")
# Ein Fragment ist EIN Listenpunkt — eine Überschrift darin gibt es nicht.
# #816 hat sich eine geschrieben; der Schnitt zog sie mit in den Punkt, und im
# Changelog stand seitdem „- ### Kurzfassungen: … Die Tragweite-Gründe …".
UEBERSCHRIFT = re.compile(r"^[ \t]*#{1,6}[ \t]")

# Zeilenbreite des Changelogs. Die Datei ist von Hand auf ~80 Zeichen umbrochen;
# ein Fragment, das als eine 900-Zeichen-Zeile landet, fiele sofort auf.
BREITE = 80


class FragmentFehler(ValueError):
    """Ein Fragment ist nicht lesbar — kaputtes Frontmatter, unbekannte
    Kategorie oder leerer Text."""


@dataclass(frozen=True)
class Fragment:
    pfad: Path
    category: str  # Kürzel, immer ASCII (siehe KATEGORIEN)
    text: str       # einzeiliger Fließtext, ohne PR-Nummer
    #: Schalter (``kern/features.py``), hinter denen das Beschriebene steht.
    #: Solange nicht alle beim Schnitt freigegeben sind (``--freigeben``),
    #: bleibt das Fragment liegen — und die Changelog-Seite zeigt es außerhalb
    #: von dev nicht. Anlass: 2.11.0 brachte nur Code nach Prod; ohne diese
    #: Zurückhaltung hätte der öffentliche Changelog Lotti, Mein Viertel und
    #: Ideen aus anderen Städten beschrieben, die dort aus waren.
    schalter: tuple[str, ...] = ()
    #: Woran wir merken, ob es wirkt: ein Schlüssel aus ``kern/wirkung.py``
    #: oder ``keine — <Grund>``. Leer bei Fehlerbehebungen und Altbestand.
    wirkung: str = ""

    @property
    def heading(self) -> str:
        return KATEGORIEN[self.category]


@dataclass
class Ergebnis:
    text: str                                  # der neue Changelog
    fragmente: list[Fragment] = field(default_factory=list)
    ohne_nummer: list[Path] = field(default_factory=list)
    zurueckgehalten: list[Fragment] = field(default_factory=list)
    geschrieben: bool = False


def _ist_fragment(pfad: Path) -> bool:
    """``_notizen.md``, ``README.md`` und Verstecktes sind keine Einträge."""
    name = pfad.name
    return (
        pfad.suffix == ".md"
        and not name.startswith((".", "_"))
        and name.lower() != "readme.md"
    )


def lies_fragment(pfad: Path) -> Fragment:
    """Ein Fragment einlesen und prüfen. Wirft ``FragmentFehler``."""
    roh = pfad.read_text(encoding="utf-8")
    treffer = FRONTMATTER.match(roh)
    if not treffer:
        raise FragmentFehler(
            f"{pfad.name}: kein Frontmatter. Erwartet wird ein Block aus "
            "'---', 'kategorie: …', '---' ganz am Dateianfang."
        )
    kopf, rumpf = treffer.group(1), treffer.group(2)

    werte = {}
    for row in kopf.splitlines():
        if not row.strip():
            continue
        paar = SCHLUESSEL.match(row)
        if not paar:
            raise FragmentFehler(f"{pfad.name}: '{row.strip()}' ist kein 'key: value'")
        werte[paar.group(1).lower()] = paar.group(2)

    roh_kategorie = werte.get("kategorie", "").strip().lower()
    category = ALIASE.get(roh_kategorie, roh_kategorie)
    if category not in KATEGORIEN:
        erlaubt = ", ".join(KATEGORIEN)
        raise FragmentFehler(
            f"{pfad.name}: kategorie '{werte.get('kategorie', '')}' unbekannt (erlaubt: {erlaubt})"
        )

    schalter = tuple(t.strip() for t in werte.get("schalter", "").split(",") if t.strip())
    if schalter:
        from kern.features import FEATURES  # noqa: PLC0415

        unbekannt = [k for k in schalter if k not in FEATURES]
        if unbekannt:
            raise FragmentFehler(
                f"{pfad.name}: schalter {', '.join(unbekannt)} gibt es nicht in kern/features.py "
                "— ein Tippfehler hielte das Fragment für immer zurück.")

    wirkung = werte.get("wirkung", "").strip()
    if wirkung and not WIRKUNG_KEINE.match(wirkung):
        if wirkung.lower().startswith("keine"):
            raise FragmentFehler(
                f"{pfad.name}: 'wirkung: {wirkung}' — ein Nein braucht einen Grund, "
                "etwa 'wirkung: keine — reine Textkorrektur'.")
        from kern.wirkung import MESSUNGEN  # noqa: PLC0415

        if wirkung not in MESSUNGEN:
            raise FragmentFehler(
                f"{pfad.name}: wirkung '{wirkung}' gibt es nicht in kern/wirkung.py "
                f"(vorhanden: {', '.join(sorted(MESSUNGEN)) or '—'}).")

    erste = next((z for z in rumpf.splitlines() if z.strip()), "")
    if UEBERSCHRIFT.match(erste):
        raise FragmentFehler(
            f"{pfad.name}: der Text beginnt mit einer Überschrift ('{erste.strip()}'). "
            "Der Eintrag wird beim Schnitt zu EINEM Listenpunkt zusammengezogen — "
            "die Überschrift landet dann mitten darin. Stattdessen fett beginnen: "
            "'**Kernsatz.** Dann der Fließtext.'"
        )

    text = " ".join(rumpf.split())
    if not text:
        raise FragmentFehler(f"{pfad.name}: kein Text unter dem Frontmatter")

    return Fragment(pfad=pfad, category=category, text=text, schalter=schalter,
                    wirkung=wirkung)


def ohne_wirkung(fragmente: list[Fragment], alt: list[str] | None = None) -> list[str]:
    """Fragmente, die sagen müssten, woran wir merken, ob sie wirken — und es
    nicht tun (s. Modulkopf, „Wirkung“). ``alt``: der Altbestand; ohne Angabe
    die Liste im Verzeichnis der Fragmente."""
    if alt is None:
        alt = ohne_wirkung_alt(fragmente[0].pfad.parent) if fragmente else []
    return sorted(f.pfad.name for f in fragmente
                  if f.category in WIRKUNG_PFLICHT and not f.wirkung
                  and f.pfad.name not in alt)


def sammle_fragmente(verzeichnis: Path) -> list[Fragment]:
    """Alle Fragmente eines Verzeichnisses, nach Dateiname sortiert.

    Die Sortierung ist bewusst der Dateiname und nicht die Änderungszeit: Sie
    ist im Diff nachvollziehbar und auf jedem Rechner dieselbe.
    """
    if not verzeichnis.is_dir():
        return []
    return [lies_fragment(p) for p in sorted(verzeichnis.iterdir()) if _ist_fragment(p)]


def _git_betreffe(pfad: Path, wurzel: Path) -> list[str]:
    """Commit-Betreffzeilen, die diese Datei berühren — ältester zuerst.

    Erst die Commits, die die Datei **angelegt** haben (``--diff-filter=A``):
    Das ist der Squash-Merge des PRs, der das Fragment mitbrachte, und nur
    dessen Nummer gehört an den Eintrag. Findet sich keiner (etwa weil das
    Fragment noch ungetrackt ist), fallen wir auf alle Commits der Datei zurück.

    ``--full-history``: Ein Fragment kann nach einem Schnitt zurückkommen, wenn
    sein Feature auf Prod wieder ausgeht (3.9.0, 24.12.2026). Ohne den Zusatz
    lässt git den Zweig aus, auf dem es angelegt und beim Schnitt gelöscht
    wurde — und die Nummer wäre die des PRs, der es zurückholte.
    """
    def lauf(zusatz: list[str]) -> list[str]:
        result = subprocess.run(
            ["git", "log", "--full-history", "--reverse", "--format=%s", *zusatz, "--", str(pfad)],
            cwd=wurzel, capture_output=True, text=True,
        )
        if result.returncode != 0:
            return []
        return [z for z in result.stdout.splitlines() if z.strip()]

    return lauf(["--diff-filter=A"]) or lauf([])


def pr_nummer(pfad: Path, wurzel: Path = WURZEL, betreffe: list[str] | None = None) -> int | None:
    """Die PR-Nummer aus dem Commit-Titel, der das Fragment angelegt hat."""
    for betreff in (betreffe if betreffe is not None else _git_betreffe(pfad, wurzel)):
        treffer = PR_NUMMER.search(betreff)
        if treffer:
            return int(treffer.group(1))
    return None


def eintrag(fragment: Fragment, nummer: int | None) -> list[str]:
    """Ein Fragment als Changelog-Listenpunkt, auf Dateibreite umbrochen."""
    text = fragment.text if nummer is None else f"{fragment.text} (#{nummer})"
    return textwrap.wrap(
        text, width=BREITE, initial_indent="- ", subsequent_indent="  ",
        break_long_words=False, break_on_hyphens=False,
    )


def _abschnitt_einfuegen(block: list[str], heading: str, eintraege: list[str]) -> list[str]:
    """Einträge ans Ende des passenden ``### …``-Abschnitts hängen.

    Fehlt der Abschnitt, entsteht er am Blockende. Alles Vorhandene bleibt
    wortgetreu stehen — auch auskommentierte Entwürfe, die eine Neuformatierung
    zerlegen würde.
    """
    start = next((i for i, z in enumerate(block) if z.strip() == f"### {heading}"), None)
    if start is None:
        neu = list(block)
        while neu and not neu[-1].strip():
            neu.pop()
        return neu + ["", f"### {heading}"] + eintraege

    ende = next(
        (i for i in range(start + 1, len(block)) if block[i].startswith("### ")),
        len(block),
    )
    # Hinter der letzten belegten Zeile des Abschnitts einfügen, nicht hinter
    # dessen Leerzeilen — sonst wandert der neue Punkt hinter die Trennzeile.
    einfuegen = ende
    while einfuegen > start + 1 and not block[einfuegen - 1].strip():
        einfuegen -= 1
    return block[:einfuegen] + eintraege + block[einfuegen:]


def _vergleichslinks(zeilen: list[str], version: str) -> list[str]:
    """``[Unreleased]``-Compare-Link umhängen und einen für die neue Version anlegen.

    Fehlt die Zeile (oder sieht sie anders aus), passiert nichts außer einer
    Warnung — der Schnitt selbst darf daran nicht scheitern.
    """
    muster = re.compile(r"^\[Unreleased\]:\s*(\S*/compare/)v(\S+?)\.\.\.(\S+)\s*$")
    for i, row in enumerate(zeilen):
        treffer = muster.match(row)
        if not treffer:
            continue
        basis, vorher, ziel = treffer.groups()
        if vorher == version:  # schon geschnitten
            return zeilen
        return (
            zeilen[:i]
            + [f"[Unreleased]: {basis}v{version}...{ziel}",
               f"[{version}]: {basis}v{vorher}...v{version}"]
            + zeilen[i + 1:]
        )
    print("  ! Kein [Unreleased]-Compare-Link gefunden — Links am Dateiende von Hand nachziehen.",
          file=sys.stderr)
    return zeilen


def einsetzen(changelog: str, eintraege_je_ueberschrift: dict[str, list[str]],
              version: str, date: str) -> str:
    """Den ``[Unreleased]``-Block zur Version machen und Fragmente einsortieren."""
    zeilen = changelog.split("\n")
    start = next((i for i, z in enumerate(zeilen) if z.startswith("## [Unreleased]")), None)
    if start is None:
        raise ValueError("CHANGELOG.md hat keinen '## [Unreleased]'-Abschnitt")
    ende = next((i for i in range(start + 1, len(zeilen)) if zeilen[i].startswith("## ")), len(zeilen))

    block = zeilen[start + 1:ende]
    # ``dict.fromkeys`` statt ``set``: Reihenfolge behalten und Doppelte werfen.
    # Der Unreleased-Block trägt regelmäßig mehrere gleichnamige Abschnitte
    # (jeder Feature-PR hängt sein eigenes „### Hinzugefügt" an) — ohne diese
    # Zeile landete jedes Fragment so oft im Changelog, wie seine Überschrift
    # dort vorkommt. Einsortiert wird in den **ersten** passenden Abschnitt.
    vorhandene = list(dict.fromkeys(z.strip()[4:] for z in block if z.startswith("### ")))
    for heading in vorhandene + [u for u in REIHENFOLGE if u not in vorhandene]:
        if eintraege_je_ueberschrift.get(heading):
            block = _abschnitt_einfuegen(block, heading, eintraege_je_ueberschrift[heading])

    while block and not block[-1].strip():
        block.pop()
    if block and block[0].strip():  # Leerzeile unter die Versionszeile
        block.insert(0, "")

    neu = (
        zeilen[:start]
        + ["## [Unreleased]", "", f"## [{version}] – {date}"]
        + block
        + [""]
        + zeilen[ende:]
    )
    return "\n".join(_vergleichslinks(neu, version))


# ---------------------------------------------------------------------------
# Die Version, die in der App steht
# ---------------------------------------------------------------------------
# `MARKETING_VERSION` ist die Zahl, die ein Nutzer in den Einstellungen sieht
# und in einer Fehlermeldung nennt. Sie stand am 04.09.2026 auf 2.0.0, während
# im Changelog längst 2.1.0 als jüngste Version geführt wurde — der Schnitt
# fasste `ios/` bis dahin nicht an, und von Hand denkt daran niemand. Eine
# falsche Versionsangabe ist der teuerste kleine Fehler, den es gibt: Sie
# schickt die Fehlersuche zum falschen Stand.
#
# Zwei Stellen, weil die `.xcodeproj` eingecheckt ist (damit man sie ohne
# XcodeGen öffnen kann) und den Wert dabei mitschleppt.
IOS_YML = "ios/project.yml"
IOS_PBX = "ios/Ratslotse.xcodeproj/project.pbxproj"
_YML_VERSION = re.compile(r"^(\s*MARKETING_VERSION:\s*)(\S+)\s*$", re.MULTILINE)
_PBX_VERSION = re.compile(r"^(\s*MARKETING_VERSION = )([^;]+)(;)\s*$", re.MULTILINE)


def app_version(wurzel: Path = WURZEL) -> str | None:
    """Die Version, die die App von sich behauptet."""
    treffer = _YML_VERSION.search((wurzel / IOS_YML).read_text(encoding="utf-8"))
    return treffer.group(2) if treffer else None


def app_version_setzen(version: str, wurzel: Path = WURZEL,
                       trocken: bool = False) -> list[str]:
    """`MARKETING_VERSION` auf die geschnittene Version ziehen.

    Der Build-Zähler (`CURRENT_PROJECT_VERSION`) bleibt unangetastet: Der
    gehört zum Upload, nicht zur Version — zwischen zwei Releases können
    mehrere Builds liegen.
    """
    geaendert: list[str] = []
    for name, muster, ersatz in (
        (IOS_YML, _YML_VERSION, rf"\g<1>{version}"),
        (IOS_PBX, _PBX_VERSION, rf"\g<1>{version}\g<3>"),
    ):
        pfad = wurzel / name
        if not pfad.exists():
            continue
        alt = pfad.read_text(encoding="utf-8")
        neu = muster.sub(ersatz, alt)
        if neu != alt:
            geaendert.append(name)
            if not trocken:
                pfad.write_text(neu, encoding="utf-8")
    return geaendert


def schnitt(version: str, tag_iso: str | None = None, wurzel: Path = WURZEL,
            trocken: bool = False, nummern=None, freigeben: tuple[str, ...] = ()) -> Ergebnis:
    """Den Versionsschnitt ausführen (bzw. bei ``trocken`` nur berechnen).

    ``nummern`` ist die Auflösung Fragment → PR-Nummer; per Default die
    Git-Historie. Die Tests reichen hier eine Attrappe herein.
    """
    tag_iso = tag_iso or date.today().isoformat()
    finder = nummern or (lambda pfad: pr_nummer(pfad, wurzel))

    alle = sammle_fragmente(wurzel / "changelog.d")
    # Was hinter einem nicht freigegebenen Schalter steht, bleibt liegen und
    # kommt mit dem Schnitt, der den Schalter freigibt.
    fragmente = [f for f in alle if all(k in freigeben for k in f.schalter)]
    zurueck = [f for f in alle if f not in fragmente]
    for f in zurueck:
        fehlt = ", ".join(k for k in f.schalter if k not in freigeben)
        print(f"  ~ {f.pfad.name}: zurückgehalten (Schalter {fehlt})", file=sys.stderr)
    eintraege: dict[str, list[str]] = {}
    ohne_nummer: list[Path] = []
    for fragment in fragmente:
        nummer = finder(fragment.pfad)
        if nummer is None:
            ohne_nummer.append(fragment.pfad)
            print(f"  ! {fragment.pfad.name}: keine PR-Nummer gefunden — Eintrag ohne Nummer.",
                  file=sys.stderr)
        eintraege.setdefault(fragment.heading, []).extend(eintrag(fragment, nummer))

    pfad = wurzel / "CHANGELOG.md"
    text = einsetzen(pfad.read_text(encoding="utf-8"), eintraege, version, tag_iso)

    if trocken:
        return Ergebnis(text=text, fragmente=fragmente, ohne_nummer=ohne_nummer,
                        zurueckgehalten=zurueck)

    pfad.write_text(text, encoding="utf-8")
    for fragment in fragmente:
        fragment.pfad.unlink()
    ohne_wirkung_streichen(wurzel / "changelog.d", {f.pfad.name for f in fragmente})
    for datei in app_version_setzen(version, wurzel):
        print(f"  App-Version nachgezogen: {datei} → {version}")
    return Ergebnis(text=text, fragmente=fragmente, ohne_nummer=ohne_nummer,
                    zurueckgehalten=zurueck, geschrieben=True)


# ---------------------------------------------------------------------------
# GitHub-Release
# ---------------------------------------------------------------------------
# Der Tag allein reicht nicht: GitHub führt ihn dann nur unter „Tags", die
# Release-Seite bleibt leer. Genau das ist dreimal passiert (v1.14.0, v1.15.0
# und v2.0.0 hingen als Tags ohne Release herum, während v1.13.2 wochenlang als
# „Latest" stand). Deshalb ist der Schritt jetzt Teil dieses Skripts.
#
# Warum als **eigener Aufruf** und nicht am Ende des Schnitts: Der Schnitt läuft
# im Release-PR, der Tag entsteht erst nach dessen Merge. Zum Schnitt-Zeitpunkt
# gibt es also noch gar nichts, worauf ein Release zeigen könnte.

# Grenze des Release-Textes bei GitHub. Der 1.14.0-Abschnitt lag mit 185.510
# Zeichen darüber — ohne Kürzung scheitert `gh release create` mit 422.
GITHUB_TEXTGRENZE = 125_000

REPO_URL = "https://github.com/Schereo/Ratslotse"

VERSIONSZEILE = re.compile(r"^## \[(\d+\.\d+\.\d+)\]")
# Die Compare-Links am Dateiende. Sie stehen hinter der ältesten Version und
# gehören in kein Release — ohne diese Grenze liefe der letzte Abschnitt bis
# zum Dateiende und nähme die Linkliste mit.
LINKZEILE = re.compile(r"^\[[^\]]+\]:\s")


def _zahl(wert: int) -> str:
    """185510 → '185.510'. ``:n`` hinge an der Locale und liefert ohne
    ``setlocale`` dieselbe nackte Ziffernfolge wie ``:d``."""
    return f"{wert:,}".replace(",", ".")


class ReleaseFehler(RuntimeError):
    """Das Release lässt sich nicht anlegen — Tag fehlt, Abschnitt fehlt,
    ``gh`` fehlt oder das Release gibt es schon."""


def abschnitt(changelog: str, version: str) -> str:
    """Der Changelog-Block einer Version, ohne die ``## [x.y.z]``-Zeile."""
    zeilen = changelog.split("\n")
    start = next(
        (i for i, z in enumerate(zeilen) if VERSIONSZEILE.match(z) and VERSIONSZEILE.match(z).group(1) == version),
        None,
    )
    if start is None:
        raise ReleaseFehler(f"CHANGELOG.md hat keinen Abschnitt '## [{version}]'")
    ende = next(
        (i for i in range(start + 1, len(zeilen))
         if zeilen[i].startswith("## ") or LINKZEILE.match(zeilen[i])),
        len(zeilen),
    )
    return "\n".join(zeilen[start + 1:ende]).strip("\n")


def _kernsatz(text: str) -> str:
    """Der fett gesetzte Kernsatz eines Eintrags — der Rest fällt weg.

    Fällt auf den ersten Satz zurück, wenn ein Eintrag nicht fett beginnt. Das
    ist im Bestand vor allem die Zeit vor den Fragmenten (v1.0–v1.4), wo Einträge
    als schlichte Sätze geschrieben wurden.
    """
    text = " ".join(text.split()).lstrip("# ")
    fett = re.match(r"\*\*(.+?)\*\*", text)
    if fett:
        return fett.group(1)
    satz = re.match(r"(.+?[.!?])(\s|$)", text)
    return satz.group(1) if satz else textwrap.shorten(text, width=120, placeholder=" …")


def kernsaetze(block: str) -> str:
    """Einen Changelog-Abschnitt auf seine Kernsätze eindampfen.

    Die ``### …``-Überschriften bleiben, jeder Eintrag schrumpft auf seinen
    Kernsatz samt PR-Nummer. Aus 185.510 Zeichen werden so rund 23.000.
    """
    zeilen: list[str] = []
    puffer: str | None = None

    def abgeben() -> None:
        nonlocal puffer
        if puffer is None:
            return
        text = " ".join(puffer.split())
        nummer = re.search(r"\(#\d+\)\s*$", text)
        zeilen.append(f"- **{_kernsatz(text)}**" + (f" {nummer.group(0)}" if nummer else ""))
        puffer = None

    for row in block.split("\n"):
        if row.startswith("### "):
            abgeben()
            zeilen.append("")
            zeilen.append(row)
        elif row.startswith("- "):
            abgeben()
            puffer = row[2:]
        elif puffer is not None and row.startswith("  "):
            puffer += " " + row.strip()
        elif not row.strip():
            abgeben()
    abgeben()
    return "\n".join(zeilen).strip("\n")


def highlight_entwurf(version: str, wurzel: Path = WURZEL) -> str:
    """Ein Vorschlag für ``kern/releases.py`` aus den offenen Fragmenten.

    **Nur ``hinzugefuegt``.** „Geändert" und „Behoben" tauchen im Entwurf gar
    nicht auf: Auf die Karte „Neu bei Ratslotse" gehören die großen Sachen,
    nicht die Reparaturen (Tims Regel 07.09.2026). Was der Entwurf nicht kann,
    ist auswählen und kürzen — er legt die Kernsätze nebeneinander, streichen
    muss ein Mensch. Deshalb ist es ein Entwurf und kein Generator: Der
    Kernsatz eines Fragments ist ein Changelog-Satz, kein Kartentext.
    """
    from kern.releases import MAX_HIGHLIGHTS

    fragmente = [f for f in sammle_fragmente(wurzel / "changelog.d")
                 if f.category == "hinzugefuegt"]
    zeilen = [
        "    Release(",
        f'        version="{version}",',
        f'        date="{date.today().isoformat()}",',
        '        title="Das …-Update",   # ein Name nach dem Hauptfeature, keine Aufzählung',
        "        highlights=(",
    ]
    for fragment in fragmente:
        kern = _kernsatz(fragment.text).rstrip(".")
        # Der Kernsatz steht im Fragment fett am Anfang und wandert in den
        # Titel — im Text wäre er ein zweites Mal dasselbe.
        rest = re.sub(r"^\*\*.+?\*\*\s*", "", fragment.text)
        zeilen += [
            "            Highlight(",
            # repr(): Die Changelog-Texte tragen Anführungszeichen und
            # Gedankenstriche. Von Hand in "…" gesetzt ergäbe das ein kaputtes
            # Python-Literal, und der Entwurf soll sich einfügen lassen.
            f"                title={kern!r},",
            f"                text={textwrap.shorten(rest, width=240, placeholder=' …')!r},",
            '                url="/…",',
            "            ),",
        ]
    zeilen += ["        ),", "    ),"]
    kopf = (
        f"# Entwurf für kern/releases.py — {len(fragmente)} Fragment(e) der "
        f"Kategorie „hinzugefügt“.\n"
        f"# Auf höchstens {MAX_HIGHLIGHTS} Highlights kürzen, Titel und Ziele setzen. "
        "Alles Übrige streichen.\n"
    )
    return kopf + "\n".join(zeilen)


def release_text(block: str, version: str) -> str:
    """Der Release-Text: der Abschnitt, notfalls als Kurzfassung mit Verweis."""
    if len(block) <= GITHUB_TEXTGRENZE:
        return block
    return "\n".join([
        f"> Dieser Jahrgang ist zu umfangreich für einen Release-Text "
        f"({_zahl(len(block))} Zeichen, GitHub erlaubt {_zahl(GITHUB_TEXTGRENZE)}).",
        "> Unten stehen deshalb nur die Kernsätze. Der vollständige Text mit allen",
        f"> Begründungen steht im [CHANGELOG.md zum Tag v{version}]"
        f"({REPO_URL}/blob/v{version}/CHANGELOG.md) und auf",
        "> [ratslotse.de/changelog](https://ratslotse.de/changelog).",
        "",
        kernsaetze(block),
    ])


def _gh(*args: str, wurzel: Path = WURZEL) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(["gh", *args], cwd=wurzel, capture_output=True, text=True)
    except FileNotFoundError as fehler:  # pragma: no cover — hängt am Rechner
        raise ReleaseFehler("'gh' ist nicht installiert — Release von Hand anlegen.") from fehler


def _tag_auf_remote(version: str, wurzel: Path = WURZEL) -> bool:
    """Liegt der Tag beim Fernarchiv? Lokal reicht nicht — das Release zeigt
    auf den Stand bei GitHub, und ein ungepushter Tag ist dort nichts."""
    result = subprocess.run(
        ["git", "ls-remote", "--tags", "origin", f"refs/tags/v{version}"],
        cwd=wurzel, capture_output=True, text=True,
    )
    return result.returncode == 0 and bool(result.stdout.strip())


def _ist_neueste(changelog: str, version: str) -> bool:
    """Ist das die oberste Version im Changelog? Nur dann wird sie „Latest".

    Ein nachgereichtes Release für einen alten Tag darf den aktuellen Stand
    nicht verdrängen — genau das wäre bei v1.14.0/v1.15.0 passiert.
    """
    for row in changelog.split("\n"):
        treffer = VERSIONSZEILE.match(row)
        if treffer:
            return treffer.group(1) == version
    return False


def release(version: str, titel: str | None = None, wurzel: Path = WURZEL,
            trocken: bool = False) -> str:
    """Das GitHub-Release zu einer bereits getaggten Version anlegen.

    Gibt den Release-Text zurück. Läuft absichtlich **nach** dem Tag-Push.
    """
    changelog = (wurzel / "CHANGELOG.md").read_text(encoding="utf-8")
    text = release_text(abschnitt(changelog, version), version)

    if not trocken:
        if not _tag_auf_remote(version, wurzel):
            raise ReleaseFehler(
                f"Der Tag v{version} liegt nicht bei origin. Erst "
                f"`git tag -a v{version} -m 'Ratslotse {version}' && git push origin v{version}`."
            )
        if _gh("release", "view", f"v{version}", wurzel=wurzel).returncode == 0:
            raise ReleaseFehler(
                f"Das Release v{version} gibt es schon. Text ändern: "
                f"`gh release edit v{version} --notes-file …`."
            )

    argumente = ["release", "create", f"v{version}",
                 "--title", titel or f"v{version}", "--verify-tag"]
    if _ist_neueste(changelog, version):
        argumente.append("--latest")

    if trocken:
        print(f"— Probelauf: `gh {' '.join(argumente)}` mit {_zahl(len(text))} Zeichen Text.",
              file=sys.stderr)
        return text

    with tempfile.NamedTemporaryFile("w", suffix=".md", encoding="utf-8", delete=False) as datei:
        datei.write(text)
        notizen = datei.name
    try:
        result = _gh(*argumente, "--notes-file", notizen, wurzel=wurzel)
    finally:
        Path(notizen).unlink(missing_ok=True)
    if result.returncode != 0:
        raise ReleaseFehler(f"gh release create ist gescheitert:\n{result.stderr.strip()}")
    print(result.stdout.strip())
    return text


def main() -> int:
    p = argparse.ArgumentParser(description="Changelog-Fragmente zur Version zusammenfassen")
    p.add_argument("version", nargs="?", help="neue Version, z. B. 1.13.0")
    p.add_argument("--date", help="Datum des Schnitts (Default: heute)")
    p.add_argument("--trocken", action="store_true", help="Ergebnis zeigen, nichts schreiben")
    p.add_argument("--freigeben", default="",
                   help="Schalter, die mit dieser Version auf Prod angehen (kommagetrennt); "
                        "Fragmente hinter anderen Schaltern bleiben liegen")
    p.add_argument("--pruefen", action="store_true",
                   help="nur prüfen, ob alle Fragmente wohlgeformt sind")
    p.add_argument("--release", action="store_true",
                   help="GitHub-Release zur (bereits getaggten und gepushten) Version anlegen")
    p.add_argument("--titel", help="Titel des Releases (Default: 'vx.y.z')")
    p.add_argument("--highlights", action="store_true",
                   help="Entwurf für kern/releases.py aus den offenen Fragmenten zeigen "
                        "(schreibt nichts — die Auswahl trifft ein Mensch)")
    args = p.parse_args()

    if args.pruefen:
        try:
            fragmente = sammle_fragmente(WURZEL / "changelog.d")
        except FragmentFehler as fehler:
            print(f"FEHLER: {fehler}", file=sys.stderr)
            return 1
        if fehlend := ohne_wirkung(fragmente):
            print("FEHLER: Diese Fragmente sagen nicht, woran wir merken, ob es wirkt:\n  "
                  + "\n  ".join(fehlend)
                  + "\nEine Zeile 'wirkung: <key>' (kern/wirkung.py, Rezept in RECIPES.md) "
                  "oder 'wirkung: keine — <Grund>' ins Frontmatter.", file=sys.stderr)
            return 1
        print(f"{len(fragmente)} Fragment(e) in Ordnung.")
        return 0

    if not args.version:
        p.error("die Version fehlt (oder --pruefen benutzen)")
    if not re.fullmatch(r"\d+\.\d+\.\d+", args.version):
        p.error(f"'{args.version}' sieht nicht wie eine Version aus (x.y.z)")

    if args.highlights:
        try:
            print(highlight_entwurf(args.version))
        except FragmentFehler as fehler:
            print(f"FEHLER: {fehler}", file=sys.stderr)
            return 1
        return 0

    if args.release:
        try:
            text = release(args.version, args.titel, trocken=args.trocken)
        except ReleaseFehler as fehler:
            print(f"FEHLER: {fehler}", file=sys.stderr)
            return 1
        if args.trocken:
            print(text)
        return 0

    try:
        freigeben = tuple(t.strip() for t in args.freigeben.split(",") if t.strip())
        result = schnitt(args.version, args.date, trocken=args.trocken, freigeben=freigeben)
    except (FragmentFehler, ValueError) as fehler:
        print(f"FEHLER: {fehler}", file=sys.stderr)
        return 1

    if args.trocken:
        # Vorspann, das leere [Unreleased] und der frisch geschnittene Block —
        # die 900 Zeilen Historie darunter interessieren beim Probelauf nicht.
        teile = result.text.split("\n## [")
        print("\n## [".join(teile[:3]))
        print(f"\n— Probelauf: {len(result.fragmente)} Fragment(e), "
              f"{len(result.zurueckgehalten)} zurückgehalten, nichts geschrieben.",
              file=sys.stderr)
    else:
        print(f"{len(result.fragmente)} Fragment(e) in Version {args.version} übernommen "
              f"und gelöscht. Danach, nach dem Merge des Release-PRs:\n"
              f"  git tag -a v{args.version} -m 'Ratslotse {args.version}' && git push origin v{args.version}\n"
              f"  python scripts/changelog_schnitt.py {args.version} --release "
              f"--titel 'v{args.version} — …'")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
