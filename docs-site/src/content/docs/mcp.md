---
title: "Feature: MCP-Server"
description: Zugriff auf Ratsdaten über MCP, verfügbare Werkzeuge und Einrichtung für Claude, ChatGPT und Cursor.
---

Über das [Model Context Protocol](https://modelcontextprotocol.io) lässt sich
ein eigener Agent an die Ratsdaten anschließen, zum Beispiel Claude Desktop,
Claude Code, ChatGPT oder Cursor. Der Agent ruft dann selbst die Werkzeuge
von Ratslotse auf: Er sucht Beschlüsse, liest Vorlagen und Tagesordnungen und
verfolgt eine Vorlage durch die Gremien.

## Zugang

Der Zugriff erfordert das Recht `mcp`. Admins vergeben es über die Rolle
**„MCP-Zugang“** im Admin-Panel unter *Web-Nutzer\*innen*. Die Rolle
ergänzt die vorhandenen Rollen des Kontos. Admins haben dieses Recht
bereits.

Wer die Rolle hat, findet in den Einstellungen die Karte **„Eigener Agent
(MCP)“** und stellt sich dort Schlüssel aus: bis zu fünf je Konto, einen je
Agent, damit man jeden einzeln zurückziehen kann. Der Schlüssel beginnt mit
`rlmcp_` und erscheint **genau einmal**. Gespeichert wird nur sein SHA-256;
die Liste zeigt die ersten Zeichen, das Datum der letzten Nutzung und die
Zahl der Aufrufe.

Entzieht ein Admin dem Konto die Rolle, bleibt der Schlüssel gespeichert.
Der Server antwortet dann mit 403. Nach erneuter Vergabe der Rolle
funktioniert der Schlüssel wieder. Beim Löschen des Kontos entfernt
Ratslotse auch die zugehörigen Schlüssel (`USER_OWNED_TABLES`).

Solange der Schalter `mcp-server` aus ist, antworten der Server und die
Schlüssel-Endpunkte mit 404.

## Anschließen

Adresse: `https://ratslotse.de/api/mcp` (auf dev entsprechend
`dev.ratslotse.de`). Transport ist *Streamable HTTP*, die Anmeldung läuft
über die Kopfzeile `Authorization: Bearer rlmcp_…`.

```bash
claude mcp add --transport http ratslotse https://ratslotse.de/api/mcp \
  --header "Authorization: Bearer rlmcp_…"
```

Andere Clients fragen nach denselben zwei Angaben, also Adresse und
Kopfzeile. Clients, die keine feste Kopfzeile können, melden sich per OAuth
an (s. u.). Das Sitzungs-Cookie öffnet den Server **nicht**: Sonst könnte jede
fremde Seite im Namen einer angemeldeten Person Anfragen stellen.

## Claude per OAuth verbinden

Ohne Schlüssel, nur mit der Adresse: Claude meldet sich selbst als Client an
und öffnet die Freigabe-Seite. Nötig sind das Recht `mcp` und auf Claude-Seite
ein Plan, der eigene Connectoren erlaubt (Pro, Max, Team, Enterprise).

**Im Browser, in der Desktop-App und auf dem iPad/iPhone:**

1. Auf claude.ai *Settings → Connectors* öffnen, dort *Add custom connector*.
2. Name `Ratslotse`, URL `https://ratslotse.de/api/mcp`. Die erweiterten
   Einstellungen (Client-ID, Secret) bleiben leer.
3. *Add*, dann *Connect*. Es öffnet sich ratslotse.de: anmelden und auf der
   Freigabe-Seite freigeben. Als Rücksprungziel muss dort `claude.ai` stehen.
4. Im Chat schaltet man Ratslotse über das Werkzeug-Menü ein und aus.

Ein im Web eingerichteter Connector steht auch in der Desktop-App und auf dem
Telefon bereit. In Team- und Enterprise-Organisationen fügt ihn zuerst ein
Owner für die Organisation hinzu.

**In Claude Code:**

```bash
claude mcp add --transport http ratslotse https://ratslotse.de/api/mcp
```

Danach in Claude Code `/mcp`, `ratslotse` wählen, *Authenticate* und im
Browser freigeben. Claude Code springt über `http://localhost` zurück; die
Freigabe-Seite zeigt dazu eine Warnung, das ist hier erwartet.

**Trennen** lässt sich jeder verbundene Agent einzeln in den Einstellungen
unter *Eigener Agent (MCP)*; er verliert den Zugang sofort.

## Anmelden per OAuth (ChatGPT, Claude im Browser)

ChatGPT schickt einem eigenen MCP-Server keinen festen Schlüssel. Es
kennt nur OAuth 2.1 mit PKCE: Laut OpenAI kann ChatGPT „can not present
custom API keys“. Ratslotse ist deshalb selbst Autorisierungsserver
(`web/backend/app/routers/mcp_oauth.py`). In ChatGPT trägt man im
Entwicklermodus nur die Adresse ein, unter chatgpt.com/plugins und auf dem
iPad in Safari. Danach geht es so weiter:

1. Der Agent ruft `/api/mcp` ohne Token. Die 401-Antwort nennt in
   `WWW-Authenticate` die Schutz-Metadaten
   `/.well-known/oauth-protected-resource` (RFC 9728). Von dort kommt er zu
   `/.well-known/oauth-authorization-server` (RFC 8414). Beide liegen im
   Backend; Next leitet sie durch, weil der Proxy nur `/api` weiterreicht.
2. Er meldet sich als Client an, auf einem von zwei Wegen. Entweder per
   *Dynamic Client Registration* (`POST /api/oauth/register`), oder er nennt
   als `client_id` eine https-Adresse, unter der sein Steckbrief liegt
   (*Client ID Metadata Document*; ChatGPT bevorzugt das).
3. Der Browser öffnet `/oauth/freigeben`. Wer nicht angemeldet ist, meldet
   sich erst an und landet danach wieder dort. Die Seite zeigt, was der
   Agent darf und was nicht, und vor allem, **wohin es danach zurückgeht**.
   Den Namen gibt sich ein Agent selbst, die Adresse nicht. Freigeben kann
   nur ein Konto mit dem Recht `mcp`.
4. Der Agent tauscht den Code gegen ein Zugangs-Token (`rloat_…`, gültig eine
   Stunde) und ein Erneuerungs-Token (`rlort_…`). Das Erneuerungs-Token
   verfällt nach 30 Tagen ohne Nutzung und wird bei jedem Gebrauch ersetzt.

Die Grenzen:

- **Rücksprungadressen exakt**, so wie registriert. Erlaubt sind https,
  `http://localhost` bzw. `127.0.0.1` und das eigene Schema einer App
  (`cursor://…`). Die letzten beiden zeigt die Seite mit einer Warnung, weil
  dort ein beliebiges Programm auf dem Gerät mithören kann. Stimmt die
  Adresse nicht, leitet die Seite **nicht** weiter, sondern zeigt nur den
  Fehler.
- **PKCE mit S256 ist Pflicht.** Andere Verfahren nimmt der Server nicht an.
- **Audience:** Ein Token gilt nur für `/api/mcp` dieser Instanz. Ein
  `resource`-Parameter für etwas anderes wird abgewiesen.
- **Einmal heißt einmal.** Wird ein Code zum zweiten Mal eingelöst oder ein
  abgelöstes Erneuerungs-Token wieder benutzt, fällt die ganze Freigabe.
- **Bremsen:** Registrierung 10 je Stunde und Adresse, insgesamt 200 je
  Stunde. Token-Endpunkt 60 je Minute, und nach 20 Fehlversuchen in zehn
  Minuten ist für diese Adresse Pause. Freigaben 30 je Stunde und Konto.
  CIMD-Steckbrief-Abrufe 10 je zehn Minuten und Adresse sowie höchstens vier
  gleichzeitig über alle Anfragen.
- **Steckbrief-Abruf ohne Umweg ins eigene Netz:** nur https, nur öffentliche
  Adressen, keine Weiterleitung, feste Gesamtfrist von drei Sekunden, zehn
  Kilobyte roh wie entpackt (inklusive gzip/deflate), einen Tag
  zwischengespeichert.
- **Trennen:** Die Einstellungen listen die verbundenen Agenten (höchstens
  zehn); jeder lässt sich einzeln trennen. „Überall abmelden“ und ein neues
  Passwort beenden alle Freigaben, ebenso ein entzogenes Recht. Wird das
  Konto gelöscht, gehen sie mit (`USER_OWNED_TABLES`).

Gespeichert werden nur die SHA-256 von Code und Tokens. Die Tokens sind
opak, keine JWT, damit ein Widerruf sofort wirkt. Ungenutzte DCR- und
CIMD-Clients ohne Freigabe räumt der Server nach einem Tag wieder ab; im
CIMD-Zwischenspeicher hält er höchstens 500 ungenutzte Einträge vor.

## Auswertung

Jeder Werkzeugaufruf landet als Zeile in `mcp_calls` (`ratslotse.sqlite`). Das
Admin-Panel zeigt die Auswertung unter *Nutzung → Agenten (MCP)*: Aufrufe je
Tag, Werkzeuge mit Fehlern und leeren Antworten, den Einstieg einer Sitzung,
die Schritte darin („search_decisions → get_decision“), welche Argumente
gesetzt werden, wonach gesucht wird, was ohne Treffer bleibt, und welche
Konten mit welchen Agenten fragen. Eine Sitzung ist eine Folge von Aufrufen
derselben Verbindung ohne Pause über 30 Minuten.

Gespeichert werden **mit Konto** (Tims Entscheidung 18.10.2026) Zeitpunkt,
Werkzeug, der Name des Agenten, Dauer, Ergebnis (`ok`, `tool_error`,
`internal`, `rate_limited`, `invalid_args`), die Trefferzahl, die Namen der
gesetzten Argumente (`args`), der Suchtext (`query`) und seit 12/2026 die
Werte aller gesetzten Argumente (`arg_values`, JSON, höchstens 1.000 Zeichen).
Erst mit den Werten lässt sich eine leere Suche erklären: Gibt es nichts, oder
hat der Agent `date_from` zu eng gesetzt? Jeder Text darin wird wie der
Suchtext auf 200 Zeichen gekürzt und von Kontaktdaten befreit, auch von einer
nackten Telefonnummer, die `kontaktdaten.maskieren` allein nicht erkennt. Bei
abgewiesenen Argumenten (`invalid_args`) werden weder Namen noch Werte oder
Suchtext gespeichert. Nach 90 Tagen sind Suchtext und Werte leer, nach einem
Jahr ist die Zeile weg, und
mit dem Konto geht alles (`USER_OWNED_TABLES`). Die Freigabe-Seite, die
Einstellungskarte und die Datenschutzerklärung sagen das, bevor jemand
verbindet.

Ratslotse schreibt die Statistik außerhalb der Antwort in Batches,
höchstens alle 15 Sekunden bzw. alle 50 Aufrufe. Es wartet dabei nicht auf
eine Schreibsperre. Schlägt das Schreiben fehl, versucht Ratslotse es
mit dem nächsten Batch erneut.

## Werkzeuge

| Werkzeug | Was es liefert |
|---|---|
| `whats_new` | Neuigkeiten seit einem Datum: Sitzungen (samt vorläufiger Video-Ergebnisse ohne Protokoll), neue öffentliche Vorlagen auf Tagesordnungen und ausgewertete Beschlüsse |
| `search_decisions` | Volltextsuche (deutsch, BM25) über Beschlüsse, filterbar nach Gremium, Ergebnis, Themenfeld, Zeitraum; blättert mit `offset` |
| `get_decision` | Ein Beschluss vollständig: Text, Abstimmung, Antragsteller, Kurzfassung, einfache Sprache, Änderungsanträge, Links |
| `get_template` | Eine Vorlage mit Beschlussvorschlag, Finanz- und Klimaauswirkungen, Volltext in Stücken zu 12.000 Zeichen und der Liste ihrer Anlagen |
| `get_attachment` | Der Text einer Anlage; eine noch nicht geladene holt Ratslotse beim ersten Abruf aus dem Ratsinformationssystem |
| `get_protocol_section` | Der Protokollabschnitt zu einem Tagesordnungspunkt: Debatte, Wortbeiträge, Abstimmung |
| `get_template_history` | Die Beratungsfolge einer Vorlage durch alle Gremien |
| `list_committees` | Alle Gremien mit nächster Sitzung |
| `list_sessions` | Sitzungen eines Gremiums, vergangen und geplant |
| `get_agenda` | Die Tagesordnung einer Sitzung samt Ergebnissen, Vorlagennummer und den Anlagen, die nur am Punkt hängen |
| `count_decisions` | Beschlüsse eines Jahres nach Ergebnis, Themenfeld, Gremium |
| `playgrounds` | Spielplatz-Bewertungen der Stadt (Anhang zur Spielleitplanung 2026, Entwurf): Größe, Geräte, Erlebniseigenschaften, Altersgruppe, Inklusion, Punktzahl, Typ — nach Name, Ortsbereich, Typ oder Inklusionspunkten |

Dazu kommen sieben Haushaltswerkzeuge — dieselben
Abfragen wie Lottis Haushaltswerkzeuge (`council/lotti_werkzeuge.py`,
`*_daten`), hier mit einem Beleg je Wert (`source` verweist in `sources`):

| Werkzeug | Was es liefert |
|---|---|
| `budget_search` | Suche in den Haushaltsdaten, derselbe Block wie in der KI-Frage (jede Zahl unter ihrem Jahr, Plan und Ist getrennt) |
| `budget_series` | Eine Kennzahl über Jahre: Schulden, Steuern, Investitionen, Personal, Ergebnis, Einwohner, Stellen, Hebesätze |
| `budget_product` | Geplante Aufwendungen und Erträge einer Aufgabe (Produkt) über Planjahre |
| `enterprise_plans` | Wirtschaftspläne der Betriebe (Erträge, Aufwendungen, geplantes Ergebnis) |
| `fee_calculations` | Gebührenkalkulationen: zu deckende Kosten, Gebührensatz |
| `cash_position` | Kassenstand je Monatsende |
| `budget_document` | Ein ganzer Bestand Zeile für Zeile: Finanzhaushalt (Investitionen), Vorbericht (Eckdaten, Erläuterungen), Schuldenübersicht, Verpflichtungsermächtigungen, Abschlüsse der Gesellschaften, Bilanz-Erläuterungen. Diese sieben standen bis 10/2026 nur auf den Haushaltsseiten. Je Abruf höchstens 100 Zeilen und 20.000 Zeichen |

Die Lotti-Werkzeuge `rechnen` und `seite_lesen` gibt es über MCP nicht.
Agenten können selbst rechnen und rufen Haushaltsdaten direkt über die
Datenwerkzeuge ab.

Alle Werkzeuge antworten mit **JSON**, auch die vier, deren Abfragen Lotti
teilt (`council/lotti_werkzeuge.py`, die `…_daten`-Funktionen): Lotti formt
daraus ihren Fließtext, der MCP-Server gibt die Daten selbst aus. Bis 10/2026
kamen diese vier als Lottis Text — mit TOP-Titeln, die bei 160 Zeichen mitten
im Wort endeten. Titel kommen jetzt ungekürzt.

Der Vorlagen-Volltext (`get_template`) ist von den Spuren des PDF-Textlayers
befreit: keine Seitenköpfe („Ausdruck vom … Seite 1/2“), Zeilen eines Absatzes
als Fließtext, Silbentrennung geheilt, die gesperrt gesetzte Unterschrift
lesbar („D r .  S v e n  U h r h a n“ → „Dr. Sven Uhrhan“). Anders als der
Auszug auf der Beschluss-Seite bleibt dabei **alles** stehen, auch Kopf und
angehängte Anlagen.

## Grenzen

- **Nur lesend.** Nichts Kontogebundenes (Themen, Lesezeichen, Gespräche).
  Den Haushalt gibt es seit 21.10.2026 — bis 12/2026 nur mit dem Recht
  `budget`, seither für jeden Schlüssel, weil der Haushalt öffentlich ist.
  Ein Werkzeug mit eigenem Recht (`Tool.recht`) sähe ein Konto ohne das Recht
  weder in `tools/list` noch in der Anleitung. `tests/test_mcp.py` prüft am
  Quelltext, dass kein Werkzeug eine kontogebundene Tabelle anfasst.
- **Kein Sprachmodell auf unserer Seite.** Das Denken macht der Agent mit
  seinem eigenen Modell; bei uns laufen SQLite und die Volltextsuche. Die
  KI-Frage und die ausführliche Recherche fehlen deshalb mit Absicht, sonst
  bezahlten wir fremde Schleifen.
- **Fremdtext wird entschärft.** Texte aus dem Ratsarchiv laufen durch
  denselben Anweisungsfilter wie bei Lotti (`kern/foreign_text.py`).
- **Bremse je Konto:** 300 Werkzeugaufrufe in der Minute, 10.000 am Tag.
  Gezählt wird `tools/call`, nicht jede HTTP-Anfrage: ChatGPT verbindet sich
  vor jedem Aufruf neu und schickt so rund vier Anfragen je Aufruf. Ist die
  Bremse voll, kommt ein Werkzeugfehler mit Wartezeit statt HTTP 429 — einen
  429 liest ein Agent als Sperre und gibt auf. Darüber liegt nur gegen
  Endlosschleifen eine Grenze für alle Anfragen (1.200 je Minute, 40.000 am
  Tag), die mit 429 antwortet. JSON-RPC-Stapel (Protokoll `2025-03-26`) sind
  auf höchstens 20 Nachrichten begrenzt; jede Nachricht im Stapel zählt gegen
  die Anfragebremse und jeder `tools/call` darin gegen die Werkzeugbremse.
  In der Auswertung stehen gebremste Aufrufe als `rate_limited`.
- **Begrenzte Argumente:** Bei `tools/call` weist der Server übergroße
  Argumente (mehr als 20 Argumente, einzelne Texte über 1.000 Zeichen oder
  mehr als 4.096 Zeichen insgesamt) mit JSON-RPC `-32602` ab. In der
  Auswertung stehen solche Aufrufe als `invalid_args` — nur mit dem
  Werkzeugnamen, ohne Argumentnamen, Werte oder Suchtext.

## Protokoll

Die Hülle in `web/backend/app/routers/mcp.py` ist selbst geschrieben, nicht
aus dem `mcp`-Paket. Für einen zustandslosen Server, der nur Werkzeuge
anbietet, braucht es vier Methoden (`initialize`, `ping`, `tools/list`,
`tools/call`) und die Regel „Benachrichtigung → 202“. Das Paket brächte
dafür ein Dutzend Abhängigkeiten, einen eigenen ASGI-Unterbau und einen
Sitzungsspeicher auf den Server. Antworten kommen immer als
`application/json`. Ein `GET` liefert 405, da der Server keinen Stream
anbietet. Verhandelt werden die Fassungen `2025-11-25`,
`2025-06-18` und `2025-03-26`.

## Protokolle und Anlagen

Was ein Beschluss **bedeutet**, steht in der Vorlage; **warum** er so ausfiel,
steht nur im Protokoll. `get_protocol_section` schneidet den Abschnitt eines
Punkts aus dem öffentlichen Protokoll — mit demselben Schnitt, mit dem die
Haushaltsdebatte ihre Reden findet (`council/haushaltsdebatte.py::top_abschnitt`,
an den Ankern „zu 7.2“). Gemessen über 400 zufällige Beschlüsse mit Protokoll:
**388 finden ihren Abschnitt** (97 %), Median rund 1.000 Zeichen. Gemeinsam
beratene Punkte (Stadion: 6.1 bis 6.3) tragen die ganze Debatte und können
30.000 Zeichen lang werden; sie kommen in Stücken. Nichtöffentliche Punkte
(„N 11“) weist das Werkzeug ab.

**Anlagen auf Zuruf.** Von den Anlagen einer Vorlage sind die meisten schon
gelesen (`text: "available"`); was der Backfill noch nicht geholt hat
(`"on_demand"`), lädt `get_attachment` beim ersten Abruf und legt den Text in
den Bestand — der zweite Abruf und die KI-Frage haben ihn dann ohne Download.
Ob ein PDF als gelesen gilt oder als Scan, entscheidet dieselbe Regel wie im
Backfill (`council/anlagentext.py`); ein Scan wird als `empty` festgehalten
und nicht bei jedem Abruf neu geladen. Gedeckelt ist das **über alle Agenten zusammen** und **je Konto**: mindestens
eine Sekunde zwischen zwei Downloads, höchstens 120 je Stunde insgesamt und
höchstens 30 je Stunde und Konto, damit ein Konto nicht die ganze Stunde für
andere aufbraucht. Gleichzeitig laufen höchstens drei Downloads insgesamt und
einer je Konto; weitere parallele Abrufe brechen sofort mit einem
Wartehinweis ab statt Threads anzustauen. Das Ratsinformationssystem ist die
Quelle des ganzen Bestands, eine Sperre dort träfe den Ingest.

**Anlagen am Tagesordnungspunkt.** Dringlichkeits- und Änderungsanträge,
Konzepte zu Fraktionsanträgen und Einwohnerfragen hängen im
Ratsinformationssystem oft direkt am Punkt, **ohne Vorlage** — gemessen 266
solcher Unterlagen im Bestand. `get_agenda` listet sie je Punkt, aber nur die,
die es nicht schon über `get_template` gibt (das System wiederholt am Punkt
die Vorlage und ihre Anlagen). Beide Arten spricht `get_attachment` über
**dieselbe Kennung** an: die Dokumentnummer aus `getfile.php?id=…`. Ein
nachgeladener Text bleibt beim täglichen Einlesen der Sitzung erhalten,
weil `save_session` ihn anhand der URL übernimmt.

**Was nicht hinausgeht:** Telefonnummern und E-Mail-Adressen werden in
Anlagen- und Protokolltext maskiert, wie beim Suchindex
(`council/kontaktdaten.py::maskieren`). Kontonummern und Anschriften stehen
ohnehin nicht im Bestand, sie fallen schon beim Speichern heraus.

