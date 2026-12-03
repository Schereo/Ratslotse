# Regeln für `tests/`

Die Suite ist in diesem Repo nicht nur Regressionsschutz, sondern das
Werkzeug, mit dem Konventionen durchgesetzt werden. Allgemeines:
[`../AGENTS.md`](../AGENTS.md).

## Tests sind die Ausnahme

Seit 12/2026, nach dem Vorbild von Orca (das Team liefert täglich aus):
**Eine Änderung wird durch Ausführen belegt, nicht durch einen neuen Test.**
Die Suite bleibt klein und hält, was still kaputtgehen und teuer werden kann;
alles andere zeigt der laufende Dienst (Tims Entscheidung 03.12.2026; die
Suite war bis dahin auf 515 Python-Dateien mit über 10.000 Fällen gewachsen).

**So belegst du eine Änderung ohne Test:**

- Backend: `python scripts/dev.py start`, dann den Endpunkt aufrufen — gegen
  echte Daten aus `scripts/lokale_daten.py`, nicht gegen drei erfundene Zeilen.
- Oberfläche: ein Bild der geänderten Stelle (Playwright gegen den lokalen
  Dev-Server); es geht ohnehin an Tim.
- Skripte und Crons: einmal gegen den lokalen Abzug laufen lassen, mit kleiner
  Grenze, und die Ausgabe lesen.

Was du so geprüft hast, steht im PR — ein Satz je Prüfung, mit Ergebnis.

**Einen Test committen nur, wo ein stiller Rückfall teuer ist:**

- Parser und Formate: Ratsinfo-Seiten, Protokolle, PDF-Text, LLM-JSON, der
  Ereignis-Strom, alles, was Dateien liest oder schreibt.
- Daten: Schema **und** Migration, alles, was Zeilen löscht, umzieht oder
  überschreibt.
- Sicherheit und Datenschutz: Rechte, Anmeldung, Token, Escaping, was der
  Fehlersammler speichert.
- Zahlen, auf die sich jemand verlässt: Haushalt, Prozente, Stimmen, Fristen
  und Zeitfenster.
- Riegel vor Nutzer*innen und Kosten: `notify.einreihen` samt Nachtruhe und
  Tagesgrenze, Kostengrenzen der Modellaufrufe.
- Verträge zwischen den Teilen: API-Antworten, iOS-Modelle.
- **Wächter** für Projektregeln (nächster Abschnitt) — sie sind die Form, in
  der dieses Repo seine Regeln durchsetzt, und bleiben ausdrücklich erwünscht.

Ein solcher Test ruft den echten Code mit so wenig Mocks wie möglich, schreibt
seine Erwartung als Wert hin (nicht vom Produktionscode berechnet), wird
**rot, wenn man den Fix zurückdreht**, und ist so groß wie die Änderung: Ein
Einzeiler-Fix bekommt etwa einen Fall. Lieber eine Invariante als zehn
Beispiele. Wichtige Wege durch die Oberfläche gehören in die Browsertests
([`../web/frontend/AGENTS.md`](../web/frontend/AGENTS.md)), nicht in
Unit-Tests.

**Keine Tests, die …**

- UI-Verhalten („Knopf tut X"), Texte, Übersetzungen, CSS-Klassen oder Layout
  aus gerendertem Markup prüfen;
- Konstanten, Vorgabewerte, Versionen, Listen oder Anzahlen abschreiben
  (`len(REGISTRY) == 50`) — ausgenommen Wächter, die eine Liste gegen die
  Wirklichkeit halten;
- nur Mock-Aufrufe, vom Mock gelieferte Werte oder die eigene Fixture prüfen;
- Produktionslogik nachbauen oder als Orakel benutzen
  (`assert aus == baue_x(ein)`);
- nichts Bestimmtes zusichern (`is not None`, `!= ""`, ein nacktes
  `pytest.raises(Exception)`);
- das Verhalten von Fremdbibliotheken prüfen (FastAPI, SQLite, React, zod);
- auf echte Zeit oder echtes Netz warten oder Laufzeiten messen;
- in privaten Zustand greifen — und kein Produktionscode, der nur für Tests
  da ist (Exporte, Schalter, Hintertüren).

**Wer einen schwachen Test anfasst, löscht ihn**, statt ihn nachzuziehen. Rot
wird so ein Test meist genau dann, wenn er einen Text oder eine Konstante
abgeschrieben hat — dann ist das Löschen die Reparatur.

## Wächter statt Bitten im Review

Wenn eine Regel wichtig genug ist, dass ihr Bruch etwas kaputt macht, gehört
sie als Test hierher und nicht in eine Prosa-Zeile, die niemand liest. Das
Muster steht in `test_api_vertrag.py`: eine ausdrückliche Ausnahmeliste, ein
Test, der die Liste gegen die Wirklichkeit hält, und ein zweiter, der meldet,
wenn ein Eintrag überflüssig geworden ist.

**Eine Ausnahmeliste, die nur wächst, ist kaputt.** Deshalb prüft jeder
Wächter beide Richtungen: Fehlt etwas, und steht etwas drin, das es nicht mehr
braucht.

Die Fehlermeldung nennt den Befehl, der das Problem behebt. Ein Wächter, der
nur „assert False" sagt, kostet die nächste Person eine halbe Stunde.

## Die Suite fasst nichts Echtes an

`conftest.py` erzwingt leere Schlüssel für Mail und LLM und schaltet das Lesen
der `.env` global ab. Der Grund ist gemessen: Ein Test, der einen Schlüssel per
`monkeypatch` entfernte, machte Platz, und der nächste Modul-Import füllte ihn
aus der Entwickler-`.env` mit einem echten Wert nach — die Suite verschickte
lokal echte Mail.

Wer einen Test schreibt, der eine Modellantwort braucht, mockt sie. Ein Test,
der nur mit Netz grün ist, ist kein Test.

## Datenbank-Tests laufen gegen eine frische DB — das ist die Lücke

Lokal und in der CI entsteht jede Datenbank aus dem Schema. Auf dev und Prod
entsteht sie aus der Migration. **Ein Test, der nur die frische DB anfasst,
sieht Migrationsfehler nie.** Genau daran hing die Mehrzahl der Fixes im
Sommer 2026.

Wer eine Migration schreibt, prüft sie deshalb gegen einen **gewachsenen**
Stand: eine Datenbank im alten Schema anlegen, migrieren, und Spalte für
Spalte mit einer frisch angelegten vergleichen. Und zweimal migrieren — eine
Migration, die beim zweiten Lauf stolpert, bricht den nächsten Deploy.

`test_migration_bestand.py` tut das automatisch, gegen die eingecheckten
Schema-Auszüge von dev **und** Prod — und seit 09/2026 auch mit **zwei Zeilen
je Tabelle**. Der Unterschied ist gemessen: Auf dem leeren Auszug fasst kein
einziger Migrationsschritt eine Zeile an, mit Inhalt sind es drei. Alles
Inhaltsabhängige — eine Werte-Migration auf einem schon vergebenen Zielwert,
ein `NOT NULL` ohne Vorgabewert, ein Umzug, der auf zwei gefüllte Tabellen
trifft — war vorher unerreichbar. Zwei Zeilen und nicht eine, weil ein
doppelter Zielwert sonst gar nicht entstehen kann.

## Echte Daten, wo sie fehlen

Die Suite läuft absichtlich gegen leere Datenbanken — das hält sie schnell und
unabhängig. Für alles, was erst an Menge auffällt (Paginierung, lange Titel,
Sonderfälle im Bestand), gibt es den Abzug: `python scripts/lokale_daten.py
hol && setz` holt die Ratsdaten von dev, `python scripts/saat_konten.py` legt
erfundene Konten dazu. Beides steht in
[`docs/rules/local-development.md`](../docs/rules/local-development.md).

Ein Test, der eine echte Datenbank braucht, hängt an einer **eigenen**
Umgebungsvariable (`RATSLOTSE_MESS_DB`), nicht an `COUNCIL_DB` — die zeigt im
Testlauf immer auf eine leere Wegwerf-Datei, eine Bedingung darauf übersprang
nie und riss den Lauf um. `test_testpfade.py` hält das fest.

## Die Suite läuft parallel — kein Modul redet über den Prozess

Der Lauf fährt `pytest -n auto` (in der CI und in `scripts/pruefe.py`); jeder
xdist-Arbeiter ist ein eigener Prozess und importiert eine **andere** Teilmenge
der Module in anderer Reihenfolge. Alles, was zwei Testmodule über eine
Prozessvariable verabreden, wird damit zum Zufall.

Bis 09/2026 taten sie genau das: Jedes Backend-Testmodul setzte beim Import
`os.environ.setdefault("COUNCIL_DB", …)` auf ein eigenes tempfile-Verzeichnis.
`setdefault` heißt „nimm, was schon da ist" — seriell entschied die feste
Import-Reihenfolge, parallel entschied der Zufall, und ein Modul schrieb seine
Zeilen in eine andere Datei, als die App las.

Deshalb setzt **`conftest.py`** diese Werte, einmal je Prozess:
`RATSLOTSE_DB`, `COUNCIL_DB`, `RATSLOTSE_SQLITE` (LLM-Kosten), `CITIES_DB`
samt Ablagen, `WAHLABEND_HISTORY_FILE`, `WEB_JWT_SECRET`, `WEB_ADMIN_EMAIL`,
`COOKIE_SECURE`, `DISABLE_RATE_LIMIT`. Ein Testmodul setzt sie nicht mehr —
`test_testpfade.py` meldet jede neue Zuweisung.

**Kein Test öffnet eine Datenbank unter `data/`.** `conftest.py` ersetzt
`sqlite3.connect` durch einen Wächter, der jeden Zugriff auf den
`data/`-Ordner des Checkouts mit einem `RuntimeError` abweist — ausgenommen
reines Lesen (`file:…?mode=ro`) für die Messtests am echten Bestand. Anlass
(23.09.2026): `kern/usage.py` fällt ohne `RATSLOTSE_SQLITE` auf
`data/ratslotse.sqlite` zurück, und jeder Lauf legte dort acht erfundene
Kostenzeilen ab, die im Admin-Panel unter *LLM-Kosten* standen. Beim
Einschalten fand der Wächter gleich den zweiten Fall: Die KI-Frage öffnete
`data/cities.sqlite` beschreibbar. Weil `usage.record` Fehler bewusst
schluckt, prüft `test_keine_echte_db.py` den Kostenpfad zusätzlich direkt.

Braucht ein Test einen anderen Wert, nimmt er `monkeypatch.setenv` (wird nach
dem Test zurückgenommen). Braucht er eine eigene Datenbank, legt er sie unter
`tmp_path` an und hängt sie über `app.dependency_overrides` ein — nicht über
die Umgebung: `web/backend/app/main.py` ruft `get_settings()` schon beim
Import, und `get_settings` ist `lru_cache`. Wer die Variable danach umsetzt,
ändert nur seine eigene Sicht, nicht die der App.

## Kein Test gegen die eigene Fixture

Wenn beide Seiten einer Schnittstelle ihre Testdaten selbst schreiben, prüfen
sie nur, dass sie sich selbst verstehen. Ein vergessenes Feld ließ so beide
Frontends „0 Tagesordnungspunkte" anzeigen, bei grüner Suite auf beiden
Seiten. Antwortformen also gegen den Vertrag prüfen, nicht gegen eine Kopie.
