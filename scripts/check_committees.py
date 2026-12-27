#!/usr/bin/env python3
"""Send committee meeting summaries to subscribed users.
Run daily via cron: 0 7 * * *
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv
load_dotenv(ROOT / ".env")

from kern import notify
from kern.store import Store
from council.store import CouncilStore
from council.scraper import CouncilScraper
from council.agenda_diff import (anlagen_schluessel, diff_satz,
                                 diff_tagesordnung, hat_aenderungen,
                                 nur_nummern_versatz)
from council import indexnow, item_place, social_text
from council.committee_rules import RENAMED
from council.committee_summary import summarize_agenda_items
from council.ergebnisse import sitzung_href
from council import tagesordnung_mail
from kern import digest_email

RATSLOTSE_DB = ROOT / "data" / "ratslotse.sqlite"
COUNCIL_DB = ROOT / "data" / "council.sqlite"


def _agenda_hash(agenda_items) -> str:
    """Stable fingerprint of the agenda; changes if any item is added/edited/removed.

    Seit 18.08.2026 zählen auch die Anhänge (per getfile-id) mit — eine neue
    Anlage an einem TOP ist eine meldenswerte Änderung (Tims Wunsch). Der
    einmalige Hash-Sprung durch die Formatänderung bleibt stumm: Der Diff
    gegen den alten Snapshot findet nichts Nennbares, und genau dieser Fall
    zieht den Stand nur nach, ohne zu melden."""
    payload = "\n".join(
        f"{i.item_number}\t{i.title}\t{i.template_number or ''}\t{int(i.is_public)}\t"
        f"{','.join(anlagen_schluessel(i.anlagen))}"
        for i in agenda_items
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _stunden_bis(session_date: str, session_time: str) -> float:
    """Stunden von jetzt bis zum Sitzungsbeginn — negativ, wenn sie vorbei ist.

    Für das 48-Stunden-Fenster der Änderungsmeldung (Design 30a). Ohne
    brauchbare Zeitangabe zählt 18 Uhr; Ratssitzungen beginnen abends, und die
    Entscheidung „noch melden oder nicht" verträgt die Unschärfe.
    """
    from datetime import datetime

    try:
        tag = datetime.strptime(str(session_date)[:10], "%Y-%m-%d")
    except (ValueError, TypeError):
        return 0.0  # unbekanntes Datum → wie „steht kurz bevor" behandeln
    stunde, minute = 18, 0
    try:
        stunde, minute = (int(x) for x in str(session_time or "")[:5].split(":"))
    except ValueError:
        pass
    beginn = tag.replace(hour=stunde, minute=minute)
    return (beginn - datetime.now()).total_seconds() / 3600


def _kartentexte(council_store: CouncilStore, ksinr: int) -> None:
    """Fehlende Kartentexte dieser Sitzung sofort schreiben.

    Warum hier und nicht erst im Nachtlauf (Tims Auftrag 30.08.26): Diese Mail
    geht raus, sobald eine Tagesordnung erscheint. ``social_kartentexte.py``
    läuft am nächsten Morgen um 7:45 — die Mail trüge bis dahin die
    titelbasierte Kurzfassung („Der Ausschuss berät über den Bebauungsplan
    837") statt des Satzes aus Vorlage und Anlagen („Geplant ist ein
    Wohngebiet auf 8,6 Hektar nördlich Eßkamp mit 110 Wohneinheiten").

    Teurer wird es dadurch nicht: Die Texte würden ohnehin geschrieben, nur
    später — ``agenda_item_social`` ist der Zwischenspeicher für beide Wege.

    Best effort, wie die Kurzfassungen selbst: Schlägt der Lauf fehl, nimmt
    die Mail, was schon da ist. Eine Sitzung mit außergewöhnlich langer
    Tagesordnung wird gedeckelt (``social_text.MAIL_MAX``); was übrig bleibt,
    holt der Nachtlauf — und es steht im Log, statt still zu fehlen.
    """
    try:
        gesucht, geschrieben = social_text.schreibe_fehlende(
            council_store, ksinr=ksinr, limit=social_text.MAIL_MAX)
        if gesucht:
            print(f"  Kartentexte: {geschrieben}/{gesucht} geschrieben")
        if gesucht >= social_text.MAIL_MAX:
            print(f"  ⚠️ Deckel bei {social_text.MAIL_MAX} Punkten erreicht — "
                  f"der Rest bekommt seinen Kartentext im Nachtlauf")
    except Exception as exc:  # noqa: BLE001 — Anreicherung ist Kür, nie Blocker
        print(f"  ⚠️ Kartentexte für {ksinr} fehlgeschlagen: {exc!r} — "
              f"die Mail nimmt die Kurzfassungen")


#: Höchstens so viele Punkte bewertet der Mail-Lauf nach. Drei Tranchen zu 20
#: — das deckt auch eine Ratssitzung mit 49 öffentlichen Punkten; was darüber
#: läge, holt der Tranchen-Lauf am Ende des Skripts.
_TRAGWEITE_MAIL_MAX = 60


def _tragweite_der_sitzung(council_store: CouncilStore, ksinr: int) -> None:
    """Fehlende Bewertungen der Tragweite dieser Sitzung sofort nachholen.

    Dasselbe Muster und derselbe Grund wie bei ``_kartentexte``: Der
    Tranchen-Lauf am Ende dieses Skripts steht HINTER der Meldeschleife, eine
    frisch erschienene Tagesordnung wäre also noch unbewertet, wenn ihre Mail
    gebaut wird.

    Teurer wird es dadurch nicht: Diese Punkte stünden ohnehin auf der Liste
    des Laufs unten, sie sind hier nur früher dran; ``agenda_item_impact`` ist
    der Zwischenspeicher für beide Wege.

    Best effort. Reißt das Modell, kommt die Mail ohne „Das Wichtigste“ — das
    ist der ehrliche Rückfall, keine geratene Rangfolge.
    """
    try:
        from council.impact import BATCH_SIZE, rate_agenda_batch  # noqa: PLC0415

        offen = council_store.agenda_items_needing_impact(
            limit=_TRAGWEITE_MAIL_MAX, ksinr=ksinr)
        for i, it in enumerate(offen):
            it["id"] = i
        nach_id = {it["id"]: it for it in offen}
        bewertet = 0
        for start in range(0, len(offen), BATCH_SIZE):
            for iid, score, grund in rate_agenda_batch(offen[start:start + BATCH_SIZE]):
                it = nach_id.get(iid)
                if it:
                    council_store.save_agenda_impact(
                        it["ksinr"], it["item_number"], score, grund)
                    bewertet += 1
        if offen:
            print(f"  Tragweite (für die Mail): {bewertet}/{len(offen)} bewertet")
        if len(offen) >= _TRAGWEITE_MAIL_MAX:
            print(f"  ⚠️ Deckel bei {_TRAGWEITE_MAIL_MAX} Punkten erreicht — "
                  f"den Rest bewertet der Tranchen-Lauf")
    except Exception as exc:  # noqa: BLE001 — Hervorhebung ist Kür, nie Blocker
        print(f"  ⚠️ Tragweite für {ksinr} fehlgeschlagen: {exc!r} — "
              f"die Mail kommt ohne Hervorhebung")


def _sitzung_ist_wichtig(council_store: CouncilStore, ksinr: int) -> bool:
    """Hat die Sitzung einen Punkt ab ``TOP_MINDEST``? Nur gemessene zählen."""
    try:
        werte = council_store.agenda_wichtigkeit(ksinr).values()
    except Exception:  # noqa: BLE001 — Kür, nie Blocker
        return False
    return any(w >= CouncilStore.TOP_MINDEST for w in werte)


def _gespeicherte_punkte(council_store: CouncilStore, ksinr: int,
                         agenda_hash: str) -> list[dict] | None:
    """The items of this agenda state with their sentences, if already written.

    ``[]`` = formalities only, ``None`` = not written yet for this state. Until
    12/2026 the finished HTML was cached instead; every change of the layout
    then needed a rule for the blocks from before. The mail is now built from
    the stored sentences each time, which costs no model call.
    """
    fertig = council_store.get_cached_summary(ksinr, agenda_hash)
    if fertig is None:
        return None
    if fertig == "":
        return []
    return council_store.item_summaries(ksinr, agenda_hash) or None


def _punkte_schreiben(council_store: CouncilStore, session, agenda_hash: str) -> list[dict] | None:
    """Have the sentences of a new agenda written and stored; ``None`` on failure."""
    try:
        # Strukturiert holen: dieselben Sätze stehen in der Mail UND (seit Tims
        # Wunsch 12.08.) unter den TOPs in der App.
        punkte = summarize_agenda_items(
            committee=session.committee,
            session_date=session.session_date,
            agenda_items=session.agenda_items,
        )
    except Exception as exc:  # noqa: BLE001
        # Ein LLM-Fehler bei EINER Sitzung (Provider-Content-Filter, ein
        # unretrybarer API-Fehler, kaputte Antwort) darf nicht den ganzen
        # Lauf für alle Konten abbrechen. Die Benachrichtigung geht dann ohne
        # Zusammenfassung raus (nur mit Link), und die nächste Runde versucht
        # es erneut.
        print(f"  ⚠️ summarize_agenda fehlgeschlagen für {session.committee} "
              f"am {session.session_date}: {exc!r} — Meldung geht ohne Zusammenfassung raus")
        return None
    if punkte is None:
        # LLM-Antwort unbrauchbar → NICHT merken, sonst stünde für diese
        # Tagesordnung dauerhaft eine falsche Aussage fest.
        return None
    council_store.save_item_summaries(session.ksinr, agenda_hash, punkte)
    # The marker that this state is done; '' = formalities only.
    council_store.save_summary(session.ksinr, agenda_hash, "punkte" if punkte else "")
    if punkte:
        _kartentexte(council_store, session.ksinr)
        _tragweite_der_sitzung(council_store, session.ksinr)
    return punkte


def _mail_punkte(punkte: list[dict] | None) -> list[dict] | None:
    return None if punkte is None else [{"number": p["number"], "text": p["summary"]} for p in punkte]


def _diff_fuer(alt: list[dict] | None, jetzt: list[dict]) -> dict | None:
    """Der Diff zweier Stände mit den Migrations-Schutzgittern — oder ``None``
    ohne Vergleichsbasis (Stand von vor der Snapshot-Zeit)."""
    if alt is None:
        return None
    # Altbestand: Snapshots von vor dem 17.08.2026 enthalten nur die
    # öffentlichen Punkte und kein is_public. Gegen die neue Vollliste
    # verglichen gälte jeder nichtöffentliche TOP als frisch eingefügt —
    # deshalb wird dann auch die neue Seite auf die öffentlichen beschnitten.
    if not any("is_public" in i for i in alt):
        jetzt = [i for i in jetzt if i.get("is_public", True)]
    # Gleiche Migrations-Falle bei den Anhängen (seit 18.08.2026 im Snapshot):
    # Kennt der Altstand keine Anlagen, würde jeder Anhang als „neu" gelten —
    # dann werden sie auf beiden Seiten aus dem Vergleich genommen.
    if not any("anlagen" in i for i in alt):
        jetzt = [{k: v for k, v in i.items() if k != "anlagen"} for i in jetzt]
    return diff_tagesordnung(alt, jetzt)


def main() -> dict:
    """Gibt die Kennzahlen des Laufs für die Cron-Übersicht zurück."""
    ratslotse_store = Store(RATSLOTSE_DB)
    moved = ratslotse_store.move_subscriptions(RENAMED)
    if moved:
        print(f"Moved {moved} subscriptions to renamed committees")
    all_subs = ratslotse_store.get_all_subscriptions()       # {owner_id: [committee_name]}
    targets = ratslotse_store.get_subscription_targets()     # {owner_id: {channel, chat, email}}

    # Daten werden auch OHNE Abonnements aktualisiert — die Web-App zeigt
    # Sitzungen und Terminplan für alle Nutzer*innen, nicht nur Abonnenten.
    council_store = CouncilStore(COUNCIL_DB)
    scraper = CouncilScraper()

    print("Refreshing committee list from Gremienübersicht…")
    committees = scraper.fetch_committee_list()
    council_store.save_committees(committees)
    print(f"  Saved {len(committees)} committees")

    print("Scanning upcoming council sessions…")
    session_ids, scheduled = scraper.upcoming_calendar(months_ahead=3)
    # Terminierte Sitzungen ohne veröffentlichte Tagesordnung (kein ksinr im
    # Kalender-HTML) — sonst bleibt ein frisch publizierter Terminplan unsichtbar.
    council_store.replace_scheduled_sessions(scheduled)
    print(f"  Found {len(session_ids)} sessions with agenda, {len(scheduled)} scheduled dates")

    notifications_sent = 0

    for ksinr in session_ids:
        session = scraper.fetch_session(ksinr)
        if not session:
            continue

        council_store.save_session(session)

        if not session.is_future or not session.agenda_items:
            continue

        # Compute agenda hash once; drives both caching and change detection.
        agenda_hash = _agenda_hash(session.agenda_items)
        # Den Stand zu diesem Hash einfrieren: save_session hat die Items
        # bereits ERSETZT — ohne Snapshot gäbe es für die Diff-Änderungsmeldung
        # (Tims Wunsch 12.08.) keine Vergleichsbasis.
        #
        # Gespeichert wird, was auch in den Hash eingeht: ALLE Punkte samt
        # Öffentlichkeits-Merkmal. Vorher waren es nur die öffentlichen — der
        # Diff sah damit weniger als die Änderungserkennung, und eine Änderung
        # im nichtöffentlichen Teil erzeugte eine Mail ohne jede Aussage. Die
        # Titel der nichtöffentlichen TOPs stehen ohnehin im Ratsinfo und auf
        # der Sitzungsseite der App (dort mit „nichtöffentlich"-Marke).
        snapshot_items = [{"item_number": i.item_number, "title": i.title,
                           "template_number": i.template_number or "",
                           "is_public": bool(i.is_public),
                           # Anhänge mit Label: Der Diff nennt neue Anlagen
                           # beim Namen, nicht nur „irgendwas ist anders".
                           "anlagen": [{"label": e.get("label") or "Anlage",
                                        "url": e.get("url") or ""}
                                       for e in (i.anlagen or [])]}
                          for i in session.agenda_items]
        # Chronik VOR dem Einfrieren: Ist dieser Hash neu, ist der bisher
        # jüngste Snapshot der Vorher-Stand — die Sitzungsseite zeigt daraus
        # „Zuletzt geändert" (Tims Wunsch 18.08.: die Push sagt den Satz, die
        # App die Einzelheiten). Owner-unabhängig, eine Zeile je neuem Stand.
        try:
            if council_store.get_agenda_snapshot(ksinr, agenda_hash) is None:
                basis = council_store.get_latest_agenda_snapshot(ksinr)
                d_chronik = _diff_fuer(basis, snapshot_items)
                if d_chronik is not None and hat_aenderungen(d_chronik):
                    council_store.save_agenda_change(ksinr, d_chronik)
        except Exception as exc:  # noqa: BLE001 — Chronik ist Zusatz, nie Blocker
            print(f"  ⚠️ Änderungs-Chronik für {ksinr} fehlgeschlagen: {exc!r}")
        council_store.save_agenda_snapshot(ksinr, agenda_hash, snapshot_items)

        # Der allgemeine Rückblick braucht diese Chronik auch ohne Abos.
        # Erst die Benachrichtigungen hängen an Empfängern.
        if not all_subs:
            continue

        # Categorise subscribers:
        # - pending_new:    never notified before
        # - pending_update: notified before but the agenda has since changed
        # Rows migrated from before hash-tracking have hash==''; treat them as
        # "already notified, skip" to avoid a one-off spurious update blast.
        pending_new: list[int] = []
        pending_update: list[int] = []
        # Design 30a: Eine Änderungsmeldung lohnt nur kurz vor der Sitzung.
        # Ändert sich eine Tagesordnung drei Wochen vorher, ist das Verwaltung,
        # keine Nachricht — und für die Betroffenen nur eine Störung mehr.
        nah_dran = _stunden_bis(session.session_date, session.session_time) <= 48
        for owner_id, names in all_subs.items():
            if session.committee not in names:
                continue
            # „Themen-Treffer gewinnt": Wer für diese Sitzung schon weiß, welcher
            # TOP ihn betrifft (aus check_council), braucht die Gremien-Meldung
            # nicht zusätzlich. Only where that alert is wanted, and only for the
            # first notice: whoever got the agenda also hears about its changes.
            last_hash = council_store.get_last_notified_hash(ksinr, owner_id)
            if last_hash is None:
                if (ratslotse_store.has_agenda_match(owner_id, ksinr)
                        and notify.gewuenscht(ratslotse_store, owner_id, notify.N2_THEMA)):
                    continue
                pending_new.append(owner_id)
            elif last_hash and last_hash != agenda_hash and nah_dran:
                pending_update.append(owner_id)

        if not pending_new and not pending_update:
            continue

        # The sentences depend only on the session — written once, then stored.
        punkte = _gespeicherte_punkte(council_store, ksinr, agenda_hash)
        if punkte is None:
            punkte = _punkte_schreiben(council_store, session, agenda_hash)
        punkte = _mail_punkte(punkte)

        # „Warum bekommst du das?" — mit Direktlink auf den Schalter, um den es
        # geht. Die Änderungs-Meldung nennt zusätzlich ihren eigenen
        # Abschalt-Weg: Abo behalten, nur die Änderungs-Meldungen loswerden.
        reason = digest_email.gremium_abo_begruendung(session.committee)
        grund_update = digest_email.gremium_abo_begruendung(
            session.committee, mit_aenderungs_schalter=True)

        subject = f"{session.committee}: Tagesordnung ist da"
        # Die Push-Vorschau nennt die Sache; Datum und Ort stehen im Weg (Tims
        # Wunsch 18.08.).
        mail_neu, push_neu = (tagesordnung_mail.neu(session, punkte, council_store)
                              if pending_new else ("", None))
        # Trägt die Sitzung einen Punkt mit großer Tragweite, darf die Meldung
        # an der Tagesgrenze vorbei (Tims Regel 06.09.2026) — dieselbe
        # Schwelle wie „Das Wichtigste" der Wochen-Karte. Ohne Bewertung keine
        # Ausnahme: Ein ungemessener Punkt ist nicht wichtig, nur unbekannt.
        wichtig = _sitzung_ist_wichtig(council_store, ksinr)
        for owner_id in pending_new:
            if owner_id not in targets:
                continue
            print(f"  {session.session_date} {session.committee} → owner {owner_id} (neu)")
            notify.einreihen(ratslotse_store, owner_id, notify.N1_TAGESORDNUNG,
                             subject, mail_neu + reason, sitzung_href(ksinr),
                             push_text=push_neu, wichtig=wichtig)
            council_store.mark_notified(ksinr, owner_id, agenda_hash)
            notifications_sent += 1

        # Änderungs-Meldung als DIFF (Tims Wunsch 12.08.): nur was sich
        # geändert hat — Neues grün, Verschobenes/Umformuliertes gelb,
        # Entferntes rot. Die Vergleichsbasis ist der Snapshot des Standes,
        # über den der jeweilige Owner zuletzt informiert wurde; Owner können
        # verschiedene Stände kennen, deshalb je last_hash ein eigenes Diff.
        # Ohne Snapshot (Bestand von vor diesem Feature) kommt die ganze
        # Tagesordnung.
        update_subject = f"{session.committee}: Tagesordnung geändert"
        diff_je_hash: dict[str, dict | None] = {}   # Diff je Vorher-Stand; None = keine Basis
        for owner_id in pending_update:
            if owner_id not in targets:
                continue
            last_hash = council_store.get_last_notified_hash(ksinr, owner_id) or ""
            if last_hash not in diff_je_hash:
                diff_je_hash[last_hash] = _diff_fuer(
                    council_store.get_agenda_snapshot(ksinr, last_hash), snapshot_items)
            d = diff_je_hash[last_hash]
            if d is not None and not hat_aenderungen(d):
                # Der Hash ist anders, die Tagesordnung liest sich aber gleich
                # (etwa nur die Reihenfolge im Quelltext). „Details einzelner
                # Punkte wurden angepasst" stand hier früher — ein Satz, der
                # niemandem sagt, was los ist, und genau deshalb weg muss
                # (Tims Befund 17.08.). Stand nachziehen, nicht melden.
                council_store.mark_notified(ksinr, owner_id, agenda_hash)
                continue
            if d is not None and nur_nummern_versatz(d):
                # Oben fiel ein Punkt weg oder kam einer dazu, der Rest ist
                # geschlossen nachgerückt: gleiche Punkte, gleiche Reihenfolge,
                # neue Nummern. Dafür will niemand eine Mail (Tims Entscheidung
                # 26.08.) — die Sitzungsseite zeigt es weiter unter „Zuletzt
                # geändert". Der Stand wird trotzdem nachgezogen, sonst käme
                # die Verschiebung mit der nächsten echten Änderung nachträglich
                # doch noch als Meldung heraus.
                print(f"  {session.session_date} {session.committee} → owner {owner_id} "
                      f"(nur Nummern-Versatz, keine Meldung)")
                council_store.mark_notified(ksinr, owner_id, agenda_hash)
                continue
            if d is not None:
                nachricht = tagesordnung_mail.geaendert(session, d, council_store) + grund_update
                # Die Push-Vorschau nennt die Änderungsart statt Datum und
                # Ort; die Einzelheiten zeigt die Sitzungsseite hinterm Tap
                # (Tims Wunsch 18.08.).
                push_kurz = diff_satz(d) or None
            else:
                # Ohne Vergleichsbasis (Meldung von vor der Snapshot-Zeit)
                # kommt die volle Liste — dann soll die Mail aber SAGEN, dass
                # sie den ganzen Stand zeigt, statt so zu tun, als wäre alles
                # davon neu (Tims Befund 18.08. an der Jugendhilfe-Mail).
                nachricht = tagesordnung_mail.geaendert_ohne_basis(
                    session, punkte, council_store)[0] + grund_update
                push_kurz = "Tippe für den aktuellen Stand der Tagesordnung."
            print(f"  {session.session_date} {session.committee} → owner {owner_id} "
                  f"(Änderung{', Diff' if d is not None else ''})")
            # Eigener Anlass seit Tims Wunsch 26.08.2026: „Ich möchte zwar die
            # Tagesordnung bekommen, aber nicht über jede Änderung informiert
            # werden." Hängt in `gewuenscht` am N1-Elternteil.
            notify.einreihen(ratslotse_store, owner_id, notify.N1_AENDERUNG,
                             update_subject, nachricht, sitzung_href(ksinr),
                             push_text=push_kurz)
            council_store.mark_notified(ksinr, owner_id, agenda_hash)
            notifications_sent += 1

    # Tragweite der frisch importierten Tagesordnungspunkte bewerten — die
    # Wochen-Karte hebt danach hervor. Läuft hier statt in einem eigenen Cron,
    # weil genau hier die neuen Tagesordnungen hereinkommen; ein Fehler darf
    # den Meldungs-Lauf nicht abbrechen.
    #
    # Der Store wird ERST DANACH geschlossen. Stand `close()` davor, warf jeder
    # Zugriff hier `ProgrammingError: Cannot operate on a closed database`, der
    # except-Zweig schluckte ihn, und der Lauf meldete trotzdem „ok" mit
    # „Tragweite bewertet: 0" — vier Tage lang unbemerkt (19.08.26).
    bewertet = 0
    offen: list = []
    tragweite_fehler: str | None = None
    try:
        from council.impact import BATCH_SIZE, rate_agenda_batch

        offen = council_store.agenda_items_needing_impact(limit=200)
        for i, it in enumerate(offen):
            it["id"] = i
        nach_id = {it["id"]: it for it in offen}
        for start in range(0, len(offen), BATCH_SIZE):
            for iid, score, reason in rate_agenda_batch(offen[start : start + BATCH_SIZE]):
                it = nach_id.get(iid)
                if it:
                    council_store.save_agenda_impact(it["ksinr"], it["item_number"], score, reason)
                    bewertet += 1
        if offen:
            print(f"  Tragweite: {bewertet}/{len(offen)} Tagesordnungspunkte bewertet")
    except Exception as exc:  # noqa: BLE001
        tragweite_fehler = repr(exc)
        print(f"  ⚠️ Tragweite-Bewertung fehlgeschlagen: {exc!r} — Karte nutzt solange die Regeln")

    # Lottis Satz je Sitzung (council/session_summary.py): nur, wo sich die
    # Angaben seit dem letzten Lauf geändert haben — neue Tagesordnung, neue
    # Kurzfassungen. Ein Fehler hält die Meldungen nicht auf.
    try:
        from council import session_summary
        saetze = session_summary.nachziehen(council_store, sorted(session_ids), max_usd=0.5)
        print(f"  Sitzungssätze: {saetze}")
    except Exception as exc:  # noqa: BLE001 — Zusatz, nie Blocker des Laufs
        saetze = {"geschrieben": 0}
        print(f"  ⚠️ Sitzungssätze übersprungen: {exc!r}")

    # New and changed agendas go to the search engines (council/indexnow.py);
    # never raises, an outage there only shows in the metrics.
    gemeldet = indexnow.report(council_store)

    # Der 7-Uhr-Lauf ist zugleich der Wecker der Warteschlange: Was über Nacht
    # anfiel (Nachtruhe 21–7), geht jetzt raus.
    stats: dict = {}
    zugestellt = notify.zustellen(ratslotse_store, stats=stats)
    try:
        item_place.follow_items(ratslotse_store, council_store)
    except Exception as exc:  # noqa: BLE001 — Zusatz, nie Blocker des Laufs
        print(f"  ⚠️ Themen-Treffer nicht nachgezogen: {exc!r}")
    ratslotse_store.close()

    # Texte der Punkt-Anlagen nachladen und einordnen (Änderungsanträge hängen
    # am Punkt, nicht an der Vorlage; council/punkt_texte.py). Läuft VOR dem
    # Schließen von ``council_store`` — sonst scheiterten beide Aufrufe still
    # mit „Cannot operate on a closed database“.
    try:
        from council import punkt_texte
        ptexte = punkt_texte.nachladen(council_store)
        print(f"Punkt-Anlagen: {ptexte['geladen']} von {ptexte['offen']} geladen, {ptexte['antraege']} Anträge.")
        # Und die Anträge kommender Sitzungen lesen (council/motions.py).
        from council import motions
        mstats = motions.nachziehen(council_store)
        ptexte["antraege_gelesen"] = mstats["gelesen"]
        print(f"Anträge gelesen: {mstats['gelesen']} von {mstats['antraege']}.")
    except Exception as exc:  # noqa: BLE001 — Zusatz, nie Blocker des Laufs
        ptexte = {"geladen": 0, "antraege": 0, "antraege_gelesen": 0}
        print(f"Punkt-Anlagen übersprungen: {exc!r}")
    finally:
        council_store.close()
    print(f"Done — {notifications_sent} Meldung(en) eingereiht, {zugestellt} zugestellt.")
    indicators = {
        "Gremien": len(committees),
        "Sitzungen mit Tagesordnung": len(session_ids),
        "Termine im Kalender": len(scheduled),
        "Benachrichtigungen": notifications_sent,
        "Punkt-Anlagen gelesen": ptexte["geladen"],
        "Anträge gelesen": ptexte.get("antraege_gelesen", 0),
        "Tragweite bewertet": bewertet,
        "Tragweite offen": len(offen),
        "Sitzungssätze geschrieben": saetze.get("geschrieben", 0),
        **stats,
        **gemeldet,
    }

    # Offene Punkte, aber kein einziger bewertet: Das ist ein Ausfall, kein
    # Zustand — und muss als Ausfall gemeldet werden. Vorher stand hier nur
    # eine Kennzahl „0", die niemandem auffiel. Erst hier werfen, damit die
    # Meldungen oben trotzdem alle rausgegangen sind.
    if offen and not bewertet:
        for k, v in indicators.items():
            print(f"  {k}: {v}")
        raise RuntimeError(
            f"Tragweite-Bewertung hat 0 von {len(offen)} Punkten bewertet"
            + (f" — {tragweite_fehler}" if tragweite_fehler else
               " — das Modell lieferte für keinen Batch ein verwertbares Ergebnis"))
    return indicators


if __name__ == "__main__":
    from kern.alerts import run_guarded
    run_guarded("check_committees", main)
