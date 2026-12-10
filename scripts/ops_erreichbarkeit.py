"""Der Anpinger von außen: Sehen Besucher und Suchmaschinen ratslotse.de?

Läuft alle zehn Minuten auf einem GitHub-Runner (`ops-erreichbarkeit.yml`),
also außerhalb des Servers. Von dort aus ruft er die Seiten so ab, wie ein
Gast oder Googlebot sie abruft: ohne Konto, ohne Cookie, über den Edge.

**Warum mehr als die Startseite.** Bis 12/2026 fragte der Anpinger nur `/`,
`/api/health` und `/api/app-config`. Vom 08. bis 10.12.2026 lieferte jede
öffentliche Ratsseite jedem Gast 500 (Beschluss, Sitzung, Thema, Archiv,
Person, Suche), zwei Tage lang. Die Startseite sagte die ganze Zeit 200, der
Anpinger blieb grün, und aufgefallen ist es erst über die Search Console. Ein
Gast-Aufruf geht durch eine andere Strecke (die Umschreibung auf den Zwilling,
web/frontend/lib/full-page.ts) als die Startseite. Also wird jede Seitenart
geprüft, die ein Gast oder ein Crawler öffnet.

**Nicht nur der Status.** Eine Seite mit 200, aber ohne Inhalt, ohne
Canonical oder plötzlich mit `noindex` fällt aus der Suche genauso heraus.
Deshalb prüft jede Probe auch, was im Dokument stehen muss. Dasselbe gilt
für robots.txt: Ein Build mit den dev-Regeln (`Disallow: /`) auf Prod sperrte
alles aus, mit Status 200.

**Welche Beschlüsse, Sitzungen, Themen.** Die zuletzt geänderten, aus den
Sitemap-Daten des Backends. Eine fest eingetragene Nummer würde irgendwann
gelöscht und schlüge dann falsch an. Die neuesten sind die, die am ehesten
jemand öffnet, und die mit den jüngsten Datenformen.

Der Rückgabewert ist immer 0: Rot oder grün entscheidet der Workflow, denn
dazwischen liegt erst noch die Frage, ob gerade ein Deploy läuft
(scripts/ops_deploy_window.py). Für ihn schreibt das Skript `ok` und
`befund` nach `$GITHUB_OUTPUT`. Für die Statusseite (status/index.html)
schreibt es eine Anmerkung `ratslotse-status` mit dem Ergebnis je Bereich;
die Seite liest sie über die öffentliche GitHub-API.

Nur Standardbibliothek: Der Runner hat kein venv.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from collections.abc import Callable
from typing import Any

BASIS = "https://ratslotse.de"
#: Wird nicht als Crawler gezählt (kern/traffic.py: kein „bot", „crawler", …).
USER_AGENT = "Ratslotse-Erreichbarkeit/1.0 (+https://status.ratslotse.de)"
ZEITLIMIT_S = 20
VERSUCHE = 3
PAUSE_S = 20
#: Titel der Anmerkung, die status/index.html sucht.
ANMERKUNG = "ratslotse-status"


@dataclass
class Probe:
    """Eine Adresse und was in ihrer Antwort stehen muss."""
    pfad: str
    #: Was im Inhalt stehen muss. Jede Prüfung gibt einen Befund zurück, oder
    #: None, wenn alles da ist.
    pruefungen: list[Callable[[str], str | None]] = field(default_factory=list)


@dataclass
class Bereich:
    key: str
    name: str
    proben: list[Probe]


@dataclass
class Ergebnis:
    pfad: str
    status: int
    befund: str | None  # None = in Ordnung

    @property
    def ok(self) -> bool:
        return self.befund is None


# ── Prüfungen am Inhalt ──────────────────────────────────────────────────────

def muss_enthalten(muster: str, befund: str, mindestens: int = 1) -> Callable[[str], str | None]:
    rx = re.compile(muster, re.I | re.M)
    return lambda inhalt: None if len(rx.findall(inhalt)) >= mindestens else befund


def darf_nicht_enthalten(muster: str, befund: str) -> Callable[[str], str | None]:
    rx = re.compile(muster, re.I | re.M)
    return lambda inhalt: befund if rx.search(inhalt) else None


def scheitert(befund: str) -> Callable[[str], str | None]:
    return lambda _inhalt: befund


TITEL = muss_enthalten(r"<title>[^<]+</title>", "ohne <title>")
CANONICAL = muss_enthalten(r'<link rel="canonical" href="https://ratslotse\.de', "ohne Canonical")
#: Server-gerenderter Inhalt, nicht nur das Gerüst (web/frontend/AGENTS.md:
#: eine Suspense-Grenze versteckt den Inhalt vor Crawlern).
UEBERSCHRIFT = muss_enthalten(r"<h1[\s>]", "ohne Überschrift im HTML")
INDEXIERBAR = darf_nicht_enthalten(r'<meta name="robots" content="[^"]*noindex', "steht auf noindex")


def seite(pfad: str, *, indexierbar: bool = True) -> Probe:
    pruefungen = [TITEL, CANONICAL, UEBERSCHRIFT]
    if indexierbar:
        pruefungen.append(INDEXIERBAR)
    return Probe(pfad, pruefungen)


# ── Welche Seiten ────────────────────────────────────────────────────────────

def neueste(eintraege: list[dict[str, Any]], schluessel: str) -> Any | None:
    """Der Wert von ``schluessel`` im zuletzt geänderten Eintrag (bei
    Gleichstand der größte, damit die Wahl nicht zwischen Läufen springt)."""
    kandidaten = [e for e in eintraege if e.get(schluessel) is not None]
    if not kandidaten:
        return None
    return max(kandidaten, key=lambda e: (str(e.get("lastmod") or ""), str(e[schluessel])))[schluessel]


def json_holen(basis: str, pfad: str) -> Any:
    _, inhalt = abruf(basis + pfad)
    return json.loads(inhalt)


def ratsseiten(basis: str) -> list[Probe]:
    """Je Seitenart eine Probe. Was sich nicht ermitteln lässt (API weg),
    bleibt als Probe stehen, die scheitert, statt still zu fehlen."""
    try:
        jahre = [j["year"] for j in json_holen(basis, "/api/council/sitemap")["years"] if j.get("pages")]
        jahr = json_holen(basis, f"/api/council/sitemap/{max(jahre)}")
        beschluss = neueste(jahr["decisions"], "id")
        sitzung = neueste(jahr["sessions"], "ksinr")
    except (OSError, ValueError, KeyError, TypeError):
        beschluss = sitzung = None
    try:
        thema = neueste(json_holen(basis, "/api/council/sitemap/topics")["topics"], "slug")
    except (OSError, ValueError, KeyError, TypeError):
        thema = None

    def oder_ohne(pfad: str, wert: object, param: str) -> Probe:
        # Ohne ermittelte Adresse bleibt die Probe stehen und scheitert,
        # statt still zu fehlen.
        if wert is None:
            return Probe(pfad, [scheitert("keine Adresse ermittelbar (Backend?)")])
        return seite(f"{pfad}?{param}={urllib.parse.quote(str(wert))}")

    proben = [
        oder_ohne("/council/decision", beschluss, "id"),
        oder_ohne("/council/sitzung", sitzung, "ksinr"),
        oder_ohne("/council/thema", thema, "slug"),
        seite("/council/archiv"),
        seite("/council/person"),
        # Jede Ergebnisseite der Suche sagt selbst noindex (lib/robots.ts).
        seite("/suche?q=haushalt", indexierbar=False),
    ]
    return proben


def bereiche(basis: str) -> list[Bereich]:
    return [
        Bereich("start", "Startseite", [Probe("/", [TITEL])]),
        Bereich("api", "Backend und App", [Probe("/api/health"), Probe("/api/app-config")]),
        Bereich("ratsseiten", "Ratsseiten ohne Konto", ratsseiten(basis)),
        Bereich("haushalt", "Haushalt", [seite("/haushalt")]),
        Bereich("suchmaschinen", "Für Suchmaschinen", [
            Probe("/robots.txt", [
                muss_enthalten(r"^Allow: /council/decision$", "gibt die Ratsseiten nicht frei"),
                muss_enthalten(r"^Sitemap: https://ratslotse\.de/sitemap\.xml$", "ohne Sitemap-Zeile"),
            ]),
            Probe("/sitemap.xml", [
                muss_enthalten(r"<sitemap><loc>", "Sitemap-Index fast leer", mindestens=5),
            ]),
            Probe("/llms.txt", [muss_enthalten(r"\S", "leer")]),
            Probe("/feed.xml", [muss_enthalten(r"<feed[\s>]", "kein Atom-Feed")]),
        ]),
    ]


# ── Abrufen und bewerten ─────────────────────────────────────────────────────

def abruf(url: str) -> tuple[int, str]:
    """Status und Inhalt. Status 0 heißt: keine Antwort."""
    anfrage = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(anfrage, timeout=ZEITLIMIT_S) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except (urllib.error.URLError, OSError):
        return 0, ""


def bewerten(probe: Probe, status: int, inhalt: str) -> Ergebnis:
    if status != 200:
        return Ergebnis(probe.pfad, status, f"antwortet {status or 'nicht'}")
    for pruefung in probe.pruefungen:
        befund = pruefung(inhalt)
        if befund:
            return Ergebnis(probe.pfad, status, befund)
    return Ergebnis(probe.pfad, status, None)


def pruefen(basis: str, liste: list[Bereich], versuche: int = VERSUCHE,
            pause: float = PAUSE_S) -> dict[str, list[Ergebnis]]:
    """Jede Probe bis zu ``versuche``-mal; wiederholt wird nur, was scheiterte.
    Ein einzelner Aussetzer ist Netz, kein Ausfall."""
    alle = [(b.key, p) for b in liste for p in b.proben]
    stand: dict[tuple[str, str], Ergebnis] = {}
    offen = alle
    for versuch in range(1, versuche + 1):
        for key, probe in offen:
            e = bewerten(probe, *abruf(basis + probe.pfad))
            stand[(key, probe.pfad)] = e
            print(f"Versuch {versuch}: {probe.pfad} -> {e.status}{'' if e.ok else ' — ' + str(e.befund)}")
        offen = [(k, p) for k, p in offen if not stand[(k, p.pfad)].ok]
        if not offen:
            break
        if versuch < versuche:
            time.sleep(pause)
    return {b.key: [stand[(b.key, p.pfad)] for p in b.proben] for b in liste}


def befund_zeile(ergebnisse: dict[str, list[Ergebnis]]) -> str:
    """Für die Alarm-Mail: dieselbe Form wie bisher, ` /pfad:status` je Fehler.

    Die Zeile geht im Workflow über SSH durch eine einfach gequotete Shell-Zeile
    in die Mail; Anführungszeichen, `$`, Backticks oder Backslashes darin
    zerlegten den Befehl. Sie fallen deshalb hier schon weg."""
    zeile = "".join(f" {e.pfad}:{e.status}" + ("" if e.status != 200 else f" ({e.befund})")
                    for es in ergebnisse.values() for e in es if not e.ok)
    return re.sub(r"['\"`$\\\r\n]", "", zeile)


def anmerkung(liste: list[Bereich], ergebnisse: dict[str, list[Ergebnis]]) -> str:
    """Die Zeile für die Statusseite, als Workflow-Befehl. Ein JSON ohne
    Zeilenumbruch; `%` muss nach den Regeln der Workflow-Befehle maskiert
    werden, sonst schneidet GitHub die Nachricht ab."""
    daten = {"v": 1, "bereiche": [
        {"key": b.key, "name": b.name, "ok": all(e.ok for e in ergebnisse[b.key]),
         "befunde": [f"{e.pfad}: {e.befund}" for e in ergebnisse[b.key] if not e.ok]}
        for b in liste]}
    text = json.dumps(daten, ensure_ascii=False, separators=(",", ":"))
    text = text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    return f"::notice title={ANMERKUNG}::{text}"


def zusammenfassung(liste: list[Bereich], ergebnisse: dict[str, list[Ergebnis]]) -> str:
    zeilen = ["| Bereich | Adresse | Status | Befund |", "|---|---|---|---|"]
    for b in liste:
        for e in ergebnisse[b.key]:
            zeilen.append(f"| {b.name} | `{e.pfad}` | {e.status or '–'} | {'✓' if e.ok else e.befund} |")
    return "\n".join(zeilen) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--basis", default=BASIS)
    ap.add_argument("--versuche", type=int, default=VERSUCHE)
    args = ap.parse_args(argv)

    liste = bereiche(args.basis)
    ergebnisse = pruefen(args.basis, liste, versuche=args.versuche)
    befund = befund_zeile(ergebnisse)
    ok = not befund
    print("Alles in Ordnung." if ok else f"NICHT IN ORDNUNG:{befund}")
    print(anmerkung(liste, ergebnisse))

    if ziel := os.environ.get("GITHUB_OUTPUT"):
        with open(ziel, "a", encoding="utf-8") as f:
            f.write(f"ok={'1' if ok else '0'}\n")
            if not ok:
                f.write(f"befund={befund}\n")
    if ziel := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(ziel, "a", encoding="utf-8") as f:
            f.write(zusammenfassung(liste, ergebnisse))
    return 0


if __name__ == "__main__":
    sys.exit(main())
