"""N5 „Morgen wird darüber gesprochen" und N6 „Die Woche im Rat" (Design 30a).

Beide sind Abend-Anlässe um 18 Uhr und beide **standardmäßig aus** — deshalb
wohnen sie in einem Modul und laufen aus einem Cron (``scripts/abendmeldungen.py``):

* **N5 · Vorabend.** Erinnerung für alle, die zuhören gehen oder vorher noch
  eine Mail an ihre Fraktion schreiben wollen. Nutzt ausschließlich die schon
  gespeicherten Treffer aus N1/N2 (``council_agenda_matches`` und die
  Gremien-Abos) — keine neue Klassifikation, kein Sprachmodell.
* **N6 · Wochenüberblick.** Sonntags eine Nachricht für alles. Wer ihn
  einschaltet, kann N1–N3 guten Gewissens ausschalten. Fällt in Sitzungspausen
  ersatzlos aus: Ohne Beschlüsse in der Woche gibt es nichts zu berichten —
  „nie ohne Ereignis" (30a, Grenze 3).

Zur Herkunft von N6: Das Artboard nimmt an, „die Digest-Strecke aus
digest_email.py läuft bereits — sie bekommt nur eine Push-Kurzfassung dazu."
Das trifft nicht zu. ``kern/digest_email.py`` rendert nur die Mail-Hülle
(``render_html_email``); einen wöchentlichen Digest-Job gibt es nicht und gab es
nicht. N6 ist deshalb hier neu gebaut — auf ``council_topic_matches``, also den
Beschluss-Treffern zu den eigenen Themen.
"""
from __future__ import annotations

import html
import logging
from datetime import date, timedelta
from typing import Any

from council import ergebnisse, tagesordnung_mail, themen_mail
from council.ergebnisse import sitzung_href
from council.mail_bausteine import datum as _datum
from council.mail_bausteine import sitzung_laden, wochentag_datum
from council.topic_intel import meldestichtage
from kern import digest_email, notify

logger = logging.getLogger("council.abendmeldungen")

# --------------------------------------------------------------- N5 ----------

def _punkte_der_sitzung(agenda: list[dict]) -> list[dict]:
    """Die öffentlichen Punkte, wie die Tagesordnungs-Mail sie zeigt.

    Gezeigt wird, wozu es einen Satz gibt — der Kartentext, sonst die
    Kurzfassung (dieselbe Reihenfolge wie in der App, ``agenda_items``). Die
    Kurzfassung lässt Routine von sich aus weg; „Feststellung der
    Beschlussfähigkeit" und „Genehmigung des Protokolls" stehen also nicht da.

    Ist zu keinem Punkt etwas geschrieben, kommen alle öffentlichen Titel —
    die Tagesordnung, wie das Ratsinformationssystem sie führt. Geschrieben
    wird hier nichts: N5 ruft kein Sprachmodell (s. Modulkopf).
    """
    oeffentlich = [a for a in agenda if a.get("is_public")]
    mit_satz = [a for a in oeffentlich if a.get("social_text") or a.get("summary")]
    return [{"number": a["item_number"], "text": a.get("social_text") or a.get("summary")}
            for a in (mit_satz or oeffentlich)]


def _n5_text(session: Any, tops: list[dict], agenda: list[dict],
             store: Any) -> tuple[str, str, str | None]:
    """Titel, HTML und Push-Text der Vorabend-Erinnerung.

    Titel und Einleitung nennen den **Tag**, nicht „Morgen". Eingereiht wird um
    18 Uhr am Vorabend, zugestellt aber erst, wenn die Grenzen aus 30a es
    zulassen: Waren an dem Tag schon zwei Meldungen draußen, wartet die
    Erinnerung bis zum nächsten Morgen — und „Morgen, 16:45 Uhr" hieß dann in
    Wahrheit heute (Tims Befund 17.08.2026). Ein Datum stimmt in jedem Fenster.

    Der Körper trägt die **Tagesordnung**: bei einem Gremien-Abo dieselbe wie in
    der Tagesordnungs-Mail, bei einem Themen-Treffer die getroffenen Punkte wie
    in der Themen-Mail. Bis zum 30.11.2026 stand für ein Gremien-Abo nur Datum
    und Ort darin (Tims Befund: „da steht gar nichts drin").
    """
    zeit = f", {session.session_time} Uhr" if session.session_time else ""
    wann = f"{_datum(session.session_date)}{zeit}"
    # Names from the council information system go into HTML escaped only (F26);
    # the title stays plain text (subject, push).
    tagt = (f"Am {html.escape(wochentag_datum(str(session.session_date)))} tagt der "
            f"{html.escape(str(session.committee))}")
    if not tops:
        title = f"{wann}: {session.committee} tagt"
        body, push = tagesordnung_mail.tagesordnung(
            session, _punkte_der_sitzung(agenda), store, intro=f"{tagt}{{anzahl}}", im_buendel="Erinnerung")
        return title, body + digest_email.gremium_abo_begruendung(str(session.committee)), push

    namen = sorted({t["topic_name"] for t in tops})
    title = f"{wann}: {namen[0]} im {session.committee}" if len(namen) == 1 \
        else f"{wann}: deine Themen im {session.committee}"
    nummern = list(dict.fromkeys(str(t["item_number"]) for t in tops))
    try:
        ctx = themen_mail.kontext_laden(session, nummern, store)
    except Exception:  # noqa: BLE001 — a plain reminder beats none
        logger.exception("Kontext für Sitzung %s fehlgeschlagen", session.ksinr)
        ctx = themen_mail.kontext_laden(session, nummern, None)
    satz_von = {str(a["item_number"]): a.get("social_text") or a.get("summary") for a in agenda}
    for it in ctx.items:
        it.topics = list(dict.fromkeys(
            t["topic_name"] for t in tops if str(t["item_number"]) == it.item_number))
        themen_mail.satz_nachtragen(it, satz_von.get(it.item_number))
        # A reminder, not the briefing: that came with the topic mail.
        it.last_decision, it.dispute, it.glossary, it.stationen = None, None, None, []
    if len(namen) <= 2:
        wem = ("Zu deinem Thema " if len(namen) == 1 else "Zu deinen Themen ") \
            + " und ".join(f"<b>{html.escape(n)}</b>" for n in namen)
    else:
        wem = f"Zu {len(namen)} deiner Themen"
    n = len(ctx.items)
    intro = f"{tagt}. {wem} {'steht ein Punkt' if n == 1 else f'stehen {n} Punkte'} an."
    return title, themen_mail.render_body(session, ctx, intro=intro), \
        themen_mail.push_kurz(session, nummern, ctx=ctx) or None


def vorabend(council_store, ratslotse_store, heute: date | None = None) -> int:
    """N5: Für alle Sitzungen von morgen die Erinnerungen einreihen.

    Empfänger sind, wer für diese Sitzung einen Themen-Treffer hat **oder** das
    Gremium abonniert hat — dieselben zwei Wege wie bei N1/N2, nur ohne neue
    Klassifikation.
    """
    heute = heute or date.today()
    morgen = (heute + timedelta(days=1)).isoformat()
    eingereiht = 0

    for sitzung in council_store.sessions_on(morgen):
        ksinr = sitzung.get("ksinr")
        if not ksinr:
            continue  # nur terminiert, ohne Tagesordnung — nichts zu erinnern
        # Einmal je Sitzung, nicht je Konto: Tagesordnung samt Sätzen und
        # Bewertung liegen schon in der Datenbank (N1, Nachtläufe).
        agenda = council_store.agenda_items(ksinr)
        session = sitzung_laden(council_store, int(ksinr))
        if session is None:
            continue
        empfaenger: dict[int, list[dict]] = {}
        for owner_id in ratslotse_store.owners_with_agenda_match(ksinr):
            empfaenger[owner_id] = ratslotse_store.agenda_matches_for_owner(
                owner_id, [ksinr]).get(ksinr, [])
        for owner_id in ratslotse_store.owners_subscribed_to(sitzung["committee"]):
            empfaenger.setdefault(owner_id, [])

        for owner_id, tops in empfaenger.items():
            # Merkmarke je (Konto, Sitzung): Ein zweiter Lauf am selben Abend
            # — von Hand oder nach einem Absturz — reihte sonst alles noch
            # einmal ein, und die Erinnerung käme doppelt.
            if ratslotse_store.evening_notice_sent(notify.N5_VORABEND, str(ksinr), owner_id):
                continue
            title, body, push = _n5_text(session, tops, agenda, council_store)
            if notify.einreihen(ratslotse_store, owner_id, notify.N5_VORABEND, title, body,
                                sitzung_href(ksinr, [str(t["item_number"]) for t in tops]),
                                push_text=push):
                ratslotse_store.mark_evening_notice(notify.N5_VORABEND, str(ksinr), owner_id)
                eingereiht += 1
    return eingereiht


# --------------------------------------------------------------- N6 ----------

#: Decisions the weekly mail shows; the rest is a number and a link.
_N6_MAX = 10


def _n6_text(themen: list[tuple[str, list[dict]]], titel: dict[int, str]) -> tuple[str, str]:
    """Title and HTML of the weekly mail: the decisions under their topics."""
    alle = [d for _, liste in themen for d in liste]
    zaehler: dict[str, int] = {}
    for d in alle:
        wort = ergebnisse.ERGEBNIS_WORT.get(d.get("outcome") or "", "entschieden")
        zaehler[wort] = zaehler.get(wort, 0) + 1
    n = len(alle)
    anzahl = ergebnisse.anzahl(alle)
    bilanz = ", ".join(f"{k} {w}" for w, k in sorted(zaehler.items(), key=lambda x: -x[1]))
    # In turns, so that the first topics do not use up all the places: a topic
    # with four results was missing, or announced with a single one.
    platz = [0] * len(themen)
    for _ in range(min(n, _N6_MAX)):
        platz[min((i for i, (_, liste) in enumerate(themen) if platz[i] < len(liste)), key=platz.__getitem__)] += 1
    gruppen = [{"name": name, "beschluesse": liste[:p], "alle": liste}
               for (name, liste), p in zip(themen, platz, strict=True) if p]
    mehr = n - _N6_MAX
    rest = (f"<p style='margin:16px 0 0'>… und {'ein weiteres Ergebnis' if mehr == 1 else f'{mehr} weitere'}.</p>"
            if mehr > 0 else "")
    return (f"Diese Woche: {anzahl} zu deinen Themen",
            f"<p style='margin:0'>Diese Woche gibt es <b>{anzahl}</b> zu deinen Themen: {bilanz}.</p>"
            + ergebnisse.gruppen_html(gruppen, titel, wo=True) + rest
            + digest_email.knopf("/topics", "Alle Treffer ansehen"))


def wochenueberblick(council_store, ratslotse_store, heute: date | None = None) -> int:
    """N6: Sonntags eine Nachricht mit den Beschlüssen der Woche zu den eigenen
    Themen. Ohne Treffer passiert nichts — die App schweigt lieber.

    „Der Woche" heißt: diese Woche neu zugeordnet **und** aktuell nach
    ``topic_intel.meldestichtage`` — dieselbe Regel wie die Abgleich-Mail.
    Die Zuordnung allein reichte nicht: Ein neu angelegtes Thema bekommt beim
    ersten Abgleich seinen ganzen Bestand gestempelt, und ein Nachlauf alter
    Protokolle ebenso. Am 27.09.2026 stand deshalb der Masterplan Fliegerhorst
    von 2019 unter „Diese Woche: 13 Beschlüsse zu deinen Themen".
    """
    heute = heute or date.today()
    # From the hour of the last run: the weekly matching stamps its hits on
    # Sunday morning, and a bare date would report last Sunday's once more.
    seit = f"{heute - timedelta(days=7)}T18:00"
    sitzung_seit, protokoll_seit = meldestichtage(heute)
    jahr, woche, _ = heute.isocalendar()
    wochen_key = f"{jahr}-W{woche:02d}"
    eingereiht = 0

    for owner_id in ratslotse_store.owners_with_topic_matches_since(seit):
        # Einmal je Konto und Kalenderwoche — derselbe Grund wie bei N5.
        if ratslotse_store.evening_notice_sent(notify.N6_WOCHE, wochen_key, owner_id):
            continue
        treffer = ratslotse_store.topic_matches_since(owner_id, seit)
        aktuell = council_store.meldewuerdige_beschluss_ids(
            list({i for _, i in treffer}), sitzung_seit=sitzung_seit, protokoll_seit=protokoll_seit)
        je_thema: dict[str, list[dict]] = {}
        gesehen: set[int] = set()
        for name, i in treffer:
            # A decision two topics share stands under the first.
            if i in aktuell and i not in gesehen and (d := council_store.get_decision(i)):
                gesehen.add(i)
                je_thema.setdefault(" ".join(name.split()), []).append(d)
        if not je_thema:
            continue
        for liste in je_thema.values():
            liste.sort(key=ergebnisse._tragweite, reverse=True)
        themen = sorted(je_thema.items(), key=lambda t: ergebnisse._tragweite(t[1][0]), reverse=True)
        title, body = _n6_text(themen, ergebnisse.kurztitel(
            council_store, [d for _, liste in themen for d in liste]))
        if notify.einreihen(ratslotse_store, owner_id, notify.N6_WOCHE, title, body, "/topics"):
            ratslotse_store.mark_evening_notice(notify.N6_WOCHE, wochen_key, owner_id)
            eingereiht += 1
    return eingereiht
