"""Die Ratslotse-E-Mail: Hülle und Bausteine.

Alles inline gestylt und ohne Layout-Tabellen — das überlebt die meisten
Mail-Programme. Bilder kommen als absolute HTTPS-Adresse von ratslotse.de;
etwas anderes lädt kein Client.

Zum Dunkelmodus: Apple Mail und Outlook färben helle Flächen eigenmächtig um.
Deshalb steht die Marke NICHT als blauer Text auf Weiß (den dreht der Client zu
Blau auf Schwarz und der Kontrast bricht weg), sondern als Bildmarke mit
eigenem Hintergrund — die bleibt in beiden Modi, wie sie ist. Aus demselben
Grund trägt jede Mail oben einen **Mail-Helden**: eine 3D-Lotti-Szene mit
eigenem Hintergrund (``web/frontend/public/mail/held-*.png``, gebaut von
``scripts/mail_helden/bauen.py``) — ein Bild mit eigenem Hintergrund statt
einer Farbfläche, die ein Client umfärben könnte.
"""
from __future__ import annotations

import html
import os
import re
from datetime import date

# Eigene Konstante statt Import aus kern.notify: notify → delivery →
# digest_email wäre ein Ring. Beide lesen dieselbe Umgebungsvariable.
from kern.mail_links import markiere

APP_BASE_URL = os.environ.get("APP_BASE_URL", "https://ratslotse.de").rstrip("/")


def absolut(pfad_oder_url: str) -> str:
    """App-Pfad → volle Adresse. In einer E-Mail gibt es keine Basis, gegen die
    ein relativer Link aufgelöst werden könnte. Was schon absolut ist (etwa ein
    Ratsinfo-Link), bleibt unangetastet."""
    ziel = (pfad_oder_url or "").strip()
    if not ziel:
        return APP_BASE_URL
    return f"{APP_BASE_URL}{ziel}" if ziel.startswith("/") else ziel

# Bildmarke (256×256, runde Kachel mit eigenem Hintergrund) — liegt im
# öffentlichen Verzeichnis des Frontends.
LOGO_URL = f"{APP_BASE_URL}/logo-mark.png"

# Innen DOPPELTE Anführungszeichen: Die style-Attribute dieser Datei sind
# einfach gequotet — mit 'Segoe UI' endete das Attribut mitten im Font-Stack,
# und alles dahinter (Farbe, Hintergrund!) fiel je nach Client weg.
_FONT = '-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif'
_MONO = '"SF Mono",SFMono-Regular,Consolas,"Liberation Mono",Menlo,monospace'
_BLAU = "#0764a6"      # Hafenblau, --primary
_TEXT = "#0f172a"
_GRAU = "#64748b"
_LEISE = "#94a3b8"
_LINIE = "#e2e8f0"
_SEITE = "#eef4f9"     # Seiten-Grund hinter der Karte, nah an der App-Seite
_RAHMEN = "#dbe5ee"    # Kartenrahmen, hsl(208 32% 89%)
_TEXT_2 = "#475569"    # secondary text on a tinted box, where _GRAU gets too pale
_TINT = "#eef5fb"      # primary tint behind the session tile
_KASTEN = "#f6f8fa"    # quiet box: earlier decision, arguments

# Die Mail-Helden: je Anlass eine 3D-Lotti-Szene (600×210, geliefert in 2×).
# Wer eine Mail baut, wählt hier — nicht mit einem freien Dateinamen.
HELDEN: dict[str, str] = {
    "meldung": "Lotti liest vor, ein Küken sitzt auf dem Papierstapel",
    "willkommen": "Lotti und zwei Küken winken neben dem Wort Moin",
    "passwort": "Lotti hält den Schlüssel zu einem großen Schloss",
    "freigeschaltet": "Lotti und zwei Küken jubeln vor einem offenen Schloss",
    "abschied": "Lotti winkt, ein Küken fährt im Papierboot davon",
    "erinnerung": "Lotti zeigt auf eine Liste, der erste Punkt ist abgehakt",
    "feedback": "Lotti hört einem Küken aufmerksam zu",
    "alarm": "Lotti staunt neben einer läutenden Schiffsglocke",
}


def held_bild(held: str | None) -> str:
    """Der Bildstreifen oben in der Karte. ``None`` = Karte ohne Helden."""
    if not held:
        return ""
    alt = HELDEN[held]
    return (
        f"<img src='{APP_BASE_URL}/mail/held-{held}.png' width='598' alt='{_esc(alt)}' "
        "style='display:block;width:100%;height:auto;border:0'>"
    )


def _esc(text: str) -> str:
    return html.escape(text or "")


def _display_date(pub_date: str) -> str:
    d = (pub_date or "").split("-")
    return f"{d[2]}.{d[1]}.{d[0]}" if len(d) == 3 else pub_date


def kopfzeile(unterzeile: str = "") -> str:
    """Bildmarke + Wortmarke, optional mit einer ruhigen zweiten Zeile.

    Die EINE Tabelle in dieser Datei, und zwar mit Grund: Outlook unter Windows
    rendert mit der Word-Engine und kennt weder `flex` noch `gap` — Logo und
    Schriftzug lägen dort untereinander statt nebeneinander. Für zwei Zellen
    nebeneinander ist die Tabelle in E-Mails das robuste Mittel, nicht das
    veraltete.
    """
    zweite = (
        f"<div style='margin-top:3px;color:{_GRAU};font-size:13px'>{_esc(unterzeile)}</div>"
        if unterzeile else ""
    )
    return (
        "<table role='presentation' cellpadding='0' cellspacing='0' border='0'><tr>"
        "<td style='padding-right:12px;vertical-align:middle'>"
        f"<img src='{LOGO_URL}' width='44' height='44' alt='Ratslotse' "
        "style='width:44px;height:44px;border-radius:11px;display:block;border:0'>"
        "</td>"
        "<td style='vertical-align:middle'>"
        f"<div style='font-size:19px;font-weight:700;color:{_BLAU};line-height:1.15'>Ratslotse</div>"
        f"{zweite}"
        "</td></tr></table>"
    )


def knopf(pfad_oder_url: str, beschriftung: str) -> str:
    """DIE eine Handlung der Mail. Bewusst ein gefüllter Block statt eines
    Textlinks: In der Mail ist er der Weg zurück in die App."""
    return (
        f"<div data-knopf style='margin-top:20px'><a href='{absolut(pfad_oder_url)}' "
        f"style='display:inline-block;background:{_BLAU};color:#ffffff;text-decoration:none;"
        "padding:11px 20px;border-radius:10px;font-size:15px;font-weight:600'>"
        f"{_esc(beschriftung)}</a></div>"
    )


def nebenlink(url: str, beschriftung: str) -> str:
    """Kleiner Verweis nach draußen (Ratsinformationssystem) — bewusst leiser
    als der Knopf: Die Quelle soll erreichbar sein, aber nicht der Hauptweg."""
    return (
        f"<div data-nebenlink style='margin-top:10px'><a href='{url}' "
        f"style='color:{_GRAU};text-decoration:underline;font-size:13px'>{_esc(beschriftung)}</a></div>"
    )


def meta(text: str) -> str:
    """Die leise Zeile unter einem Titel: Gremium, Datum — Einordnung, kein Link.

    Sie stand lange nirgends, und genau das führte am 30.08.2026 zur Rückfrage
    „warum bekomme ich diese Mail mit diesem alten Beschluss?": Die Meldung
    trug nur den Titel, und in dem stand zufällig ein fremdes Datum (das der
    Anfrage), nicht das der Sitzung.
    """
    return (
        f"<div style='margin-top:3px;color:{_GRAU};font-size:13px;line-height:1.4'>"
        f"{_esc(text)}</div>"
    )


#: Badge colours. Blue strengths for what is planned; green, red and amber only
#: say how something ended or what became of an item.
_PILLEN = {
    "voll": f"background:{_BLAU};color:#ffffff",
    "hell": "background:#dcebf7;color:#064f80",
    "grau": f"background:#eef2f6;color:{_TEXT_2}",
    "gruen": "background:#dcfce7;color:#166534",
    "rot": "background:#fee2e2;color:#991b1b",
    "gelb": "background:#fef3c7;color:#92400e",
}

#: The same meanings as text colour, for the right end of a ``zeile``.
_WORTFARBE = {"gruen": "#166534", "rot": "#991b1b", "gelb": "#92400e"}

_MONATE_KURZ = ("Jan.", "Feb.", "März", "Apr.", "Mai", "Juni",
                "Juli", "Aug.", "Sep.", "Okt.", "Nov.", "Dez.")


def datum_kurz(iso: str, bezug: str = "") -> str:
    """``2. Dez.``; with the year when it differs from the one in ``bezug``."""
    try:
        jahr, monat, tag = (int(x) for x in iso[:10].split("-"))
        text = f"{tag}. {_MONATE_KURZ[monat - 1]}"
    except (ValueError, IndexError):
        return iso
    return text if iso[:4] == bezug[:4] else f"{text} {jahr}"


def pille(text: str, art: str = "hell") -> str:
    """Badge: ``voll`` for what gets decided, ``hell`` for what is on the way,
    ``grau`` for what is only reported, ``gruen``/``rot``/``gelb`` for how it
    ended."""
    return (
        f"<span style='display:inline-block;{_PILLEN[art]};font-size:12px;font-weight:600;"
        f"line-height:22px;padding:0 10px;border-radius:11px'>{_esc(text)}</span>"
    )


def terminkachel(iso: str, titel: str, zeilen: list[str]) -> str:
    """Calendar leaf plus who meets, when and where — the head of a session mail.

    A table like ``kopfzeile``: Outlook knows neither flex nor gap. The date
    also stands in ``data-termin``, so ``buendel`` can sort by it.
    """
    tag = date.fromisoformat(iso[:10])
    monat = _MONATE_KURZ[tag.month - 1].rstrip(".").upper()
    unter = "<br>".join(_esc(z) for z in zeilen if z)
    return (
        f"<table data-termin='{tag.isoformat()}' role='presentation' cellpadding='0' "
        "cellspacing='0' border='0' width='100%' "
        f"style='width:100%;background:{_TINT};border-radius:14px'><tr>"
        "<td width='58' style='padding:12px 0 12px 12px;vertical-align:middle'>"
        "<div style='width:58px;background:#ffffff;border:1px solid #cfe0ee;border-radius:10px;"
        "overflow:hidden;text-align:center'>"
        f"<div style='background:{_BLAU};color:#ffffff;font-size:11px;font-weight:700;"
        f"letter-spacing:.06em;line-height:18px'>{_esc(monat)}</div>"
        f"<div style='font-size:24px;font-weight:700;line-height:32px;color:{_TEXT}'>{tag.day}</div>"
        "</div></td>"
        "<td style='padding:12px 14px;vertical-align:middle'>"
        f"<div style='font-size:19px;font-weight:700;line-height:1.25;color:{_TEXT}'>{_esc(titel)}</div>"
        f"<div style='margin-top:2px;font-size:14px;line-height:1.4;color:{_TEXT_2}'>{unter}</div>"
        "</td></tr></table>"
    )


def gruppenkopf(name: str, zaehler: str = "") -> str:
    """Heading over a group of entries, with an honest count beside it."""
    zahl = (f"<span style='font-size:13px;color:{_GRAU}'>&nbsp;&nbsp;{_esc(zaehler)}</span>"
            if zaehler else "")
    return (
        f"<div style='margin-top:28px;border-bottom:2px solid {_BLAU};padding-bottom:6px'>"
        f"<span style='font-size:16px;font-weight:700;color:{_BLAU}'>{_esc(name)}</span>{zahl}</div>"
    )


def stationen(zeilen: list[tuple[str, str, str]]) -> str:
    """The way through the committees: ``(where, when, state)``, one row each.

    ``state`` is ``war`` (grey dot), ``jetzt`` (blue dot, bold) or ``kommt``
    (empty ring). The words carry the meaning, the dot only the position.
    """
    # Characters, not styled boxes: Outlook ignores border-radius, and an empty
    # inline-block loses its line height without a doctype.
    punkte = {
        "war": "<span style='color:#94a3b8'>&#9679;</span>",
        "jetzt": f"<span style='color:{_BLAU}'>&#9679;</span>",
        "kommt": f"<span style='color:{_BLAU}'>&#9675;</span>",
    }
    html_ = ""
    for wo, wann, stand in zeilen:
        schrift = f"font-weight:600;color:{_TEXT}" if stand == "jetzt" else f"color:{_GRAU}"
        zelle = f"font-size:13px;line-height:21px;vertical-align:top;{schrift}"
        html_ += (
            "<tr><td width='18' style='vertical-align:top;font-size:13px;line-height:21px'>"
            f"{punkte[stand]}</td>"
            f"<td style='{zelle}'>{_esc(wo)}</td>"
            f"<td align='right' style='{zelle};white-space:nowrap;padding-left:12px'>{_esc(wann)}</td></tr>"
        )
    return (
        "<table role='presentation' cellpadding='0' cellspacing='0' border='0' width='100%' "
        f"style='width:100%;margin-top:12px'>{html_}</table>"
    )


def zeile(titel: str, *, href: str = "", rechts: str = "", farbe: str = "",
          unter: str = "", erst: bool = False) -> str:
    """One entry as a table row: short title, a word at the right, a quiet line
    below. ``erst`` = no hairline above; ``farbe`` (a badge colour) paints the
    word at the right. Everything is escaped here."""
    rand = "" if erst else f"border-top:1px solid {_LINIE};"
    text = _esc(titel)
    if href:
        text = f"<a href='{_esc(absolut(href))}' style='color:{_TEXT};text-decoration:none'>{text}</a>"
    if unter:
        text += (f"<div style='margin-top:2px;font-size:13px;font-weight:400;line-height:1.45;"
                 f"color:{_GRAU}'>{_esc(unter)}</div>")
    wort = f"color:{_WORTFARBE[farbe]};font-weight:600" if farbe in _WORTFARBE else f"color:{_GRAU}"
    return (
        "<table role='presentation' cellpadding='0' cellspacing='0' border='0' width='100%' "
        f"style='width:100%;{rand}'><tr>"
        f"<td style='padding:9px 0;font-size:15px;font-weight:500;line-height:1.35'>{text}</td>"
        f"<td align='right' style='padding:9px 0 9px 12px;vertical-align:top;font-size:12px;"
        f"line-height:20px;white-space:nowrap;{wort}'>{_esc(rechts)}</td></tr></table>"
    )


def block(abzeichen_html: str, zeilen: list[str]) -> str:
    """Rows of one kind under their badge."""
    return (f"<div style='margin-top:22px'>{abzeichen_html}"
            f"<div style='margin-top:6px'>{''.join(zeilen)}</div></div>")


def kasten(inhalt_html: str) -> str:
    """Quiet box for what belongs to an entry but is not the news itself."""
    return (
        f"<div style='margin-top:12px;background:{_KASTEN};border-radius:10px;"
        f"padding:10px 12px;font-size:13px;line-height:1.45;color:{_TEXT}'>{inhalt_html}</div>"
    )


def pfeil(text_html: str) -> str:
    """Link text with an arrow that never stands alone on the next line."""
    return f"{text_html}&nbsp;<span style='color:{_BLAU}'>&rarr;</span>"


def gremium_abo_begruendung(committee: str, mit_aenderungs_schalter: bool = False) -> str:
    """„Warum bekommst du das?" unter einer Gremien-Meldung (N1).

    Die Zeile gehört in den **Meldungskörper**, nicht in die Mail-Hülle: Nur so
    klebt sie im Bündel an ihrem Abschnitt. Die ``?zeig=``-Parameter heben auf
    der Zielseite genau den Schalter hervor, um den es geht, und überleben als
    Query (anders als ein ``#``-Anker) den Login-Umweg über ``?weiter=``.
    """
    def link(pfad: str, text: str) -> str:
        return (f"<a href=\"{absolut(pfad)}\" style='color:{_GRAU};"
                f"text-decoration:underline'>{_esc(text)}</a>")

    # Seit dem 28.08.2026 haben die Abos eine eigene Seite; vorher waren sie
    # ein Block unter „Meine Themen", den `?zeig=abos` hervorhob. Ältere Mails
    # tragen den alten Link noch — `/topics` leitet ihn deshalb weiter.
    wege = link("/abos", "Gremien-Abos verwalten")
    if mit_aenderungs_schalter:
        wege += " &middot; " + link("/account?zeig=n1_aenderung",
                                    "Nur Änderungs-Meldungen abschalten")
    return (
        f"<div style='margin-top:18px;color:{_GRAU};font-size:12px;line-height:1.6'>"
        f"Du bekommst diese Meldung, weil du das Gremium „{_esc(committee)}“ abonniert hast."
        f"<br>{wege}</div>"
    )


#: Kennzeichen der Abschnitts-Kicker. Es steht in der Mail als ``class``, die
#: dort nichts tut — gebraucht wird es von ``ohne_abschnitte`` für die
#: Push-Vorschau. Ein Marker im HTML ist der einzige Weg zurück: Die fertige
#: Zusammenfassung wird als EIN String gecacht, ihre Teile stehen dem
#: Aufrufer später nicht mehr getrennt zur Verfügung.
_ABSCHNITT_MARKE = "rl-abschnitt"
_ABSCHNITT_RE = re.compile(
    rf"<div class='{_ABSCHNITT_MARKE}'.*?</div>", re.DOTALL)


def abschnitt(kicker: str, zaehler: str = "") -> str:
    """Mono-Kicker über einem Block, rechts eine ehrliche Zahl.

    Der Baustein aus der Designsprache (§5: „QUELLEN · AKTUELLES VON DER
    STADT …" plus Zähl-Angabe), hier für die E-Mail: Er teilt eine lange
    Tagesordnung in „Das Wichtigste" und „Alle Punkte", statt sie als eine
    Liste ohne Halt zu schicken (Tims Befund 03.09.2026).

    Die Zahl gehört dazu, nicht als Schmuck: „Alle Punkte 10" sagt vor dem
    Scrollen, worauf man sich einlässt — die Designsprache verlangt Zahl statt
    „viele". Für die zwei Zellen nebeneinander steht hier wie in der Kopfzeile
    eine Tabelle: Outlook rendert mit der Word-Engine und kennt kein ``flex``.
    """
    rechts = (
        f"<td style='font-family:{_MONO};font-size:11px;color:{_LEISE};"
        f"text-align:right;white-space:nowrap;padding-left:12px'>{_esc(zaehler)}</td>"
        if zaehler else ""
    )
    return (
        f"<div class='{_ABSCHNITT_MARKE}' style='margin:20px 0 12px;"
        f"border-top:1px solid {_LINIE};padding-top:14px'>"
        "<table role='presentation' width='100%' cellpadding='0' cellspacing='0' "
        "border='0' style='width:100%'><tr>"
        f"<td style='font-family:{_MONO};font-size:11px;letter-spacing:.11em;"
        f"text-transform:uppercase;color:{_GRAU}'>{_esc(kicker)}</td>"
        f"{rechts}</tr></table></div>"
    )


def ohne_abschnitte(html: str) -> str:
    """Dieselbe Nachricht ohne ihre Abschnitts-Kicker — für die Push-Vorschau.

    Auf dem Sperrbildschirm sind 180 Zeichen alles, was es gibt; „Das
    Wichtigste Alle Punkte 10" wäre davon ein Fünftel Gliederung und kein Wort
    Inhalt.
    """
    return _ABSCHNITT_RE.sub("", html or "")


def liste(zeilen: list[str]) -> str:
    """Aufzählung statt Fließtext. Vorher standen die Tagesordnungspunkte als
    eine einzige, mit Semikolons verkettete Wand — auf dem Telefon zehn Zeilen
    ohne Halt, in denen man den eigenen Punkt nicht wiederfand."""
    if not zeilen:
        return ""
    posten = "".join(
        f"<li style='margin:0 0 8px;padding:0'>{z}</li>" for z in zeilen
    )
    return f"<ul style='margin:14px 0 0;padding-left:20px;font-size:15px;line-height:1.5'>{posten}</ul>"


_EINZELN_RE = re.compile(r"<p data-einzeln(?:='([^']*)')?[^>]*>.*?</p>", re.S)
_KNOPF_RE = re.compile(r"<div data-knopf[^>]*><a href='([^']*)'[^>]*>(.*?)</a></div>", re.S)
_NEBENLINK_RE = re.compile(r"<div data-nebenlink[^>]*>.*?</div>", re.S)
_TERMIN_RE = re.compile(r" data-termin='(\d{4}-\d\d-\d\d)'")


def einzel_absatz(text_html: str, im_buendel: str = "", *, bleibt: bool = False) -> str:
    """The opening sentence of a stand-alone mail.

    In a bundle every part stands under its own heading (``im_buendel``); the
    sentence would say the same again, so ``buendel`` drops it — unless
    ``bleibt``, for one that says something the rest of the body does not.
    """
    name = f"='{_esc(im_buendel)}'" if im_buendel else ""
    return (f"<p data-einzeln{name}{' data-bleibt' if bleibt else ''} "
            f"style='margin:0 0 16px'>{text_html}</p>")


def buendel(posten: list[dict]) -> str:
    """Several due notifications as ONE mail, each with its full content.

    A short overview comes first (what, and when), then the parts in the order
    of their session dates. Within a part the button turns into a plain link
    and the council-info link goes: three identical buttons in one mail are
    none.

    ``posten``: queue rows with ``title``, ``body_html``, ``url``. Bodies queued
    before a deploy carry none of the markers and stay as they are. The heading
    links to the target of the notification — the way back for a kind whose
    body has no link of its own.
    """
    teile = []
    for p in posten:
        body = str(p["body_html"] or "")
        kopf, _, rest = str(p["title"] or "").partition(": ")
        name = _EINZELN_RE.search(body)
        termin = _TERMIN_RE.search(body)
        if termin:
            # The date stands at the right; "am 14. Dezember im Verkehrsausschuss"
            # need not say it again.
            rest = re.sub(r"\s*\bam \d{1,2}\. \w+\b\s*", " ", rest).strip().removeprefix("im ")
        body = _EINZELN_RE.sub(lambda m: m[0] if " data-bleibt " in m[0] else "", body)
        body = _NEBENLINK_RE.sub("", body)
        body = _KNOPF_RE.sub(
            rf"<div style='margin-top:14px'><a href='\1' style='color:{_BLAU};font-size:14px;"
            r"font-weight:600;text-decoration:none'>\2 &rarr;</a></div>", body)
        teile.append({
            "kopf": kopf, "rest": rest, "url": p["url"], "body": body,
            "name": html.unescape(name[1]) if name and name[1] else str(p["title"] or ""),
            "termin": termin[1] if termin else "",
        })
    # Without a date at the end, in the order they were queued.
    teile.sort(key=lambda t: t["termin"] or "9999")
    jahr = date.today().isoformat()
    uebersicht = "".join(
        zeile(t["kopf"], href=t["url"], unter=t["rest"], erst=i == 0,
              rechts=datum_kurz(t["termin"], jahr) if t["termin"] else "")
        for i, t in enumerate(teile))
    # No line breaks: the shell renders with ``white-space:pre-wrap``.
    return (
        f"<p style='margin:0 0 14px'>{len(teile)} Neuigkeiten aus dem Rat, gesammelt in einer Mail:</p>"
        f"<div style='background:{_TINT};border-radius:14px;padding:4px 14px'>{uebersicht}</div>"
        + "".join(
            f"<div style='margin-top:30px;border-top:2px solid {_BLAU};padding-top:14px'>"
            f"<a href='{_esc(absolut(t['url']))}' style='color:{_BLAU};font-size:18px;"
            f"font-weight:700;text-decoration:none;line-height:1.3'>{_esc(t['name'])}</a>"
            f"<div style='margin-top:12px'>{t['body']}</div></div>"
            for t in teile)
    )


def _vorschau(text_html: str, grenze: int = 140) -> str:
    """The first words of a mail as plain text."""
    t = re.sub(r"(?i)</?(?:p|div|li|ul|ol|br|h[1-6]|table|tr|td|blockquote)\b[^>]*>", " ", text_html or "")
    t = " ".join(html.unescape(re.sub(r"<[^>]+>", "", t)).split())
    return t if len(t) <= grenze else t[: grenze - 1].rstrip() + "…"


def _preheader(text: str) -> str:
    """What the inbox shows beside the subject.

    Without it mail programs take the first text they find — the alt text of
    the logo and "Moin …". The invisible filler keeps them from appending just
    that after a short preview.
    """
    if not text:
        return ""
    return (
        "<div style='display:none;max-height:0;max-width:0;overflow:hidden;opacity:0;"
        f"font-size:1px;line-height:1px;color:{_SEITE};mso-hide:all'>{_esc(text)}"
        + "&#847;&zwnj;&nbsp;" * 60 + "</div>"
    )


def render_html_email(
    subject: str,
    body_html_or_text: str,
    greeting_name: str | None = None,
    unterzeile: str = "",
    *,
    held: str | None = "meldung",
    kicker: str | None = None,
    title: str | None = None,
    fusszeile: str | None = None,
    anlass: str | None = None,
    vorschau: str | None = None,
    abmelde_url: str | None = None,
) -> str:
    """Eine fertig formatierte Nachricht in die Ratslotse-Hülle setzen.

    Aufbau: Seiten-Grund → Kopfzeile → weiße Karte (Mail-Held oben, Inhalt
    darunter) → Fuß. ``held`` wählt die Lotti-Szene über der Nachricht
    (Schlüssel aus ``HELDEN``, ``None`` = ohne Bild); ``kicker`` und ``title``
    setzen eine Überschrift über den Text — Benachrichtigungen lassen beides
    weg, weil ihr Körper seinen Kopf schon mitbringt. ``fusszeile`` ersetzt
    das Abmelde-Kleingedruckte (fertiges HTML; ``""`` = gar keins) — die
    Bestätigungs-Mail etwa geht an Konten, die noch gar keine Zustellung
    gewählt haben.

    ``body_html_or_text`` darf Telegram-Erbe mit ``\\n`` enthalten — deshalb
    steht ``white-space:pre-wrap`` am Textblock. Wer sauberes HTML liefert
    (Absätze, Listen), bekommt es unverändert gerendert.

    ``anlass`` hängt an jeden Link auf die eigene Domäne ``?von=<anlass>`` —
    daran ist später zu sehen, ob die Mail jemanden zurückgeholt hat
    (``kern/mail_links.py``). Die Markierung sitzt bewusst HIER, am Ende der
    Kette: Ein neuer Meldeanlass bringt sie damit mit, ohne dass jemand an
    jeder einzelnen Link-Stelle daran denken muss.

    ``vorschau`` ist der Text, den das Postfach neben dem Betreff zeigt; ohne
    Angabe sind es die ersten Worte der Nachricht.

    ``abmelde_url`` ist der persönliche Link zum Abbestellen ohne Anmeldung
    (``kern/unsubscribe.py``); ohne ihn führt der Fuß nur in die Einstellungen.
    """
    kopf = ""
    if kicker:
        kopf += (
            f"<div style='font-family:{_MONO};font-size:11px;letter-spacing:.11em;"
            f"text-transform:uppercase;color:{_GRAU}'>{_esc(kicker)}</div>"
        )
    if title:
        kopf += (
            f"<div style='margin-top:{6 if kicker else 0}px;font-size:21px;font-weight:700;"
            f"color:{_TEXT};line-height:1.3'>{_esc(title)}</div>"
        )
    greeting = (
        f"<div style='margin-top:{16 if kopf else 0}px;font-size:15px;color:{_TEXT}'>"
        f"Moin {_esc(greeting_name)},</div>"
        if greeting_name else ""
    )
    abstand = 14 if (kopf or greeting) else 0
    if vorschau is None:
        vorschau = _vorschau(body_html_or_text)
    return markiere((
        f"<div style='margin:0;padding:28px 12px;background:{_SEITE}'>"
        f"{_preheader(vorschau)}"
        f"<div style='max-width:600px;margin:0 auto;font-family:{_FONT};color:{_TEXT}'>"
        f"<div style='padding:0 6px 14px'>{kopfzeile(unterzeile)}</div>"
        f"<div style='background:#ffffff;border:1px solid {_RAHMEN};border-radius:18px;overflow:hidden'>"
        f"{held_bild(held)}"
        f"<div style='padding:24px 24px 28px'>"
        f"{kopf}{greeting}"
        f"<div style='margin-top:{abstand}px;white-space:pre-wrap;font-size:15px;line-height:1.55'>"
        f"{body_html_or_text}</div>"
        "</div></div>"
        f"{_fuss(fusszeile if fusszeile is not None or anlass not in _IMMER_HINWEIS else _IMMER_HINWEIS[anlass](abmelde_url), abmelde_url)}"
        "</div></div>"
    ), anlass, APP_BASE_URL)


def _fuss_link(url: str, text: str) -> str:
    return f"<a href='{url}' style='color:{_LEISE};text-decoration:underline'>{text}</a>"


def _fuss(fusszeile: str | None, abmelde_url: str | None = None) -> str:
    """Unter der Karte: der Rückweg in die App plus Kleingedrucktes."""
    if fusszeile is None:
        note = _abmelde_hinweis(abmelde_url)
    elif fusszeile:
        note = (
            f"<div style='margin-top:10px;color:{_LEISE};font-size:12px;line-height:1.5'>"
            f"{fusszeile}</div>"
        )
    else:
        note = ""
    return (
        "<div style='padding:18px 6px 6px'>"
        f"<a href='{APP_BASE_URL}' style='color:{_BLAU};text-decoration:none;"
        "font-size:14px;font-weight:600'>Zu Ratslotse &rarr;</a>"
        f"{note}"
        "</div>"
    )


def _news_hinweis(abmelde_url: str | None = None) -> str:
    """Fußzeile der Release-Ankündigung. Sie kommt per Mail auch an Konten,
    die Benachrichtigungen ausgeschaltet haben (``kern.notify.IMMER_PER_MAIL``)
    — deshalb sagt sie das und führt direkt zum einen Schalter, der sie
    abbestellt (``/account?zeig=n7_news``)."""
    schalter = _fuss_link(f"{APP_BASE_URL}/account?zeig=n7_news", "„Neu bei Ratslotse“")
    weg = (f"kannst du sie {_fuss_link(abmelde_url, 'abbestellen')}." if abmelde_url
           else f"schalte {schalter} in deinen Einstellungen ab.")
    return (
        "Du erhältst diese Mail, weil es bei Ratslotse etwas Neues gibt. Das kommt nur ein "
        "paar Mal im Jahr, deshalb auch dann, wenn deine übrigen Benachrichtigungen aus sind. "
        f"Wenn du auch diese seltenen Mails nicht möchtest, {weg}"
    )


def _einladung_hinweis(abmelde_url: str | None = None) -> str:
    """Fußzeile der Einladung zu einer gemeinsamen Notiz — sie kommt wie die
    Release-Ankündigung auch bei ausgeschalteten Benachrichtigungen
    (``kern.notify.IMMER_PER_MAIL``) und führt zu ihrem einen Schalter."""
    schalter = _fuss_link(f"{APP_BASE_URL}/account?zeig=n8_note_invite",
                          "„Einladungen zu gemeinsamen Notizen“")
    weg = (f"kannst du sie {_fuss_link(abmelde_url, 'abbestellen')}." if abmelde_url
           else f"schalte {schalter} in deinen Einstellungen ab.")
    return (
        "Du erhältst diese Mail, weil dich jemand persönlich eingeladen hat — deshalb auch dann, "
        "wenn deine übrigen Benachrichtigungen aus sind. Möchtest du keine Einladungen per Mail, "
        f"{weg}"
    )


#: Fußzeilen der Anlässe aus ``IMMER_PER_MAIL``: Die gewöhnliche sagte „weil du
#: den Mailversand aktiviert hast“ — genau das stimmt bei ihnen nicht.
_IMMER_HINWEIS = {"n7_news": _news_hinweis, "n8_note_invite": _einladung_hinweis}


def _abmelde_hinweis(abmelde_url: str | None = None) -> str:
    """Kleingedruckte Fußzeile mit dem Weg zum Abschalten — „Mein Konto" ist ein
    echter Link auf die Zustellungs-Schalter, kein bloßer Seitenname zum
    Selbst-Suchen (Tims Wunsch 26.08.2026). Mit ``abmelde_url`` steht der Weg
    ohne Anmeldung daneben."""
    konto = _fuss_link(f"{APP_BASE_URL}/account?zeig=zustellung", "„Mein Konto“")
    weg = (f"Du kannst sie {_fuss_link(abmelde_url, 'abbestellen')} oder unter {konto} einstellen, "
           "was du bekommst." if abmelde_url
           else f"Unter {konto} kannst du das jederzeit ändern.")
    return (
        f"<div style='margin-top:10px;color:{_LEISE};font-size:12px;line-height:1.5'>"
        f"Du erhältst diese Mail, weil du bei Ratslotse den Mailversand aktiviert hast. {weg}</div>"
    )
