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

from council import ris, tagesordnung_mail
from council.ergebnisse import sitzung_href
from council.topic_intel import meldestichtage
from kern import digest_email, notify

logger = logging.getLogger("council.abendmeldungen")

MONATE = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli",
          "August", "September", "Oktober", "November", "Dezember")


def _datum(iso: str) -> str:
    teile = str(iso or "")[:10].split("-")
    try:
        return f"{int(teile[2])}. {MONATE[int(teile[1]) - 1]}"
    except (ValueError, IndexError):
        return str(iso or "")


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
    return [{"number": a["item_number"], "title": a.get("title"),
             "text": a.get("social_text") or a.get("summary")}
            for a in (mit_satz or oeffentlich)]


def _n5_text(sitzung: dict, tops: list[dict], agenda: list[dict] | None = None,
             wichtig: dict[str, int] | None = None) -> tuple[str, str, str | None]:
    """Titel, HTML und Push-Text der Vorabend-Erinnerung.

    Der Titel nennt den **Tag**, nicht „Morgen". Eingereiht wird um 18 Uhr am
    Vorabend, zugestellt aber erst, wenn die Grenzen aus 30a es zulassen: Waren
    an dem Tag schon zwei Meldungen draußen, wartet die Erinnerung bis zum
    nächsten Morgen — und „Morgen, 16:45 Uhr" hieß dann in Wahrheit heute
    (Tims Befund 17.08.2026). Ein Datum stimmt in jedem Fenster.

    Der Körper trägt die **Tagesordnung**. Bis zum 30.11.2026 stand für ein
    Gremien-Abo nur „Schulausschuss am 1. Dezember, 17:00 Uhr, Alte Fleiwa,
    Industriestraße 1d" darin — kein Punkt, kein Weg dorthin außer „Zu
    Ratslotse" (Tims Befund: „da steht gar nichts drin"). Dabei ist N1 ab Werk
    aus: Für viele war diese Erinnerung die einzige Mail zur Sitzung. Jetzt
    steht dort dieselbe Liste wie in der Tagesordnungs-Mail, und bei einem
    Themen-Treffer die getroffenen Punkte mit Titel und Satz statt „TOP Ö 6 —
    Radwege".
    """
    agenda = agenda or []
    zeit = f", {sitzung['session_time']} Uhr" if sitzung.get("session_time") else ""
    wann = f"{_datum(sitzung['session_date'])}{zeit}"
    # Gremium, Ort und TOP-Nummer kommen aus dem Ratsinformationssystem — ins
    # HTML nur maskiert (F26). Der Titel bleibt Klartext (Betreff, Push).
    esc = html.escape
    gremium = esc(str(sitzung["committee"]))
    ort = f", {esc(str(sitzung['location']))}" if sitzung.get("location") else ""
    kopf = f"<p>{gremium} am {_datum(sitzung['session_date'])}{esc(zeit)}{ort}.</p>"

    titel_von = {a["item_number"]: a.get("title") for a in agenda}
    satz_von = {a["item_number"]: a.get("social_text") or a.get("summary") for a in agenda}
    if tops:
        namen = sorted({t["topic_name"] for t in tops})
        title = f"{wann}: {namen[0]} im {sitzung['committee']}" if len(namen) == 1 \
            else f"{wann}: deine Themen im {sitzung['committee']}"
        nummern: list[str] = []
        teile: list[str] = []
        for name in namen:
            teile.append(digest_email.abschnitt(f"Dein Thema · {name}"))
            for t in tops:
                if t["topic_name"] != name:
                    continue
                nr = str(t["item_number"])
                nummern.append(nr)
                teile.append(tagesordnung_mail.punkt_block(
                    {"number": nr, "title": titel_von.get(nr), "text": satz_von.get(nr)}))
        punkte = "".join(teile)
        ziel = sitzung_href(sitzung["ksinr"], list(dict.fromkeys(nummern))) \
            if sitzung.get("ksinr") else None
        grund = ""
    else:
        title = f"{wann}: {sitzung['committee']} tagt"
        punkte = tagesordnung_mail.aufzaehlung(_punkte_der_sitzung(agenda), wichtig or {})
        ziel = sitzung_href(sitzung["ksinr"]) if sitzung.get("ksinr") else None
        grund = digest_email.gremium_abo_begruendung(str(sitzung["committee"]))

    # Der Weg zur ganzen Tagesordnung — mit Anlagen und dem nichtöffentlichen
    # Teil — ist derselbe wie in der Tagesordnungs-Mail: Knopf in die App,
    # Ratsinfo als leiser Nebenlink.
    wege = ""
    if ziel:
        wege = (digest_email.knopf(ziel, "Tagesordnung ansehen")
                + digest_email.nebenlink(ris.session_url(int(sitzung["ksinr"])),
                                         "Im Ratsinformationssystem öffnen"))
    # Datum und Ort stehen schon im Betreff — der Push nennt die Sache.
    push = tagesordnung_mail.push_kurz(punkte) or None
    return title, kopf + punkte + wege + grund, push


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
        wichtig = council_store.agenda_wichtigkeit(ksinr)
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
            title, html, push = _n5_text(sitzung, tops, agenda, wichtig)
            if notify.einreihen(ratslotse_store, owner_id, notify.N5_VORABEND, title, html,
                                sitzung_href(ksinr, [str(t["item_number"]) for t in tops]),
                                push_text=push):
                ratslotse_store.mark_evening_notice(notify.N5_VORABEND, str(ksinr), owner_id)
                eingereiht += 1
    return eingereiht


# --------------------------------------------------------------- N6 ----------

ERGEBNIS_WORT = {
    "accepted": "angenommen", "rejected": "abgelehnt", "postponed": "vertagt",
    "noted": "zur Kenntnis genommen", "no_decision": "ohne Beschluss",
    "settled": "als behandelt erklärt",
}


def _n6_text(beschluesse: list[dict]) -> tuple[str, str]:
    zaehler: dict[str, int] = {}
    for d in beschluesse:
        wort = ERGEBNIS_WORT.get(d.get("outcome") or "", "entschieden")
        zaehler[wort] = zaehler.get(wort, 0) + 1
    n = len(beschluesse)
    title = f"Diese Woche: {n} {'Beschluss' if n == 1 else 'Beschlüsse'} zu deinen Themen"
    bilanz = ", ".join(f"{k} {w}" for w, k in sorted(zaehler.items(), key=lambda x: -x[1]))
    # Absolute Links: In einer E-Mail gibt es keine Basis, gegen die
    # ``/council/…`` aufgelöst werden könnte — relativ wären sie dort tot.
    zeilen = "".join(
        f"<li style='margin-bottom:6px'>"
        f"<a href=\"{digest_email.absolut(f'/council/decision?id={d["id"]}')}\">"
        f"{html.escape((d.get('title') or 'Beschluss').strip())}</a>"
        f" — {ERGEBNIS_WORT.get(d.get('outcome') or '', 'entschieden')}</li>"
        for d in beschluesse[:10])
    rest = "" if n <= 10 else f"<p>… und {n - 10} weitere.</p>"
    return title, f"<p>{bilanz}.</p><ul style='margin:0;padding-left:18px'>{zeilen}</ul>{rest}"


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
    seit = (heute - timedelta(days=7)).isoformat()
    sitzung_seit, protokoll_seit = meldestichtage(heute)
    jahr, woche, _ = heute.isocalendar()
    wochen_key = f"{jahr}-W{woche:02d}"
    eingereiht = 0

    for owner_id in ratslotse_store.owners_with_topic_matches_since(seit):
        # Einmal je Konto und Kalenderwoche — derselbe Grund wie bei N5.
        if ratslotse_store.evening_notice_sent(notify.N6_WOCHE, wochen_key, owner_id):
            continue
        ids = ratslotse_store.topic_match_decision_ids_since(owner_id, seit)
        aktuell = council_store.meldewuerdige_beschluss_ids(
            ids, sitzung_seit=sitzung_seit, protokoll_seit=protokoll_seit)
        ids = [i for i in ids if i in aktuell]
        if not ids:
            continue
        beschluesse = council_store.get_decisions_by_ids(ids)
        if not beschluesse:
            continue
        title, html = _n6_text(beschluesse)
        if notify.einreihen(ratslotse_store, owner_id, notify.N6_WOCHE, title, html, "/topics"):
            ratslotse_store.mark_evening_notice(notify.N6_WOCHE, wochen_key, owner_id)
            eingereiht += 1
    return eingereiht
