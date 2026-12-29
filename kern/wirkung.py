"""Bringt ein Feature, wofür es gebaut wurde? — die eine Stelle, an der das steht.

**Wozu.** Gebaut wird schnell, nachgesehen wird selten. Bis 12/2026 hatte
kaum ein Feature eine Zahl, an der man ablesen konnte, ob es wirkt: Die Frage
nach E-Mail-Meldungen im Einrichtungs-Assistenten stand drei Monate lang da,
und erst eine Analyse von Hand zeigte, dass 19 von 31 neuen Konten Nein sagten
oder vorbeiklickten. Tims Vorgabe vom 07.12.2026: Jedes Feature, das wir
bauen, bekommt eine Messung, ob es sinnvoll ist.

**Was ein Eintrag festhält.** Die Frage, die das Feature beantworten soll
(nicht „wird es benutzt?", sondern „hilft es?"), ein Ziel, an dem man das
abliest, und ein Datum, an dem jemand hinsieht und entscheidet. Dazu die
Zahlen: ein Trichter aus Ereignissen (``Store.EREIGNISSE``, gezählt in
``user_activity``) und, wo die Wirkung nicht im Trichter steht, ein
Ergebnis — eine eigene Abfrage in ``Store.wirkung_ergebnis``.

**Wie es angezeigt und gemeldet wird.** Das Admin-Panel zeigt jede Messung
unter *Nutzung → Wirkung* (``GET /api/admin/stats/wirkung``). Am
``pruefen_am``-Tag und danach jede Woche bringt der tägliche Herzschlag
(``scripts/check_herzschlag.py``) die Zahlen per Mail, bis der Eintrag
entschieden ist.

**Nach der Prüfung** bleibt der Eintrag nicht einfach stehen — wie ein
Feature-Schalter ist er eine Schuld mit Ablaufdatum:

- *Wirkt:* Eintrag raus, die Zähler dürfen bleiben.
- *Wirkt noch nicht genug:* Feature ändern, ``pruefen_am`` neu setzen und in
  ``geprueft`` festhalten, was entschieden wurde.
- *Wirkt nicht:* Feature zurückbauen, Eintrag raus.

**Wie man einen Eintrag anlegt:** ``RECIPES.md`` → „Measuring whether a
feature works". Jedes Changelog-Fragment der Kategorien ``hinzugefuegt`` und
``geaendert`` nennt seine Messung (``wirkung: <key>``) oder sagt, warum es
keine gibt (``wirkung: keine — <Grund>``); ``tests/test_wirkung.py`` hält das.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Trichter:
    """Ein Weg in Schritten: das erste Ereignis ist der Nenner („gezeigt“),
    jedes weitere wird als Anteil davon gelesen — gezählt in Konten, nicht in
    Klicks, sonst zählte ein Mensch, der zweimal schaut, doppelt."""
    titel: str
    schritte: tuple[str, ...]


@dataclass(frozen=True)
class Messung:
    key: str
    #: Kurzer Name des Features, wie im Admin-Panel.
    titel: str
    #: Die Frage, die das Feature beantworten soll — ein Satz.
    frage: str
    #: Woran man abliest, dass es wirkt. Eine Zahl mit Schwelle, kein
    #: „wird gut angenommen".
    ziel: str
    #: Wann jemand hinsieht und entscheidet (ISO-Datum).
    pruefen_am: str
    #: Wege aus Ereignissen in ``Store.EREIGNISSE``. Leer, wenn die Wirkung
    #: nur im Ergebnis steht.
    trichter: tuple[Trichter, ...] = ()
    #: Name einer Ergebnis-Abfrage in ``Store.WIRKUNG_ERGEBNISSE`` — die Zahl,
    #: an der das Ziel hängt, wenn sie nicht im Trichter steht.
    ergebnis: str = ""
    #: Seiten aus der Positivliste ``kern/seitenaufrufe.py``: Aufrufe mit und
    #: ohne Konto gegen die Spanne davor. Für Features, die eine Seite sind.
    seiten: tuple[str, ...] = ()
    #: Seitenarten aus ``kern/traffic.BOT_PAGES``: Abrufe durch Crawler und
    #: Feedreader, samt der Tage mit Abruf. Für alles, was Maschinen lesen.
    crawler_seiten: tuple[str, ...] = ()
    #: Was bei früheren Prüfungen entschieden wurde (Datum: Satz).
    geprueft: tuple[str, ...] = ()


#: Alle laufenden Messungen. Eine Messung, die hier nicht steht, gibt es nicht:
#: ``wirkung:`` in einem Changelog-Fragment muss einen dieser Schlüssel nennen.
MESSUNGEN: dict[str, Messung] = {m.key: m for m in (
    Messung(
        key="zustellweg-frage",
        titel="Frage nach E-Mail-Meldungen",
        frage=("Bekommen Konten, die Themen oder Abos angelegt haben, auch "
               "Meldungen — statt stumm zu bleiben?"),
        ziel=("Im Assistenten sagt mehr als die Hälfte Ja (vorher 12 von 31 neuen "
              "Browser-Konten); der Anteil stummer Konten mit Themen oder Abos "
              "sinkt unter 10 % (am 07.12.2026: 13 von 40)."),
        pruefen_am="2027-01-18",
        trichter=(
            Trichter("Im Einrichtungs-Assistenten",
                     ("setup_mail_shown", "setup_mail_yes", "setup_mail_no")),
            Trichter("Nachfrage in der App",
                     ("mail_ask_shown", "mail_ask_yes", "mail_ask_no")),
        ),
        ergebnis="stumme_konten",
    ),
    Messung(
        key="passkey-anmeldung",
        titel="Mit Passkey anmelden",
        frage=("Steigen Konten, die sich mit Passwort anmelden, auf den Passkey um, "
               "wenn die Frage gleich nach der Anmeldung kommt?"),
        ziel=("Mindestens ein Viertel der gefragten Konten legt einen Passkey an. "
              "Vorher: keine Vergleichszahl, auf Prod gibt es noch keinen Passkey."),
        pruefen_am="2027-03-31",
        trichter=(
            Trichter("Frage nach der Anmeldung mit Passwort",
                     ("passkey_ask_shown", "passkey_ask_yes", "passkey_ask_no")),
        ),
    ),
    # Nachgetragen am 08.12.2026 für Features, die vor der Regel gebaut wurden;
    # die Ziele hat Tim am selben Tag bestätigt.
    Messung(
        key="suche-frage-uebergabe",
        titel="Frage-Hinweis in der Suche (#2119)",
        frage=("Geht, wer eine ganze Frage in die Beschluss-Suche oder die "
               "Befehlspalette tippt, zu „Frag den Rat“ weiter?"),
        ziel=("Mindestens ein Drittel der Konten, die den Hinweis sehen, übernimmt "
              "ihn. Vorher: In der Analyse vom 07.12.2026 tippten vier Konten "
              "ganze Fragen in die Suche und bekamen null Treffer."),
        pruefen_am="2027-02-01",
        trichter=(
            Trichter("Suche und Befehlspalette",
                     ("search_question_shown", "search_question_taken")),
        ),
    ),
    Messung(
        key="sitzungsbericht",
        titel="Bericht nach der Ratssitzung",
        frage=("Lesen die, die den Rat abonniert haben, am Abend der Sitzung nach, "
               "was entschieden wurde — statt Wochen auf das Protokoll zu warten?"),
        ziel=("Mindestens ein Aufruf über einen Link der Mail je drei verschickten Berichten "
              "(0,33 je Mail). Vorher: Bis zum Protokoll gab es zu einer Ratssitzung keine "
              "Meldung."),
        pruefen_am="2027-03-31",
        ergebnis="sitzungsbericht",
    ),
    Messung(
        key="sitzungsseite",
        titel="Sitzungsseite mit Kurs und Punkt-Seiten",
        frage=("Liest, wer ohne Konto auf einer Sitzung landet, auch zu einem einzelnen "
               "Punkt weiter — statt nach der Liste zu gehen?"),
        ziel=("Auf vier Aufrufe der Sitzungsseite ohne Konto kommt mindestens einer einer "
              "Punkt-Seite. Vorher: 475 Aufrufe der Sitzungsseite ohne Konto vom 25.11. bis "
              "22.12.2026 in 470 Besuchen, also fast immer nur die eine Seite; Punkt-Seiten "
              "gab es nicht."),
        pruefen_am="2027-03-01",
        seiten=("/council/sitzung", "/council/punkt"),
    ),
    Messung(
        key="sitzung-vorbereitung",
        titel="Tagesordnungspunkt: woher er kommt, wohin er geht",
        frage=("Hilft beim Vorbereiten, was vor und nach der Sitzung liegt — geht jemand "
               "von einem Punkt zu einer früheren Station, einer genannten Vorlage oder "
               "der Themenseite weiter?"),
        ziel=("Mindestens jedes fünfte Konto, das auf einer Punkt-Seite Vorgeschichte oder "
              "nächste Station sieht, öffnet etwas daraus. Vorher: 237 von 393 Punkten der "
              "Sitzungen von September bis Dezember 2026 kannten nur diese eine Sitzung."),
        pruefen_am="2027-03-31",
        trichter=(
            Trichter("Weg eines Punkts", ("item_path_shown", "item_path_opened")),
        ),
    ),
    Messung(
        key="tagesordnung-liste",
        titel="Tagesordnung als Liste, am Handy von selbst",
        frage=("Kommt man mit der Liste schneller zu einem Punkt — öffnen Leute aus ihr heraus "
               "etwas, statt die Sitzung wieder zu verlassen?"),
        ziel=("Mindestens jedes dritte Konto, das die Liste sieht, öffnet daraus einen Punkt. "
              "Vorher: nicht gezählt; die Tagesordnung des Rats vom 21.12.2026 mit 46 "
              "öffentlichen Punkten war am Handy rund 16 Bildschirme lang."),
        pruefen_am="2027-03-31",
        trichter=(
            Trichter("Von der Liste zum Punkt", ("agenda_list_shown", "agenda_list_opened")),
            Trichter("Suche in der Tagesordnung", ("agenda_list_shown", "agenda_searched")),
        ),
    ),
    Messung(
        key="app-sitzung",
        titel="Sitzung in der App: Kurs, Etappen, zwei Spalten auf dem iPad",
        frage=("Gehen Leute mit der App eine Tagesordnung durch — öffnen sie aus der Sitzung "
               "heraus einzelne Punkte?"),
        ziel=("Mindestens jedes dritte Konto, das in der App eine Sitzung öffnet, öffnet daraus "
              "einen Punkt. Vorher: nicht gezählt; die App zeigte die Tagesordnung als eine "
              "lange Liste ohne Etappen und ohne die wichtigen Punkte vorn."),
        pruefen_am="2027-03-31",
        trichter=(
            Trichter("Von der Sitzung zum Punkt", ("app_session_shown", "app_session_item")),
        ),
    ),
    Messung(
        key="app-mitlesen",
        titel="Mitlesen und Mitschrieb in der App",
        frage=("Sitzen Leute mit der App in einer Sitzung und schreiben darin mit?"),
        ziel=("Mindestens fünf Konten öffnen das Mitlesen, und mindestens zwei davon schreiben "
              "zu einem Punkt etwas mit. Die Zahl ist klein, weil es um die geht, die im Saal "
              "sitzen. Vorher: in der App nicht möglich."),
        pruefen_am="2027-03-31",
        trichter=(
            Trichter("Vom Mitlesen zum Mitschrieb", ("app_follow_shown", "app_transcript_saved")),
        ),
    ),
    Messung(
        key="frag-am-punkt",
        titel="„Frag den Rat“ am Tagesordnungspunkt",
        frage=("Fragt jemand dort, wo die Unterlagen liegen — und antwortet Ratslotse "
               "dann auch aus ihnen?"),
        ziel=("Mindestens jedes fünfte Konto, das fragt, fragt auch an einem Punkt oder "
              "Beschluss, und bei drei von vier dieser Konten steht eine Unterlage des "
              "Punkts als Beleg. Vorher: In 64 Testfragen zitierte keine Antwort eine "
              "Unterlage des Punkts, vor dem man stand."),
        pruefen_am="2027-03-31",
        trichter=(
            Trichter("Fragen am Punkt", ("ai_question", "item_question", "item_question_own")),
        ),
    ),
    Messung(
        key="aenderungen-verlinkt",
        titel="Geänderte Tagesordnung: Zeilen führen zum Punkt",
        frage=("Kommt, wer an einer anstehenden Sitzung „Zuletzt geändert“ sieht, "
               "über die Zeile zum geänderten Punkt oder zur neuen Anlage?"),
        ziel=("Mindestens ein Viertel der Konten, die den Kasten sehen, springt "
              "zu einem Punkt oder öffnet eine Anlage. Vorher: Die Zeilen waren "
              "reiner Text, man musste den Punkt in bis zu 55 TOPs selbst suchen."),
        pruefen_am="2027-02-15",
        trichter=(
            Trichter("„Zuletzt geändert“ an der Sitzung",
                     ("agenda_changes_shown", "agenda_change_jump", "agenda_change_attachment")),
        ),
    ),
    Messung(
        key="ratsmitglieder-verzeichnis",
        titel="Ratsmitglieder-Verzeichnis ohne Konto (#2112)",
        frage=("Finden Menschen ohne Konto und Suchmaschinen die Seiten der "
               "Ratsmitglieder?"),
        ziel=("Mindestens 30 Aufrufe ohne Konto in 30 Tagen, und Suchmaschinen "
              "holen die Personenseiten ab. Vorher: nur mit Konto erreichbar."),
        pruefen_am="2027-01-18",
        seiten=("/council/person",),
        crawler_seiten=("person",),
    ),
    Messung(
        key="personenseiten",
        titel="Personenseiten neu gestaltet, mit eigenen Angaben",
        frage=("Kommen mehr Menschen ohne Konto auf die Seiten der Ratsmitglieder — "
               "und schicken die Ratsmitglieder eigene Texte und Kontaktwege?"),
        ziel=("Mindestens 400 Aufrufe ohne Konto in 30 Tagen (vorher: 98 in den zwölf "
              "Tagen vom 10. bis 21.12.2026, 93 davon als erste Seite des Besuchs) und "
              "mindestens fünf Personen mit eigenen Angaben (vorher: keine)."),
        pruefen_am="2027-03-01",
        ergebnis="personenseiten_texte",
        seiten=("/council/person",),
    ),
    Messung(
        key="ausschussseiten",
        titel="Seiten für Rat und Ausschüsse",
        frage=("Finden mehr Menschen ohne Konto über die Ausschüsse zu Ratslotse, seit dort "
               "steht, wer darin sitzt?"),
        ziel=("Mindestens 200 Aufrufe des Ratsarchivs ohne Konto in 30 Tagen (vorher: 36 in "
              "den 13 Tagen vom 09. bis 21.12.2026)."),
        pruefen_am="2027-03-01",
        seiten=("/council/archiv",),
        crawler_seiten=("archive",),
    ),
    Messung(
        key="eigene-gremien",
        titel="Werkzeuge: eigene Gremien zuerst",
        frage=("Rechnen Ratsmitglieder häufiger Mehrheiten in ihren Ausschüssen, seit diese "
               "in den Werkzeugen oben stehen?"),
        ziel=("Mindestens 50 Aufrufe des Mehrheitsrechners in 30 Tagen (vorher: 26 vom "
              "22.11. bis 21.12.2026, bei 15 Konten mit Zugang)."),
        pruefen_am="2027-03-01",
        seiten=("/werkzeuge", "/werkzeuge/mehrheiten"),
    ),
    Messung(
        key="eigene-sitzungen",
        titel="Sitzungsvorbereitung",
        frage="Bereiten sich Ratsmitglieder von dort aus auf ihre Sitzungen vor?",
        ziel=("Mindestens 40 Aufrufe in 30 Tagen, bei 15 Konten mit Zugang und rund 15 Sitzungen im "
              "Februar und März. Vorher standen die eigenen Gremien nur mit dem nächsten Termin auf "
              "der Übersicht der Werkzeuge."),
        pruefen_am="2027-03-31",
        seiten=("/werkzeuge/sitzungsvorbereitung",),
    ),
    Messung(
        key="haushalt-kompakt",
        titel="Haushalt: direkt zu den Kapiteln",
        frage=("Geht, wer auf der Haushalts-Übersicht landet, in ein Kapitel weiter — statt vor "
               "einer langen Seite umzukehren?"),
        # Page views, no path: a chapter opened from a search engine counts the
        # same as one opened from the overview. So the target is the change after
        # switching on, not a share of visits.
        ziel=("Auf zwei Aufrufe der Übersicht kommt mindestens einer eines der sechs verlinkten "
              "Kapitel, und mehr als vor dem Einschalten. Gezählt werden alle Aufrufe, auch die "
              "direkt aus einer Suchmaschine: Es zählt die Veränderung. Vorher stand der erste Weg "
              "zu einem Kapitel am Handy auf dem sechsten Bildschirm von sechzehn."),
        pruefen_am="2027-03-31",
        seiten=("/haushalt", "/haushalt/einnahmen", "/haushalt/produkte",
                "/haushalt/investitionen", "/haushalt/schulden", "/haushalt/mitreden",
                "/haushalt/labor"),
    ),
    Messung(
        key="suche-vorgaenge",
        titel="Suche: eine Karte je Vorlage, Themenseite zuerst",
        frage="Findet, wer etwas sucht, danach auch einen Treffer, den er öffnet?",
        ziel=("Mindestens zwei von drei Konten, die suchen, öffnen einen Treffer oder die "
              "Themenseite. Vorher ungezählt; die alte Liste meldet dasselbe Ereignis, die Wochen "
              "vor dem Anschalten sind also der Vergleich."),
        pruefen_am="2027-03-31",
        trichter=(Trichter("Suche", ("search", "search_hit_opened")),),
    ),
    Messung(
        key="kurzantwort",
        titel="Kurzfassung oben auf jeder Beschluss-Seite",
        frage=("Lesen Besucher aus der Suche eher weiter, seit auch Berichte und kurze Beschlüsse "
               "mit einer Erklärung beginnen?"),
        ziel=("Mindestens 25 Prozent der Gäste, die über Suche oder Link kommen, öffnen eine "
              "zweite Seite (19. bis 23.12.2026: 23 von 146, 16 Prozent)."),
        pruefen_am="2027-03-01",
        ergebnis="gaeste_zweite_seite",
    ),
    Messung(
        key="folgen-per-mail",
        titel="Verfolgen nur mit E-Mail-Adresse",
        frage=("Verfolgen mehr Besucher ein Thema, wenn eine Adresse genügt und kein Konto "
               "nötig ist?"),
        ziel=("Mindestens 15 bestätigte Themen in 30 Tagen, und mindestens die Hälfte der "
              "verschickten Mails wird bestätigt. Vorher (07. bis 23.12.2026): 14 Gäste auf der "
              "Registrierung, 4 Themen von Beschluss-Seiten aus."),
        pruefen_am="2027-03-31",
        ergebnis="folgen_per_mail",
    ),
    Messung(
        key="bescheid",
        titel="Knopf „Bescheid“ und „Was du verfolgst“",
        frage=("Lassen sich mehr Leute Bescheid geben, wenn ein Tipp auf der Seite selbst genügt?"),
        ziel=("Mindestens 20 Prozent der Konten, die den Knopf sehen, schalten dort eine Meldung ein. "
              "Und je Woche kommen mindestens doppelt so viele verfolgte Vorgänge und "
              "Ergebnis-Hinweise dazu wie in den vier Wochen vor dem Einschalten."),
        pruefen_am="2027-03-31",
        trichter=(Trichter("Knopf „Bescheid“", ("bescheid_shown", "bescheid_on")),),
        ergebnis="bescheid",
    ),
    Messung(
        key="notizen",
        titel="Eigene und gemeinsame Notizen",
        frage=("Bereiten Leute Sitzungen mit Notizen bei Ratslotse vor, und schreiben sie "
               "zusammen?"),
        ziel=("Mindestens 8 Konten haben Notizen an zwei oder mehr Stellen, und mindestens 3 "
              "gemeinsame Notizen haben zwei oder mehr Leute. Beim Einschalten am 02.01.2027 "
              "stand beides bei null."),
        pruefen_am="2027-03-31",
        ergebnis="notizen",
    ),
    Messung(
        key="beschluss-kopf",
        titel="Beschluss-Seite mit kurzem Kopf und Reitern",
        frage=("Kommt, wer einen Beschluss öffnet, über den Überblick hinaus — zu einem "
               "weiteren Reiter oder zu einer Quelle im Ratsinfo?"),
        ziel=("Mindestens jedes dritte Konto, das einen Beschluss öffnet, öffnet dort einen weiteren "
              "Reiter oder eine Quelle. Vorher nicht gezählt: Alles stand auf einer Seite, die "
              "am Telefon acht Bildschirme lang war."),
        pruefen_am="2027-03-31",
        trichter=(
            Trichter("Beschluss-Seite", ("decision_page_shown", "decision_page_more", "decision_page_source")),
        ),
    ),
    Messung(
        key="beschluesse-feed",
        titel="Atom-Feed neuer Beschlüsse (#2113)",
        frage="Wird der Feed abonniert und regelmäßig abgerufen?",
        ziel=("Feedreader rufen ihn an mindestens 20 von 30 Tagen ab. Gezählt wird "
              "erst seit 12/2026; vorher sah niemand, ob er gelesen wird."),
        pruefen_am="2027-02-01",
        crawler_seiten=("feed",),
    ),
    Messung(
        key="suchtreffer-ratsseiten",
        titel="Sitzungen und Beschlüsse in Suchtreffern",
        frage=("Kommen Menschen ohne Konto über Suchmaschinen und KI-Suchen auf "
               "Beschluss- und Sitzungsseiten — seit die Sitzung ihre Themen nennt "
               "und jede Beratung zur nächsten verlinkt?"),
        ziel=("Mindestens 100 Aufrufe ohne Konto in 30 Tagen auf Beschluss- und "
              "Sitzungsseiten zusammen. Vorher (08.11.–08.12.2026): je 12. Misst "
              "die Auffindbarkeit insgesamt, nicht nur diesen Schritt; die Klicks "
              "aus der Google-Suche zeigt die Search Console unter „Leistung“."),
        pruefen_am="2027-01-18",
        seiten=("/council/decision", "/council/sitzung"),
        crawler_seiten=("decision", "session"),
    ),
    Messung(
        key="selbstauskunft",
        titel="Selbstauskunft in „Frag den Rat“",
        frage=("Bekommt, wer nach Ratslotse selbst fragt, Betreiber und Kontakt — "
               "und springt das nur bei solchen Fragen an?"),
        ziel=("Höchstens 5 % der fragenden Konten bekommen die Selbstauskunft; mehr "
              "hieße, sie greift auch bei Ratsfragen. Die Treffsicherheit hält "
              "tests/test_qa_selbstauskunft.py (24 Selbst-, 20 Ratsfragen, 170 Eval-Fragen)."),
        pruefen_am="2027-02-01",
        trichter=(
            Trichter("Fragende Konten", ("ai_question", "ai_self_question")),
        ),
    ),
    Messung(
        key="themenseite",
        titel="Kuratierte Themenseiten",
        frage=("Bringen die Themenseiten Leute zu Ratslotse, die etwas über Oldenburg "
               "suchen — und stellen angemeldete Nutzer*innen dort Fragen?"),
        ziel=("Mindestens 50 Besuche von außen ohne Konto in 30 Tagen, die Hälfte davon "
              "über Suchmaschinen oder KI-Dienste, und ein Viertel der Besuche liest auf "
              "einer zweiten Seite weiter. Außerdem stellen mindestens 10 % der fragenden "
              "Konten eine Frage direkt von einer Themenseite."),
        pruefen_am="2027-02-01",
        trichter=(
            Trichter("Fragen von der Themenseite", ("ai_question", "themenakte_question")),
            # How often the page's question block sends a question on to the
            # open question page (`qa.analyse_topic_question`). A high share
            # means readers expect the block to answer anything.
            Trichter("Davon zu einem anderen Thema", ("themenakte_question", "themenakte_question_other")),
        ),
        ergebnis="themenseiten",
        seiten=("/council/thema",),
        crawler_seiten=("topic",),
    ),
    Messung(
        key="frag-nachschlagen",
        titel="„Frag den Rat“ schlägt vor der Antwort nach",
        frage=("Findet „Frag den Rat“ mit dem Nachschlagen Antworten, die es vorher "
               "nicht fand?"),
        ziel=("Der Anteil der Antworten ohne Quelle (Nutzung → Fragen) liegt nach vier "
              "Wochen auf Prod unter dem der vier Wochen davor, und höchstens zwei von drei "
              "Fragen brauchen das Nachschlagen (am Gold 62 %) — sonst findet die erste "
              "Suche zu wenig. Gold am 22.12.2026: 63 und 64 statt 58 und 56 von 85 Fällen "
              "bestanden."),
        pruefen_am="2027-02-15",
        trichter=(
            Trichter("Fragende Konten", ("ai_question", "ai_lookup")),
        ),
    ),
    Messung(
        key="themenseite-treffer",
        titel="Themenseite in der Suche",
        frage=("Finden angemeldete Nutzer*innen über die Suche zur Seite eines Themas — "
               "und stellen sie dort Fragen?"),
        ziel=("Mindestens 40 Aufrufe von /council/thema mit Konto in 30 Tagen. Vorher "
              "waren es 7 in gut drei Monaten (09.09. bis 20.12.2026), weil von der "
              "Suche kein Weg dorthin führte."),
        pruefen_am="2027-02-15",
        seiten=("/council/thema",),
    ),
    Messung(
        key="themen-steht-an",
        titel="„Steht an“ auf Meine Themen",
        frage=("Sehen Nutzer*innen auf „Meine Themen“, wann ihr Thema als Nächstes im "
               "Rat oder in einem Ausschuss drankommt — und öffnen sie den Punkt von dort?"),
        ziel=("Mindestens ein Drittel der Konten, denen „Steht an“ gezeigt wird, öffnet "
              "daraus einen Punkt. Vorher stand auf der Seite nur, was schon "
              "beschlossen war (Tims Befund 21.12.2026)."),
        pruefen_am="2027-02-15",
        trichter=(
            Trichter("Meine Themen", ("topic_upcoming_shown", "topic_upcoming_opened")),
        ),
    ),
    Messung(
        key="heute-neu",
        titel="Heute: neue Treffer, Frage-Feld, große Themen",
        frage=("Führt „Heute“ weiter — zu den neuen Treffern der eigenen Themen, zu einer "
               "Frage, zu einem großen Thema?"),
        ziel=("Mindestens jedes dritte Konto, dem neue Treffer gezeigt werden, öffnet einen "
              "davon, und mindestens jedes zehnte Konto auf „Heute“ stellt von dort eine Frage. "
              "Vorher nicht gezählt: Die Seite nannte die Treffer nicht, „Frag den Rat“ war ein "
              "Knopf auf die Fragen-Seite."),
        pruefen_am="2027-03-31",
        trichter=(
            Trichter("Weiter von Heute", ("today_shown", "today_opened")),
            Trichter("Neue Treffer", ("today_hits_shown", "today_hits_opened")),
            Trichter("Frage von Heute aus", ("today_shown", "today_question_asked")),
            Trichter("Große Themen", ("today_shown", "today_topic_opened")),
        ),
    ),
    Messung(
        key="parteien-seite",
        titel="Parteien-Seite: der Rat von heute",
        frage=("Zeigt die neue Parteien-Seite etwas, wofür Leute wiederkommen: wer was "
               "beantragt und worin sich die Programme unterscheiden?"),
        ziel=("Mindestens zehn Konten öffnen die Seite in 30 Tagen (vorher 4 von 36 aktiven, "
              "22.12.2026), und mindestens die Hälfte klappt eine Fraktion oder eine "
              "Streitfrage auf."),
        pruefen_am="2027-03-01",
        trichter=(
            Trichter("Anträge", ("analysis", "faction_opened")),
            Trichter("Wahlprogramme", ("analysis", "programme_dispute_opened")),
        ),
    ),
    Messung(
        key="trends-seite",
        titel="Trends: was zunimmt, ein Wort durch die Jahre",
        frage=("Schauen Leute genauer hin, was im Rat gerade häufiger wird, und "
               "zählen sie eigene Wörter nach?"),
        ziel=("Mindestens zehn Konten öffnen die Seite in 30 Tagen, und mindestens "
              "die Hälfte wählt ein anderes Thema oder Wort als das vorgegebene. "
              "Einen Zähler für die alte Seite gab es nicht."),
        pruefen_am="2027-03-01",
        trichter=(
            Trichter("Was gerade zunimmt", ("trends", "trend_topic_opened")),
            Trichter("Ein Wort durch die Jahre", ("trends", "trend_word_counted")),
            Trichter("Zuletzt entschieden", ("trends", "trend_decision_opened")),
            Trichter("Von der Grafik zum Beschluss", ("trends", "trend_example_opened")),
        ),
    ),
    Messung(
        key="personen-uebersicht",
        titel="Personen: der Rat als Namensschilder",
        frage=("Schauen Leute sich an, wer im Rat sitzt, wenn sie ihn umsortieren können, "
               "statt eine lange Liste zu überfliegen?"),
        ziel=("Mindestens zehn Konten öffnen die Seite in 30 Tagen, und mindestens die "
              "Hälfte sortiert um, wählt ein Thema oder öffnet eine Person. Einen Zähler "
              "für die alte Liste gab es nicht."),
        pruefen_am="2027-03-01",
        trichter=(
            Trichter("Umsortieren", ("roster", "roster_regrouped")),
            Trichter("Wer redet über …", ("roster", "roster_topic_chosen")),
            Trichter("Zur Person", ("roster", "roster_person_opened")),
        ),
    ),
    Messung(
        key="plaene",
        titel="Pläne der Stadt auf einer Zeitachse",
        frage=("Lesen Leute nach, was aus einem Plan geworden ist, wenn Beschluss, "
               "Laufzeit und Berichte auf einer Achse stehen?"),
        ziel=("Mindestens zehn Konten öffnen die Seite in 30 Tagen, und mindestens die "
              "Hälfte klappt eine Zeile auf oder öffnet einen Plan. Die alte "
              "Ziel-Seite hatte keinen Zähler."),
        pruefen_am="2027-03-01",
        trichter=(
            Trichter("Zeile aufgeklappt", ("plans", "plan_row_opened")),
            Trichter("Zum Plan", ("plans", "plan_opened")),
            Trichter("Vom Zeitband zum Beschluss", ("plans", "plan_mark_opened")),
            Trichter("Den Rat fragen", ("plans", "plan_question_taken")),
        ),
    ),
    Messung(
        key="themen-fragen",
        titel="Frag den Rat: Fragen zu den eigenen Themen",
        frage=("Fragen Konten mit eigenen Themen eher etwas, wenn die leere "
               "Fragen-Seite mit ihren Themen beginnt statt mit Beispielen für alle?"),
        ziel=("Mindestens ein Viertel der Konten, die eine solche Frage sehen, tippt "
              "sie an. Vorher: 9 von 117 Fragen in 90 Tagen kamen aus einem "
              "Vorschlag, und 18 von 29 aktiven Konten mit Thema fragten in 30 "
              "Tagen nichts (21.12.2026)."),
        pruefen_am="2027-02-15",
        trichter=(
            Trichter("Leere Fragen-Seite", ("topic_question_shown", "topic_question_taken")),
        ),
    ),
    Messung(
        key="antwort-aufgeraeumt",
        titel="Frag den Rat: ein Baustein offen, der Rest in einer Liste",
        frage=("Bleibt unter der Antwort der richtige Baustein offen, oder klappen "
               "Leser*innen ständig denselben anderen auf?"),
        ziel=("Kein Baustein wird von mehr als jedem zweiten Konto aufgeklappt, das die "
              "Liste „Mehr dazu“ sieht; sonst gehört er offen unter die Antwort. Vorher "
              "standen unter 52 von 97 gespeicherten Antworten mindestens drei "
              "Bausteine offen (22.12.2026)."),
        pruefen_am="2027-02-15",
        trichter=(
            Trichter("„Mehr dazu“ unter der Antwort",
                     ("answer_more_shown", "answer_more_timeline", "answer_more_parties",
                      "answer_more_chart", "answer_more_money", "answer_more_outlook",
                      "answer_more_map", "answer_more_speeches",
                      "answer_more_attachments", "answer_more_press")),
        ),
    ),
    Messung(
        key="themen-mail-kontext",
        titel="Themen-Mail mit Kontext",
        frage=("Öffnen mehr Leser*innen den Tagesordnungspunkt aus der Themen-Mail "
               "als vorher?"),
        ziel=("Beide Anteile steigen gegenüber der vorherigen Spanne: mehr "
              "erreichte Konten klicken auf den Mail-Link, und je Einzel-Themen-Mail "
              "kommen mehr Aufrufe zurück."),
        pruefen_am="2027-02-01",
        ergebnis="themen_mail_oeffnungen",
    ),
    Messung(
        key="live-faktencheck",
        titel="Live-Faktencheck im Sitzungs-Mitschnitt",
        frage="Stimmen die Abweichungen, die der Faktencheck meldet?",
        ziel="Keine von Hand gesichtete Abweichung (`differs`) ist ein Fehlalarm (`false_alarm`).",
        pruefen_am="2027-03-22",
        ergebnis="live_faktencheck",
    ),
    Messung(
        key="startseite-suche",
        titel="Startseite: Suchfeld im Kopf, Echtes aus dem Rat",
        frage=("Gehen Gäste von der Startseite weiter, wenn sie dort gleich suchen "
               "können und sehen, worum es im Rat gerade geht?"),
        # Page views, no path: nobody counts who came from the start page. So the
        # target is the change against the span before switching on.
        ziel=("Auf fünf Aufrufe der Startseite ohne Konto kommt mindestens einer der Suche "
              "oder der Registrierung, und beide liegen über der Zeit vor dem Einschalten. "
              "Gezählt werden alle Aufrufe, auch die direkt aus einer Suchmaschine."),
        pruefen_am="2027-03-31",
        seiten=("/", "/suche", "/council/thema", "/register"),
    ),
    Messung(
        key="mails-neu-gestaltet",
        titel="Rats-Mails neu gestaltet",
        frage=("Öffnen mehr Leser*innen aus den Mails zu Tagesordnung, Ergebnissen, "
               "Vorabend und verfolgten Vorlagen einen Punkt als vorher?"),
        ziel=("Beide Anteile steigen gegenüber der vorherigen Spanne: mehr erreichte "
              "Konten klicken auf einen Mail-Link, und je Mail kommen mehr Aufrufe "
              "zurück."),
        pruefen_am="2027-02-15",
        ergebnis="rats_mail_oeffnungen",
    ),
    Messung(
        key="von-instagram",
        titel="Von Instagram auf die Website",
        frage=("Kommen Leute über unsere Reels auf die Seite, die sie zeigen, und "
               "lesen sie dort weiter?"),
        ziel=("Von 03.01. bis 14.02.2027 mindestens 100 Aufrufe ohne Konto von /analyse und "
              "/insta zusammen. Vorher gab es beide Seiten nicht; aus sozialen Netzwerken "
              "kamen in den vier Wochen bis 28.12.2026 drei Besuche."),
        pruefen_am="2027-02-14",
        seiten=("/analyse", "/insta", "/council/thema", "/council/sitzung"),
    ),
)}


def faellig(messung: Messung, heute: date | None = None) -> bool:
    """Ist die Prüfung dran (am Tag selbst oder danach)?"""
    return (heute or date.today()) >= date.fromisoformat(messung.pruefen_am)


def erinnern(messung: Messung, heute: date | None = None) -> bool:
    """Soll der Herzschlag heute daran erinnern? Am Prüftag und danach im
    Wochentakt — täglich wäre Lärm, einmal würde überlesen."""
    heute = heute or date.today()
    tage = (heute - date.fromisoformat(messung.pruefen_am)).days
    return tage >= 0 and tage % 7 == 0
