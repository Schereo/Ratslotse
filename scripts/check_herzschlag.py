#!/usr/bin/env python3
"""Merkt, wenn ein Cron-Job aufhört zu laufen — und wenn die Platte vollläuft.

**Die Lücke.** ``run_guarded`` meldet einen Job, der ABSTÜRZT. Ein Job, der
gar nicht mehr STARTET, stürzt nicht ab: Er fehlt einfach. Sichtbar war das
bisher nur als Ampel im Admin-Panel — wer nicht hinsieht, merkt monatelang
nicht, dass die Protokolle seit Wochen nicht mehr geholt werden. Genau so
lag ``hebesatz_probe`` still (s. ``kern/dbfehler.py``).

Dieser Lauf dreht es um: Einmal am Tag prüft er alle Jobs gegen ihren
erwarteten Takt (``kern/jobs.py``) und meldet, was fehlt.

**Und die Registrierungen.** Dieselbe Lücke eine Etage höher: Die FYI-Mail an
die Admins geht erst raus, wenn jemand seine Adresse BESTÄTIGT hat. Ein Skript,
das tausend Konten anlegt und nie einen Link klickt, löst damit keine einzige
Mail aus. Der Herzschlag zählt deshalb einmal am Tag, wie viele Konten in 24
Stunden dazugekommen sind, wie viele davon unbestätigt blieben und wie oft die
Bremse oder der Wegwerf-Riegel zugeschlagen hat.

**Und den Speicherplatz.** Läuft die Platte voll, schlagen SQLite-Schreibvorgänge
fehl — und zwar als ``OperationalError: attempt to write a readonly database``
oder ``disk I/O error``. Das sieht wie ein Anwendungsfehler aus, und man sucht
tagelang am falschen Ende. Eine Zahl im Blick zu haben, kostet nichts.

**Und den Bestand** (Plan „Akte“, Phase 6). Ein Fehler in den Ratsdaten
stürzt nicht ab, er steht einfach da — die Antworten der Verwaltung lagen
wochenlang im Feld eines Ratsbeitrags, bevor eine Antwort es zeigte. Die
Regeln stehen in ``council/datenpruefung.py``; was über NEUE Zeilen urteilt,
schaut nur auf die Zeit seit dem letzten Herzschlag.

**Und das Ratsinformationssystem** (seit 11/2026). Ein Abruf, der läuft und
nichts findet, schweigt nicht — er meldet „0 Termine“, und das sieht keine der
Prüfungen oben. So blieb der Umzug des Ratsinfos unbemerkt. ``ratsinfo()``
fragt deshalb täglich von außen: Antwortet es wie gewohnt, und steht jede
Sitzung, die es verlinkt, auch im Bestand?

**Und hält die Wegwerf-Liste frisch** (seit 11/2026). Die Liste, nach der
Adressen keine Mail bekommen (``kern/disposable_email.py``), stand zwei Monate
still, weil sie nur von Hand nachgezogen wurde — das Konto vom 23.11.2026 kam
über einen Anbieter herein, den sie upstream längst führte. ``wegwerf_liste()``
zieht sie deshalb nach, sobald sie eine Woche alt ist, in eine Kopie unter
``data/``. Ebenso ``network_list()`` die Liste der Netzbetreiber
(``kern/ip_networks.py``), alle 30 Tage. Nur diese beiden Teile schreiben; das
gehört trotzdem hierher, weil er dieselbe Frage beantwortet („ist etwas still
veraltet?") und ohne eigene crontab-Zeile auskommt. Gemeldet wird erst, wenn
das Nachziehen einen Monat lang nicht gelingt.

**Was er NICHT auffängt**, und das gehört dazu: Stirbt der Cron-Dienst als
GANZES, stirbt dieser Lauf mit. Er merkt, dass EIN Job schweigt, nicht dass
alle schweigen. Dafür bräuchte es eine Prüfung von außerhalb der Maschine —
ein Anpinger auf ``/api/health`` etwa. Der ist hier bewusst nicht gebaut: Er
gehört nicht ins Repo, sondern auf einen zweiten Rechner.

**Gemeldet wird höchstens einmal am Tag**, weil der Lauf einmal am Tag
stattfindet — eine eigene Dämpfung braucht es nicht. Meldet er nichts, hat er
nichts gefunden; die Kennzahlen stehen trotzdem im Admin-Panel.

Cron (als Nutzer tim auf dem App-Server):
  30 6 * * * /home/<user>/app/.venv/bin/python /home/<user>/app/scripts/check_herzschlag.py
"""
from __future__ import annotations

import os
import shutil
import sys
from datetime import date, datetime
from pathlib import Path

WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL))

from kern.jobs import JOBS, zustand  # noqa: E402

#: Ab hier wird der Platz knapp. 10 % klingt viel, sind auf einer 40-GB-Platte
#: aber 4 GB — und ein Datenbank-Backup samt WAL braucht davon einen guten Teil.
PLATZ_WARNUNG_PROZENT = 10
#: Ab hier ist es dringend: Ein Schreibvorgang kann jederzeit scheitern.
PLATZ_ALARM_PROZENT = 5

#: Ab wie vielen neuen Konten in 24 Stunden es gemeldet wird. Gemessen auf Prod
#: (09/2026): etwa **eines pro Tag**, Spitze drei. Zehn liegt weit vom Alltag
#: weg und nah genug dran, dass eine Welle noch am selben Tag auffällt.
#:
#: Warum es das braucht: Die FYI-Mail an die Admins geht erst raus, wenn jemand
#: seine Adresse BESTÄTIGT hat. Ein Skript, das tausend Konten anlegt und nie
#: einen Link klickt, löst damit keine einzige Mail aus — es hinterlässt nur
#: tausend Zeilen, die niemand ansieht.
ANMELDUNGEN_ALARM = 10
#: Dieselbe Zahl für die unbestätigten darunter. Getrennt, weil genau sie den
#: Unterschied macht: 12 neue Konten nach einem Zeitungsartikel sind eine gute
#: Nachricht, 12 unbestätigte in derselben Nacht sind keine.
UNBESTAETIGT_ALARM = 10
#: Abgewiesene Registrierungen (Bremse + Wegwerf-Riegel) über gestern und
#: heute. Höher angesetzt: Hier abzuprallen ist folgenlos, die Zahl darf also
#: erst auffallen, wenn sie nach System aussieht. `duplicate_email` zählt
#: NICHT mit — wer sein Konto vergessen hat, ist kein Angriff.
ABWEISUNGEN_ALARM = 20
#: **Kostenalarm**: Ab diesem Betrag (USD) an Modellkosten am Vortag kommt
#: eine Mail (``LLM_TAGESKOSTEN_ALARM_USD``; 0 schaltet ihn ab). Anlass: das
#: Review vom 05.10.2026 — die Kontingente deckeln jedes Konto, aber nichts
#: sagte, wenn der Tag als GANZES aus dem Ruder lief (eine Schleife in einem
#: Cron, ein neues Feature ohne Bremse, ein teureres Modell).
#:
#: **Warum 5 $.** Gemessen ist ein gewöhnlicher Sonntag des Städtevergleichs
#: mit 1,62 $ (13.09.2026), und der stand damals für rund 70 % der
#: Modellkosten (``kern/jobs.py``) — ein ganzer Tag lag also grob bei 2–3 $.
#: Seit der Städtevergleich pausiert ist, liegt er darunter. 5 $ ist damit
#: gut das Doppelte des teuersten gewöhnlichen Tages: Ein Ausreißer fällt am
#: nächsten Morgen auf, der Alltag weckt niemanden. Nach den ersten Wochen
#: lohnt ein Blick ins Admin-Panel (*Kosten*), ob der Wert zum Alltag passt.
KOSTEN_ALARM_VAR = "LLM_TAGESKOSTEN_ALARM_USD"
KOSTEN_ALARM_VORGABE = 5.0
#: **Selbstprüfung still wirkungslos?** Fällt das Prüfer-Modell weg (ein
#: Preview-Modell, das OpenRouter abschaltet), liefert ``self_check.judge``
#: für JEDE Antwort „unknown“ — ohne Fehler, ohne Mail; im Panel sähe es aus
#: wie „nichts zu beanstanden“. Ab diesem Anteil „unknown“ unter den
#: Prüfer-Urteilen eines Tages wird gemeldet — und nur mit genug Urteilen,
#: damit nicht ein einzelner Zeitüberschreiter um 3 Uhr den Alarm auslöst.
#: Im Alltag ist „unknown“ der seltene Fall (Frist 20 s, p50 1,4 s).
PRUEFER_UNKNOWN_ANTEIL = 0.5
PRUEFER_MIN_URTEILE = 5
#: Ab diesem Alter (Tage) zieht der Herzschlag die Wegwerf-Liste nach. Upstream
#: kommen wöchentlich neue Anbieter dazu; täglich zu fragen brächte nichts.
WEGWERF_NACHZIEHEN_TAGE = 7
#: Ab diesem Alter ist es eine Meldung wert: Dann scheitert das Nachziehen seit
#: Wochen, und neue Anbieter kommen ungehindert durch.
WEGWERF_ALARM_TAGE = 30
#: Welche Gründe als Angriff zählen (s. `kern/store.SIGNUP_REJECTION_REASONS`).
ABWEISUNGSGRUENDE = ("rate_limit", "disposable_email")
#: Nur für die Mail — die Kennzahlen bleiben englisch.
ABWEISUNGS_LABEL = {
    "rate_limit": "Bremse",
    "disposable_email": "Wegwerf-Adresse",
    "duplicate_email": "Adresse schon vergeben",
}


def platz(pfad: Path) -> dict:
    """Freier Platz auf der Platte, auf der ``pfad`` liegt."""
    gesamt, _, frei = shutil.disk_usage(pfad)
    return {
        "frei_gb": round(frei / 1024**3, 1),
        "gesamt_gb": round(gesamt / 1024**3, 1),
        "frei_prozent": round(frei / gesamt * 100, 1) if gesamt else 0.0,
    }


def schweigende(store) -> list[tuple[dict, str, float | None]]:
    """Die Jobs, die nicht laufen wie erwartet — mit ihrem Zustand."""
    runs = store.job_runs(limit=500)
    letzte: dict[str, dict] = {}
    for r in runs:                       # neueste zuerst
        letzte.setdefault(r["job"], r)
    aus = []
    for job in JOBS:
        # Der Herzschlag selbst zählt nicht mit: Er läuft ja gerade.
        if job["key"] == "check_herzschlag":
            continue
        st, alter = zustand(job, letzte.get(job["key"]))
        if st in ("stale", "unknown"):
            aus.append((job, st, alter))
    return aus


def anmeldungen(store) -> dict:
    """Die Registrierungs-Signale des letzten Tages.

    ``created``/``unverified`` über die letzten 24 Stunden (Zeitstempel),
    ``abgewiesen`` über **gestern und heute** — die Abweisungen liegen nur als
    Tagessumme vor, ein 24-Stunden-Fenster gibt es dafür nicht. Die beiden
    Fenster sind also verschieden groß; die Mail sagt das auch so.
    """
    from datetime import timedelta

    from kern.store import today_utc

    frisch = store.signup_recent(24)
    # Der UTC-Tag, weil die Abweisungen so gezählt werden (kern.store.today_utc).
    gruende = store.signup_rejections_since((today_utc() - timedelta(days=1)).isoformat())
    return {
        "created": frisch["created"],
        "unverified": frisch["unverified"],
        "abgewiesen": sum(gruende.get(g, 0) for g in ABWEISUNGSGRUENDE),
        "abgewiesen_je_grund": gruende,
    }


def kostenschwelle() -> float | None:
    """Die Alarmschwelle aus der Umgebung; ``0`` oder Unlesbares heißt „aus"."""
    import os
    roh = (os.environ.get(KOSTEN_ALARM_VAR) or "").strip()
    if not roh:
        return KOSTEN_ALARM_VORGABE
    try:
        wert = float(roh.replace(",", "."))
    except ValueError:
        return KOSTEN_ALARM_VORGABE
    return wert if wert > 0 else None


def gestern() -> str:
    """Der Vortag in Oldenburger Ortszeit (``YYYY-MM-DD``)."""
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo
    return (datetime.now(ZoneInfo("Europe/Berlin")).date() - timedelta(days=1)).isoformat()


def kosten_gestern() -> dict:
    from kern import usage
    return usage.tageskosten(gestern())


def pruefer_gestern(store) -> dict:
    """Die Prüfer-Urteile des Vortags (UTC-Tag, wie ``assistant_checks.created``)."""
    from datetime import timedelta

    from kern.store import today_utc
    try:
        return store.selbstpruefung_tag((today_utc() - timedelta(days=1)).isoformat())
    except Exception:  # noqa: BLE001 — eine fehlende Tabelle ist kein Absturz des Herzschlags
        return {"model": 0, "unknown": 0}


def letzter_lauf(store) -> str:
    """Beginn des letzten Herzschlags (UTC, ISO) — ab da gilt eine Zeile als
    neu. Ohne früheren Lauf: die letzten 24 Stunden."""
    from datetime import datetime, timedelta

    for r in store.job_runs(job="check_herzschlag", limit=1):
        if r.get("started_at"):
            return r["started_at"]
    return (datetime.utcnow() - timedelta(hours=24)).isoformat(timespec="seconds")


def daten(seit: str) -> dict:
    """Die stehenden Datenprüfungen über den Rats-Bestand.

    Scheitert die Prüfung, wird das ein Befund — die übrigen Meldungen
    (stumme Jobs, Platz) dürfen nicht an ihr hängen."""
    import logging
    import os

    pfad = Path(os.environ.get("COUNCIL_DB", WURZEL / "data" / "council.sqlite"))
    if not pfad.exists():
        return {"kennzahlen": {}, "befunde": []}
    try:
        from council import datenpruefung
        from council.store import CouncilStore

        store = CouncilStore(pfad)
        try:
            return datenpruefung.pruefen(store, seit)
        finally:
            store.close()
    except Exception as exc:  # noqa: BLE001 — eine Meldung, kein Absturz
        logging.getLogger(__name__).exception("Datenprüfung gescheitert")
        return {"kennzahlen": {"fehler": type(exc).__name__},
                "befunde": [f"Die Datenprüfung lief nicht: {type(exc).__name__}: {exc}"]}


#: Eine Sitzung, die im Ratsinfo verlinkt ist und spätestens in so vielen
#: Tagen stattfindet, MUSS im Bestand sein: `check_council` läuft zweimal am
#: Tag, und Tagesordnungen erscheinen Tage vorher. Was weiter weg liegt, darf
#: der nächste Lauf noch holen.
RIS_BESTAND_TAGE = 1


def ratsinfo() -> dict:
    """Der Blick von außen aufs Ratsinformationssystem — und auf den Bestand.

    **Wogegen das steht.** Im 11/2026 zog die Stadt das Ratsinfo um; der alte
    Host leitete jede Adresse auf die Startseite um. Der Abruf lief weiter,
    fand nichts und meldete „0 Termine“ — kein Absturz, keine stumme Ampel,
    nichts, was eine der anderen Prüfungen hier gesehen hätte. Aufgefallen ist
    es zufällig (Geschichte in ``council/ris.py``).

    Zwei Fragen, täglich:

    1. **Antwortet das Ratsinfo so, wie wir es kennen?** (``ris.probe``:
       Kalender und RSS-Feed, ohne Umzug, mit SessionNet-Kennung und Gerüst.)
    2. **Kommt, was dort steht, bei uns an?** Jede Sitzung, die der Kalender
       des laufenden Monats verlinkt und die schon war oder morgen ist, muss
       im Bestand stehen. Das prüft den ganzen Weg — auch den Fall, dass der
       Abruf läuft, die Seite stimmt und trotzdem nichts gespeichert wird.

    ``RATSLOTSE_RIS_PROBE=0`` schaltet beides ab (Tests, Rechner ohne Netz).
    Wirft nie: Scheitert die Prüfung selbst, ist das ein Befund.
    """
    import logging
    import os
    from datetime import date, timedelta

    if os.environ.get("RATSLOTSE_RIS_PROBE", "1") == "0":
        return {"kennzahlen": {}, "befunde": []}
    try:
        from council import ris
        from council.scraper import CouncilScraper
        from council.store import CouncilStore

        aus = ris.probe()
        k, befunde = dict(aus["kennzahlen"]), list(aus["befunde"])
        pfad = Path(os.environ.get("COUNCIL_DB", WURZEL / "data" / "council.sqlite"))
        if befunde or not pfad.exists():
            return {"kennzahlen": k, "befunde": befunde}

        scraper = CouncilScraper(delay=1.0)
        heute = date.today()
        verlinkt = scraper.session_ids_for_month(heute.year, heute.month)
        store = CouncilStore(pfad)
        try:
            unbekannt = sorted(set(verlinkt) - store.known_session_ids(verlinkt))
        finally:
            store.close()
        grenze = (heute + timedelta(days=RIS_BESTAND_TAGE)).isoformat()
        fehlend: list[str] = []
        for ksinr in unbekannt[:10]:          # höflich: nie mehr als zehn Nachfragen
            sitzung = scraper.fetch_session(ksinr)
            if sitzung and sitzung.agenda_items and sitzung.session_date <= grenze:
                fehlend.append(f"{sitzung.committee} am {sitzung.session_date} (ksinr {ksinr})")
        k["ris_sitzungen_verlinkt"] = len(verlinkt)
        k["ris_sitzungen_fehlen"] = len(fehlend)
        if fehlend:
            befunde.append(
                f"<b>{len(fehlend)} Sitzung(en) stehen im Ratsinformationssystem, aber nicht "
                f"im Bestand</b>: {'; '.join(fehlend)}. Der Abruf läuft, speichert sie aber "
                "nicht — <code>check_council</code> im Admin-Panel unter "
                "<i>Betrieb → Cron-Jobs</i> ansehen.")
        return {"kennzahlen": k, "befunde": befunde}
    except Exception as exc:  # noqa: BLE001 — eine Meldung, kein Absturz
        logging.getLogger(__name__).exception("Ratsinfo-Prüfung gescheitert")
        return {"kennzahlen": {"ris_fehler": type(exc).__name__},
                "befunde": [f"Die Prüfung des Ratsinformationssystems lief nicht: "
                            f"{type(exc).__name__}: {exc}"]}


def wegwerf_liste(heute: date | None = None) -> dict:
    """Die Wegwerf-Liste nachziehen, wenn sie eine Woche alt ist.

    ``RATSLOTSE_WEGWERF_NACHZIEHEN=0`` schaltet das Nachziehen ab (Tests,
    Rechner ohne Netz) — der Stand wird trotzdem berichtet. Wirft nie: Ein
    gescheiterter Abruf ist erst nach ``WEGWERF_ALARM_TAGE`` ein Befund.
    """
    import logging
    import os

    from kern import disposable_email

    heute = heute or date.today()
    stand = disposable_email.stand()
    alter = (heute - stand).days if stand else None
    aus = {"alter_tage": alter, "nachgezogen": 0, "befund": None}
    faellig = alter is None or alter >= WEGWERF_NACHZIEHEN_TAGE
    if not faellig or os.environ.get("RATSLOTSE_WEGWERF_NACHZIEHEN", "1") == "0":
        return aus
    try:
        ergebnis = disposable_email.nachziehen(heute)
    except (OSError, ValueError) as exc:     # URLError ist ein OSError, Decode ein ValueError
        logging.getLogger(__name__).warning("Wegwerf-Liste nicht nachgezogen: %s", exc)
        grund = f"Abruf gescheitert ({type(exc).__name__}: {exc})"
    else:
        if "gruende" not in ergebnis:
            return {**aus, "alter_tage": 0, "nachgezogen": 1, "dazu": ergebnis["dazu"]}
        grund = "nicht übernommen: " + "; ".join(ergebnis["gruende"])
    if alter is None or alter >= WEGWERF_ALARM_TAGE:
        wie_alt = f"{alter} Tage alt" if alter is not None else "ohne lesbaren Stand"
        aus["befund"] = (
            f"<b>Die Wegwerf-Liste ist {wie_alt}</b> und lässt sich nicht nachziehen — "
            f"{grund}. Neue Wegwerf-Anbieter kommen solange durch. Von Hand: "
            "<code>scripts/update_disposable_domains.py</code>.")
    return aus


def network_list(now: datetime | None = None) -> dict:
    """Fetch the list of network operators when it is missing or 30 days old
    (``kern/ip_networks.py``). The switch of ``wegwerf_liste`` holds here too.
    Never raises; a finding only once the list is twice that old — or missing."""
    import logging

    from kern import ip_networks

    age = ip_networks.age_days(now or datetime.now())
    out = {"age_days": age, "refreshed": 0, "befund": None}
    due = age is None or age >= ip_networks.MAX_AGE_DAYS
    if not due or os.environ.get("RATSLOTSE_WEGWERF_NACHZIEHEN", "1") == "0":
        return out
    try:
        ranges = ip_networks.refresh()
    except Exception as exc:  # noqa: BLE001 — a missing list must not stop the heartbeat
        logging.getLogger(__name__).warning("Network list not refreshed: %s", exc)
        if age is None or age >= 2 * ip_networks.MAX_AGE_DAYS:
            out["befund"] = ("<b>Die Liste der Netzbetreiber lässt sich nicht holen</b> "
                             f"({type(exc).__name__}: {exc}). Im Admin-Panel fehlt solange, aus welchem "
                             "Netz Besuche ohne Verweis kommen, oder die Angabe ist veraltet.")
        return out
    return {**out, "age_days": 0, "refreshed": 1, "ranges": ranges}


def wirkung_faellig(store, heute: date | None = None) -> list[str]:
    """Messungen aus ``kern/wirkung.py``, deren Prüfung heute dran ist — mit den
    Zahlen, damit sich aus der Mail entscheiden lässt.

    Am Prüftag und danach im Wochentakt (``wirkung.erinnern``), bis der Eintrag
    entschieden ist. Ein Feature ohne diesen Anstoß wird gebaut und vergessen;
    genau daraus ist die Messung entstanden (Tim, 07.12.2026).
    """
    from kern import wirkung

    heute = heute or date.today()
    dran = [m for m in wirkung.MESSUNGEN.values() if wirkung.erinnern(m, heute)]
    if not dran:
        return []
    domains = [d for d in os.environ.get("STATS_EXCLUDE_DOMAINS", "").split(",") if d.strip()]
    zahlen = {m["key"]: m for m in store.wirkung(30, ausschluss_domains=domains, heute=heute)["measurements"]}

    def prozent(wert) -> str:
        return "–" if wert is None else f"{round(wert * 100)} %"

    meldungen = []
    for m in dran:
        z = zahlen.get(m.key, {})
        zeilen = [f"<b>Wirkung prüfen: {m.titel}</b> (fällig seit {m.pruefen_am})",
                  f"Frage: {m.frage}", f"Ziel: {m.ziel}", "Letzte 30 Tage:"]
        for t in z.get("funnels", []):
            erster, *rest = t["steps"]
            teile = ", ".join(f"{s['label']}: {s['users']} ({prozent(s['share'])})" for s in rest)
            zeilen.append(f"• {t['title']}: {erster['users']} Konten gefragt — {teile}")
        for k in z.get("results", []):
            basis = f" ({k['base'][0]} von {k['base'][1]})" if k.get("base") else ""
            wert = prozent(k["value"]) if k["is_share"] else k["value"]
            zeilen.append(f"• {k['label']}: {wert}{basis}")
        zeilen.append("Entscheiden und in <code>kern/wirkung.py</code> festhalten: "
                      "Eintrag raus (wirkt), neues Prüfdatum (ändern) oder Feature zurückbauen. "
                      "Im Admin-Panel unter <i>Nutzung → Wirkung</i>.")
        meldungen.append("\n".join(zeilen))
    return meldungen


def main() -> dict:
    from kern.alerts import notify_admin
    from kern.store import Store

    db = Path(__import__("os").environ.get("RATSLOTSE_DB", WURZEL / "data" / "ratslotse.sqlite"))
    store = Store(db)
    try:
        stumm = schweigende(store)
        konten = anmeldungen(store)
        seit = letzter_lauf(store)
        pruefer = pruefer_gestern(store)
        # Für die Wirkungsmessung der Frage nach E-Mail-Meldungen: der tägliche
        # Stand landet über die Rückgabe in `job_runs` — das ist ihr Verlauf.
        stumme_konten, mit_anlass = store.stumme_konten(
            [d for d in os.environ.get("STATS_EXCLUDE_DOMAINS", "").split(",") if d.strip()])
        wirkung_dran = wirkung_faellig(store)
    finally:
        store.close()
    pruefung = daten(seit)
    ris_stand = ratsinfo()
    wegwerf = wegwerf_liste()
    netze = network_list()
    kosten = kosten_gestern()
    schwelle = kostenschwelle()

    p = platz(db.parent if db.parent.exists() else WURZEL)

    meldungen: list[str] = []
    # Zuerst: Ohne das Ratsinfo kommt nichts Neues herein, egal was sonst läuft.
    meldungen.extend(ris_stand["befunde"])
    if stumm:
        zeilen = []
        for job, st, alter in stumm:
            wann = f"zuletzt vor {alter} h" if alter is not None else "noch nie gelaufen"
            zeilen.append(f"• <b>{job['label']}</b> ({job['key']}) — {wann}, "
                          f"erwartet {job['schedule']}")
        meldungen.append("Diese Jobs laufen nicht wie erwartet:\n" + "\n".join(zeilen))
    if p["frei_prozent"] < PLATZ_ALARM_PROZENT:
        meldungen.append(f"<b>Die Platte ist fast voll</b>: noch {p['frei_gb']} GB "
                         f"({p['frei_prozent']} %) von {p['gesamt_gb']} GB. "
                         "Schreibvorgänge können jederzeit scheitern.")
    elif p["frei_prozent"] < PLATZ_WARNUNG_PROZENT:
        meldungen.append(f"Der Platz wird knapp: noch {p['frei_gb']} GB "
                         f"({p['frei_prozent']} %) von {p['gesamt_gb']} GB.")

    auffaellig = False
    if konten["created"] >= ANMELDUNGEN_ALARM:
        auffaellig = True
        meldungen.append(
            f"<b>Ungewöhnlich viele neue Konten</b>: {konten['created']} in den letzten "
            f"24 Stunden, davon {konten['unverified']} ohne bestätigte Adresse. "
            f"Normal sind hier ein bis drei am Tag. "
            "Im Admin-Panel unter <i>Statistik → Registrierungen</i> steht der Verlauf.")
    elif konten["unverified"] >= UNBESTAETIGT_ALARM:
        auffaellig = True
        meldungen.append(
            f"<b>Viele unbestätigte Konten</b>: {konten['unverified']} der "
            f"{konten['created']} neuen Konten der letzten 24 Stunden haben ihre "
            "Adresse nicht bestätigt. Genau diese lösen sonst keine Mail aus.")
    if konten["abgewiesen"] >= ABWEISUNGEN_ALARM:
        auffaellig = True
        je_grund = ", ".join(f"{ABWEISUNGS_LABEL.get(g, g)}: {n}"
                             for g, n in sorted(konten["abgewiesen_je_grund"].items())
                             if g in ABWEISUNGSGRUENDE and n)
        meldungen.append(
            f"<b>Viele abgewiesene Registrierungen</b>: {konten['abgewiesen']} gestern "
            f"und heute ({je_grund}). Die Bremse und der Wegwerf-Riegel haben also "
            "gehalten — aber jemand hat es oft versucht.")

    teuer = schwelle is not None and kosten["usd"] >= schwelle
    if teuer:
        oben = ", ".join(f"{f}: {k:.2f} $" for f, k in kosten["features"][:3])
        meldungen.append(
            f"<b>Hohe Modellkosten gestern</b>: {kosten['usd']:.2f} $ in "
            f"{kosten['calls']} Aufrufen (Schwelle {schwelle:.2f} $). Am teuersten: {oben}. "
            "Im Admin-Panel unter <i>Kosten</i> steht der Verlauf.")
    pruefer_still = (pruefer["model"] >= PRUEFER_MIN_URTEILE
                     and pruefer["unknown"] / pruefer["model"] >= PRUEFER_UNKNOWN_ANTEIL)
    if pruefer_still:
        meldungen.append(
            f"<b>Die Selbstprüfung prüft nicht mehr</b>: {pruefer['unknown']} von "
            f"{pruefer['model']} Prüfer-Urteilen gestern waren „unknown“. Meist ist das "
            "Prüfer-Modell weggefallen oder gedrosselt "
            "(<code>COUNCIL_ASSISTANT_PRUEFER_MODEL</code>, <code>council/self_check.py</code>).")

    if wegwerf["befund"]:
        meldungen.append(wegwerf["befund"])
    if netze["befund"]:
        meldungen.append(netze["befund"])

    if pruefung["befunde"]:
        meldungen.append("Die Datenprüfung hat etwas gefunden:\n"
                         + "\n".join(f"• {b}" for b in pruefung["befunde"]))

    meldungen.extend(wirkung_dran)

    if meldungen:
        if ris_stand["befunde"]:
            betreff = "Ratslotse – Ratsinfo liefert nicht"
        elif stumm:
            betreff = "Ratslotse – ein Job schweigt"
        elif auffaellig:
            betreff = "Ratslotse – auffällige Registrierungen"
        elif teuer:
            betreff = "Ratslotse – hohe Modellkosten"
        elif pruefer_still:
            betreff = "Ratslotse – Selbstprüfung ohne Urteil"
        elif pruefung["befunde"]:
            betreff = "Ratslotse – Datenprüfung"
        elif wegwerf["befund"]:
            betreff = "Ratslotse – Wegwerf-Liste veraltet"
        elif netze["befund"]:
            betreff = "Ratslotse – Netzliste veraltet"
        elif wirkung_dran and len(wirkung_dran) == len(meldungen):
            betreff = "Ratslotse – Wirkung eines Features prüfen"
        else:
            betreff = "Ratslotse – Platz wird knapp"
        notify_admin(
            "\n\n".join(meldungen),
            betreff=betreff,
            fusszeile="Täglicher Herzschlag. Ein Job, der gar nicht startet, "
                      "stürzt auch nicht ab — deshalb diese Prüfung.")

    from kern import features as schalter
    rollout = schalter.rollout_status()
    print(schalter.rollout_log_line(), flush=True)

    return {
        "jobs_geprueft": len([j for j in JOBS if j["key"] != "check_herzschlag"]),
        "jobs_stumm": len(stumm),
        "platz_frei_gb": p["frei_gb"],
        "platz_frei_prozent": p["frei_prozent"],
        "konten_24h": konten["created"],
        "konten_24h_unbestaetigt": konten["unverified"],
        "registrierungen_abgewiesen": konten["abgewiesen"],
        "wegwerf_liste_alter_tage": wegwerf["alter_tage"],
        "wegwerf_liste_nachgezogen": wegwerf["nachgezogen"],
        "network_list_age_days": netze["age_days"],
        "network_list_refreshed": netze["refreshed"],
        "llm_kosten_gestern_usd": kosten["usd"],
        "pruefer_urteile_gestern": pruefer["model"],
        "pruefer_unknown_gestern": pruefer["unknown"],
        "stage": rollout["stage"],
        "schalter_aktiv": rollout["active_flags_count"],
        "bereiche_unveroeffentlicht": sum(1 for a in rollout["areas"] if a["state"] != "live"),
        "stumme_konten": stumme_konten,
        "konten_mit_anlass": mit_anlass,
        "wirkung_faellig": len(wirkung_dran),
        **{f"daten_{k}": v for k, v in pruefung["kennzahlen"].items()},
        **ris_stand["kennzahlen"],
        "gemeldet": len(meldungen),
    }


if __name__ == "__main__":
    from kern.alerts import run_guarded

    run_guarded("check_herzschlag", main)
