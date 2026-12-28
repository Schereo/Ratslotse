"""Warteschlange und harte Grenzen für Benachrichtigungen (Design 30a).

Bis hierher schickte jeder Anlass direkt los, sobald er etwas fand. Bei mehreren
Gremien-Abos konnten daraus an einem Sitzungstag beliebig viele Meldungen
werden, und ein Beschluss um 22:40 Uhr klingelte um 22:40 Uhr.

30a stellt vier Grenzen über *alle* Anlässe. Zwei davon sind hier zu Hause:

* **Höchstens zwei am Tag.** Pro Person, nicht pro Anlass. Fällt mehr an, wird
  gebündelt statt gestapelt — die letzte freie Zustellung des Tages nimmt alles
  Übrige als eine Nachricht mit. Nichts geht verloren, nichts wird zur Flut.
  Ausnahme sind die **termingebundenen** Anlässe (s. ``TERMINGEBUNDEN``): Sie
  haben ihren eigenen Vorrat von zwei am Tag.
* **Nachtruhe 21–7 Uhr.** Ratssitzungen enden regelmäßig nach 22 Uhr. Was danach
  entschieden wird, wartet bis zum Morgen — nichts im Rat ist so dringend, dass
  es jemanden weckt.

Die beiden anderen Grenzen stehen nicht hier, sondern in der Bauweise:
*nie ohne Ereignis* (es gibt schlicht keine Funktion, die ohne Ratsvorgang
einreiht) und *jede Mitteilung landet auf einer echten Seite* — ``url`` ist ein
Pflichtfeld, kein Vorgabewert auf die Startseite.

Ablauf: Die Cron-Jobs **reihen ein** (``einreihen``) und stoßen am Ende ihres
Laufs die **Zustellung** an (``zustellen``). Damit braucht es keinen eigenen
Cron-Eintrag: ``check_committees`` läuft um 7 Uhr und leert damit genau dann,
was die Nacht über liegen geblieben ist.
"""
from __future__ import annotations

import logging
import os
import uuid
from datetime import datetime, timedelta, UTC
from zoneinfo import ZoneInfo

logger = logging.getLogger("kern.notify")

#: Für Links in E-Mails — dort ist ein App-Pfad allein wertlos.
APP_BASE_URL = os.environ.get("APP_BASE_URL", "https://ratslotse.de").rstrip("/")

# Ortszeit ist maßgeblich: „nichts zwischen 21 und 7 Uhr" meint 21 Uhr in
# Oldenburg, nicht in UTC. Gespeichert wird trotzdem UTC (wie überall sonst).
ZONE = ZoneInfo("Europe/Berlin")

NACHTRUHE_AB = 21   # ab 21:00 Ortszeit geht nichts mehr raus
NACHTRUHE_BIS = 7   # … bis 7:00 Ortszeit
TAGESGRENZE = 2     # höchstens zwei Zustellungen pro Person und Tag

#: Anlässe aus 30a/B. Der Schlüssel steht so in der Warteschlange und in den
#: Schaltern der Einstellungs-Seite.
N1_TAGESORDNUNG = "n1_tagesordnung"
#: Unter-Option von N1 (Tims Wunsch 26.08.2026): „Ich möchte zwar die
#: Tagesordnung bekommen, aber nicht über jede Änderung informiert werden."
#: Greift nur, solange N1 selbst an ist — siehe ``gewuenscht``.
N1_AENDERUNG = "n1_aenderung"
N2_THEMA = "n2_thema"
N3_ERGEBNIS = "n3_result"
N4_VORGANG = "n4_vorgang"
#: Where all followed matters stand together (``followed-vorgaenge.tsx``).
ALLE_VORGAENGE = "/topics#vorgaenge"
N5_VORABEND = "n5_vorabend"
N6_WOCHE = "n6_woche"
#: „Neu bei Ratslotse" — die Highlights eines Releases (``kern/releases.py``).
#: Der einzige Anlass, der nicht aus dem Rat kommt, sondern von uns; deshalb
#: geht er auch nur von Hand raus (Admin-Panel), nie aus einem Cron.
N7_NEWS = "n7_news"
#: Jemand lädt dich zu einer gemeinsamen Notiz ein (Schalter ``notizen-teilen``).
#: Kein Ratsvorgang, sondern eine Person, die wartet — deshalb ``wichtig``
#: (an der Tagesgrenze vorbei, nie in der Nachtruhe), sofort zugestellt
#: (``zustellen_an``) und per Mail auch bei ausgeschalteten Benachrichtigungen
#: (``IMMER_PER_MAIL``, Tims Entscheidung 24.11.2026) — abbestellen lässt sie
#: sich nur über ihren eigenen Schalter.
N8_NOTIZ_EINLADUNG = "n8_note_invite"
#: Der Bericht vom Abend einer Ratssitzung (``council/session_highlight.py``,
#: Schalter ``sitzungsbericht``): das Wichtigste und alle behandelten Punkte,
#: aus der Live-Übertragung, für alle mit Abo auf das Gremium. Höchstens
#: einmal je Sitzung, also etwa einmal im Monat.
N9_SITZUNGSBERICHT = "n9_session_report"

#: Anlässe, die an einen Termin gebunden sind: Kommen sie einen Tag später, sind
#: sie nicht verspätet, sondern wertlos — die Sitzung hat dann stattgefunden.
#: Sie bekommen deshalb einen eigenen Vorrat von ``TAGESGRENZE`` Zustellungen am
#: Tag (Tims Wunsch 17.08.2026: „die Morgen-Erinnerung soll immer am Vortag
#: kommen, egal wie viele Meldungen es schon gab"). Vorher teilten sie sich
#: einen Topf mit allem anderen — und weil der Vorabend-Lauf um 18 Uhr der
#: letzte des Tages ist, verlor die Erinnerung diesen Wettlauf regelmäßig: Am
#: 16.08.2026 lag sie ab 18 Uhr fertig da und ging erst am nächsten Morgen
#: raus, am Sitzungstag selbst.
#:
#: Es bleibt bei einem *eigenen* Topf statt bei „gar keine Grenze": Ein
#: Sitzungsabend mit drei Gremien soll nicht drei Erinnerungen einzeln
#: schicken — ab der dritten wird auch hier gebündelt.
TERMINGEBUNDEN = frozenset({N5_VORABEND})

#: Vorgaben für ein neues Konto ohne besondere Rolle (Tims Entscheidung
#: 06.09.2026). Bis dahin galt 30a/B: N1–N4 an, N5/N6 aus — und auf Prod
#: gemessen (Sept. 2026) machten die Tagesordnungs-Meldungen 41 % aller Posten
#: aus, getrieben von Konten mit im Mittel neun Gremien-Abos, während der
#: Wochenüberblick bei fast allen aus war. Jetzt umgekehrt: Die Tagesordnung
#: je Gremium bekommt nur, wer sie **ausdrücklich** einschaltet; der
#: Wochenüberblick kommt ab Werk. Ein Abo ohne Sofort-Meldung ist kein
#: Widerspruch — das Gremium steht in der Ratswoche und im Wochenbrief.
#:
#: ``N1_AENDERUNG`` bleibt an: Es ist die Unter-Option von N1 und wirkt nur,
#: wenn N1 an ist (``NOTIFY_PARENT``). Wer N1 einschaltet, soll die
#: Änderungen mitbekommen, ohne einen zweiten Schalter suchen zu müssen.
NOTIFY_DEFAULTS: dict[str, bool] = {
    N1_TAGESORDNUNG: False,
    N1_AENDERUNG: True,
    N2_THEMA: True,
    N3_ERGEBNIS: True,
    N4_VORGANG: True,
    N5_VORABEND: False,
    N6_WOCHE: True,
    # Ein paar Mal im Jahr, und es ist die einzige Gelegenheit, von einem
    # neuen Feature zu erfahren, ohne selbst nachzusehen. Ab Werk an; wer sie
    # nicht will, hat hier den Schalter (Tims Entscheidung 07.09.2026).
    N7_NEWS: True,
    N8_NOTIZ_EINLADUNG: True,
    # Einmal im Monat und nur für die, die den Rat abonniert haben — und es
    # ist die erste Nachricht darüber, was entschieden wurde: Das Protokoll
    # (N3) kommt Wochen später.
    N9_SITZUNGSBERICHT: True,
}

#: Was ein Ratsmandat (Recht ``mandate``, siehe kern/roles.py) an den
#: Vorgaben ändert: alles Abonnierte sofort. Wer im Rat sitzt, will die
#: Tagesordnung jedes Gremiums, das er abonniert hat — auch bei zehn Abos.
NOTIFY_DEFAULTS_MANDATE: dict[str, bool] = {
    N1_TAGESORDNUNG: True,
}

#: Die Vorgaben VOR dem 06.09.2026 — für die Stempelung der Bestandskonten
#: (``Store._notify_vorgaben_einfrieren``): Wer damals nichts angefasst hat,
#: soll weiter genau das bekommen, was er bis dahin bekam.
NOTIFY_DEFAULTS_BIS_2026_09: dict[str, bool] = {
    N1_TAGESORDNUNG: True,
    N6_WOCHE: False,
}


def vorgaben_fuer(store, owner_id: int) -> dict[str, bool]:
    """Die Vorgaben dieses Kontos — nach Rolle, nicht nach Rollenname.

    Geprüft wird das Recht ``mandate`` (kern/roles.py), so wie überall sonst
    gegen Rechte und nie gegen ``role == "council_member"``. Ein Store-Double
    ohne Rollen-Abfrage bekommt die Vorgaben des Normalfalls.
    """
    from kern.roles import permissions_for

    try:
        rollen = store.get_web_user_roles(owner_id)
    except AttributeError:
        rollen = []
    vorgaben = dict(NOTIFY_DEFAULTS)
    if "mandate" in permissions_for(rollen):
        vorgaben.update(NOTIFY_DEFAULTS_MANDATE)
    return vorgaben

#: Beschriftungen für die Einstellungs-Seite (30a/E) — hier, damit Backend und
#: Oberfläche dieselbe Liste benutzen und keine Art vergessen wird.
NOTIFY_LABELS: dict[str, tuple[str, str]] = {
    N1_TAGESORDNUNG: ("Tagesordnung in meinen Gremien",
                      "Sobald ein abonniertes Gremium seine Tagesordnung veröffentlicht"),
    N1_AENDERUNG: ("Änderungen an Tagesordnungen",
                   "Wenn sich eine schon gemeldete Tagesordnung kurz vor der Sitzung noch einmal ändert"),
    N2_THEMA: ("Meine Themen auf einer Tagesordnung",
               "Wenn ein Thema von dir auf den Tisch kommt — auch in Gremien ohne Abo"),
    N3_ERGEBNIS: ("Ergebnisse zu meinen Themen",
                  "Wenn der Rat entschieden hat. Kommt mit dem Protokoll, oft erst Wochen später"),
    N4_VORGANG: ("Verfolgte Vorgänge",
                 "Neue Stationen einer Vorlage, der du folgst — endet automatisch"),
    N5_VORABEND: ("Erinnerung am Vorabend",
                  "18 Uhr, wenn morgen etwas ansteht"),
    N6_WOCHE: ("Wochenüberblick",
               "Sonntag 18 Uhr, alles in einer Nachricht"),
    N7_NEWS: ("Neu bei Ratslotse",
              "Was eine neue Version bringt — ein paar Mal im Jahr, per Mail auch dann, "
              "wenn die übrigen Benachrichtigungen aus sind"),
    N8_NOTIZ_EINLADUNG: ("Einladungen zu gemeinsamen Notizen",
                         "Wenn dich jemand einlädt, eine Notiz gemeinsam zu schreiben — per Mail auch dann, "
                         "wenn die übrigen Benachrichtigungen aus sind"),
    N9_SITZUNGSBERICHT: ("Bericht nach der Ratssitzung",
                         "Am Abend oder am Morgen danach, wenn du den Rat abonniert hast: "
                         "was entschieden wurde, vorläufig aus der Live-Übertragung"),
}

#: Anlässe hinter einem Feature-Schalter: Ihr Schalter in den Einstellungen
#: erscheint erst, wenn das Feature an ist.
NOTIFY_FEATURE: dict[str, str] = {
    N8_NOTIZ_EINLADUNG: "notizen-teilen",
    N9_SITZUNGSBERICHT: "sitzungsbericht",
}


#: Unter-Optionen: Anlass → übergeordneter Anlass. Eine Unter-Option wirkt nur,
#: solange ihr Elternteil an ist — wer „Tagesordnung in meinen Gremien"
#: abschaltet, bekommt auch keine Änderungs-Meldungen dazu, egal wie der
#: Unter-Schalter steht. Die Einstellungs-Seite rückt sie entsprechend ein.
NOTIFY_PARENT: dict[str, str] = {
    N1_AENDERUNG: N1_TAGESORDNUNG,
}


#: Unter welcher Überschrift ein Anlass in den Einstellungen steht. Zehn
#: Schalter in einer Liste las niemand durch; gegliedert nach dem Zeitpunkt
#: findet man den gemeinten. Die Reihenfolge ist die von ``NOTIFY_DEFAULTS``.
NOTIFY_GROUP: dict[str, str] = {
    N1_TAGESORDNUNG: "Vor der Sitzung",
    N1_AENDERUNG: "Vor der Sitzung",
    N2_THEMA: "Vor der Sitzung",
    N5_VORABEND: "Vor der Sitzung",
    N3_ERGEBNIS: "Nach der Sitzung",
    N9_SITZUNGSBERICHT: "Nach der Sitzung",
    N4_VORGANG: "Auf dem Laufenden",
    N6_WOCHE: "Auf dem Laufenden",
    N7_NEWS: "Auf dem Laufenden",
    N8_NOTIZ_EINLADUNG: "Auf dem Laufenden",
}


#: What the settings show for a kind: ``(when, title, body)``. ``when`` is the
#: line under the switch label, title and body are a real message, composed
#: once by the functions that send it (N1 to N5 and N9: the parking fees of
#: December 2026 and the public baths of October). Whoever changes how a
#: message reads changes its sample here.
NOTIFY_SAMPLE: dict[str, tuple[str, str, str]] = {
    N1_TAGESORDNUNG: (
        "Sobald sie veröffentlicht ist",
        "Verkehrsausschuss: Tagesordnung ist da",
        "Vergünstigtes Monatsticket für Oldenburg-Pass-Inhaber · Parkgebühren in Oldenburg erhöhen · "
        "Abknickende Vorfahrt Rauhehorst/Brookweg"),
    N1_AENDERUNG: (
        "Wenn sich danach noch etwas ändert",
        "Verkehrsausschuss: Tagesordnung geändert",
        "Ein Punkt ist neu."),
    N2_THEMA: (
        "Auch in Gremien ohne Abo",
        "Parken: am 14. Dezember im Verkehrsausschuss",
        "17:00 Uhr: Parkgebühren in Oldenburg erhöhen"),
    N5_VORABEND: (
        "Um 18 Uhr",
        "14. Dezember, 17:00 Uhr: Verkehrsausschuss tagt",
        "Vergünstigtes Monatsticket für Oldenburg-Pass-Inhaber · Parkgebühren in Oldenburg erhöhen"),
    N3_ERGEBNIS: (
        "Mit dem Protokoll, oft Wochen später",
        "Städtischen Bäderbetrieb in einer Gesellschaft bündeln: angenommen",
        "Im Rat am 26. Oktober 2026 angenommen (mehrheitlich, 4 dagegen)."),
    N9_SITZUNGSBERICHT: (
        "Kurz danach, wenn du den Rat abonniert hast",
        "Aus dem Rat: Parkgebühren und Grundschulessen werden teurer",
        "Parkgebühren: In allen 3 Parkzonen steigen die Gebühren um 5 Cent je Viertelstunde."),
    N4_VORGANG: (
        "Bei jedem neuen Termin",
        "Parkgebühren ab Februar 2027 erhöhen: Rat am 21. Dezember",
        "Zu einem Vorgang, den du verfolgst, gibt es Neues."),
    N6_WOCHE: (
        "Sonntags um 18 Uhr",
        "Diese Woche: 3 Beschlüsse zu deinen Themen",
        "Diese Woche gibt es 3 Beschlüsse zu deinen Themen: 2 angenommen, 1 vertagt."),
    N7_NEWS: (
        "Ein paar Mal im Jahr",
        "Neu bei Ratslotse: Das Erklär-Update",
        "Lotti erklärt dir, was du siehst · Mein Viertel · Ideen aus anderen Städten"),
    N8_NOTIZ_EINLADUNG: (
        "Wenn dich jemand einlädt",
        "Kim lädt dich zu einer gemeinsamen Notiz ein",
        "Kim lädt dich ein, gemeinsam eine Notiz zu „Parkgebühren in Oldenburg erhöhen“ zu schreiben."),
}


#: Zustellweg „gar nicht". Wer das wählt, hört von Ratslotse nichts mehr —
#: keine Meldung, kein Bündel, keine Erinnerung. Ausnahme: die Release-
#: Ankündigung (``IMMER_PER_MAIL``).
KANAL_AUS = "off"

#: Anlässe, die per Mail kommen, egal welchen Zustellweg das Konto gewählt hat
#: — abschaltbar nur einzeln (der Schalter bleibt in den Einstellungen dafür
#: bedienbar). Tims Entscheidung 08.11.2026: Die Ankündigung einer neuen
#: Version kommt ein paar Mal im Jahr, und genau die, die sonst nichts
#: bekommen, sollen von ihr hören. Ihre Fußzeile sagt das und verlinkt den
#: Schalter (``kern.digest_email``).
IMMER_PER_MAIL = (N7_NEWS, N8_NOTIZ_EINLADUNG)


def kanal_fuer(kanal: str | None, art: str | None) -> str | None:
    """Der Zustellweg für diesen Anlass: bei ``IMMER_PER_MAIL`` mit Mail."""
    if art not in IMMER_PER_MAIL:
        return kanal
    return {KANAL_AUS: "email", "push": "both", None: "email", "": "email"}.get(kanal, kanal)


def zustellung_aus(store, owner_id: int) -> bool:
    """Hat dieses Konto Benachrichtigungen ganz abgeschaltet?"""
    try:
        return store.get_delivery_channel(owner_id) == KANAL_AUS
    except AttributeError:
        # Ältere/abgespeckte Store-Doubles in Tests kennen die Abfrage nicht.
        # Im Zweifel weiterschicken: Ein Fehler hier darf niemanden versehentlich
        # stumm stellen — die Umkehrung wäre der teurere Irrtum.
        return False


def konto_aktiv(store, owner_id: int) -> bool:
    """Darf das Konto überhaupt Post bekommen (``status = 'active'``)?"""
    try:
        return store.is_owner_active(owner_id)
    except AttributeError:
        # Store-Doubles in Tests kennen die Abfrage nicht — wie bei
        # ``zustellung_aus``: im Zweifel nicht stumm stellen.
        return True


def gewuenscht(store, owner_id: int, art: str) -> bool:
    """Will dieses Konto diesen Anlass? Unbekannte Arten gelten als gewünscht —
    ein neuer Anlass soll nicht versehentlich still sein.

    Der Zustellweg zählt mit: Bei ``off`` ist die Antwort für jeden Anlass nein.
    Die Prüfung gehört hierher und nicht erst in die Zustellung — sonst füllte
    sich die Warteschlange mit Meldungen, die nie jemand bekommt, und sie
    zählten gegen die Tagesgrenze. Wer sie später wieder anschaltet, bekäme
    dann eine Nachlieferung aus der Zeit, in der er ausdrücklich nichts wollte.
    """
    if zustellung_aus(store, owner_id) and art not in IMMER_PER_MAIL:
        return False
    prefs = store.get_notify_prefs(owner_id)
    vorgaben = vorgaben_fuer(store, owner_id)

    def an(a: str) -> bool:
        return bool(prefs.get(a, vorgaben.get(a, True)))

    # Unter-Optionen hängen an ihrem Elternteil: „Änderungen an Tagesordnungen"
    # ohne „Tagesordnung in meinen Gremien" ergäbe Meldungen über Änderungen an
    # etwas, das man nie bekommen hat.
    eltern = NOTIFY_PARENT.get(art)
    if eltern and not an(eltern):
        return False
    return an(art)


def _jetzt(jetzt: datetime | None = None) -> datetime:
    return (jetzt or datetime.now(UTC)).astimezone(UTC)


def naechstes_fenster(jetzt: datetime | None = None) -> datetime:
    """Frühester Zeitpunkt, zu dem zugestellt werden darf (UTC).

    Innerhalb der Nachtruhe ist das der kommende 7-Uhr-Morgen in Ortszeit,
    sonst der Moment selbst.
    """
    n = _jetzt(jetzt)
    lokal = n.astimezone(ZONE)
    if lokal.hour >= NACHTRUHE_AB:
        ziel = (lokal + timedelta(days=1)).replace(hour=NACHTRUHE_BIS, minute=0, second=0, microsecond=0)
    elif lokal.hour < NACHTRUHE_BIS:
        ziel = lokal.replace(hour=NACHTRUHE_BIS, minute=0, second=0, microsecond=0)
    else:
        return n
    return ziel.astimezone(UTC)


def ist_nachtruhe(jetzt: datetime | None = None) -> bool:
    lokal = _jetzt(jetzt).astimezone(ZONE)
    return lokal.hour >= NACHTRUHE_AB or lokal.hour < NACHTRUHE_BIS


def _tag(zeitpunkt: datetime) -> str:
    """Kalendertag in Ortszeit — die Bezugsgröße der Tagesgrenze."""
    return zeitpunkt.astimezone(ZONE).date().isoformat()


def ist_app_pfad(url: str) -> bool:
    """Zeigt diese Adresse auf eine Seite *dieser* App?

    ``//fremde.example`` und ``https://…`` sind für den Browser Ziele außerhalb;
    der Tap-Handler der App (``lib/push.ts``) navigiert ausschließlich zu
    Pfaden, die mit einem einzelnen Schrägstrich beginnen.
    """
    return bool(url) and url.startswith("/") and not url.startswith("//")


def einreihen(store, owner_id: int, kind: str, title: str, html: str, url: str,
              jetzt: datetime | None = None, push_text: str | None = None,
              wichtig: bool = False) -> int:
    """Eine Benachrichtigung in die Warteschlange legen. Gibt ihre id zurück.

    ``wichtig`` lässt die Meldung an der Tagesgrenze vorbei (Tims Regel
    06.09.2026: „wenn es was Spannendes gibt, wollen wir die Leute auch
    informieren"). Sie wird trotzdem nie in der Nachtruhe zugestellt und zählt
    für die übrigen Meldungen des Tages mit — sie umgeht die Grenze, sie hebt
    sie nicht auf. Wer sie setzt, hat eine **Tragweite gemessen**
    (``CouncilStore.TOP_MINDEST``), keinen Bauch befragt.

    ``url`` ist Pflicht (Grenze 4): Antippen muss den Beschluss oder die
    Tagesordnung öffnen, nie nur die Startseite. Und es muss ein **App-Pfad**
    sein: Der Tap-Handler in ``lib/push.ts`` navigiert nur zu Adressen, die mit
    ``/`` beginnen — eine externe Ratsinfo-URL lässt ihn wortlos nichts tun,
    die App bleibt auf der Startseite stehen. Genau so ist es N1 und N2
    passiert; die Prüfung hier ist die Lehre daraus.
    """
    if not url:
        raise ValueError("Jede Benachrichtigung braucht ein Ziel (30a, Grenze 4).")
    if not ist_app_pfad(url):
        raise ValueError(
            f"Ziel muss ein App-Pfad sein (mit / beginnend), war: {url!r}. "
            "Externe Links gehören in den Meldungstext, nicht ins Tap-Ziel."
        )
    # Gesperrte und unbestätigte Konten bekommen keine Post; eingereiht
    # blieben ihre Meldungen für immer liegen (die Zustellung fasst nur
    # aktive Konten an). Die Zustellung räumt Altbestand zusätzlich weg.
    if not konto_aktiv(store, owner_id):
        return 0
    # Abgeschaltete Anlässe gar nicht erst einreihen — sonst zählten sie
    # gegen die Tagesgrenze, ohne je zugestellt zu werden.
    if not gewuenscht(store, owner_id, kind):
        return 0
    n = _jetzt(jetzt)
    return store.enqueue_notification(
        owner_id=owner_id, kind=kind, title=title, body_html=html, url=url,
        created_at=n.isoformat(timespec="seconds"),
        deliver_after=naechstes_fenster(n).isoformat(timespec="seconds"),
        push_text=push_text, wichtig=wichtig,
    )


def _buendel(posten: list[dict]) -> tuple[str, str, str, str]:
    """Aus mehreren Fälligen eine Nachricht machen (titel, html, url, push_text).

    Das Tap-Ziel ist bewusst die Übersicht: Ein Bündel hat mehrere Ereignisse,
    also kann es nicht auf eine einzelne Seite zeigen — „Heute" listet sie alle.
    Nur verfolgte Vorgänge stehen dort nicht; ein Bündel allein aus ihnen führt
    zu ihrer Liste.
    Die Mail selbst baut ``digest_email.buendel``: volle Inhalte je Abschnitt
    statt einer nackten Linkliste. Der Push-Text bleibt trotzdem die Titelzeile
    der Posten — die Vorschau soll die Sachen nennen, nicht den Einleitungssatz
    der Mail.
    """
    from kern import digest_email

    title = f"{len(posten)} Neuigkeiten aus dem Rat"
    push_text = " · ".join(p["title"] for p in posten)
    if len(push_text) > 180:
        push_text = push_text[:179] + "…"
    ziel = ALLE_VORGAENGE if all(p["kind"] == N4_VORGANG for p in posten) else "/dashboard"
    return title, digest_email.buendel(posten), ziel, push_text


def zustellen(store, jetzt: datetime | None = None, stats: dict | None = None) -> int:
    """Fällige Benachrichtigungen ausliefern — unter den Grenzen aus 30a/C.

    Gibt die Zahl der tatsächlich verschickten Nachrichten zurück (ein Bündel
    zählt als eine). Alles, was heute nicht mehr durchpasst, bleibt in der
    Warteschlange und kommt morgen im Bündel mit. Was gar nicht rausging (etwa
    weil der Mailversand streikt), bleibt liegen und wird erneut versucht —
    siehe ``_zustellen_fuer``.
    """
    n = _jetzt(jetzt)
    if ist_nachtruhe(n):
        return 0

    heute = _tag(n)
    jetzt_iso = n.isoformat(timespec="seconds")
    verschickt = 0
    for owner_id in store.owners_with_due_notifications(jetzt_iso):
        # Ein Konto darf den Lauf nicht abbrechen. Vorher riss ein einzelner
        # Fehler (kaputter Datensatz, Ausfall beim Versand) alle nachfolgenden
        # Konten mit — die bekamen an diesem Tag gar nichts mehr.
        try:
            verschickt += _zustellen_fuer(store, owner_id, heute, jetzt_iso)
        except Exception:   # noqa: BLE001 — bewusst breit, s. o.
            logger.exception("Zustellung für Konto %s fehlgeschlagen", owner_id)

    if stats is not None:
        stats["Zugestellte Benachrichtigungen"] = verschickt
    return verschickt


def zustellen_an(store, owner_id: int, jetzt: datetime | None = None) -> int:
    """Die fälligen Meldungen EINES Kontos ausliefern — für Anlässe, die eine
    Person auslöst (eine Einladung), statt bis zum nächsten Cron-Lauf zu
    warten. Dieselben Grenzen wie ``zustellen``."""
    n = _jetzt(jetzt)
    if ist_nachtruhe(n):
        return 0
    return _zustellen_fuer(store, owner_id, _tag(n), n.isoformat(timespec="seconds"))


def _zustellen_fuer(store, owner_id: int, heute: str, jetzt_iso: str) -> int:
    """Die fälligen Meldungen *eines* Kontos. Gibt die Zahl der Zustellungen zurück."""
    owner = store.get_owner_delivery(owner_id)
    if not owner:
        # Gesperrt, unbestätigt oder gelöscht: ``get_owner_delivery`` liefert
        # nur aktive Konten. Vorher blieben die Posten dann einfach liegen —
        # ohne Versuchszähler, also für immer, und jeder Lauf fand sie wieder.
        weg = store.drop_pending_notifications(owner_id)
        if weg:
            logger.info("owner %s ist nicht aktiv — %d wartende Meldung(en) verworfen",
                        owner_id, weg)
        return 0
    # Abgeschaltet? Dann ist das hier nicht bloß ein leerer Versand, sondern
    # Altbestand: Meldungen, die vor dem Abschalten eingereiht wurden. Sie
    # werden verworfen statt dreimal vergeblich verschickt — sonst lägen sie
    # noch da, wenn jemand kurz darauf wieder einschaltet.
    if owner.get("delivery_channel") == KANAL_AUS:
        weg = store.drop_pending_notifications(owner_id, ausser=IMMER_PER_MAIL)
        if weg:
            logger.info("owner %s hat abgeschaltet — %d wartende Meldung(en) verworfen",
                        owner_id, weg)
        # Was bleibt, ist nur noch Post aus IMMER_PER_MAIL — die geht weiter.
    # A kind switched off since its message was queued: deleted, not skipped,
    # or it would arrive once the kind is switched on again.
    unwanted = tuple(kind for kind in store.pending_notification_kinds(owner_id)
                     if not gewuenscht(store, owner_id, kind))
    if unwanted:
        store.drop_pending_notifications(owner_id, kinds=unwanted)
    # Reservieren statt bloß lesen: Ein zweiter, gleichzeitiger Lauf sieht die
    # Posten dann nicht mehr und verschickt sie nicht ein zweites Mal.
    token = uuid.uuid4().hex
    offen = store.claim_due_notifications(owner_id, jetzt_iso, token)
    if not offen:
        return 0
    try:
        return _zustellen_reserviert(store, owner, owner_id, offen, heute, jetzt_iso)
    finally:
        store.release_notification_claim(token)


def _zustellen_reserviert(store, owner: dict, owner_id: int, offen: list[dict],
                          heute: str, jetzt_iso: str) -> int:
    """Die reservierten Posten eines Kontos unter den Grenzen aus 30a/C ausliefern."""
    from kern.delivery import deliver_message

    def _abschicken(posten_ids: list[int], html: str, title: str, url: str, gebuendelt: bool,
                    push_text: str | None = None, anlass: str | None = None) -> bool:
        """Einmal zustellen und das Ergebnis verbuchen.

        ``deliver_message`` schluckt Fehler und meldet über den Rückgabewert,
        welche Kanäle tatsächlich bedient wurden. Eine leere Liste heißt: Es ist
        **nichts** rausgegangen. Früher wurde trotzdem ``sent_at`` gesetzt — ein
        Resend-Ausfall ließ Meldungen also lautlos für immer verschwinden.
        """
        empfaenger = {**owner, "delivery_channel": kanal_fuer(owner.get("delivery_channel"), anlass)}
        channels = deliver_message(empfaenger, html, email_subject=title, push_url=url,
                                  push_text=push_text, anlass=anlass, store=store)
        if not channels:
            store.bump_notification_attempts(posten_ids)
            logger.warning("owner %s: Zustellung erfolglos, %d Meldung(en) bleiben in der "
                           "Warteschlange", owner_id, len(posten_ids))
            return False
        store.mark_notification_sent(posten_ids, jetzt_iso, bundled=gebuendelt)
        return True

    def _topf(posten: list[dict], schon: int, name: str) -> int:
        """Ein Kontingent abarbeiten: einzeln, solange Platz ist, Rest als Bündel.

        Wichtiges (``wichtig``-Marke aus ``einreihen``) geht vorweg und
        einzeln — auch wenn die Grenze schon erreicht ist. Es zählt danach
        mit: Zwei wichtige Meldungen am Morgen heißen, dass die dritte,
        gewöhnliche auf morgen wartet.
        """
        if not posten:
            return 0
        wichtige = [p for p in posten if p.get("wichtig")]
        posten = [p for p in posten if not p.get("wichtig")]
        n = 0
        for p in wichtige:
            if _abschicken([p["id"]], p["body_html"], p["title"], p["url"], False,
                           push_text=p.get("push_text"), anlass=p["kind"]):
                n += 1
                schon += 1
        if not posten:
            return n
        frei = TAGESGRENZE - schon
        if frei <= 0:
            logger.info("owner %s: Tagesgrenze (%s) erreicht, %d warten auf morgen",
                        owner_id, name, len(posten))
            return n
        # Passt alles einzeln? Sonst nimmt die letzte freie Zustellung den Rest
        # als ein Bündel mit — „ab der dritten wird gebündelt statt gestapelt".
        einzeln = posten if len(posten) <= frei else posten[: frei - 1]
        rest = posten[len(einzeln):]
        for p in einzeln:
            # Kurztext nur bei Einzelzustellung — ein Bündel baut seinen
            # eigenen Sammel-Text.
            if _abschicken([p["id"]], p["body_html"], p["title"], p["url"], False,
                           push_text=p.get("push_text"), anlass=p["kind"]):
                n += 1
        if rest:
            title, html, url, push_text = _buendel(rest)
            # Ein Bündel trägt Posten EINER Sorte, aber es ist EINE Mail —
            # im Protokoll steht es deshalb als `bundel`, nicht als die Sorte.
            if _abschicken([p["id"] for p in rest], html, title, url, True,
                           push_text=push_text, anlass="bundel"):
                n += 1
        return n

    # Zwei Kontingente statt einem. Ein Bündel enthält damit immer nur Posten
    # EINER Sorte — nur deshalb darf die Tagesgrenze je Sorte nach `kind`
    # zählen (ein gemischtes Bündel wäre in beiden Töpfen eine Zustellung).
    termin = [p for p in offen if p["kind"] in TERMINGEBUNDEN]
    uebrige = [p for p in offen if p["kind"] not in TERMINGEBUNDEN]
    schon_termin = store.notifications_sent_on(owner_id, heute, TERMINGEBUNDEN)
    schon_uebrige = store.notifications_sent_on(owner_id, heute, TERMINGEBUNDEN, ohne=True)
    return (_topf(termin, schon_termin, "termingebunden")
            + _topf(uebrige, schon_uebrige, "übrige"))
