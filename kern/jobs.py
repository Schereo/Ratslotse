"""Registry der Cron-Jobs — was läuft, wie oft, und ab wann ist es überfällig.

Die Zeitpläne stehen in der crontab auf dem Server, nicht im Repo; diese Liste
ist ihre lesbare Entsprechung fürs Admin-Panel. Wer einen Cron-Eintrag ändert,
zieht ``schedule``/``max_age_h`` hier nach — sonst schlägt die Überfällig-Ampel
falsch an. ``max_age_h`` ist bewusst großzügiger als der Abstand zweier Läufe,
damit ein einzelner verspäteter Lauf nicht sofort Alarm auslöst.

Ein Job kann ``"pausiert"`` tragen — mit dem Grund im Klartext. Dann ist sein
Schweigen der GEWOLLTE Zustand: keine Überfällig-Ampel, keine Herzschlag-Mail.
Anlass war ``check_cities`` am 20.09.2026: Der Städtevergleich ist noch nicht
ausgeliefert und stand trotzdem für rund 70 % der Modellkosten. Ohne dieses
Feld hieße „Cron aus" entweder „jeden Tag eine Mail, dass er schweigt" oder
„Eintrag aus der Registry löschen" — und beim Wiedereinschalten fiele
niemandem auf, dass er fehlt.
"""
from __future__ import annotations

from datetime import datetime

JOBS: list[dict] = [
    {
        "key": "check_committees",
        "label": "Gremien & Terminplan",
        "description": "Gremienliste, Sitzungskalender, Ausschuss-Benachrichtigungen und die Tragweite neuer Tagesordnungspunkte.",
        "schedule": "täglich 7 Uhr",
        "max_age_h": 30,
    },
    {
        "key": "check_council",
        "label": "Sitzungen & Themen-Alarme",
        "description": "Tagesordnungen der nächsten 3 Monate, Klassifikation und Benachrichtigungen zu eigenen Themen.",
        "schedule": "täglich 8 und 14 Uhr",
        "max_age_h": 26,
    },
    {
        "key": "check_protocols",
        "label": "Protokolle & Beschlüsse",
        "description": "Neue Protokolle, die am längsten nicht gelesenen Sitzungen noch einmal, Beschluss-Klassifikation, Vorlagen-Volltexte, „Einfach erklärt“ und Scores.",
        "schedule": "täglich 9 Uhr",
        "max_age_h": 30,
    },
    {
        "key": "check_council_videos",
        "label": "Video-Ergebnisse (vorläufig)",
        "description": "Abstimmungsergebnisse aus der O1-Aufzeichnung der Ratssitzung — als vorläufiger Stand, bis das Protokoll kommt.",
        "schedule": "täglich 10:30 Uhr",
        "max_age_h": 30,
    },
    {
        "key": "record_council_livestream",
        "label": "Livestream-Mitschnitt (Rat)",
        "description": "Schneidet die Ratssitzung live aus dem O1-Stream mit, verfolgt dabei, welcher TOP gerade läuft und wer spricht (Live-Karte), und liest die Abstimmungsergebnisse noch am Sitzungsabend; mit dem Schalter `sitzungsbericht` schreibt er danach den Bericht vom Abend und meldet ihn — an Tagen ohne Ratssitzung ein Leerlauf.",
        "schedule": "täglich 13 Uhr UTC (14/15 Uhr lokal)",
        "max_age_h": 30,
    },
    {
        "key": "abendmeldungen",
        "label": "Abend-Anlässe (30a)",
        "description": "N5 Vorabend-Erinnerung (täglich) und N6 Wochenüberblick (sonntags).",
        "schedule": "täglich 18 Uhr",
        "max_age_h": 30,
    },
    {
        "key": "check_vorlage_follows",
        "label": "Verfolgte Vorgänge",
        "description": "Neue Beratungsstationen zu Vorlagen, denen jemand folgt.",
        "schedule": "täglich 9:30 Uhr",
        "max_age_h": 30,
    },
    {
        "key": "vorlagen_dossiers",
        "label": "Dossiers der Vorlagen",
        "description": "Aus den Unterlagen: holt nachgetragene Vorlagen und Punkt-Texte, dann Dossiers für die Vorlagen von drei Tagen zurück bis 21 Tage voraus (belegt, Kostengrenze je Lauf); mit Schaltern danach Fachwörter, Wahlprogramme und die Befunde aus dem Vorbericht zum Haushaltsentwurf.",
        "schedule": "täglich 10 und 15 Uhr",
        "max_age_h": 30,
    },
    {
        "key": "antraege_nachzuegler",
        "label": "Änderungsanträge (Nachzügler)",
        "description": "An Sitzungstagen und am Tag davor: Tagesordnung neu lesen, neue Anträge laden und lesen.",
        "schedule": "täglich 11, 13, 16, 18 Uhr",
        "max_age_h": 30,
    },
    {
        "key": "check_presse",
        "label": "Stadt-Quellen (Presse + Beteiligung)",
        "description": "RSS-Abgleich der städtischen Pressemitteilungen und der laufenden Bauleitplan-Beteiligungen.",
        "schedule": "täglich 5:15 Uhr",
        "max_age_h": 30,
    },
    {
        "key": "check_cities",
        "label": "Andere Städte",
        "description": "Werktags Oldenburg aus der eigenen Rats-Datenbank übernehmen "
                       "und einbetten (ohne Netz und Modell) — daraus entsteht „Anderswo“ "
                       "unter neuen Beschlüssen. Sonntags zusätzlich Vorlagen, Sitzungen "
                       "und Ergebnisse der Vergleichsstädte, Einordnung, Ideen-Gruppen "
                       "und die Urteile über Oldenburg, gedeckelt auf CITIES_MAX_USD.",
        # Zwei crontab-Zeilen, EIN Job (s. scripts/check_cities.py): werktags
        # 10:15 nach `check_protocols` (9 Uhr) mit `--nur-oldenburg`, sonntags
        # 5 Uhr alles. Fünf Uhr und nicht drei: `weekly_enrich` läuft sonntags
        # um drei, und zwei Läufe, die beide ein Embedding-Modell laden,
        # gehören nicht auf dieselbe Stunde einer VM mit zwei Kernen.
        #
        # Vom 20.09. bis 10/2026 pausiert (Tims Entscheidung: Feature nicht
        # ausgeliefert, rund 70 % der Modellkosten). Wieder an mit dem Release
        # 3.0.0 — schlank: Urteile nur über Neues, eine Kostengrenze für den
        # ganzen Lauf (CITIES_MAX_USD, Vorgabe 2 $).
        "schedule": "werktags 10:15 Uhr (nur Oldenburg), sonntags 5 Uhr (alles)",
        # Täglich: Sonntag 5 Uhr bis Montag 10:15 sind 29 Stunden.
        "max_age_h": 30,
    },
    {
        "key": "zahl_der_woche",
        "label": "Zahl der Woche",
        "description": "Wählt für „Heute“ aus den Beschluss-Beträgen der letzten sieben Tage, dem Haushaltsentwurf (mit Schalter) und der Zahl der Beschlüsse eine Zahl und schreibt sie in Alltagssprache. Kostet LLM nur, wenn ein Kandidat dazukam.",
        "schedule": "täglich 11:30 Uhr",
        "max_age_h": 30,
    },
    {
        "key": "social_kartentexte",
        "label": "Kartentexte (Tagesordnung)",
        "description": "Ein erklärender Satz je inhaltlichem Tagesordnungspunkt der nächsten drei Wochen — der einzige Text, der die ganze Vorlage samt Anlagen liest. Kostet LLM, schreibt nie zweimal dasselbe.",
        "schedule": "täglich 7:45 Uhr",
        "max_age_h": 30,
    },
    {
        "key": "render_plaene",
        "label": "Planzeichnungen rendern",
        "description": "Neue Bauleitplan-Anlagen (Planzeichnung, Lageplan, …) als Bilder für die Beschluss-Seite.",
        "schedule": "sonntags 4:30 Uhr",
        "max_age_h": 8 * 24,
    },
    {
        "key": "check_finanzdaten",
        "label": "Haushaltsdaten",
        "description": "Neue Jahresabschlüsse, Teilhaushalts-Pläne und Prüfberichte aus dem Anlagenbestand; ruft die Ingest-Skripte von Vollzug, Satzung, Gebühren und Wirtschaftsplänen, sobald ein neues Dokument da ist — plus Hinweis, wenn ein Jahrgang ausbleibt.",
        # Bestandsgesteuert, nicht kalendergesteuert: Der Takt bestimmt nur,
        # wie schnell ein neuer Jahrgang auf der Seite steht (s. Skript-Kopf).
        #
        # AM 03.09.2026 IN DER PROD-CRONTAB NACHGESEHEN — vorher stand hier
        # („alle zwei Wochen, sonntags 4:30 Uhr") eine Angabe, die nie zur
        # Wirklichkeit gehört hat, und im Kommentar daneben die Behauptung, der
        # Job laufe nur auf dev. Beides falsch: Er steht auf **Prod** und
        # nirgends sonst, als `0 6 * * 0`. Auf der Dev-VM gibt es ihn gar nicht.
        #
        # Die Lehre daran ist die Datei selbst: Was hier steht, ist eine KOPIE
        # der crontab, und eine Kopie wird nur dann nicht zur Lüge, wenn jemand
        # nachsieht. Wer den Takt ändert, sieht auf dem Server nach — er rät
        # ihn nicht aus dem Kommentar darüber ab.
        #
        # Sichtbar wurde die Abweichung erst über die Logdateien: `weekly_enrich`
        # (0 3 * * 0) hat am 30.08. geschrieben, `check_finanzdaten.log` gibt es
        # gar nicht. Der Eintrag ist also jünger als letzter Sonntag und feuert
        # zum ersten Mal am kommenden.
        "schedule": "sonntags 6:00 Uhr",
        # Eine Woche plus Puffer, wie bei `render_plaene`. Die vorherigen
        # 16 Tage hätten zu einem zweiwöchigen Takt gepasst, den es nicht gibt:
        # Die Ampel hätte eine Woche Stillstand für normal gehalten.
        "max_age_h": 8 * 24,
    },
    {
        "key": "check_beteiligungsbericht",
        "label": "Beteiligungsbericht",
        "description": "Lädt die Beteiligungsberichte von oldenburg.de und liest Gesellschaften, Aufsichtsorgane und Kennzahlen daraus.",
        # Der zweite Cron des Haushalts-Bereichs, und der einzige, der selbst
        # herunterlädt. Bestandsgesteuert wie check_finanzdaten — der Takt
        # bestimmt nur, wie schnell ein neuer Bericht auf der Seite steht, und
        # die Quelle erscheint einmal im Jahr.
        #
        # Ebenfalls am 03.09.2026 nachgesehen: `30 6 * * 0` auf Prod, also
        # WÖCHENTLICH und nicht alle vier Wochen. Die Ampel misst „ist der Job
        # gelaufen", nicht „gab es etwas zu tun" — ein Lauf, der nichts findet,
        # zählt trotzdem.
        "schedule": "sonntags 6:30 Uhr",
        "max_age_h": 8 * 24,
    },
    {
        "key": "archive_statistik",
        "label": "Statistik-Archiv",
        "description": "Sichert Jahrbuch-Tabellen, Open-Data-Dateien und die KFA-Tabellen des Landes versioniert unter data/archiv/ — bevor die nächste Ausgabe sie überschreibt.",
        # Täglich, obwohl sich täglich nichts ändert: Die Quellen aktualisieren
        # in Schüben (29 Open-Data-Datensätze am 19.06.2026, 20 am 14.07.2026),
        # und weil es kein Archiv gibt, ist Vorlauf der einzige Puffer. Ein Lauf
        # ohne Änderung kostet bedingte Abrufe und praktisch keine Bytes.
        "schedule": "täglich 4 Uhr",
        "max_age_h": 30,
    },
    {
        "key": "weekly_enrich",
        "label": "Wöchentliche Anreicherung",
        "description": "Entitäten, Geocoding, Embeddings, Rückblicke, Interessantheit und Tragweite in Tranchen.",
        "schedule": "sonntags 3 Uhr",
        "max_age_h": 8 * 24,
    },
    {
        "key": "remind_setup",
        "label": "Erinnerung an die Einrichtung",
        "description": "Einmalige Service-Mail an Konten, die den Einrichtungs-Assistenten angefangen und nicht beendet haben.",
        "schedule": "täglich 11 Uhr",
        "max_age_h": 30,
    },
    {
        "key": "backup_db",
        "label": "Datenbank-Backup",
        "description": "Nächtliche Sicherung aller Datenbanken, der .env, der crontab und unersetzlicher Dateien, gespiegelt auf die Storage Box.",
        "schedule": "täglich 3 Uhr",
        "max_age_h": 30,
    },
    {
        "key": "speicherfristen",
        "label": "Speicherfristen",
        "description": "Löscht Recherchen von Konten ohne Einwilligung ins Speichern sieben "
                       "Tage nach ihrem letzten Stand (Datenschutzerklärung, "
                       "Store.DEEP_JOB_FRIST_TAGE), und Kopien von Antworten, die in keinem "
                       "gespeicherten Gespräch stehen, nach 24 Stunden "
                       "(Store.qa_answer_records_expired).",
        "schedule": "täglich 4:40 Uhr",
        "max_age_h": 30,
    },
    {
        "key": "person_lock",
        "label": "Personensperre",
        "description": "Hält Personen, die der gesammelten Darstellung widersprochen haben, aus den "
                       "Daten heraus: bereinigt, was ein Import, der nächtliche Abgleich oder ein "
                       "zurückgespieltes Backup wieder hereingebracht hat. Meldet, wenn die Liste "
                       "fehlt (scripts/person_lock.py enforce).",
        "schedule": "täglich 4:50 Uhr",
        "max_age_h": 30,
    },
    {
        "key": "check_wahltermine",
        "label": "Wahltermine der Stadt",
        "description": "Vergleicht den Terminkalender des Votemanagers mit kommunalwahl/wahlen/ — "
                       "meldet eine Wahl, die wir nicht kennen, und eine Wahl-Id, die endlich da ist "
                       "(oder kurz vor dem Wahltag immer noch fehlt).",
        "schedule": "täglich 6:15 Uhr",
        "max_age_h": 30,
    },
    {
        "key": "check_herzschlag",
        "label": "Herzschlag",
        "description": "Meldet Jobs, die nicht mehr laufen, einen vollen Datenträger, "
                       "auffällige Registrierungen und Verstöße gegen die Datenregeln "
                       "(council/datenpruefung.py); zieht wöchentlich die "
                       "Wegwerf-Liste nach. Ein Job, der gar nicht startet, "
                       "stürzt auch nicht ab — und Konten, die ihre Adresse nie "
                       "bestätigen, lösen keine einzige Mail aus.",
        "schedule": "täglich 6:30 Uhr",
        "max_age_h": 30,
    },
]

BY_KEY = {j["key"]: j for j in JOBS}


def zustand(job: dict, letzter: dict | None,
            jetzt: datetime | None = None) -> tuple[str, float | None]:
    """Wie steht dieser Job da? ``(zustand, alter_in_stunden)``.

    Vier Zustände, und der interessanteste ist ``stale``:

    * ``ok``      — lief zuletzt erfolgreich und rechtzeitig.
    * ``error``   — der letzte Lauf ist abgestürzt. Dafür kam schon eine Mail
                    aus ``run_guarded``; hier steht er der Vollständigkeit halber.
    * ``stale``   — er lief LÄNGER NICHT als erwartet. Das ist der Fall, für den
                    es sonst gar keine Meldung gibt: Ein Job, der gar nicht
                    startet, stürzt auch nicht ab.
    * ``unknown`` — noch kein einziger Lauf verzeichnet.
    * ``pausiert`` — absichtlich abgeschaltet (Feld ``pausiert`` in ``JOBS``).
                    Sein Schweigen ist der gewollte Zustand und kein Befund.

    Steht bewusst HIER und nicht im Admin-Router: Seit 09/2026 fragt auch
    ``scripts/check_herzschlag.py`` danach, und zwei Fassungen derselben Regel
    liefen unweigerlich auseinander — die Ampel im Panel zeigte dann etwas
    anderes als die Mail.
    """
    if job.get("pausiert"):
        # Zuerst, noch vor „noch kein Lauf": Ein pausierter Job SOLL schweigen.
        # Die Ampel darf daraus keinen Ausfall machen, sonst kommt jeden Tag
        # eine Mail über einen Zustand, den jemand absichtlich hergestellt hat.
        return "pausiert", None
    if not letzter:
        return "unknown", None
    jetzt = jetzt or datetime.utcnow()
    alter = None
    try:
        alter = round((jetzt - datetime.fromisoformat(letzter["started_at"]))
                      .total_seconds() / 3600, 1)
    except (ValueError, TypeError, KeyError):
        alter = None
    if letzter.get("status") == "error":
        return "error", alter
    if alter is not None and alter > job["max_age_h"]:
        return "stale", alter
    return "ok", alter
