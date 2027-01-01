"""Jeder Endpunkt ist angemeldet — oder steht mit Begründung in der Liste.

**Warum das ein Test ist.** Der Schutz eines Endpunkts hängt an einer einzigen
Zeile: ``user=Depends(require_active)``. Wer sie beim Anlegen vergisst,
bekommt einen offenen Endpunkt — und die Suite bleibt grün, weil es bis
09/2026 nur endpunkt-eigene Tests gab und keinen, der über alle Routen läuft.
Ein versehentlich offener Endpunkt fiel damit durch **kein** Netz.

Der Test dreht die Beweislast um: Nicht der Schutz muss begründet werden,
sondern seine Abwesenheit. Wer einen Endpunkt öffentlich haben will, trägt ihn
unten ein — das ist eine Zeile im Diff, über die jemand im Review stolpert.

**Der Wächter darf nicht stumm aufhören zu wachen.** Wie FastAPI seine Routen
intern ablegt, hat sich schon einmal geändert (in 0.137 hängen die
eingebundenen Router hinter ``_IncludedRouter``). Ein Zähler-Abgleich gegen
das OpenAPI-Schema stellt deshalb sicher, dass der Läufer wirklich jeden
Endpunkt gesehen hat; findet er weniger, wird er rot statt grün.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web" / "backend"))

#: Abhängigkeiten, die einen Endpunkt als geschützt ausweisen.
#:
#: ``optional_user`` steht bewusst dabei: Er ist kein Schutz, sondern die
#: ausdrückliche Entscheidung „öffentlich, aber mit persönlichem Zusatz" —
#: und er prüft dieselbe Schwelle wie ``require_active``, damit er kein
#: Seiteneingang an der Sperre vorbei wird.
SCHUTZ = {
    "get_current_user",
    "require_active",
    "require_admin",
    "optional_user",
    "bot_token",
}

#: Endpunkte, die ohne Anmeldung erreichbar sein MÜSSEN.
#:
#: Jede Zeile ist eine Entscheidung. Wer hier etwas hinzufügt, öffnet einen
#: Endpunkt fürs offene Netz; wer einen Endpunkt nachträglich schützt,
#: streicht seine Zeile (sonst meldet der zweite Test sie als veraltet).
OEFFENTLICH = {
    # Betrieb: Der Health-Check und die Bereitschaftsprobe sind die Deploy-Gates,
    # die App-Konfiguration sagt einer alten App-Fassung, dass sie zu alt ist —
    # alles muss ohne Konto gehen, sonst kann sich niemand mehr anmelden.
    ("get", "/api/health"),
    ("get", "/api/ready"),
    ("get", "/api/app-config"),

    # Anmeldung selbst. Ein Konto zu verlangen, um sich anzumelden, ginge
    # schlecht.
    ("post", "/api/auth/register"),
    ("post", "/api/auth/login"),
    # Anmeldelink aus einer Mail (kern/zugangslink.py): Der Zweck IST die
    # Anmeldung ohne Sitzung; das signierte Token ersetzt das Passwort.
    # `/magic/preview` zeigt vor der Bestätigung das Zielkonto (Name +
    # maskierte Adresse), legt keine Sitzung an und ist wie `/magic` gebremst
    # und gegen Fremdaufrufe geschützt.
    ("post", "/api/auth/magic/preview"),
    ("post", "/api/auth/magic"),
    # Verfolgen nur mit E-Mail-Adresse (Schalter `folgen-per-mail`): Der Zweck
    # IST, ohne Konto zu folgen. Die Anfrage schickt höchstens eine Mail an die
    # genannte Adresse und antwortet immer gleich; erst der Klick auf den
    # signierten Link darin legt etwas an.
    ("post", "/api/follow"),
    ("post", "/api/follow/preview"),
    ("post", "/api/follow/confirm"),
    # Mails abbestellen ohne Anmeldung (kern/unsubscribe.py): Wer sein Passwort
    # nicht mehr weiß, muss trotzdem abbestellen können. Das signierte Token
    # aus der Mail schaltet nur aus und verrät nur, um welche Mail es geht.
    # Den Ein-Klick-Weg ruft der Postfach-Anbieter auf (RFC 8058); das GET auf
    # dieselbe Adresse leitet nur auf die Seite weiter und ändert nichts.
    ("post", "/api/mail/unsubscribe/preview"),
    ("post", "/api/mail/unsubscribe"),
    ("post", "/api/mail/unsubscribe/one-click"),
    ("get", "/api/mail/unsubscribe/one-click"),
    ("post", "/api/auth/logout"),
    ("post", "/api/auth/apple"),
    # Mit Passkey registrieren und anmelden (app/passkeys.py): Der Zweck IST
    # die Anmeldung ohne Sitzung. Die Optionen stellen nur eine einmalige
    # Challenge aus; den Nachweis bringt die Signatur des Passkeys.
    ("post", "/api/auth/passkey/signup/options"),
    ("post", "/api/auth/passkey/signup"),
    ("post", "/api/auth/passkey/login/options"),
    ("post", "/api/auth/passkey/login"),
    ("post", "/api/auth/verify-email"),
    ("post", "/api/auth/forgot-password"),
    ("post", "/api/auth/reset-password"),

    # Fehlermeldungen aus dem Browser. Ein Konto zu verlangen hieße, nur noch
    # von Angemeldeten zu erfahren, dass die Seite kaputt ist — und der
    # häufigste Fall ist der, in dem gerade gar nichts geht. Der Endpunkt
    # nimmt nur vier gedeckelte Textfelder, antwortet immer 200 und ist
    # gebremst (`client_error_limiter`).
    ("post", "/api/client-errors"),

    # Seitenaufrufe. Der ganze Zweck ist die Nutzung OHNE Anmeldung: Startseite,
    # geteilte Beschlüsse, Changelog. Ein Zähler, der erst nach dem Anmelden
    # anspringt, beantwortet die Frage nicht, für die er gebaut ist. Der
    # Endpunkt nimmt vier gedeckelte Felder, bildet den Pfad auf eine
    # Positivliste ab (`kern/seitenaufrufe.py`), speichert nur Summen ohne
    # jede Kennung, antwortet immer 200 und ist gebremst (`page_view_limiter`).
    # Bewusst NICHT `optional_user`: Der Server soll für die Zählung gar kein
    # Konto auflösen — der Anmeldestatus kommt als Ja/Nein vom Client.
    ("post", "/api/page-views"),

    # Crawler-Abrufe, gemeldet vom Next-Proxy (lib/bot-counter.ts). Der
    # Aufrufer ist der Frontend-Server nebenan, kein Konto. Geschützt ist der
    # Endpunkt trotzdem: Er nimmt nur Aufrufe vom eigenen Rechner OHNE
    # `X-Forwarded-For` an (`_from_this_host`), alles über den Reverse-Proxy
    # bekommt 403 — `tests/test_herkunft_crawler.py` hält das fest.
    ("post", "/api/page-views/bots"),

    # Öffentliche Ratsinhalte: Beschluss-, Personen- und Ortsseiten sind ohne
    # Konto lesbar, weil die Arbeit des Rats öffentlich ist. Die Sitzung
    # hängt daran (die Beschluss-Seite zieht Gremium und Datum nach).
    ("get", "/api/council/session/{ksinr}"),
    # Der Punkt einer Sitzung (/session/{ksinr}/item) steht seit 11/2026 NICHT
    # mehr hier: Er ist weiter ohne Konto lesbar, hängt aber an
    # `optional_user` — ein angemeldeter Besuch holt ein fehlendes Dossier
    # nach (Plan Vorlagen aufbereiten § 4.3), und dieser Wächter zählt
    # `optional_user` als Schutz.
    ("get", "/api/council/entity/{slug}"),
    # Curated topic pages live on `/council/thema?slug=<page_slug>` and share
    # the same guest accessibility as entity pages (public council records,
    # gated behind flag `themenseiten`, 404 when off or unmaterialized).
    ("get", "/api/council/themenakte/{key}"),
    # The list of those pages: name, address and title picture.
    ("get", "/api/council/topic-pages"),
    # The start page for guests: titles and results of agenda items that have
    # a public page, and words to search for. Nothing about a reader.
    ("get", "/api/council/landing"),
    # The word search as it opens (page `/analyse`): five words, the first one
    # counted by year, and new words per year, all from public agendas and
    # minutes. The two endpoints that take a word hang on `optional_user`.
    ("get", "/api/council/trends/words"),
    # The pictures of that page: a handful of pages of public Ratsinfo
    # attachments, named by curation (`themenakten.images`) — no client ever
    # names a document, so this is no open PDF renderer.
    ("get", "/api/council/themenakte/{key}/bild/{nr}"),
    # The wording of the minutes for "Stimmen aus dem Rat": passages from the
    # public part of the minutes (the PDF is public in the Ratsinfo), and only
    # for the one debate named by curation (`themenakten.debate`) — no client
    # names a session or an agenda point.
    ("get", "/api/council/themenakte/{key}/debatte"),
    # What the page was written from ("Grundlage dieser Seite"): summaries of
    # the debates and attachments of the dossier, from the register in the
    # repo (`council/themenakten_sichtung/`). Only attachments of templates
    # that stand publicly on the page and debates with public minutes; a
    # resident who asked a question is not named.
    ("get", "/api/council/themenakte/{key}/grundlage"),
    # What every party and group said on the topic, across all debates of
    # the same register: generated one-sentence summaries of public minutes.
    ("get", "/api/council/themenakte/{key}/stimmen"),
    ("get", "/api/council/person/{slug}"),
    ("get", "/api/council/person/{slug}/speeches"),
    # Whether that page is no longer offered — the website asks before it
    # renders, for guests and crawlers too, to answer 410.
    ("get", "/api/council/person/{slug}/gone"),
    # What a person sent in to be shown on their public page.
    ("get", "/api/council/person/{slug}/statement"),
    # Their e-mail and phone, if they want to be reached: only on a click,
    # ten per hour and connection.
    ("post", "/api/council/person/{slug}/contact"),
    ("get", "/api/council/people-directory"),
    # Der gewählte Rat: das bekannt gemachte Wahlergebnis mit Angaben aus der
    # amtlichen Bekanntmachung der Wahlvorschläge — die Personen-Seite braucht
    # es ohne Konto, genau wie ihr Profil.
    ("get", "/api/council/elected"),
    ("get", "/api/council/elected/{slug}"),
    ("get", "/api/council/place/{place_id}"),
    # „Anderswo beschlossen" steht auf derselben Seite wie der Beschluss
    # selbst und zeigt ausschließlich Vorlagen aus den öffentlichen
    # Ratsinformationssystemen anderer Städte — nichts Persönliches, nichts
    # Kontobezogenes. Hinter dem Schalter `andere-staedte`.
    ("get", "/api/council/decision/{decision_id}/elsewhere"),
    # „Ideen aus anderen Städten": dieselbe Begründung eine Ebene weiter.
    # Was hier steht, sind Ratsdokumente anderer Kommunen und ein Urteil
    # darüber, ob Oldenburg dasselbe schon hat — nichts Persönliches,
    # nichts Kontobezogenes. Hinter dem Schalter `ideen-anderswo`.
    ("get", "/api/council/cities/ideas/fields"),
    # Die Bewegungen (Plan PR 50): dieselben Dokumente, je Idee gebündelt,
    # samt EINEM Urteil je Idee. Ohne Rückmeldung je Konto — deshalb kein
    # `optional_user`, sondern hier.
    ("get", "/api/council/cities/movements"),
    ("get", "/api/council/cities/movements/detail"),
    # Die Liste und die Suche standen bis 09/2026 auch hier. Sie sind WEITER
    # ohne Konto erreichbar — sie hängen aber jetzt an `optional_user`, weil
    # sie die eigene Rückmeldung mitliefern („stimmt / stimmt nicht"), und
    # dieser Wächter zählt `optional_user` als Schutz. Wer sie hier wieder
    # einträgt, bekommt keinen offenen Endpunkt, sondern einen roten Test.
    # „Mein Viertel" (/api/districts/projects, /lookup) stand hier bis 09/2026.
    # Seit dem Umzug auf die vereinte Stadtkarte liegt alles davon hinter der
    # Anmeldung (STADTKARTE-PLAN.md, Schritt 5).
    ("get", "/api/council/heute"),
    ("get", "/api/council/public-stats"),
    ("get", "/api/council/qa-beispiele"),
    # Wahlabend: Open Data der Stadt, nachgerechnet — nichts Persönliches
    # daran. Hinter dem Feature-Schalter `wahlabend` (404, solange er aus ist).
    ("get", "/api/wahlabend"),
    # Dieselben Zahlen, nur als Kandidaten-Rangliste sortiert und gefiltert —
    # Namen, Beruf und Jahrgang stehen so auf dem amtlichen Stimmzettel.
    ("get", "/api/wahlabend/kandidaten"),
    # Und dieselben Zahlen je Wahlbezirk — Open Data der Stadt, nichts
    # Persönliches: Ein Wahlbezirk hat mindestens einige hundert Wählende.
    ("get", "/api/wahlabend/wahlbezirke"),
    ("get", "/api/wahlabend/wahlbezirke/rangliste"),
    # Dieselben Zahlen für die Stadtkarte: wer je Urnenbezirk vorn lag und in
    # welchen Ortsbereichen der Bezirk liegt (docs/plan-viertel-wahlkarte.md).
    ("get", "/api/wahlabend/karte"),
    # Und dieselbe Tabelle von der anderen Seite: eine Kandidatur in allen
    # ihren Wahlbezirken. Namen und Zahlen stehen so in der amtlichen
    # Ergebnisdarstellung.
    ("get", "/api/wahlabend/kandidat"),
    # Dasselbe als Bild zum Teilen. Es zeigt exakt das, was die öffentliche
    # Seite zeigt, und wird gerade von denen abgeholt, die kein Konto haben:
    # WhatsApp und die sozialen Netze, wenn sie einen Link auspacken.
    ("get", "/api/wahlabend/bild.png"),
    ("get", "/api/wahlabend/karte.png"),
    # Die OB-Wahl gehört zum selben Feature-Schalter — Teil des Wahlabends.
    ("get", "/api/wahlabend/ob"),
    ("get", "/api/wahlabend/stichwahl"),
    # Die 133 Wahlbezirke der Stichwahl — dieselbe Ergebnisdarstellung der
    # Stadt, eine Ebene tiefer; ein Bezirk hat einige hundert Wählende.
    ("get", "/api/wahlabend/stichwahl/bezirke"),
    # Und ihr Stand als Bild zum Teilen — dieselben Zahlen wie die Seite,
    # abgeholt von Messengern ohne Konto.
    ("get", "/api/wahlabend/stichwahl/bild.png"),
    # Der Rückblick auf die Stichwahl: nur Arithmetik auf den eingefrorenen,
    # öffentlichen Ergebnissen beider Wahlgänge — nichts Persönliches, kein
    # Sprachmodell, gerechnet einmal je Prozess (lru_cache).
    ("get", "/api/wahlabend/stichwahl/analyse"),
    ("get", "/api/wahlabend/stichwahl/analyse/bezirke"),
    # Die Potenzial-Rechnung der Stichwahl: kein Konto, aber ein Token aus
    # der .env (WAHLKAMPF_TOKEN) — ohne ihn 404, ein falscher ebenso. Die
    # Daten sind öffentliche Wahlergebnisse; der Token schützt vor Zufall,
    # nicht vor Angriff (docs/plan-stichwahl-potenzial.md §3).
    ("get", "/api/wahlabend/stichwahl/potenzial"),
    # /api/wahlen stand hier bis 09/2026. Es ist WEITER ohne Konto erreichbar —
    # es hängt aber jetzt an `optional_user`, weil es je Wahl den Weg zum
    # Tippspiel mitliefert und eine Konto-Runde für Anonyme gar nicht erst
    # verlinkt werden darf. Dieser Wächter zählt `optional_user` als Schutz.

    # Tippspiel (docs/plan-tippspiel-ratswahl.md): die Runden zur Ratswahl
    # gehen ohne Konto — die Identität ist der Cookie-Token. Hinter dem
    # Schalter `tippspiel` (404, solange er aus ist). Admin-Routen
    # (`/api/tipp/admin/…`) brauchen `require_admin` und stehen NICHT hier.
    #
    # `setup`, `POST /api/tipp` und `/api/tipp/me` sind seit 09/2026 an
    # `optional_user` gehängt: Eine Runde mit `visibility = 'konto'` verlangt
    # eine Anmeldung, und dieser Riegel gehört in den Router, nicht in einen
    # versteckten Link. Sie stehen deshalb nicht mehr in dieser Liste — für
    # die öffentlichen Runden ändert sich nichts. `stand` folgte 10/2026: Die
    # Tabelle einer Konto-Runde nennt Anzeigenamen samt Partei.
    ("post", "/api/tipp/abmelden"),  # geteiltes Gerät: nur der eigene Cookie geht, kein Datenzugriff
    ("get", "/api/tipp/qr.png"),

    # Geteilte Antworten: Der Token IST der Zugang — wer den Link hat, darf
    # lesen und melden. Ein Konto zu verlangen machte das Teilen sinnlos.
    ("get", "/api/council/qa-share/{token}"),
    ("post", "/api/council/qa-share/{token}/report"),

    # Vorschaubilder und Planzeichnungen holen sich Messenger und soziale
    # Netze beim Auspacken eines Links; sie haben kein Konto.
    ("get", "/api/council/preview/{kind}/{key:path}"),
    ("get", "/api/council/plan-bild/{document_id}"),

    # Die Sitemap für Suchmaschinen (council/store_sitemap.py): nur Adressen
    # von Seiten, die ohnehin jede*r ohne Konto lesen kann — Crawler haben keins.
    ("get", "/api/council/sitemap"),
    ("get", "/api/council/sitemap/topics"),
    ("get", "/api/council/sitemap/{year}"),
    ("get", "/api/council/sitemap/people"),
    # The IndexNow key file: search engines fetch it without an account, and
    # it only answers under the name that is the key itself.
    ("get", "/api/council/indexnow-key/{file}"),
    # The council archive and the public search (page /council/archiv and
    # /suche): ways into the public council pages for guests, search engines
    # and agents. Nothing personal; the search is rate-limited per address.
    ("get", "/api/council/archive"),
    ("get", "/api/council/archive/sessions"),
    # One committee: members with a council mandate, decisions, next session.
    ("get", "/api/council/committee"),
    ("get", "/api/council/public-search"),
    # The directory of people in a public function (page /council/person
    # without a slug): council members and the administration with an
    # office, no advisory committee members.
    ("get", "/api/council/member-directory"),
    # The feed of new decisions (`/feed.xml`): what the sitemap lists anyway,
    # newest first.
    ("get", "/api/council/feed"),

    # Der Kalender-Feed: Apple Kalender, Google und Outlook rufen ihn ohne
    # Konto ab, ein Kalender-Abo kennt keine Anmeldung. Autorisiert ist er
    # über das Token in der Adresse (eigenes Geheimnis je Konto, erneuerbar);
    # unbekanntes Token und gesperrtes Konto antworten gleich mit 404.
    ("get", "/api/calendar/{token}.ics"),

    # Instagram webhook: Meta has no account here. The POST is checked against
    # the app secret (X-Hub-Signature-256), the GET against our verify token;
    # without both settings the address answers 404. A report only changes a
    # counter, nothing of it is stored (routers/social.py).
    ("get", "/api/social/instagram/webhook"),
    ("post", "/api/social/instagram/webhook"),

    # Der MCP-Server: Ein Agent hat keine Sitzung, er schickt seinen
    # persönlichen Schlüssel (`Authorization: Bearer rlmcp_…`). Der Handler
    # prüft ihn selbst — Hash, aktives Konto, Recht `mcp` — und nimmt das
    # Sitzungs-Cookie ausdrücklich NICHT an (tests/test_mcp.py hält beides).
    ("post", "/api/mcp"),

    # OAuth für den MCP-Server (routers/mcp_oauth.py) — für ChatGPT, das
    # keinen festen Schlüssel schicken kann. Die Metadaten MÜSSEN ohne
    # Anmeldung lesbar sein, sonst findet kein Client den Weg (RFC 9728/8414).
    # Registrieren, Token und Widerruf ruft der Agent selbst, ohne Sitzung;
    # alle drei sind gebremst, und keiner öffnet etwas ohne eine Freigabe
    # durch ein Konto mit dem Recht `mcp` (POST /api/oauth/authorize, das ist
    # NICHT offen). Die Prüfung der Anfrage für die Freigabe-Seite muss auch
    # ohne Anmeldung antworten: Die Seite erklärt dann, warum es erst zur
    # Anmeldung geht.
    ("get", "/.well-known/oauth-protected-resource"),
    ("get", "/.well-known/oauth-protected-resource/api/mcp"),
    ("get", "/.well-known/oauth-authorization-server"),
    ("post", "/api/oauth/register"),
    ("post", "/api/oauth/token"),
    ("post", "/api/oauth/revoke"),
    ("get", "/api/oauth/authorize"),

    # Wahlprogramm-Quellen: Belege einer öffentlichen Vergleichsseite.
    ("get", "/api/kommunalwahl/source/{slug}"),

    # Der Haushalt (seit 12/2026, Tims Entscheidung 04.12.2026): öffentlich
    # wie Beschlüsse und Sitzungen. Haushaltsplan, Abschlüsse, Berichte und
    # Vergleiche sind Veröffentlichungen der Stadt; jede Route liest nur
    # Zahlen, die für alle gleich sind — nichts Kontobezogenes, kein
    # Sprachmodell. Bis dahin hingen sie am Recht `budget`.
    ("get", "/api/council/budget"),
    ("get", "/api/council/budget/amendment-lists"),
    ("get", "/api/council/budget/assets"),
    ("get", "/api/council/budget/audit-reports"),
    ("get", "/api/council/budget/balance-sheet"),
    ("get", "/api/council/budget/comparison"),
    ("get", "/api/council/budget/data-status"),
    ("get", "/api/council/budget/debate"),
    ("get", "/api/council/budget/debt"),
    ("get", "/api/council/budget/debt-comparison"),
    ("get", "/api/council/budget/documents"),
    ("get", "/api/council/budget/draft"),
    ("get", "/api/council/budget/execution"),
    ("get", "/api/council/budget/federal-comparison"),
    ("get", "/api/council/budget/grants"),
    ("get", "/api/council/budget/grants-received"),
    ("get", "/api/council/budget/group"),
    ("get", "/api/council/budget/investment-programme"),
    ("get", "/api/council/budget/investments"),
    ("get", "/api/council/budget/journey"),
    ("get", "/api/council/budget/liquidity"),
    ("get", "/api/council/budget/loans"),
    ("get", "/api/council/budget/measures"),
    ("get", "/api/council/budget/notes"),
    ("get", "/api/council/budget/plan/{key}"),
    ("get", "/api/council/budget/preface-figures"),
    ("get", "/api/council/budget/products"),
    ("get", "/api/council/budget/shareholdings"),
    ("get", "/api/council/budget/source-stats"),
    ("get", "/api/council/budget/staff-plan"),

    # Kontaktformular — der einzige Schreibpfad ohne Konto. Er ist deshalb
    # eigens ratenbegrenzt.
    ("post", "/api/feedback/contact"),
}


def _namen(dependant) -> set[str]:
    """Alle Abhängigkeitsfunktionen eines Endpunkts, rekursiv."""
    gefunden: set[str] = set()
    for d in dependant.dependencies:
        if d.call is not None:
            gefunden.add(getattr(d.call, "__name__", str(d.call)))
        gefunden |= _namen(d)
    return gefunden


def _endpunkte():
    """``[(methode, pfad, {abhängigkeiten}), …]`` über alle eingebundenen Router.

    FastAPI hängt eingebundene Router seit 0.137 hinter ``_IncludedRouter``;
    deren ``effective_route_contexts()`` kennt auch die Abhängigkeiten, die am
    Router selbst hängen (so schützt sich der Bot-Router). Der ältere Weg über
    ``.routes`` bleibt als Rückfall stehen.
    """
    from fastapi.routing import APIRoute

    from app.main import app

    def laufen(routen):
        for r in routen:
            if isinstance(r, APIRoute):
                yield r.path, r.methods, r.dependant, []
            elif hasattr(r, "effective_route_contexts"):
                for ctx in r.effective_route_contexts():
                    yield ctx.path, ctx.methods, ctx.dependant, list(ctx.dependencies)
            elif hasattr(r, "routes"):
                yield from laufen(r.routes)

    aus = []
    for pfad, methoden, dependant, extra in laufen(app.routes):
        if dependant is None or not methoden:
            # Eine WebSocket-Route hat weder HTTP-Methoden noch ihre Prüfung
            # als Abhängigkeit — sie steht in WEBSOCKETS und hat ihren eigenen
            # Wächter (`test_jede_websocket_route_ist_bekannt`).
            continue
        namen = _namen(dependant)
        for d in extra:
            call = getattr(d, "dependency", None) or getattr(d, "call", None)
            if call is not None:
                namen.add(getattr(call, "__name__", str(call)))
        for m in sorted(set(methoden) - {"HEAD", "OPTIONS"}):
            aus.append((m.lower(), pfad, namen))
    return aus


@pytest.fixture(scope="module")
def endpunkte():
    return _endpunkte()


def test_der_waechter_sieht_wirklich_jeden_endpunkt(endpunkte):
    """Zähler-Abgleich gegen das OpenAPI-Schema.

    Ohne ihn wäre der Preis einer FastAPI-Umstellung ein Test, der nichts
    mehr prüft und trotzdem grün ist — die schlechteste aller Lagen.
    """
    from app.main import app

    im_schema = sum(
        1
        for ops in app.openapi()["paths"].values()
        for m in ops
        if m in ("get", "post", "put", "patch", "delete")
    )
    assert len(endpunkte) == im_schema, (
        f"Der Läufer hat {len(endpunkte)} Endpunkte gefunden, das Schema kennt "
        f"{im_schema}. Wahrscheinlich legt FastAPI seine Routen inzwischen "
        f"anders ab — `_endpunkte()` in dieser Datei nachziehen. Solange das "
        f"nicht stimmt, prüft der Schutz-Wächter unten zu wenig."
    )


def test_kein_endpunkt_ist_versehentlich_offen(endpunkte):
    offen = sorted(
        f"{m.upper()} {p}"
        for m, p, namen in endpunkte
        if not (namen & SCHUTZ) and (m, p) not in OEFFENTLICH
    )
    assert not offen, (
        "Diese Endpunkte verlangen keine Anmeldung:\n  "
        + "\n  ".join(offen)
        + "\n\nEntweder `user=Depends(require_active)` (bzw. `require_admin`, "
          "`optional_user`) ergänzen — oder, wenn der Endpunkt wirklich "
          "öffentlich sein soll, mit Begründung in OEFFENTLICH eintragen."
    )


def test_die_liste_der_offenen_endpunkte_ist_aktuell(endpunkte):
    """Eine Ausnahmeliste, die nur wächst, ist keine Liste, sondern ein Rest."""
    vorhanden = {(m, p) for m, p, _ in endpunkte}
    geschuetzt = {(m, p) for m, p, namen in endpunkte if namen & SCHUTZ}

    verschwunden = sorted(f"{m.upper()} {p}" for m, p in OEFFENTLICH - vorhanden)
    assert not verschwunden, (
        "Diese Einträge in OEFFENTLICH gibt es als Endpunkt nicht (mehr):\n  "
        + "\n  ".join(verschwunden)
    )
    inzwischen = sorted(f"{m.upper()} {p}" for m, p in OEFFENTLICH & geschuetzt)
    assert not inzwischen, (
        "Diese Endpunkte stehen in OEFFENTLICH, verlangen aber inzwischen eine "
        "Anmeldung — bitte aus der Liste streichen:\n  " + "\n  ".join(inzwischen)
    )


#: WebSocket-Routen und wie sie sich anmelden. Sie fallen durch die Prüfung
#: oben (keine HTTP-Methode, keine Abhängigkeit) — deshalb steht jede hier,
#: und eine neue ist eine bewusste Entscheidung, keine Lücke.
WEBSOCKETS = {
    # Einmal-Kennung aus POST /{note_id}/ticket (require_active + Mitgliedschaft),
    # nicht das Cookie: Das öffnete jeder fremden Seite die Tür (CSWSH).
    "/api/shared-notes/{note_id}/live": "ticket",
}


def test_jede_websocket_route_ist_bekannt():
    from fastapi.routing import APIWebSocketRoute

    from app.main import app

    def laufen(routen):
        for r in routen:
            if isinstance(r, APIWebSocketRoute):
                yield r.path
            elif hasattr(r, "effective_route_contexts"):
                for ctx in r.effective_route_contexts():
                    if isinstance(ctx.original_route, APIWebSocketRoute):
                        yield ctx.original_route.path
            elif hasattr(r, "routes"):
                yield from laufen(r.routes)

    gefunden = set(laufen(app.routes))
    assert gefunden == set(WEBSOCKETS), (
        f"WebSocket-Routen ohne Eintrag: {sorted(gefunden - set(WEBSOCKETS))}; "
        f"Einträge ohne Route: {sorted(set(WEBSOCKETS) - gefunden)}. Jede WebSocket-Route "
        "steht mit ihrer Anmeldung in WEBSOCKETS (tests/test_endpunkt_schutz.py)."
    )
