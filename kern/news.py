"""„Neu bei Ratslotse" verschicken — die Highlights eines Releases als Mail/Push.

Der Text kommt aus ``kern/releases.py``, der Weg aus ``kern/notify.py``. Dass
er über die **Warteschlange** geht und nicht direkt an ``send_email``, ist der
Punkt: Nur so greifen der Aus-Schalter des Kontos, der eigene Anlass-Schalter
(``N7_NEWS``), die Nachtruhe, die Tagesgrenze und die Wiederholung bei einem
Zustell-Ausfall. Eine Ankündigung, die diese vier Grenzen umgeht, wäre genau
der Newsletter, der Ratslotse nicht sein soll.

**Von Hand, nicht aus einem Cron.** Alle anderen Anlässe reagieren auf den Rat;
dieser hier auf uns. Er wird im Admin-Panel ausgelöst, wenn der Deploy ein paar
Tage stabil ist — Ausliefern und Ankündigen sind zwei Entscheidungen.

**Zweimal drücken schadet nicht.** ``news_sent_version`` am Konto vermerkt, wer
diese Version schon bekommen hat; der zweite Lauf findet null Empfänger. Auch
Konten, für die nichts eingereiht wurde (Anlass aus, Zustellung aus), werden
vermerkt — sonst fragte sie jeder weitere Lauf erneut.
"""
from __future__ import annotations

import html
import logging

from kern import digest_email, notify, releases
from kern.releases import Release

logger = logging.getLogger("kern.news")

#: Wohin der Tipp auf die Push-Mitteilung führt: die Übersicht, auf der die
#: Karte steht. Ein einzelnes Highlight wäre das falsche Ziel — die Meldung
#: kündigt mehrere an.
TAP_ZIEL = "/dashboard"


def title_for(release: Release) -> str:
    """Die Betreffzeile: Was es gibt, nicht welche Zahl es trägt.

    Die Version steht in der Karte und im Changelog. Im Postfach konkurriert
    „Ratslotse 2.3.0" mit allem anderen — der Halbsatz aus dem Eintrag sagt
    wenigstens, worum es geht.
    """
    return f"Neu bei Ratslotse: {release.title}"


def push_text_for(release: Release) -> str:
    """Die Vorschau auf dem Sperrbildschirm — die Sachen, nicht die Einleitung.

    Dieselbe Regel wie bei den Ratsmeldungen (``kern.notify._buendel``): Dort
    sind es die Titel der Posten, hier die der Highlights.
    """
    text = " · ".join(h.title for h in release.highlights)
    return text[:179] + "…" if len(text) > 180 else text


#: Die Farben der Ankündigung — dieselben wie die Hülle (``kern.digest_email``).
_BLAU = "#0764a6"
_SIGNAL = "#d9480f"
_TEXT = "#0f172a"
_GRAU = "#64748b"
_RAHMEN = "#dbe5ee"
_FLAECHE = "#f3f7fb"


_ZAHLWORT = {2: "zwei", 3: "drei", 4: "vier"}


def _version_kurz(version: str) -> str:
    """„3.0.0" → „3.0" — so steht die Zahl auch auf der Karte."""
    teile = version.split(".")
    return ".".join(teile[:2]) if len(teile) >= 2 else version


def _logo(release: Release) -> str:
    """Das Logo der Ausgabe über der Überschrift; ohne eins steht dort nichts
    (Lotti trägt schon der Kopf der Hülle)."""
    if not release.logo_png:
        return ""
    return (
        f"<img src='{digest_email.absolut(release.logo_png)}' alt='' width='104' height='104' "
        "style='display:block;width:104px;height:104px;border:0;margin:0 0 14px'>"
    )


def _highlight_block(h: releases.Highlight, nr: int) -> str:
    """Ein Feature als eigene Karte: Szene oben (verlinkt), darunter Nummer,
    Titel, Satz und der Weg dorthin als Verb („Mein Viertel ausprobieren →")."""
    ziel = digest_email.absolut(h.url)
    quelle = h.mail_image or (
        (h.media.poster if h.media.kind == "video" else h.media.src) if h.media else None)
    bild = ""
    if quelle:
        alt = html.escape(h.media.alt if h.media else h.title, quote=True)
        bild = (
            f"<a href='{ziel}' style='display:block;text-decoration:none'>"
            f"<img src='{digest_email.absolut(quelle)}' alt='{alt}' width='552' "
            "style='display:block;width:100%;max-width:552px;height:auto;border:0;"
            "border-radius:12px 12px 0 0'></a>"
        )
    return (
        f"<div style='margin-top:20px;border:1px solid {_RAHMEN};border-radius:13px;"
        "overflow:hidden;background:#ffffff'>"
        f"{bild}"
        "<div style='padding:16px 18px 18px'>"
        f"<div style='font-size:12px;font-weight:700;letter-spacing:0.08em;color:{_BLAU}'>"
        f"NEU · {nr}</div>"
        f"<div style='margin-top:4px;font-size:18px;font-weight:700;line-height:1.3;color:{_TEXT}'>"
        f"{html.escape(h.title)}</div>"
        f"<div style='margin-top:6px;font-size:15px;line-height:1.55;color:{_TEXT}'>"
        f"{html.escape(h.text)}</div>"
        f"<div style='margin-top:12px'><a href='{ziel}' style='color:{_BLAU};font-size:15px;"
        f"font-weight:600;text-decoration:none'>{html.escape(h.action or 'Ansehen')} &rarr;</a></div>"
        "</div></div>"
    )


def body_html(release: Release) -> str:
    """Der Meldungskörper für Mail und Warteschlange.

    Ohne Hülle und ohne Anrede — beides setzt ``kern.delivery.deliver_message``
    beim Zustellen. Oben Version und Name des Updates, dann je großes Feature
    eine Karte mit einer **Szene aus dem Clip** (nicht dessen Titelbild),
    darunter „Außerdem neu" für die kleinen Dinge, der eine Knopf zurück in die
    App und ein Gruß. Überarbeitet am 08.11.2026 (Tim: „ein bisschen
    aufwerten, dass sie schöner wirkt"): Vorher standen vier gleich gebaute
    Absätze mit Titelbildern untereinander, und das kleine Nebenbei-Feature
    wog so viel wie die drei großen.
    """
    gross = [h for h in release.highlights if not h.aside]
    nebenbei = [h for h in release.highlights if h.aside]
    zahl = _ZAHLWORT.get(len(gross), len(gross))
    teile = [
        # Der Satz gehört direkt unter die Anrede („Moin Tim,“ setzt
        # ``deliver_message``), erst danach Version und Name — Tim 08.11.2026:
        # Anrede und dann sofort „NEU IN VERSION 3.0“ las sich abgehackt.
        # Nicht der Teaser der Karte: Der verspricht „je ein kurzes Video“,
        # und in der Mail läuft keins. Und keine App: Die neue ist noch nicht
        # im Store, die Videos zeigt die Karte beim nächsten Besuch.
        f"<p style='margin:0 0 22px;font-size:15px;line-height:1.55;color:{_TEXT}'>"
        f"bei Ratslotse gibt es {zahl} neue Möglichkeiten, die Arbeit des Rates "
        "nachzuvollziehen. Wenn du dich das nächste Mal anmeldest, findest du zu jeder "
        "Neuerung ein kurzes Video.</p>",
        _logo(release),
        f"<div style='font-size:12px;font-weight:700;letter-spacing:0.12em;color:{_SIGNAL}'>"
        f"NEU IN VERSION {html.escape(_version_kurz(release.version))}</div>",
        # Nicht der Name der Karte („Das Erklär-Update“): In der Mail sagt die
        # Überschrift, was drinsteht (Tims Text 08.11.2026).
        f"<div style='margin-top:6px;font-size:26px;font-weight:800;line-height:1.2;color:{_TEXT}'>"
        f"{str(zahl).capitalize()} Neuerungen bei Ratslotse</div>",
    ]
    teile += [_highlight_block(h, i) for i, h in enumerate(gross, start=1)]
    # Das kleine Feature unter „Außerdem neu": Titel, Satz und — wenn es eins
    # hat — sein Bild darunter (für 3.0 eine kleine Zeitleiste).
    zeilen = []
    for h in nebenbei:
        bild = (
            f"<a href='{digest_email.absolut(h.url)}' style='display:block;margin-top:10px'>"
            f"<img src='{digest_email.absolut(h.mail_image)}' alt='' width='516' "
            "style='display:block;width:100%;max-width:516px;height:auto;border:0;border-radius:10px'></a>"
            if h.mail_image else ""
        )
        zeilen.append(
            "<div style='margin-top:10px'>"
            f"<a href='{digest_email.absolut(h.url)}' style='color:{_TEXT};font-weight:700;"
            f"text-decoration:none'>{html.escape(h.title)}</a>"
            f"<div style='margin-top:2px;color:{_TEXT}'>{html.escape(h.text)}</div>{bild}</div>"
        )
    if zeilen:
        teile.append(
            f"<div style='margin-top:22px;padding:16px 18px;border-radius:13px;background:{_FLAECHE};"
            "font-size:15px;line-height:1.55'>"
            f"<div style='font-size:12px;font-weight:700;letter-spacing:0.08em;color:{_GRAU}'>"
            "AUSSERDEM NEU</div>"
            + "".join(zeilen)
            + "</div>"
        )
    teile.append(digest_email.knopf(TAP_ZIEL, "Jetzt Ratslotse öffnen"))
    teile.append(
        f"<p style='margin:22px 0 0;font-size:15px;line-height:1.55;color:{_TEXT}'>"
        "Viel Spaß beim Ausprobieren! Wenn dir etwas auffällt, schreib mir gern über die "
        "Feedbackfunktion in Ratslotse.<br>Lotti</p>"
    )
    teile.append(
        digest_email.nebenlink(
            digest_email.absolut("/changelog"), "Alle Änderungen dieser Version"))
    # Ohne Zeilenumbrüche zusammensetzen: Die Hülle rendert mit
    # ``white-space:pre-wrap``, jedes ``\n`` zwischen den Blöcken wäre eine
    # sichtbare Leerzeile (dieselbe Falle wie in ``digest_email.buendel``).
    return "".join(teile)


def recipients(store, release: Release) -> list[int]:
    """Wer diese Ankündigung noch bekommen soll.

    Drei Bedingungen, jede mit einem Grund:

    * **noch nicht angeschrieben** — ``news_sent_version`` liegt unter dieser
      Version (Hochwassermarke, verglichen über ``releases.version_key``).
    * **die Karte noch nicht weggeklickt** — wer die Neuigkeiten schon gesehen
      hat, braucht keine Mail darüber. Die Mail ist für die, die nicht von
      selbst vorbeikommen.
    * **das Konto ist älter als das Release** — wer danach dazugekommen ist,
      hat das Feature von der ersten Minute an gehabt.

    Ob jemand Mail, Push oder nichts will, steht hier bewusst **nicht**: Das
    entscheidet ``notify.einreihen`` für alle Anlässe an einer Stelle.
    """
    ziel = releases.version_key(release.version)

    def erledigt(marke: str | None) -> bool:
        """Deckt diese Marke die Zielversion schon ab? Eine unlesbare Marke
        gilt als „nichts gemerkt" — lieber eine Ankündigung zu viel als eine
        Person, die wegen eines kaputten Werts nie wieder etwas hört."""
        if not marke:
            return False
        try:
            return releases.version_key(marke) >= ziel
        except ValueError:
            return False

    return [
        konto["id"] for konto in store.news_candidates()
        if not erledigt(konto.get("news_sent_version"))
        and not erledigt(konto.get("news_seen_version"))
        and (konto.get("created_at") or "")[:10] < release.date
    ]


def announce(store, release: Release, *, dry_run: bool = False) -> dict:
    """Die Ankündigung einreihen. Gibt Kennzahlen zurück.

    ``queued`` zählt die tatsächlich eingereihten Meldungen, ``skipped`` die
    Konten, die den Anlass abgeschaltet haben (``einreihen`` gibt dort 0
    zurück). Beide gelten danach als angeschrieben: Ein Nein ist eine Antwort,
    keine offene Aufgabe.

    ``dry_run`` zählt nur — der Weg, mit dem das Admin-Panel die Empfängerzahl
    zeigt, bevor jemand drückt.
    """
    empfaenger = recipients(store, release)
    if dry_run:
        return {"recipients": len(empfaenger), "queued": 0, "skipped": 0}

    titel = title_for(release)
    text = body_html(release)
    push = push_text_for(release)
    erledigt: list[int] = []
    queued = 0
    for owner_id in empfaenger:
        try:
            if notify.einreihen(store, owner_id, notify.N7_NEWS, titel, text,
                                TAP_ZIEL, push_text=push):
                queued += 1
        except Exception:
            # Ein einzelnes Konto darf den Lauf nicht beenden. Es bleibt
            # unmarkiert und kommt beim nächsten Drücken wieder dran — deshalb
            # steht es NICHT in `erledigt`.
            logger.exception("Release-Ankündigung für Konto %s fehlgeschlagen", owner_id)
            continue
        erledigt.append(owner_id)
    store.mark_news_sent(erledigt, release.version)
    return {"recipients": len(erledigt), "queued": queued,
            "skipped": len(erledigt) - queued}
