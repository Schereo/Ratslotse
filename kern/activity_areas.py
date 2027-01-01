"""Welche Bereiche ein Konto an einem Tag besucht hat — grob, ohne Seiten.

**Warum es das gibt.** Das Admin-Panel zeigte je Konto nur einen Balken mit
der Zahl der API-Anfragen pro Tag. Daraus ließ sich weder lesen, wie lange
jemand da war, noch was er ungefähr gemacht hat (Tims Befund 09.11.2026):
Eine Seite löst ein Dutzend Anfragen aus, und „61" hieß damit „ein paar
Seiten", nicht „61 Mal etwas getan". Tim hat sich für diese Zählung
entschieden; die Datenschutzerklärung nennt sie.

**Was gezählt wird:** je Konto und Tag die BEREICHE aus der Liste unten
(Fragen, Beschlüsse, Karte, Haushalt …), als Feature ``area:<key>`` in
``user_activity``. Dazu zählt ``app.deps`` die aktiven Minuten.

**Was NICHT gezählt wird:** keine einzelne Seite, keine Kennung aus der Query
(welcher Beschluss, welche Suche), keine Uhrzeit. Der Pfad geht erst durch
``kern.seitenaufrufe.normalisieren`` (Positivliste, Query fällt weg) und dann
durch diese Liste; was hier nicht steht, wird nicht gezählt.

**Every page of the app belongs to an area (since 12/2026).** On 19.12.2026,
59 of 153 active account days on prod carried no area at all: agenda items,
live reading, notes, tools, the archive and the open search had none, so a
visit there looked like "signed in and did nothing". A new page pattern now
goes into ``AREAS`` or, deliberately, into ``NO_AREA`` —
``tests/test_activity_areas.py`` holds the two lists against
``seitenaufrufe.ROUTEN``.

**The iOS app reports the same patterns** (since 12/2026, before that it sent
nothing and an app-only account showed minutes without an area): each screen
maps to the web path of its page (``AppRouter.activityPath`` in
``ios/Packages/RatslotseAPI``), so no second list exists here.
"""
from __future__ import annotations

from kern import seitenaufrufe

#: Feature-Präfix in ``user_activity``.
PREFIX = "area:"

#: (Schlüssel, Anzeige, Seitenmuster aus ``kern.seitenaufrufe``). Die
#: Reihenfolge ist die der Anzeige. Ein Muster gehört zu höchstens einem
#: Bereich (``tests/test_activity_areas.py``).
AREAS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("today", "Heute", ("/dashboard",)),
    ("questions", "Fragen", ("/fragen",)),
    ("search", "Suche", ("/council", "/council?tab=decisions", "/council?tab=themen", "/suche")),
    ("decisions", "Beschlüsse", ("/council/decision", "/council/thema")),
    ("sessions", "Sitzungen", ("/council?tab=sessions", "/council/sitzung", "/council/archiv")),
    ("items", "Tagesordnungspunkte", ("/council/punkt",)),
    ("live", "Mitlesen", ("/council/sitzung/mitlesen",)),
    ("analysis", "Analyse", ("/council?tab=analysis", "/council/plan")),
    ("people", "Personen", ("/council/person", "/council/neuer-rat")),
    ("map", "Karte", ("/karte", "/council/ort")),
    ("district", "Mein Viertel", ("/viertel",)),
    ("ideas", "Ideen anderer Städte", ("/council/ideen", "/council/ideen/bewegung")),
    ("budget", "Haushalt", tuple(r for r in sorted(seitenaufrufe.ROUTEN) if r.startswith("/haushalt"))),
    ("tools", "Werkzeuge", ("/werkzeuge", "/werkzeuge/mehrheiten", "/werkzeuge/sitzungsvorbereitung")),
    ("topics", "Themen", ("/topics", "/topics/vorgaenge")),
    ("subscriptions", "Abos", ("/abos",)),
    ("bookmarks", "Merkliste", ("/bookmarks",)),
    ("notes", "Notizen", ("/notizen", "/notiz-einladung")),
    ("quiz", "Quiz", ("/quiz", "/quiz/stats")),
    ("elections", "Wahlen", tuple(r for r in sorted(seitenaufrufe.ROUTEN)
                                  if r.startswith(("/wahl", "/stichwahl", "/kommunalwahl"))
                                  or r in ("/tipp", "/tipp/live"))),
    ("help", "Hilfe und Neuigkeiten", ("/hilfe", "/changelog")),
    ("account", "Konto", ("/account",)),
    ("admin", "Admin", ("/admin", "/admin/faktencheck", "/tipp/admin")),
)

#: Page patterns that deliberately count for no area: the way in (start page,
#: sign-in, password and address confirmation), the legal pages, the consent
#: page for agents, a shared answer and the catch-all row. None of them says
#: what an account did with Ratslotse.
NO_AREA: frozenset[str] = frozenset({
    "/", "/login", "/register", "/forgot-password", "/reset-password", "/verify-email", "/abmelden", "/folgen",
    "/impressum", "/datenschutz", "/barrierefreiheit", "/oauth/freigeben", "/g",
    # For guests: signed-in readers of /analyse land on the analysis.
    "/analyse", "/insta",
    seitenaufrufe.ANDERE,
})

_BY_ROUTE: dict[str, str] = {r: key for key, _label, routes in AREAS for r in routes}
LABELS: dict[str, str] = {key: label for key, label, _routes in AREAS}


def area_for(route: str | None) -> str | None:
    """Der Bereich eines gemeldeten Pfads — oder ``None``, wenn er zu keinem
    gehört (öffentliche Seiten, Unbekanntes)."""
    return _BY_ROUTE.get(seitenaufrufe.normalisieren(route))


def ordered(keys: set[str]) -> list[dict[str, str]]:
    """Bereiche in Anzeige-Reihenfolge, mit Beschriftung."""
    return [{"key": key, "label": label} for key, label, _routes in AREAS if key in keys]
