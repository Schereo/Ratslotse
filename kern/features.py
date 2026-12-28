"""Welche Features an sind — die eine Stelle, an der das steht.

**Wozu.** Ein Feature fährt heute in dem Moment nach Prod, in dem sein PR
gemergt wird. Wer etwas Größeres baut, hat drei Möglichkeiten, und alle drei
sind unangenehm: den Zweig wochenlang offen halten (und mit jedem Tag
schwerer mergen), auf eine eigene Vorschau-Instanz ausweichen (wo niemand
mitliest), oder es einfach live schalten und hoffen.

Ein Schalter trennt **Ausliefern** von **Freischalten**. Der Code fährt
fertig nach `main`, bleibt aber dunkel, bis jemand ihn anschaltet — und lässt
sich in derselben Minute wieder ausschalten, ohne Revert und ohne Deploy.

**Warum über ``/api/app-config`` und nicht über ``NEXT_PUBLIC_``.** Eine
``NEXT_PUBLIC_``-Variable wird zur BAUZEIT einkompiliert; sie umzulegen heißt,
neu zu bauen und neu zu deployen — also genau das, was der Schalter ersparen
soll. Dieselbe Falle hat den CARTO-Kartenschlüssel erwischt (s. ``CLAUDE.md``).
``/api/app-config`` fragt jede Oberfläche ohnehin vor allem anderen ab, das
Web wie die native App; ein Neustart des Dienstes genügt.

**Was ein Schalter NICHT ist.** Er ist keine Rechteprüfung. Wer eine Fläche
vor bestimmten Konten schützen will, nimmt ein Recht (``kern/roles.py``) — das
Backend setzt es durch. Ein Feature-Schalter regelt, ob etwas **schon so
weit** ist, nicht, **wer** es sehen darf. Deshalb reicht es, wenn die
Oberfläche ihn liest: Was hinter ihm liegt, ist ohnehin unfertig und nicht
geheim. Braucht ein halbfertiges Feature zusätzlich Schutz, gehört ein Recht
davor, nicht ein zweiter Schalter.

**Eintragen, benutzen, wieder entfernen.** Ein Schalter ist eine Schuld wie
eine Ausnahme im Linter: Sobald das Feature steht, fliegt er raus und der Code
bleibt. ``tests/test_features.py`` hält beide Richtungen — kein Schalter ohne
Nutzung, keine Nutzung ohne Schalter.
"""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Feature:
    key: str
    #: Ein Satz: Was schaltet dieser Schalter frei? Menschentext.
    description: str
    #: Woran man erkennt, dass er weg kann. Ohne das bleibt jeder Schalter für
    #: immer stehen — „vielleicht braucht ihn noch jemand".
    fertig_wenn: str
    #: Wo die Technik-Doku das Feature erklärt: ``seite`` oder ``seite#anker``
    #: unter ``docs-site/src/content/docs/``. Ein Schalter ohne Doku-Stelle
    #: heißt, dass ein Feature entsteht, das niemand beschrieben hat —
    #: ``tests/test_docs_current.py`` verlangt den Eintrag und prüft das Ziel.
    docs: str = ""


#: Alle Schalter, die es gibt. Ein Name, der hier nicht steht, ist ein
#: Tippfehler — und ein Tippfehler in einem Schalter schaltet lautlos NIE ein.
#:
#: **Absichtlich leer.** Die Mechanik steht bereit; der erste Schalter kommt
#: mit dem ersten Feature, das ihn braucht. Ein Beispiel-Eintrag „auf Vorrat"
#: wäre schon die Schuld, gegen die `fertig_wenn` geschrieben ist.
#:
#: So sieht ein Eintrag aus::
#:
#:     "neue-suche": Feature(
#:         key="neue-suche",
#:         description="Die überarbeitete Beschluss-Suche mit Facetten.",
#:         fertig_wenn="Die Stadion-Fragen liefern mindestens so gute Treffer "
#:                     "wie vorher (tests/…/eval).",
#:     ),
FEATURES: dict[str, Feature] = {
    "suche-ausbau": Feature(
        key="suche-ausbau",
        description="„Frag den Rat“: Die Analyse wählt Themen auch ohne wörtlichen Namen "
                    "(qa.themen_kandidaten), deren Beschlüsse kommen als Hinweis in die Suche; "
                    "ein wörtlicher Ort filtert zusätzlich auf die Beschlüsse des gleichnamigen "
                    "Themas.",
        fertig_wenn="Kontext-Recall im Gold-Lauf höher als ohne, Abdeckung ohne Rückschritt; "
                    "dann Normalweg.",
        docs="frag-den-rat#themen-als-suchhinweis",
    ),
    "kontext-diaet": Feature(
        key="kontext-diaet",
        description="„Frag den Rat“ gibt dem Antwort-Modell höchstens 24 Wortbeiträge statt "
                    "aller (50–98), die Aussprache zu den Beschlüssen im Prompt zuerst "
                    "(qa.debatten_diaet).",
        fertig_wenn="Zwei Gold-Läufe auf dev ohne Rückschritt gegenüber zwei ohne, weniger "
                    "„im Prompt, aber weggelassen“; dann ist die Diät der Normalweg.",
        docs="frag-den-rat#debatten-im-prompt-wenige-und-die-richtigen",
    ),
    "nachrecherche": Feature(
        key="nachrecherche",
        description="„Frag den Rat“ sieht nach der ersten Suche auf die Titel der Treffer und "
                    "sucht bis zu dreimal gezielt nach, wenn etwas Gefragtes fehlt "
                    "(qa.nachrecherche_anfragen, embeddings.nachsuche).",
        fertig_wenn="Gold „Frag den Rat“ auf dev ohne Rückschritt und mit mehr bestandenen "
                    "Fällen als ohne, Laufzeit auf Prod gemessen; dann ist sie der Normalweg.",
        docs="frag-den-rat#nachrecherche",
    ),
    "frag-nachschlagen": Feature(
        key="frag-nachschlagen",
        description="„Frag den Rat“ hält die Frage vor der Antwort gegen das Gefundene und "
                    "schlägt nach, was fehlt: weitere Beschlüsse, eine Vorlage oder Anlage ganz, "
                    "Vorlagen ohne Beschluss, Haushalt, Besetzung der Gremien. Jeder Schritt "
                    "steht im Suchweg, jeder Fund wird Quelle (council/qa_agent.py).",
        fertig_wenn="Tim hat Antworten und Wartezeit auf dev gesehen, und zwei Gold-Läufe mit "
                    "Nachschlagen liegen über zweien ohne; nach vier Wochen auf Prod ohne "
                    "Rückschritt bei den Antworten ohne Quelle ist es der Normalweg.",
        docs="frag-den-rat#nachschlagen-vor-der-antwort",
    ),
    "akten-suche": Feature(
        key="akten-suche",
        description="„Frag den Rat“ liest zu den besten Treffern die ganze Akte des "
                    "Vorgangs mit — die neuesten Beschlüsse, die passenden Wortbeiträge "
                    "samt jüngster Aussagen der Verwaltung, die neuesten "
                    "Pressemitteilungen (council/akte_suche.py, docs/plan-akte.md).",
        fertig_wenn="Phase 3 hat ihr Tor erreicht (Gold „Frag den Rat“ +10 Pp und "
                    "mindestens drei Fälle mehr bestanden, Retrieval ohne Rückschritt) "
                    "und lag zwei Wochen auf Prod an; dann ist die Akte der Normalweg.",
        docs="frag-den-rat#akten-suche",
    ),
    "themenakten": Feature(
        key="themenakten",
        description="Kuratierte Themenakten für große Mehrjahres-Vorgänge in „Frag den Rat“ "
                    "(Pilot: Stadionneubau Maastrichter Straße): fest definierter, mit den "
                    "Grundakten aktualisierter Quellenumfang über mehrere Projektbezeichnungen, "
                    "Teilthemen, harte Abgrenzung gegen Namensvettern und gezielte Auswahl "
                    "wichtiger Stationen (council/themenakten.py). Wirkt zusammen mit "
                    "`akten-suche` (Zeitleiste, „Zuletzt“ und Eckdaten zusätzlich mit "
                    "`akten-zeitleiste`).",
        fertig_wenn="Abgleich gegen unabhängige Stadion-Referenzfälle und Gold-Lauf zeigt "
                    "höhere Vollständigkeit ohne Fehlgriffe (LzO, Straßenumbenennungen, "
                    "Marschwegstadion) und ohne Rückschritt bei übrigen Fragen; dann auf "
                    "Prod freischalten und später Schalter entfernen.",
        docs="frag-den-rat#kuratierte-themenakten",
    ),
    "themenseiten": Feature(
        key="themenseiten",
        description="Öffentliche Themenseiten für kuratierte Themenakten auf der bestehenden "
                    "Entitätsseite `/council/thema?slug=<page_slug>` (Pilot: Stadionneubau "
                    "Maastrichter Straße): Endpunkt `/api/council/themenakte/{key}`, "
                    "Verlinkungsdaten an Entitäts- und Beschlussseiten sowie fester "
                    "Lotti-Kontext für Fragen direkt von der Themenseite.",
        fertig_wenn="Stadion-Themenseite ist auf dev mit echtem Bestand und Frontend geprüft "
                    "(Gäste, Suchmaschinen, Lotti-Kontext ohne Lecks), von Tim abgenommen "
                    "und auf Prod freigeschaltet; danach Schalter entfernen.",
        docs="frag-den-rat#curated-topic-pages",
    ),
    "recherche-agentisch": Feature(
        key="recherche-agentisch",
        description="Die Gründliche Recherche fasst nach: Eine Werkzeug-Schleife hält das "
                    "Gefundene gegen die Frage, sucht gezielt nach (weitere Stationen, "
                    "Aussprache, Stelle in der Vorlage, Presse) und sagt im Fenster, was sie "
                    "gerade tut (council/research_agent.py).",
        fertig_wenn="Die Gold-Fälle der Gründlichen Recherche zeigen mit Schleife mehr "
                    "Abdeckung als ohne (zwei Läufe je Seite, über der Streuung) und keinen "
                    "Verstoß mehr; dann ist das Nachfassen der Normalweg.",
        docs="frag-den-rat#nachfassen",
    ),
    "anlagen-stellen": Feature(
        key="anlagen-stellen",
        description="Die Gründliche Recherche sucht in Anlagen über den ganzen Text: Stellen "
                    "mit Seite und Kapitel statt der ersten Seiten jeder Anlage, und das "
                    "Nachfassen kann in einer Anlage suchen und ihre Gliederung lesen "
                    "(council/attachment_passages.py).",
        fertig_wenn="Tim hat die Zahlen vorher/nachher gesehen (Stellen-Recall am Gold "
                    "eval/cases_anlagen_stellen.json, Antworten, Laufzeit, Speicher) und "
                    "entschieden, ob der Index auf Prod gebaut und auch in die schnelle "
                    "Frage gehängt wird.",
        docs="frag-den-rat#stellen-in-anlagen",
    ),
    "recherche-bausteine": Feature(
        key="recherche-bausteine",
        description="Konten mit „Recherche Plus“ bekommen den Bericht der Gründlichen "
                    "Recherche aus Bausteinen: GPT-6.2 Sol wählt in einem Aufruf die Form "
                    "(Antwort, Urteil, Kennzahlen, Zeitleiste, Positionen …) und füllt sie "
                    "(council/report_plan.py). Alle anderen behalten den Bericht in einem Zug.",
        fertig_wenn="Die Bausteine haben im Web eigene Komponenten und die Gold-Fälle zeigen "
                    "für Recherche Plus keine Verschlechterung gegenüber dem Bericht in einem Zug; "
                    "dann ist der Bausteine-Bericht der Normalweg für Recherche Plus.",
        docs="frag-den-rat#bericht-aus-bausteinen",
    ),
    "akten-zeitleiste": Feature(
        key="akten-zeitleiste",
        description="„Frag den Rat“ bekommt den Vorgang als datierte Zeitleiste (Block "
                    "„AKTE“) samt angekündigter Stationen, erzählt ihn in zeitlicher Folge "
                    "und nennt den aktuellen Stand; fehlt er, hängt der Server ihn an "
                    "(Plan „Akte“, Phase 4). Unter der Antwort stehen der Verlauf als "
                    "Zeitleiste und die Eckdaten (Abstimmung, Betrag, Stand, nächster "
                    "Termin). Wirkt nur zusammen mit `akten-suche`.",
        fertig_wenn="Phase 4 hat ihr Tor erreicht (Gold „Frag den Rat“: +10 Pp bei "
                    "„Fakt genannt, wenn Material vorhanden“ gegenüber Phase 3, Fakten-Eval "
                    "ohne Zunahme) und lag zwei Wochen auf Prod an.",
        docs="frag-den-rat#zeitleiste",
    ),
    "mein-viertel": Feature(
        key="mein-viertel",
        description="„Mein Viertel“: Was sich in einem Ortsbereich in den nächsten "
                    "Jahren ändert — Vorhaben aus Beschlüssen, gebündelt und geprüft.",
        fertig_wenn="Das Vorhaben-Register läuft einige Wochen ohne „Gehört nicht "
                    "hierher“-Treffer auf Prod, und Tim hat die Tafel freigegeben.",
        docs="mein-viertel",
    ),
    "andere-staedte": Feature(
        key="andere-staedte",
        description="„In anderen Städten“: Auf Beschluss-Seiten, was andere Städte "
                    "zu derselben Sache beantragt, beraten oder beschlossen haben — aus "
                    "deren Ratsinformationssystemen (council/cities).",
        # Mit 3.0.0 auf Prod an (Tims Entscheidung 03.10.2026: Die Messung
        # beginnt mit Prod). Der Schalter bleibt als Notaus.
        fertig_wenn="Vier Wochen nach dem Prod-Start von 3.0.0: Die Rückmeldungen "
                    "„stimmt / stimmt nicht“ (Tabelle `feedback` in cities.sqlite) zeigen mehr "
                    "Zustimmung als Widerspruch, und mindestens zwei Nutzer*innen mit "
                    "Mandat haben die Treffer als brauchbar bestätigt — dann Schalter raus. "
                    "Überwiegt der Widerspruch, auf Prod wieder aus und die Einordnung "
                    "nacharbeiten.",
        docs="andere-staedte",
    ),
    "ideen-anderswo": Feature(
        key="ideen-anderswo",
        description="„Ideen aus anderen Städten“: je Themenfeld, was andere Räte "
                    "beantragt oder beschlossen haben und Oldenburg fehlt — mit Urteil, Belegen "
                    "und dem Weg zum Original (council/cities, Annotator `fit`).",
        # Mit 3.0.0 auf Prod an (Tims Entscheidung 03.10.2026: Die Messung
        # beginnt mit Prod). Der Schalter bleibt als Notaus.
        fertig_wenn="Vier Wochen nach dem Prod-Start von 3.0.0: Die Urteile der beiden "
                    "meistbesuchten Themenfelder sind anhand der Rückmeldungen „stimmt / "
                    "stimmt nicht“ geprüft und tragen (mehr Zustimmung als Widerspruch) — "
                    "dann Schalter raus. Kippen sie, auf Prod wieder aus.",
        docs="andere-staedte#das-urteil-hat-oldenburg-das-schon",
    ),
    "wahlabend": Feature(
        key="wahlabend",
        description="Der Wahlabend zur Ratswahl am 13.09.2026: Auszählungsstand, "
                    "Sitze je Liste und Wahlbereich, wer nach NKWG gerade drin wäre "
                    "— aus den Open-Data-CSVs des Votemanagers der Stadt.",
        # Seit 10/2026 regelt dieser Schalter NICHT mehr, wie laut die Wahl ist —
        # das tut der Kalender (`elections.prominent`: Hinweis auf Heute und
        # Streifen auf der Startseite nur eine Woche vor bis drei Tage nach dem
        # Wahlschluss). Er ist nur noch der Notaus für den ganzen Bereich:
        # /wahlen, /wahlabend, Stichwahl, Wahlkarte in Mein Viertel.
        fertig_wenn="Die Wahlseiten sind ein dauerhafter Bereich (/wahlen, Reiter "
                    "„Wahlen“ in der Analyse); die Prominenz kommt aus der Wahl-Phase. "
                    "Er kann weg, sobald keine App-Fassung im Store mehr `wahlabend` "
                    "abfragt (Karten-Ebene in CityMapView, Mehr-Zeile) — dann alle "
                    "Abfragen entfernen und APP_MIN_BUILD nachziehen.",
        docs="wahlabend",
    ),
    "lotti-assistentin": Feature(
        key="lotti-assistentin",
        description="Lotti als Assistentin: ein Knopf auf jeder Seite, der erklärt, was "
                    "gerade auf dem Bildschirm steht — die Seite, ein angeklicktes "
                    "Element oder markierter Text — und Ratsfragen an „Frag den Rat“ "
                    "weiterreicht.",
        fertig_wenn="Zwei Wochen auf dev; die Probe-Aufrufe aus docs/plan-lotti-assistentin.md "
                    "kosten im Mittel unter 0,3 Cent; der Eval (eval/run_assistant.py) ist "
                    "grün, die sechs Injektions-Fälle eingeschlossen; Tim hat den Knopf "
                    "freigegeben.",
        docs="ki-pipeline#lotti-als-assistentin-erklären-statt-suchen",
    ),
    "lotti-anstupser": Feature(
        key="lotti-anstupser",
        description="Lotti klopft selten von selbst an („Hast du eine Frage zu dem, "
                    "was du siehst?“) — auf Leseseiten, nach 45 s Lesezeit, höchstens "
                    "einmal am Tag und dreimal in 30 Tagen.",
        # Mit 3.0.0 auf Prod an (Tims Entscheidung 03.10.2026: Die Messung
        # beginnt mit Prod — auf dev klopft er bei niemandem an).
        fertig_wenn="Vier Wochen auf Prod gemessen, gezählt ab dem Start von 3.0.0 "
                    "(Admin-Panel, Reiter „Lotti“): Liegt die Ja-Quote unter 5 %, wird er "
                    "seltener oder abgeschafft — Tims Entscheidung. Bleibt er, fliegt der "
                    "Schalter raus.",
        docs="ki-pipeline#der-anstupser",
    ),
    "lotti-selbstpruefung": Feature(
        key="lotti-selbstpruefung",
        description="Lottis Selbstprüfung als stille Stichprobe: Ein Anteil der Erklärungen "
                    "(COUNCIL_ASSISTANT_PRUEFER_ANTEIL, Vorgabe 10 %) wird NACH der Antwort "
                    "geprüft — erst ohne Modell, dann von einem Prüfer-Modell einer anderen "
                    "Familie; das Urteil zählt der Admin-Reiter „Lotti“ (council/self_check.py). "
                    "Niemand wartet darauf, nichts wird ersetzt.",
        # Mit 3.0.0 auf Prod an (Tims Entscheidung 03.10.2026: Die Messung
        # beginnt mit Prod — auf dev fragt kaum jemand Lotti).
        fertig_wenn="Vier Wochen Stichprobe auf Prod, gezählt ab dem Start von 3.0.0: "
                    "Zeigt der Admin-Reiter Seiten mit auffällig vielen Beanstandungen, "
                    "gehen sie als Aufgaben an die Kontext- und Regelarbeit; dann entscheidet "
                    "Tim, ob die Stichprobe dauerhaft läuft (Schalter raus) oder wegfällt "
                    "(docs/lotti-selbstpruefung.md).",
        docs="ki-pipeline#selbstprüfung-eine-stille-stichprobe",
    ),
    "lotti-werkzeuge": Feature(
        key="lotti-werkzeuge",
        description="Lotti darf nachschlagen: Zeitreihen, Haushaltszahlen anderer Seiten, "
                    "Ratsbeschlüsse, und rechnen nur mit belegten Zahlen — höchstens drei "
                    "Runden je Antwort, nur lesend (council/lotti_werkzeuge.py).",
        fertig_wenn="Die mehrstufigen Fälle der Fakten-Eval (haushalt/mehrstufig) liegen "
                    "deutlich über dem Stand ohne Werkzeuge, die übrigen Haushaltsfälle und "
                    "die Wartezeit nicht schlechter — dann auf Prod an und Schalter raus.",
        docs="ki-pipeline#werkzeuge-nachschlagen-statt-raten",
    ),
    "mcp-server": Feature(
        key="mcp-server",
        description="Der MCP-Server unter /api/mcp: Wer die Rolle „MCP-Zugang“ hat, stellt "
                    "sich in den Einstellungen einen persönlichen Schlüssel aus und schließt "
                    "damit einen eigenen Agenten an die Ratsdaten an — lesend; den Haushalt nur "
                    "mit dem Recht `budget` "
                    "(council/mcp_tools.py, web/backend/app/routers/mcp.py).",
        fertig_wenn="Ein paar Konten haben ihn auf dev und Prod mit Claude/ChatGPT/Cursor "
                    "benutzt, die Last ist gemessen (mcp_tokens.calls) und die Bremse hat "
                    "nicht zugeschlagen, wo sie nicht sollte — dann Schalter raus; der "
                    "Zugang hängt ohnehin am Recht `mcp`.",
        docs="mcp",
    ),
    "zugangslinks": Feature(
        key="zugangslinks",
        description="Anmeldelinks in der Release-Ankündigung: Jeder Link der Mail meldet "
                    "zehn Tage lang per Klick an — mit einer Sitzung, die weder Passwort "
                    "noch Adresse ändern, das Konto löschen oder ins Admin-Panel darf "
                    "(kern/zugangslink.py).",
        fertig_wenn="Eine Release-Mail ist mit Anmeldelinks rausgegangen, die Klickquote "
                    "(mail_returns, angemeldet vs. nicht) ist gelesen und keine "
                    "Fehlermeldung zu `/api/auth/magic` aufgelaufen — dann Normalweg.",
        docs="app-und-konten#anmeldelinks-in-mails",
    ),
    "neuer-rat": Feature(
        key="neuer-rat",
        description="Der gewählte Rat vor seiner ersten Sitzung: die Liste der 52 "
                    "Gewählten aus dem Wahlergebnis, dazu eine Personen-Seite für "
                    "alle, die noch in keinem Protokoll stehen.",
        fertig_wenn="Tim hat die Liste nach dem amtlichen Endergebnis freigegeben. "
                    "Nach der konstituierenden Sitzung (02.11.2026) prüfen, ob die "
                    "Vorab-Liste noch gebraucht wird.",
        docs="wahlabend#der-neue-rat-vor-seiner-ersten-sitzung",
    ),
    "plaene": Feature(
        key="plaene",
        description="„Pläne der Stadt“ statt „Ziele“ in der Analyse: jeder Plan mit Beschluss, "
                    "Laufzeit, Berichten im Rat und den Beschlüssen dazu (council/plans.py, "
                    "docs/plan-ziele-plaene.md).",
        fertig_wenn="Alle Phasen des Plans stehen auf dev und Tim hat die Seite freigegeben; mit dem "
                    "nächsten Release auf Prod an. Danach fliegt der Schalter raus, und die alte "
                    "Ziel-Ansicht geht, sobald APP_MIN_BUILD auf einem App-Build mit „Pläne“ steht.",
        docs="plaene",
    ),
    "tippspiel": Feature(
        key="tippspiel",
        description="Das Tippspiel zu den Wahlen 2026: zur Ratswahl am 13.09. Sitze je "
                    "Liste, zur OB-Stichwahl am 27.09. die Prozente der beiden Kandidaturen, "
                    "jeweils dazu die Wahlbeteiligung; Live-Vergleich und Scoreboard "
                    "(docs/plan-tippspiel-ratswahl.md) — ohne Konto, per QR-Link.",
        # Seit 10/2026: Die Einladungen zum Tippen hängen an der Wahl-Phase
        # (nur, solange die Wahl prominent ist bzw. in /wahlen noch nicht vorbei),
        # die Scoreboards bleiben als Rückblick erreichbar.
        fertig_wenn="Die Scoreboards 2026 sind Rückblick, Einladungen kommen nur noch "
                    "aus der Wahl-Phase. Er kann weg, wenn das Tippspiel zu einer "
                    "künftigen Wahl ohne Freischaltung starten darf — dann die "
                    "Abfragen in /tipp und /api/tipp entfernen.",
        docs="tippspiel",
    ),
    "mitlesen": Feature(
        key="mitlesen",
        description="Mitlesen während der Sitzung: Punkt für Punkt mit dem Kurs, Zurück und "
                    "Weiter; im Rat folgt die Seite der Übertragung "
                    "(docs/plan-sitzungsseite-kurs.md, Schritt 5).",
        fertig_wenn="Zwei echte Sitzungen (ein Ausschuss, ein Rat mit Übertragung) auf dev "
                    "mitgelesen ohne Befund, von Tim abgenommen und auf Prod angeschaltet.",
        docs="sitzungen#mitlesen",
    ),
    "mitschrieb": Feature(
        key="mitschrieb",
        description="„Mein Mitschrieb“ beim Mitlesen: je Punkt die eigene Einschätzung, was passiert "
                    "ist, und ein Text — verschlüsselt wie die Notizen; färbt die Bojen nur im eigenen "
                    "Kurs (docs/plan-sitzungsseite-kurs.md 3.17).",
        fertig_wenn="Tim hat Frage 8.3 beantwortet (die Idee bleibt), eine echte Sitzung auf dev damit "
                    "mitgeschrieben, und `notizen` ist auf Prod an; dann mit ihm zusammen an.",
        docs="sitzungen#mitlesen",
    ),
    "notizen": Feature(
        key="notizen",
        description="„Meine Notiz“ an Tagesordnungspunkten und Beschlüssen — auf dem Gerät "
                    "verschlüsselt, mit eigener Notiz-Passphrase und Wiederherstellungscode "
                    "(docs/plan-notizen-verschluesselt.md).",
        fertig_wenn="Datenschutzerklärung abgenommen (Tim, 23.12.2026), auf dev zwei Wochen ohne Befund "
                    "(Einrichten, zweites Gerät, Passphrase wechseln, Wiederherstellung), App liest "
                    "dieselben Testvektoren; dann mit dem Release auf Prod an.",
        docs="app-und-konten#notizen-auf-dem-gerät-verschlüsselt",
    ),
    "notizen-teilen": Feature(
        key="notizen-teilen",
        description="Gemeinsame Notizen: per Link einladen und live zusammen schreiben, Ende-zu-Ende "
                    "verschlüsselt (eigener Notizschlüssel je Notiz, Yjs über eine Live-Verbindung). "
                    "Braucht auch `notizen`.",
        fertig_wenn="Datenschutzerklärung zu gemeinsamen Notizen abgenommen (Tim, 23.12.2026), auf dev "
                    "zwei Wochen mit mindestens zwei Konten ohne Befund (einladen, gleichzeitig schreiben, "
                    "Verbindung weg und wieder da, Mitglied entfernen), App liest gemeinsame Notizen; dann "
                    "mit dem Release auf Prod an.",
        docs="app-und-konten#gemeinsame-notizen",
    ),
    "passkey-anmeldung": Feature(
        key="passkey-anmeldung",
        description="„Mit Passkey anmelden“ und „Mit Passkey registrieren“ neben Passwort und Apple; "
                    "Passkeys im Konto. Derselbe Passkey schließt die Notizen auf — eine Abfrage für "
                    "beides (web/backend/app/passkeys.py).",
        fertig_wenn="Datenschutzerklärung abgenommen (Tim, 23.12.2026), auf dev zwei Wochen ohne Befund (Registrieren, "
                    "Anmelden, zweites Gerät, Entfernen, Löschen ohne Passwort) und zusammen mit `notizen` "
                    "auf Prod an.",
        docs="app-und-konten#mit-passkey-anmelden",
    ),
    "beschluss-chat": Feature(
        key="beschluss-chat",
        description="„Frag den Rat“ direkt auf der Seite eines Beschlusses: Die Antwort entsteht "
                    "dort, mit dem Beschluss als Gegenstand, statt auf die Fragen-Seite zu "
                    "springen (Tims Wunsch 11.11.2026; auf der Punkt-Seite gehört er zu "
                    "`punkt-seite`).",
        fertig_wenn="Auf dev zwei Wochen ohne Befund, Antworten mit Beschluss-Bezug von Tim "
                    "gegengelesen und auf Prod angeschaltet.",
        docs="frag-den-rat#auf-der-seite-eines-beschlusses-oder-punkts",
    ),
    "vorschlagsfragen": Feature(
        key="vorschlagsfragen",
        description="Vorschlagsfragen unter „Frag den Rat“ auf Punkt- und Beschluss-Seite vom "
                    "Sprachmodell, passend zu genau diesem Gegenstand (council/vorschlagsfragen.py); "
                    "sonst feste Fragen.",
        fertig_wenn="Auf dev zwei Wochen ohne unpassende Frage, Kosten im Admin-Panel unter "
                    "page_questions gesichtet, von Tim abgenommen und auf Prod angeschaltet.",
        docs="frag-den-rat#auf-der-seite-eines-beschlusses-oder-punkts",
    ),
    "aus-den-unterlagen": Feature(
        key="aus-den-unterlagen",
        description="Karte „Aus den Unterlagen“ auf der Punkt-Seite: was Vorlage und Anträge tragen — "
                    "Beschlussvorschlag, Anträge mit Antragsteller, Kosten, Klima, Federführung; ab dem "
                    "Dossier mit belegten Abschnitten (docs/plan-vorlagen-aufbereiten.md).",
        fertig_wenn="Dossier-Tore aus Plan § 7.2 erreicht, von Tim abgenommen und auf Prod angeschaltet.",
        docs="sitzungen#aus-den-unterlagen-das-dossier",
    ),
    "folgetexte-aus-dossier": Feature(
        key="folgetexte-aus-dossier",
        description="Kartentext und Tragweite lesen die belegten Dossier-Zeilen statt Vorlagen-Rohtext "
                    "(Stufe 4, docs/plan-vorlagen-aufbereiten.md § 7.4; A/B am 13.11.2026 bestanden).",
        fertig_wenn="Zwei Wochen auf dev ohne Befund in den Kartentexten, dann auf Prod an und der "
                    "Schalter samt Rückweg auf den Rohtext entfernt.",
        docs="sitzungen#aus-den-unterlagen-das-dossier",
    ),
    "aenderungsantraege": Feature(
        key="aenderungsantraege",
        description="Änderungsanträge auf Punkt-, Sitzungs- und Beschluss-Seite: wer was an welcher Stelle will, "
                    "alt gegen neu mit Belegen, nach dem Protokoll mit Ergebnis (council/motions.py, "
                    "docs/plan-vorlagen-aufbereiten.md § 5).",
        fertig_wenn="Tore aus Plan § 7.3 auf Prod-Daten bestätigt, von Tim abgenommen und auf Prod angeschaltet.",
        docs="sitzungen#änderungsanträge",
    ),
    "punkt-argumente": Feature(
        key="punkt-argumente",
        description="Die Reiter „Argumente“ und „Fraktionen“ auf der Punkt-Seite: Streitpunkte mit "
                    "Dafür und Dagegen aus den Wortbeiträgen und der Vorlage, jede Aussage mit "
                    "Fundstelle; Wortmeldungen je Fraktion (docs/plan-punkt-argumente.md).",
        fertig_wenn="Bestand auf dev erzeugt (scripts/punkt_argumente.py), zwei Wochen ohne Befund, "
                    "von Tim abgenommen und mit dem Release auf Prod angeschaltet; die Erzeugung "
                    "neuer Vorgänge hängt dann am Protokoll-Cron.",
        docs="sitzungen#argumente-und-fraktionen",
    ),
    "haushalt-am-punkt": Feature(
        key="haushalt-am-punkt",
        description="Der Kasten „Im Haushalt“ auf der Punkt-Seite: Zahlenreihen aus dem Haushalt zu dem, was "
                    "die Vorlage nennt — Teilhaushalt, Produkt, Betrieb, Steuer, Schulden — mit Beleg, für "
                    "alle sichtbar (council/punkt_haushalt.py; Tims Entscheidung 13.11.2026).",
        fertig_wenn="Auf dev zwei Wochen ohne Befund an echten Finanz-Punkten, von Tim abgenommen und auf "
                    "Prod angeschaltet — unabhängig davon, ob der Haushalts-Bereich selbst dort schon frei ist.",
        docs="sitzungen#im-haushalt",
    ),
    "begriffe-aus-vorlage": Feature(
        key="begriffe-aus-vorlage",
        description="Fachwörter auf der Punkt-Seite, die das geprüfte Glossar nicht kennt: Ein Modell schlägt "
                    "sie je Vorlage vor, ein zweites prüft jede Erklärung, die Seite zeigt sie mit KI-Stern "
                    "(council/vorlage_begriffe.py). Das Glossar am Wort braucht den Schalter nicht.",
        fertig_wenn="Bestand der letzten zwölf Monate auf dev erzeugt, Stichprobe von 50 Erklärungen ohne "
                    "Fehler gesichtet, von Tim abgenommen und auf Prod angeschaltet.",
        docs="sitzungen#fachwörter-aus-der-vorlage",
    ),
    "punkt-umfeld": Feature(
        key="punkt-umfeld",
        description="Das Umfeld auf der Punkt-Seite: Ort mit Karte, ähnliche frühere Beschlüsse, Sprung in die "
                    "Aufzeichnung (nur Rat) und laufende Bürgerbeteiligung — aus vorhandenen Daten, ohne Modell "
                    "(council/punkt_umfeld.py; Tims Auswahl 13.11.2026).",
        fertig_wenn="Auf dev zwei Wochen ohne Befund, auf Prod mit echten Beteiligungen und Videos gesichtet, "
                    "von Tim abgenommen und angeschaltet.",
        docs="sitzungen#das-umfeld",
    ),
    "wahlprogramm-am-punkt": Feature(
        key="wahlprogramm-am-punkt",
        description="„Was die Wahlprogramme dazu sagen“ auf der Punkt-Seite: je Liste im Rat, ob ihr Programm "
                    "zur Ratswahl 2026 für oder gegen das Anliegen spricht — mit wörtlichem Zitat und Seite, "
                    "im Code geprüft und von einem zweiten Modell bestätigt (council/programm_bezug.py, "
                    "docs/plan-wahlprogramm-am-punkt.md).",
        fertig_wenn="Bestand auf dev erzeugt, 50 Einordnungen von Hand ohne falsche Zuschreibung gesichtet, "
                    "von Tim abgenommen und auf Prod angeschaltet.",
        docs="sitzungen#was-die-wahlprogramme-dazu-sagen",
    ),
    "haushaltsentwurf-befunde": Feature(
        key="haushaltsentwurf-befunde",
        description="„Was der Haushaltsentwurf zeigt“ auf der Punkt-Seite zum Haushaltsentwurf: bis zu zehn "
                    "Befunde aus den Grafiken des Vorberichts, je mit Kennzahl und eigener Grafik — jede Zahl im "
                    "Code gegen die Grafik geprüft, jede Deutung von einem zweiten Modell bestätigt "
                    "(council/budget_charts.py, council/budget_findings.py).",
        fertig_wenn="Vorbericht 2027 auf dev erzeugt, jeder Befund von Hand gegen das PDF gesichtet, "
                    "von Tim abgenommen und auf Prod angeschaltet.",
        docs="sitzungen#was-der-haushaltsentwurf-zeigt",
    ),
    "punkt-seite": Feature(
        key="punkt-seite",
        description="Jeder Tagesordnungspunkt bekommt eine eigene Seite mit Kurzfassung, "
                    "Vorgeschichte, Unterlagen und „Frag den Rat“ zu diesem Punkt; die Karten der "
                    "Sitzungsseite führen dorthin (docs/plan-sitzungsseite-kurs.md, Schritt 4).",
        fertig_wenn="Auf dev zwei Wochen ohne Befund, Messung „Frag den Rat mit Punkt-Bezug“ "
                    "ohne Rückschritt, von Tim abgenommen und auf Prod angeschaltet.",
        docs="sitzungen#die-punkt-seite",
    ),
    "sitzung-vorbereitung": Feature(
        key="sitzung-vorbereitung",
        description="Was Sitzungs- und Punkt-Seite über die eigene Tagesordnung hinaus zeigen: wohin ein "
                    "Punkt danach geht, seine Vorgeschichte über alle Gremien und Vorlagenfassungen, "
                    "frühere Vorlagen aus dem Text, die Themenseite dazu und der nächste Termin des "
                    "Gremiums aus dem Kalender (council/store_outlook.py).",
        fertig_wenn="Zwei Tagesordnungen lang auf dev ohne falsche Station oder falschen Termin, von "
                    "Tim abgenommen und auf Prod angeschaltet.",
        docs="sitzungen#was-vor-und-nach-der-sitzung-liegt",
    ),
    "tagesordnung-liste": Feature(
        key="tagesordnung-liste",
        description="Die Tagesordnung einer Sitzung lässt sich als Liste oder als Karten ansehen und "
                    "durchsuchen, auch über die Titel der Unterlagen. Am Handy ist die Liste die "
                    "Vorgabe; die eigene Wahl bleibt gemerkt.",
        fertig_wenn="Von Tim auf dev an einer Ratssitzung abgenommen und auf Prod angeschaltet; die "
                    "Messung vom 31.03.2027 entscheidet, ob die Liste am Handy die Vorgabe bleibt.",
        docs="sitzungen#die-tagesordnung-als-liste",
    ),
    "folgen-per-mail": Feature(
        key="folgen-per-mail",
        description="„Kostenlos verfolgen“ auf Beschluss- und Themenseiten fragt Gäste nur nach der "
                    "E-Mail-Adresse statt nach einem Konto; bestätigt wird mit einem Klick in der "
                    "Mail (web/backend/app/routers/follow.py).",
        fertig_wenn="Tim hat den Absatz in der Datenschutzerklärung gelesen, der Schalter ist auf Prod "
                    "an und die Messung vom 31.03.2027 entschieden.",
        docs="app-und-konten#verfolgen-nur-mit-e-mail-adresse",
    ),
    "heute-neu": Feature(
        key="heute-neu",
        description="„Heute“ sagt, was zu den eigenen Themen neu ist, und führt schneller weiter: "
                    "neue Treffer im Rückblick, ein Eingabefeld für „Frag den Rat“, die großen "
                    "Themen mit Bild; „Neu bei Ratslotse“ ist ab dem zweiten Besuch eine Zeile.",
        fertig_wenn="Von Tim auf dev abgenommen und auf Prod angeschaltet, frühestens zwei Wochen "
                    "nach 4.0.0; die Messung vom 31.03.2027 entscheidet über Feld und Bilderreihe.",
        docs="app-und-konten#was-auf-heute-steht",
    ),
    "suche-vorgaenge": Feature(
        key="suche-vorgaenge",
        description="Die Suche nach Vorgängen: eine Karte je Vorlage mit allen Beratungen, die passende "
                    "Themenseite zuerst, ein Weg zu „Frag den Rat“ (council/decision_groups.py, "
                    "components/council-search/search-view.tsx). Mit und ohne Konto.",
        fertig_wenn="Auf dev zwei Wochen ohne Befund, von Tim abgenommen und auf Prod angeschaltet; dann "
                    "fallen die alte Trefferliste in council/view.tsx und der alte Teil von /suche weg.",
        docs="beschluesse#suche-nach-vorgängen",
    ),
    "bescheid": Feature(
        key="bescheid",
        description="Der Knopf „Bescheid“ an Punkt, Beschluss, Thema und Sitzung schaltet mit einem Tipp "
                    "eine Meldung ein und zeigt darunter, worüber genau; Themen, Gremien, Vorgänge und "
                    "Gemerktes stehen auf einer Seite „Was du verfolgst“ "
                    "(web/frontend/components/bescheid/, components/following/).",
        fertig_wenn="Zwei Wochen auf dev ohne Befund, von Tim abgenommen und auf Prod angeschaltet; dann "
                    "fliegen die drei alten Seiten samt Schalter raus.",
        docs="app-und-konten#bescheid-und-was-du-verfolgst",
    ),
    "beschluss-kopf": Feature(
        key="beschluss-kopf",
        description="Beschluss und Tagesordnungspunkt mit einem gemeinsamen kurzen Kopf und denselben "
                    "Reitern (Überblick, Vorlage, Verlauf, Unterlagen, Meine Notiz); Eckdaten und „Frag "
                    "den Rat“ stehen am Rechner daneben (web/frontend/components/council-detail/).",
        fertig_wenn="Zwei Wochen auf dev ohne Befund, von Tim abgenommen und auf Prod angeschaltet; dann "
                    "fliegen die beiden alten Ansichten samt Schalter raus.",
        docs="sitzungen#beschluss-und-punkt-ein-kopf-dann-reiter",
    ),
    "eigene-sitzungen": Feature(
        key="eigene-sitzungen",
        description="Die Sitzungsvorbereitung unter Werkzeuge (`/werkzeuge/sitzungsvorbereitung`): die nächsten "
                    "Sitzungen der eigenen Gremien, je Sitzung die Punkte zum Vorbereiten mit dem Weg auf ihre "
                    "Seite (web/backend/app/session_preparation.py).",
        fertig_wenn="Von Tim mit einem Ratsmitglied als Auswahl angesehen und auf Prod angeschaltet, vor dem Rat "
                    "am 22.02.2027.",
        docs="sitzungen#die-sitzungsvorbereitung",
    ),
    "sitzung-kurs": Feature(
        key="sitzung-kurs",
        description="Die neue Seite einer einzelnen Sitzung: Kopf auf der Anzeigetafel mit dem "
                    "„Kurs der Sitzung“, „Wichtig in dieser Sitzung“, Tagesordnung als Linie mit "
                    "Etappen und Karten (docs/plan-sitzungsseite-kurs.md, Schritt 3).",
        fertig_wenn="Auf dev zwei Wochen ohne Befund an echten Sitzungen (vorher, nachher, "
                    "Rat mit vielen Punkten), von Tim abgenommen und auf Prod angeschaltet; dann "
                    "fliegt die alte Seite samt Schalter raus.",
        docs="sitzungen#kurs-der-sitzung",
    ),
    "antwort-tabellen": Feature(
        key="antwort-tabellen",
        description="„Frag den Rat“ darf eine Tabelle schreiben, wenn es mindestens "
                    "drei gleichartige Einträge mit je zwei Angaben nebeneinanderstellt "
                    "(Termine, Beträge nach Jahren); Web und App zeichnen sie wie die Tabelle "
                    "der Recherche, mit Abstand, Veränderung, kleinstem und größtem Wert "
                    "(qa.TABELLEN_REGEL, report_table.analyse_answer). Die App bekommt sie "
                    "erst ab dem Stand, der `tables` mitschickt.",
        fertig_wenn="Tim hat auf dev Antworten mit Tabelle in Web und App gesehen und "
                    "entschieden, und der App-Stand, der `tables` schickt, ist ausgeliefert. "
                    "Dann ist die Regel der Normalweg.",
        docs="frag-den-rat#tabellen-in-der-antwort",
    ),
    "sitzungsbericht": Feature(
        key="sitzungsbericht",
        description="Bericht vom Abend einer Ratssitzung: Nach dem Mitschnitt schreibt "
                    "`council/session_highlight.py` aus dem Live-Transkript je behandeltem "
                    "Tagesordnungspunkt einen geprüften Kurztext und wählt daraus das Wichtigste; "
                    "wer den Rat abonniert hat, bekommt beides als Meldung (`n9_session_report`), "
                    "und „Heute“ zeigt es fünf Tage lang als Karte. "
                    "Ohne den Schalter wird weder geschrieben noch gemeldet noch gezeigt.",
        fertig_wenn="Tim hat die Berichte zu drei Ratssitzungen gegen das Transkript gelesen und "
                    "ohne sachlichen Fehler gefunden, und die Messung `sitzungsbericht` ist am "
                    "Prüfdatum entschieden. Dann läuft der Bericht nach jeder Sitzung ohne Schalter.",
        docs="sitzungen#bericht-vom-abend",
    ),
    "haushalt-kompakt": Feature(
        key="haushalt-kompakt",
        description="Haushalt mit kurzen Wegen: sechs Ziele unter der Anzeigetafel statt des Wegweisers weiter "
                    "unten, „Schritt 3 von 12“ zum Aufklappen auf jeder Schritt-Seite, und auf der Seite der "
                    "einzelnen Aufgaben steht die Suche vor den Erklärungen (components/haushalt/).",
        fertig_wenn="Auf dev von Tim an Handy und Rechner abgenommen und auf Prod angeschaltet; danach der alte "
                    "Kopf der Übersicht, der alte Schritt-Pfad und die alte Aufgaben-Seite raus.",
        docs="haushalt#kurze-wege",
    ),
    "live-faktencheck": Feature(
        key="live-faktencheck",
        description="Live-Faktencheck im Sitzungs-Mitschnitt: prüft Tatsachenbehauptungen "
                    "aus der Übertragung gegen die Unterlagen des laufenden Punkts; nur für "
                    "Admins sichtbar.",
        fertig_wenn="Zwei echte Ratssitzungen auf Prod mitgelaufen (nur für Admins sichtbar), "
                    "jedes `differs` von Hand gelesen und keine falsche Korrektur dabei; danach "
                    "entscheidet Tim, ob neben Admins noch jemand die Ergebnisse sieht.",
        docs="sitzungen#live-faktencheck",
    ),
    "app-oeffentlich": Feature(
        key="app-oeffentlich",
        description="Die App für iPhone und iPad darf öffentlich genannt werden (Tim, 28.12.2026: erst, wenn "
                    "sie im App Store ist). Bis dahin bleiben Changelog-Einträge nur über die App "
                    "(`schalter: app-oeffentlich`) beim Versionsschnitt liegen.",
        fertig_wenn="Die App steht im App Store und die liegen gebliebenen Einträge sind mit "
                    "`--freigeben app-oeffentlich` ausgeliefert.",
        docs="app-und-konten#native-app-swiftui",
    ),
    "startseite-suche": Feature(
        key="startseite-suche",
        description="Neue Startseite für Gäste: Suchfeld mit Vorschau im Kopf, eine ganze Frage "
                    "geht durch Registrierung und Anmeldung mit, „Zuletzt im Rat“ "
                    "(`council/landing.py`), die großen Themen mit Foto und eine echte "
                    "Beispielantwort. Ohne den Schalter bleibt die bisherige Startseite.",
        fertig_wenn="Tim hat die Seite an Rechner und Handy abgenommen, sie ist auf Prod an, und "
                    "die Messung `startseite-suche` ist am Prüfdatum entschieden. Dann fliegen "
                    "die alte Fassung (`components/landing/classic.tsx`) und der Schalter raus.",
        docs="app-und-konten#die-startseite",
    ),
}


def aktive(roh: str | None = None) -> list[str]:
    """Die eingeschalteten Schalter, aus ``FEATURE_FLAGS``.

    Kommagetrennt, Leerraum egal: ``FEATURE_FLAGS=haushalt-labor, neue-suche``.
    ``FEATURE_FLAGS=*`` heißt: alle — die Vorgabe für dev.
    Ein Name, den ``FEATURES`` nicht kennt, wird **verworfen** und nicht
    durchgereicht — sonst schaltete ein Tippfehler in der ``.env`` etwas frei,
    das es nicht gibt, und niemand sähe den Unterschied zu „ist eben aus".

    Die Reihenfolge folgt der Registry, nicht der ``.env``: So ist die Antwort
    von ``/api/app-config`` stabil und taugt als Cache-Schlüssel.
    """
    wert = os.environ.get("FEATURE_FLAGS", "") if roh is None else roh
    gewuenscht = {t.strip() for t in wert.split(",") if t.strip()}
    # ``*`` schaltet ALLE Schalter an — für dev, wo jedes Feature sichtbar
    # sein soll, sobald es gemergt ist (Tim, 07.09.2026), statt dass jeder PR
    # einen Eintrag in der ``.env`` der VM nachzieht. Auf Prod bleibt die
    # Liste explizit; ein ``*`` dort wäre eine Entscheidung, kein Versehen.
    if "*" in gewuenscht:
        return list(FEATURES)
    return [k for k in FEATURES if k in gewuenscht]


def an(key: str, roh: str | None = None) -> bool:
    """Ist dieser Schalter an? Für den Gebrauch im Backend."""
    return key in aktive(roh)


#: Umgebungsvariable für den Veröffentlichungsstand der nativen iOS-App:
#: ``internal`` (Vorgabe, solange nur TestFlight / intern genutzt) oder
#: ``public`` (im App Store veröffentlicht).
APP_RELEASE_ENV = "APP_RELEASE_STATUS"

#: Welche Ereignisse aus ``Store.EREIGNISSE`` an einem Feature-Schalter hängen.
#: Damit zeigen Admin-Statistik und Logs bei „0 Aktionen“, ob eine Funktion
#: nicht genutzt wird oder auf dieser Instanz schlicht abgeschaltet ist.
EREIGNIS_SCHALTER: dict[str, str] = {
    "assistant_explain": "lotti-assistentin",
    "assistant_deterministic": "lotti-assistentin",
    "assistant_open": "lotti-assistentin",
    "assistant_to_ask": "lotti-assistentin",
    "assistant_to_ask_auto": "lotti-assistentin",
    "assistant_nudge_shown": "lotti-anstupser",
    "assistant_nudge_accepted": "lotti-anstupser",
    "assistant_nudge_dismissed": "lotti-anstupser",
    "ai_answer_table": "antwort-tabellen",
    "ai_lookup": "frag-nachschlagen",
    "themenakte_question": "themenseiten",
    "themenakte_question_other": "themenseiten",
    "bescheid_shown": "bescheid",
    "bescheid_on": "bescheid",
    "decision_page_shown": "beschluss-kopf",
    "decision_page_more": "beschluss-kopf",
    "decision_page_source": "beschluss-kopf",
}

#: Bereiche, deren Freischaltungsstand in Logs und Admin-Statistik explizit
#: ausgewiesen wird — damit 0 Nutzung für unveröffentlichte oder nur auf Dev
#: aktive Funktionen nicht als Desinteresse fehlgedeutet wird.
_ROLLOUT_BEREICHE: tuple[tuple[str, str, str | None, str, str], ...] = (
    ("notizen", "Verschlüsselte Notizen", "notizen",
     "Auf dieser Instanz aktiv (Ende-zu-Ende verschlüsselt, inkl. Teilen auf Dev).",
     "Noch nicht auf Prod freigeschaltet — derzeit nur auf Dev / intern aktiv."),
    ("passkeys", "Passkeys (Anmelden & Entsperren)", "passkey-anmeldung",
     "Auf dieser Instanz aktiv.",
     "Noch nicht auf Prod freigeschaltet — derzeit nur auf Dev / intern aktiv."),
    ("ios_app", "iOS-App", None,
     "Im App Store veröffentlicht.",
     "Noch nicht im App Store veröffentlicht — Zugriffe stammen nur aus internen Tests / TestFlight."),
    ("mitschrieb", "Mein Mitschrieb", "mitschrieb",
     "Auf dieser Instanz aktiv.",
     "Noch nicht auf Prod freigeschaltet — derzeit nur auf Dev / intern aktiv."),
    ("lotti", "Lotti-Assistentin", "lotti-assistentin",
     "Auf dieser Instanz aktiv.",
     "Schalter lotti-assistentin ist auf dieser Instanz aus."),
    ("mcp", "MCP-Server (eigene Agenten)", "mcp-server",
     "Auf dieser Instanz aktiv (Zugang über Rolle „MCP-Zugang“).",
     "Schalter mcp-server ist auf dieser Instanz aus."),
)


def rollout_status(roh: str | None = None, app_release: str | None = None) -> dict:
    """Freischaltungsstand der Instanz für Logs und Admin-Statistik.

    Unterscheidet Dev (``FEATURE_FLAGS=*``) von Prod und weist bei jedem
    Schlüsselbereich aus, ob er live, nur auf Dev oder noch intern/unveröffentlicht
    ist (Notizen, Passkeys, iOS-App, Mitschrieb …).
    """
    wert = os.environ.get("FEATURE_FLAGS", "") if roh is None else roh
    tokens = {t.strip() for t in wert.split(",") if t.strip()}
    stage = "dev" if "*" in tokens else "prod"
    akt = set(aktive(wert))
    ios_raw = (os.environ.get(APP_RELEASE_ENV, "internal") if app_release is None else app_release)
    ios_public = (ios_raw or "").strip().lower() == "public"

    areas: list[dict] = []
    for key, label, flag, note_live, note_off in _ROLLOUT_BEREICHE:
        if key == "ios_app":
            state = "live" if ios_public else "internal"
            state_label = "im App Store" if ios_public else "intern · TestFlight"
            note = note_live if ios_public else note_off
        else:
            is_on = flag in akt if flag else False
            if is_on:
                state = "live"
                state_label = "auf Dev aktiv" if stage == "dev" else "freigeschaltet"
                note = note_live
            else:
                state = "dev_only"
                state_label = "nur Dev · auf Prod aus"
                note = note_off
        areas.append({
            "key": key,
            "label": label,
            "flag": flag,
            "state": state,
            "state_label": state_label,
            "note": note,
        })

    return {
        "stage": stage,
        "active_flags_count": len(akt),
        "total_flags_count": len(FEATURES),
        "ios_release": "public" if ios_public else "internal",
        "areas": areas,
    }


def rollout_log_line(roh: str | None = None, app_release: str | None = None) -> str:
    """Einzeilige, maschinenlesbare Zusammenfassung für Server- und Cron-Logs."""
    st = rollout_status(roh=roh, app_release=app_release)
    teile = " ".join(f"{a['key']}={a['state']}" for a in st["areas"])
    return (
        f"feature_rollout stage={st['stage']} "
        f"active={st['active_flags_count']}/{st['total_flags_count']} {teile}"
    )
