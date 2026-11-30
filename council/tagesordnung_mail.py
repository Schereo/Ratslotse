"""Die Tagesordnung als Mail-Block — geteilt von N1 und N5.

Bis zum 30.11.2026 stand das allein in ``scripts/check_committees.py``, und
die Vorabend-Erinnerung (``council/abendmeldungen.py``) durfte es von dort
nicht holen: ``council`` importiert nicht aus ``scripts``
(``tests/test_schichten.py``). Sie schickte deshalb an Gremien-Abos nur
„Schulausschuss am 1. Dezember, 17:00 Uhr, Alte Fleiwa" — ohne einen einzigen
Punkt (Tims Befund: „da steht gar nichts drin"). Jetzt bauen beide Mails die
Tagesordnung aus denselben Bausteinen.

Hier wird nichts erzeugt, nur gesetzt: Sätze und Bewertungen kommen fertig
herein. Wer sie vorher noch schreiben lässt (N1), tut das selbst.
"""
from __future__ import annotations

import re
from html import escape as _esc
from html import unescape

from council.dringlichkeit import ist_dringlichkeitsantrag
from council.store_sitzungen import SitzungenMixin
from kern import digest_email

#: Kennzeichen eines Tagesordnungspunkts in der gecachten Mail. Daran erkennt
#: ``check_committees._gecachte_aufzaehlung``, ob ein Block aus der Zeit vor
#: den Überschriften stammt — der wird dann aus den gespeicherten Sätzen neu
#: gebaut.
TOP_MARKE = "rl-top"
_DRINGLICH_MARKE_RE = re.compile(r"^\s*Dringlichkeitsantrag\s*[:–-]\s*", re.IGNORECASE)

#: Höchstens so viele Punkte stehen oben. Dieselbe Zahl wie auf der
#: Wochen-Karte (``store_sitzungen``): Vier sind keine Auswahl mehr.
HERVOR_MAX = 3

#: Erst ab so vielen Punkten wird überhaupt gegliedert. Bei vier Punkten gibt
#: es nichts zu überblicken — da wäre der Kicker Bürokratie über einer Liste,
#: die ohnehin auf den Schirm passt.
HERVOR_AB = 5


def top_block(mark: str, title: str | None, text: str | None) -> str:
    """Ein Tagesordnungspunkt der Mail: Überschrift oben, der Satz darunter.

    Bis zum 19.09.2026 stand je Punkt nur „Ö 6.3: Beantragt sind 9.512.500
    Euro zusätzlich für Wohngeld …" — der Kartentext nennt bewusst nicht, wie
    der Punkt heißt (er ergänzt den Titel, unter dem er in der App steht), in
    der Mail fehlte der Titel aber ganz. Zwanzig Sätze ohne Überschrift, und
    man wusste bei keinem, worum es formal geht (Tims Befund an der
    Rats-Tagesordnung vom 28.09.2026).

    Jetzt steht über jedem Satz, was auch in der App darüber steht: Nummer
    und Titel des Punktes, so wie das Ratsinformationssystem ihn führt. Bei
    einem Dringlichkeitsantrag nennt die Überschrift, was er ist, und lässt
    die Marke im Titel weg — dieselbe Regel wie ``ohneMarke`` in der
    Tagesordnung des Webs.

    Ohne Satz bleibt die Überschrift allein stehen — die Vorabend-Erinnerung
    zeigt so auch eine Tagesordnung, zu der noch nichts geschrieben ist.

    Der Umbruch zwischen Überschrift und Satz ist ein ``\\n``, kein ``<br>``:
    Die Hülle rendert mit ``white-space:pre-wrap``, und die Push-Vorschau
    streicht Tags ersatzlos — mit ``<br>`` klebte dort der Titel am Satz.
    """
    if title and mark == "Dringlichkeitsantrag":
        title = _DRINGLICH_MARKE_RE.sub("", title).strip() or None
    kopf = f"{_esc(mark)} · {_esc(title)}" if title else _esc(mark)
    # Der Satz ist Modellausgabe, geschrieben aus Vorlagen und Anlagen der
    # Stadt — fremder Text. Unmaskiert wurde eine `<a href=…>` darin in jeder
    # Tagesordnungs-Mail zum echten Link (Sicherheitsprüfung 10/2026, F26).
    satz = f"\n{_esc(text, quote=False)}" if text else ""
    return (f"<div class='{TOP_MARKE}' style='margin:0 0 14px'>"
            f"<b>{kopf}</b>{satz}</div>")


def punkt_block(p: dict) -> str:
    """``top_block`` für einen Punkt aus ``number``, ``title`` und ``text``.

    Die Kennung eines Dringlichkeitsantrags heißt in der Mail, was sie ist:
    „DZT 1" ist eine Nummer, die wir selbst vergeben haben — im
    Ratsinformationssystem sucht man sie vergeblich.
    """
    nummer = p["number"]
    mark = "Dringlichkeitsantrag" if ist_dringlichkeitsantrag(nummer) else nummer
    return top_block(mark, p.get("title"), p.get("text"))


def hervorgehoben(wichtig: dict[str, int], nummern: list[str]) -> set[str]:
    """Die Nummern, die oben stehen: höchstens drei, und nur über der Schwelle.

    Die Schwelle ist dieselbe wie auf der Wochen-Karte
    (``CouncilStore.WICHTIG_MINDEST``) — derselbe Punkt soll nicht in der Mail
    „das Wichtigste" heißen und auf der Karte durchfallen. Eine Tagesordnung
    aus Widmungen und Kenntnisnahmen bekommt so gar keine Hervorhebung, statt
    drei künstlich gekürte Belanglosigkeiten.

    Unbewertete Punkte zählen nicht mit: Ohne Bewertung gibt es keine
    Rangfolge, und geraten wird hier nichts.
    """
    if len(nummern) < HERVOR_AB:
        return set()
    kandidaten = [n for n in nummern
                  if wichtig.get(n, 0) >= SitzungenMixin.WICHTIG_MINDEST]
    kandidaten.sort(key=lambda n: -wichtig[n])
    return set(kandidaten[:HERVOR_MAX])


def aufzaehlung(punkte: list[dict], wichtig: dict[str, int]) -> str:
    """Die Tagesordnung als Mail-Block, das Wichtigste vorweg.

    ``punkte`` in der Reihenfolge der Tagesordnung, je Punkt ``number``,
    ``title`` und ``text`` (der bessere Satz, den es gibt — oder keiner).

    Über der vollständigen Liste stehen seit dem 03.09.2026 die höchstens drei
    wichtigsten Punkte (Tims Befund: „momentan ist das einfach eine lange
    Liste, die schwer zu überblicken ist"). Vollständig bleibt sie trotzdem —
    die hervorgehobenen Punkte stehen unten ein zweites Mal, an ihrem Platz in
    der Tagesordnung. Wer die Mail von oben nach unten liest, soll die
    Tagesordnung lesen und nicht eine Auswahl daraus.

    Die Reihenfolge oben ist die der Tagesordnung, nicht die der Punktzahl:
    Ein Rang wäre eine Aussage über den Abstand zwischen zwei Punkten, und den
    misst die Bewertung nicht genau genug.
    """
    alle = "".join(punkt_block(p) for p in punkte)
    oben = hervorgehoben(wichtig, [p["number"] for p in punkte])
    if not oben:
        return alle
    # Ohne Zeilenumbruch an die Kicker gesetzt: Die Mail-Hülle rendert mit
    # ``white-space:pre-wrap`` — jedes ``\n`` neben einem Block wäre dort eine
    # sichtbare Leerzeile.
    return (digest_email.abschnitt("Das Wichtigste")
            + "".join(punkt_block(p) for p in punkte if p["number"] in oben)
            + digest_email.abschnitt("Alle Punkte", str(len(punkte)))
            + alle)


def push_kurz(html: str, limit: int = 180) -> str:
    """HTML zu einem Push-tauglichen Kurztext einstampfen — wie
    ``kern.delivery._plain``, nur ohne den Mail-Kopf davor.

    Die Abschnitts-Kicker fallen vorher weg: Auf dem Sperrbildschirm sind 180
    Zeichen alles, was es gibt — „Das Wichtigste Alle Punkte 10" wäre davon
    ein Fünftel Gliederung und kein Wort Inhalt. Übrig bleibt genau die
    Reihenfolge, die dort zählt: die hervorgehobenen Punkte zuerst.

    Blockkanten werden zu Leerzeichen (sonst klebte der Satz eines Punktes an
    der Nummer des nächsten: „… pro Essen.Ö 8 · …"), und die Maskierung fällt
    weg — ein Push ist Klartext, „&quot;Satzung&quot;" wäre dort wörtlich zu
    lesen."""
    t = re.sub(r"(?i)</?(div|p|li|ul|br)\b[^>]*>", " ", digest_email.ohne_abschnitte(html or ""))
    t = unescape(re.sub(r"<[^>]+>", "", t))
    t = re.sub(r"\s+", " ", t).strip()
    return (t[: limit - 1] + "…") if len(t) > limit else t
