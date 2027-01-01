"""N3 „Es ist entschieden" — die Ergebnis-Meldung (Design 30a).

Die App weckte bisher **vor** der Debatte und schwieg beim Beschluss: Der
Moment, auf den alles zulief, kam nie an. Diese Meldung schließt den Vorgang.

**Wann sie kommt — und warum nicht am nächsten Morgen.** 30a setzt sie auf den
Tag nach der Sitzung („beschlossen um 22:40, zugestellt um 7 Uhr"). Das gibt die
Quelle nicht her: Beschlüsse entstehen ausschließlich aus dem Protokoll-PDF, und
das erscheint spät. Nachgemessen am 26.07.2026:

* Verkehrsausschuss 16.02. ✓ · 09.03. ✓ · 20.04. ✓ · **08.06. noch keins** (48 Tage)
* Juni-Sitzungen insgesamt: 1 von 15 mit Protokoll
* Rat 01.06.: nach rund 3,5 Wochen da — der Rat ist schneller als die Ausschüsse

Weder die Sitzungsseite noch die Beratungsfolge der Vorlage tragen das Ergebnis
vorher: Auf der Sitzungsseite kommen „angenommen", „abgelehnt", „einstimmig"
kein einziges Mal vor, und ``council_deliberations.result`` kennt nur
``Kenntnisnahme`` / ``Entscheidung`` / ``Vorberatung`` — die Beratungsart, nicht
das Ergebnis.

Die Meldung sagt deshalb **das Sitzungsdatum dazu**. Sie darf keine Frische
suggerieren, die es nicht gibt: „Beschlossen im Verkehrsausschuss am 8. Juni"
statt eines Textes, der nach „gerade eben" klingt. Ausgelöst wird sie vom
Protokoll-Import (``scripts/check_protocols.py``), nicht von der Sitzung.
"""
from __future__ import annotations

from datetime import date
from urllib.parse import quote
import html
import logging

from kern import digest_email, notify
from council import bookmarks as bookmark_logic
from council import course, dissent, mail_bausteine, outcome_note

logger = logging.getLogger("council.ergebnisse")

#: Wie ein Ergebnis in der Meldung heißt.
ERGEBNIS_WORT = {
    "accepted": "angenommen",
    "rejected": "abgelehnt",
    "postponed": "vertagt",
    "noted": "zur Kenntnis genommen",
    "no_decision": "ohne Beschluss geblieben",
    "settled": "als behandelt erklärt",
}

#: The same as a badge in the mail: (colour, word).
ERGEBNIS_ETIKETT = {
    "accepted": ("gruen", "Angenommen"),
    "rejected": ("rot", "Abgelehnt"),
    "postponed": ("gelb", "Vertagt"),
    "noted": ("grau", "Zur Kenntnis genommen"),
    "no_decision": ("grau", "Ohne Beschluss"),
    "settled": ("grau", "Als behandelt erklärt"),
}

MONATE = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli",
          "August", "September", "Oktober", "November", "Dezember")


def _datum(iso: str) -> str:
    teile = str(iso or "")[:10].split("-")
    try:
        return f"{int(teile[2])}. {MONATE[int(teile[1]) - 1]}"
    except (ValueError, IndexError):
        return str(iso or "")


def datum_lang(iso: str) -> str:
    """„7. März 2026" — mit Jahr, im Gegensatz zu ``_datum``.

    Die Protokoll-Meldung darf das Jahr weglassen: Sie kommt Wochen nach der
    Sitzung, das Jahr ist dasselbe. Der Wochenabgleich meldet dagegen alles aus
    einem halben Jahr, und ein halbes Jahr reicht über den Jahreswechsel —
    „7. März" wäre dort im Januar schlicht mehrdeutig.
    """
    teile = str(iso or "")[:10].split("-")
    try:
        return f"{int(teile[2])}. {MONATE[int(teile[1]) - 1]} {int(teile[0])}"
    except (ValueError, IndexError):
        return str(iso or "")


#: Wie ein Abstimmungsverhältnis in der Meldung heißt.
VOTE_WORT = {"unanimous": "einstimmig", "majority": "mehrheitlich"}


def _stimmen(d: dict) -> str:
    """„einstimmig" bzw. „mehrheitlich, 11 dagegen" — nur, wenn belegt."""
    teile = []
    if d.get("vote"):
        teile.append(VOTE_WORT.get(d["vote"], str(d["vote"])))
    if d.get("no_votes"):
        teile.append(dissent.counted(d))
    if d.get("abstentions"):
        n = d["abstentions"]
        teile.append("1 Enthaltung" if n == 1 else f"{n} Enthaltungen")
    return ", ".join(teile)


def _ohne_nachsatz(text: str | None) -> str:
    """Titel ohne den amtlichen Nachsatz „- Beschluss": Dass es ein Beschluss
    ist, sagt der Brief schon — in der Zeile darunter steht das Ergebnis."""
    t = " ".join(str(text or "").split())
    for schwanz in (" - Beschluss", " – Beschluss", " - Beschlussfassung"):
        if t.endswith(schwanz):
            t = t[: -len(schwanz)]
    return t


def _kurz(text: str | None, grenze: int = 60) -> str:
    """Kurzform für Betreff und Push."""
    t = _ohne_nachsatz(text)
    return t if len(t) <= grenze else t[: grenze - 1].rstrip() + "…"


def _tragweite(d: dict) -> int:
    """Tragweite eines Beschlusses — ``impact``, ersatzweise ``importance``."""
    wert = d.get("impact")
    if wert is None:
        wert = d.get("importance")
    return int(wert or 0)


def _betrag(d: dict) -> str:
    """„57,3 Mio. €" bzw. „48.000 €" — nur, wenn ein Betrag belegt ist."""
    betrag = d.get("amount_eur")
    if not betrag:
        return ""
    if betrag >= 1_000_000:
        return f"{betrag / 1_000_000:.1f}".replace(".", ",") + " Mio. €"
    return f"{int(betrag):,}".replace(",", ".") + " €"


def _entschieden(d: dict) -> bool:
    """Was it decided, or only noted, postponed or closed without a decision?"""
    return (d.get("outcome") or "accepted") in ("accepted", "rejected")


def anzahl(liste: list[dict]) -> str:
    """"2 Beschlüsse" — "2 Ergebnisse" as soon as one of them was not decided."""
    n = len(liste)
    if all(_entschieden(d) for d in liste):
        return "1 Beschluss" if n == 1 else f"{n} Beschlüsse"
    return "1 Ergebnis" if n == 1 else f"{n} Ergebnisse"


def _satz(d: dict) -> str:
    """„Im Verkehrsausschuss am 8. Juni angenommen (mehrheitlich, 11 dagegen)."

    Mit Sitzungsdatum — die Meldung kommt Wochen nach der Sitzung und darf
    keine Frische behaupten (siehe Modul-Doku).
    """
    wort = ERGEBNIS_WORT.get(d.get("outcome") or "", "entschieden")
    stimmen = _stimmen(d)
    # Mit Jahr: Der Brief aus dem Wochenabgleich reicht ein halbes Jahr zurück,
    # und ein halbes Jahr reicht über den Jahreswechsel (Tim, 30.08.2026).
    wann = f"{d.get('committee') or 'Rat'} am {datum_lang(d.get('session_date') or '')}"
    return f"Im {wann} {wort}" + (f" ({stimmen})" if stimmen else "") + "."


def kurztitel(store, decisions: list[dict]) -> dict[int, str]:
    """``{decision id: plain-language headline}`` where one is stored.

    The headline was written for the agenda item, before the vote. Beside
    "Abgelehnt" it could read as if the proposal applied — an item that was not
    adopted therefore keeps its official title (council/AGENTS.md: a text about
    a decision knows its outcome).
    """
    je_sitzung: dict[int, dict[str, str]] = {}
    out: dict[int, str] = {}
    for d in decisions:
        ksinr = d.get("ksinr")
        if not ksinr or d.get("outcome") in outcome_note.NOT_ADOPTED:
            continue
        if ksinr not in je_sitzung:
            try:
                je_sitzung[ksinr] = store.agenda_social_headlines(int(ksinr))
            except Exception:  # noqa: BLE001 — the official title does as well
                je_sitzung[ksinr] = {}
        nr = str(d.get("item_number") or "").strip()
        zeile = je_sitzung[ksinr].get(nr) or je_sitzung[ksinr].get(f"Ö {nr}")
        if zeile:
            out[int(d["id"])] = mail_bausteine.euro_format(zeile)
    return out


def _titel(d: dict, titel: dict[int, str]) -> str:
    return titel.get(d["id"]) or mail_bausteine.titel_kurz(d.get("title")) or "Beschluss"


def _wo_wann(d: dict) -> str:
    """"Rat · 26. Okt." — with the year when it is not this one."""
    wann = digest_email.datum_kurz(str(d.get("session_date") or ""), date.today().isoformat())
    # The date never breaks in two.
    return f"{mail_bausteine.gremium_kurz(d.get('committee') or 'Rat')} · " + wann.replace(" ", "\u00a0")


def _voran(d: dict, titel: dict[int, str], *, wo: bool) -> str:
    """The decision that leads its group: outcome, vote, title and what it means."""
    farbe, wort = ERGEBNIS_ETIKETT.get(d.get("outcome") or "", ("grau", "Entschieden"))
    # Two sentences are enough here; the page has the whole text.
    kurz = mail_bausteine.euro_format(
        " ".join(mail_bausteine.saetze(d.get("simple_summary") or "")[:2]))
    unter = " · ".join(t for t in (_wo_wann(d) if wo else "", "" if kurz else _betrag(d)) if t)
    return (
        f"<div style='{mail_bausteine.rand(14)}'>"
        "<table role='presentation' width='100%' cellpadding='0' cellspacing='0' border='0' "
        f"style='width:100%'><tr><td>{digest_email.pille(wort, farbe)}</td>"
        f"<td align='right' style='padding-left:12px;font-size:12px;color:#64748b'>{html.escape(_stimmen(d))}</td>"
        "</tr></table>"
        f"<div style='margin-top:8px;line-height:1.3'><a href='{html.escape(digest_email.absolut(decision_href(d['id'])))}' "
        "style='color:#0f172a;text-decoration:none;font-size:18px;font-weight:700;line-height:1.3'>"
        f"{digest_email.pfeil(html.escape(_titel(d, titel)))}</a></div>"
        + (digest_email.meta(unter) if unter else "")
        + (f"<div style='margin-top:6px;font-size:15px;line-height:1.5'>{mail_bausteine.fett(kurz)}</div>"
           if kurz else "")
        + "</div>"
    )


def _reihe(d: dict, titel: dict[int, str], *, wo: bool, erst: bool) -> str:
    farbe, wort = ERGEBNIS_ETIKETT.get(d.get("outcome") or "", ("grau", "Entschieden"))
    return digest_email.zeile(
        _titel(d, titel), href=decision_href(d["id"]), farbe=farbe, erst=erst,
        rechts="Zur Kenntnis" if d.get("outcome") == "noted" else wort,
        unter=" · ".join(t for t in (_wo_wann(d) if wo else "", _betrag(d)) if t))


def gruppen_html(gruppen: list[dict], titel: dict[int, str] | None = None, *, wo: bool) -> str:
    """Decisions under the reader's topics; the weightiest leads each group.
    ``alle``: everything the group has, when ``beschluesse`` is only part of it.

    ``wo``: committee and date at every entry. Only a mail about a single
    session goes without, because its opening sentence names both.
    """
    titel = titel or {}
    teile = []
    for g in gruppen:
        if not (liste := g["beschluesse"]):
            continue
        n = len(liste)
        if g.get("name"):
            teile.append(digest_email.gruppenkopf(g["name"], anzahl(g.get("alle") or liste)))
        teile.append(_voran(liste[0], titel, wo=wo))
        if n > 1:
            teile.append("<div style='margin-top:14px'>" + "".join(
                _reihe(d, titel, wo=wo, erst=False) for d in liste[1:]) + "</div>")
    return "".join(teile)


def _aufzaehlen(teile: list[str]) -> str:
    return teile[0] if len(teile) == 1 else ", ".join(teile[:-1]) + " und " + teile[-1]


def _wozu(gruppen: list[dict]) -> str:
    """"zu deinen Themen Bäder und Schulen und zu gemerkten Punkten" as HTML."""
    themen = [g["name"] for g in gruppen if g["beschluesse"] and not g.get("gemerkt")]
    teile = []
    if len(themen) > 2:
        teile.append(f"zu {len(themen)} deiner Themen")
    elif themen:
        teile.append(("zu deinem Thema " if len(themen) == 1 else "zu deinen Themen ")
                     + " und ".join(f"<b>{html.escape(t)}</b>" for t in themen))
    if any(g.get("gemerkt") and g["beschluesse"] for g in gruppen):
        teile.append("zu deinen gemerkten Punkten")
    return " und ".join(teile)


def _einleitung(gruppen: list[dict], protokolle: list[tuple[str, str]], alle: list[dict]) -> str:
    """Who decided how much on what, and which minutes brought it."""
    # In session order, not in that of the run. The date stands there because
    # minutes appear weeks later — nothing here may sound like yesterday.
    folge = sorted(set(protokolle), key=lambda p: p[1])
    dieses_jahr = str(date.today().year)

    def wann(iso: str) -> str:
        return _datum(iso) if str(iso)[:4] == dieses_jahr else datum_lang(iso)

    n = len(alle)
    if len(folge) == 1:
        gremium, tag = folge[0]
        if not n:
            return f"Das Protokoll ist da: <b>{html.escape(gremium)}</b> vom {wann(tag)}."
        if all(_entschieden(d) for d in alle):
            was = f"{'einen Beschluss' if n == 1 else f'{n} Beschlüsse'} gefasst"
        else:
            was = f"{'einen Punkt' if n == 1 else f'{n} Punkte'} behandelt"
        return (f"Der {html.escape(gremium)} hat {_wozu(gruppen)} {was}. "
                f"Das Protokoll vom <b>{wann(tag)}</b> ist da.")
    namen = _aufzaehlen([f"<b>{html.escape(g)}</b> vom {wann(t)}" for g, t in folge])
    if not n:
        return f"Neue Protokolle sind da: {namen}."
    return f"Neue Protokolle: {namen}. Darin {'steht' if n == 1 else 'stehen'} {_wozu(gruppen)} " \
           f"{anzahl(alle).replace('1 ', 'ein ', 1) if n == 1 else anzahl(alle)}."


def _push_zeile(gruppen: list[dict], n: int, protokolle: int | None) -> str:
    """„Stadion: angenommen (18 dagegen) · Wärmeplan: angenommen · 3 weitere
    aus 2 Protokollen" — die zwei stärksten Gruppen, der Rest als Zahl."""
    teile = []
    for g in gruppen:
        if not g["beschluesse"]:
            continue
        lead = g["beschluesse"][0]
        wort = ERGEBNIS_WORT.get(lead.get("outcome") or "", "entschieden")
        stimmen = f" ({dissent.counted(lead)})" if lead.get("no_votes") else ""
        teile.append(f"{_kurz(g['name'], 30)}: {wort}{stimmen}")
    push = " · ".join(teile[:2])
    uebrig = n - min(2, len(teile))
    if uebrig > 0:
        push += f" · {uebrig} weitere"
        if protokolle:
            push += f" aus {protokolle} Protokoll" + ("en" if protokolle != 1 else "")
    return push if len(push) <= 180 else push[:179] + "…"


def _uebersicht(gruppen: list[dict]) -> str:
    """The page that lists the results of a letter with more than one: the
    watch list when most of them come from bookmarked items, otherwise the
    topics. Until 12/2026 it was always the topics, where a bookmarked item
    does not appear at all."""
    gemerkt = sum(len(g["beschluesse"]) for g in gruppen if g.get("gemerkt"))
    return "/bookmarks" if 2 * gemerkt > sum(len(g["beschluesse"]) for g in gruppen) else "/topics"


#: Woher ein Brief kommt — bestimmt Einleitung, Betreff und ob er an der
#: Tagesgrenze vorbeidarf.
ANLASS_PROTOKOLL = "protokoll"
ANLASS_ABGLEICH = "abgleich"


def schubbrief(gruppen: list[dict], protokolle: list[tuple[str, str]],
               ohne_beschluss: list[dict], *, anlass: str = ANLASS_PROTOKOLL,
               titel: dict[int, str] | None = None) -> tuple[str, str, str, str, bool]:
    """EIN Brief je Person und Protokoll-Schub (Tims Wunsch 06.09.2026).

    ``anlass``: ``ANLASS_PROTOKOLL`` (frische Protokolle, Einleitung nennt
    sie, Betreff „Entschieden: …", darf bei großer Tragweite an der
    Tagesgrenze vorbei) oder ``ANLASS_ABGLEICH`` (der wöchentliche
    Ähnlichkeits-Abgleich: Beschlüsse, die neu über die Relevanzschwelle
    gerutscht sind — bis zu ein halbes Jahr alt, deshalb Betreff „Neu zu …"
    und nie ``wichtig``: Ein Treffer von vor fünf Monaten ist keine Eilpost).

    Vorher ging je Sitzung eine Meldung raus — bei einem Schub aus Rat und
    drei Ausschüssen also vier, die die Tagesgrenze prompt zu einem
    Sammelposten ohne Struktur bündelte. Jetzt kommt alles in einem Brief,
    gruppiert nach dem, WARUM man es bekommt: „Stadion", „Gemerkte Punkte".
    Je Gruppe führt der Beschluss mit der größten Tragweite, der Rest steht
    als kurze Zeilen darunter.

    ``gruppen``: ``[{"name": "Stadion", "beschluesse": [...]}]`` — jede Liste
    absteigend nach Tragweite; ``"gemerkt": True`` an der Gruppe der gemerkten
    Punkte. ``titel``: verständliche Überschriften aus ``kurztitel``.
    ``protokolle``: ``[(gremium, sitzungsdatum)]`` für den Einleitungssatz.
    ``ohne_beschluss``: gemerkte Punkte, zu denen das Protokoll keinen
    eigenen Beschluss trägt (``{"title", "ksinr", "committee",
    "session_date", "tops"}``) — sie bekommen eine ehrliche Zeile.

    Liefert ``(betreff, html, ziel, push_text, wichtig)``. ``wichtig`` ist
    gesetzt, sobald ein Beschluss ``TOP_MINDEST`` erreicht — dann darf der
    Brief an der Tagesgrenze vorbei (kern.notify.einreihen).
    """
    from council.store import CouncilStore

    titel = titel or {}
    alle = [d for g in gruppen for d in g["beschluesse"]]
    n = len(alle)
    abgleich = anlass == ANLASS_ABGLEICH
    wichtig = (not abgleich) and any(_tragweite(d) >= CouncilStore.TOP_MINDEST for d in alle)
    namen = [g["name"] for g in gruppen if g["beschluesse"]]

    # Betreff, Ziel und Push-Text.
    if abgleich and n:
        # Betreff wie seit 13a-D: „Neu zu „Finanzen“ — 2 Beschlüsse"; bei
        # mehreren Themen alle Namen, Tap-Ziel die Themen-Trefferliste.
        themen = ", ".join(f"\u201e{_kurz(x, 40)}\u201c" for x in namen[:3])
        if len(namen) > 3:
            themen += f" und {len(namen) - 3} weitere"
        betreff = f"Neu zu {themen}" + (f" \u2014 {anzahl(alle)}" if n > 1 else "")
        ziel = "/topics"
        push = _push_zeile(gruppen, n, None)
    elif n == 1:
        lead = alle[0]
        wort = ERGEBNIS_WORT.get(lead.get("outcome") or "", "entschieden")
        betreff = f"{_kurz(_titel(lead, titel), 90)}: {wort}"
        ziel = decision_href(lead["id"])
        push = _satz(lead)
    elif n:
        kopf = " und ".join(namen[:2]) + (" u. a." if len(namen) > 2 else "")
        betreff = f"{'Entschieden' if any(_entschieden(d) for d in alle) else 'Behandelt'}: {kopf} — {n} Ergebnisse"
        ziel = _uebersicht(gruppen)
        push = _push_zeile(gruppen, n, len(protokolle))
    else:
        # Nur gemerkte Punkte ohne erkannten Beschluss.
        erster = ohne_beschluss[0]
        betreff = f"Protokoll ist da: {erster['title']}"
        ziel = sitzung_href(erster["ksinr"], erster.get("tops"))
        push = "Für den gemerkten Punkt wurde kein eigener Beschluss erkannt."

    # Der Brief.
    if abgleich:
        einleitung = (f"{'Ein neuer Treffer' if n == 1 else f'{n} neue Treffer'} {_wozu(gruppen)} "
                      "aus gerade veröffentlichten Protokollen.")
    else:
        einleitung = _einleitung(gruppen, protokolle, alle)
    teile_html = [digest_email.einzel_absatz(einleitung, "Neue Ergebnisse", bleibt=True), 
                  gruppen_html(gruppen, titel, wo=abgleich or len(set(protokolle)) > 1)]
    for o in ohne_beschluss:
        teile_html.append(digest_email.gruppenkopf("Gemerkter Punkt", "kein Beschluss"))
        link = sitzung_href(o["ksinr"], o.get("tops"))
        teile_html.append(
            f"<div style='margin-top:14px'><a href='{html.escape(digest_email.absolut(link))}' "
            "style='color:#0f172a;text-decoration:none;font-size:16px;font-weight:700;line-height:1.3'>"
            f"{digest_email.pfeil(html.escape(mail_bausteine.titel_kurz(o['title'])))}</a>"
            + digest_email.meta(f"{o.get('committee') or 'Rat'} · {datum_lang(o.get('session_date') or '')}")
            + "<div style='margin-top:6px;font-size:15px;line-height:1.5'>Das Protokoll ist da, aber zu "
              "diesem Punkt wurde kein eigener Beschluss erkannt, etwa weil er abgesetzt, nur beraten "
              "oder als Formalie behandelt wurde.</div></div>"
        )
    if abgleich:
        teile_html.append(digest_email.knopf("/topics", "Alle Treffer ansehen"))
    elif n > 1:
        teile_html.append(digest_email.knopf(ziel, "Alle Ergebnisse ansehen"))
    elif n == 1:
        teile_html.append(digest_email.knopf(ziel, "Zum Beschluss" if _entschieden(alle[0]) else "Zum Ergebnis"))
    # Ohne Zeilenumbrüche: die Hülle rendert mit white-space:pre-wrap.
    return betreff, "".join(teile_html), ziel, push, wichtig


def decision_href(decision_id: int) -> str:
    """Ziel einer Ergebnis-Meldung — die Beschluss-Seite (30a, Grenze 4).
    Spiegelt web/frontend/lib/routes.ts (Query-Parameter statt Pfad-Segment,
    damit der (app)-Bereich statisch exportierbar bleibt)."""
    return f"/council/decision?id={decision_id}"


def punkt_href(ksinr: int, item_number: str) -> str:
    """Target URL of a single agenda item page (``/council/punkt``).

    Mirrors ``punktHref`` in ``web/frontend/lib/routes.ts``. Mail callers must
    check ``kern.features.an("punkt-seite")`` first and fall back to
    ``sitzung_href(ksinr, [item_number])`` when the flag is off, so a mail
    never lands on the redirect notice.
    """
    return f"/council/punkt?ksinr={int(ksinr)}&top={quote(str(item_number).strip(), safe='')}"


def sitzung_href(ksinr: int, tops: list[str] | None = None) -> str:
    """Ziel einer Tagesordnungs-Meldung — die Sitzung in der App (30a, Grenze 4).

    Bewusst ein App-Pfad und NICHT die Ratsinfo-Adresse: Der Tap-Handler der App
    (``lib/push.ts``) navigiert nur zu Zielen, die mit ``/`` beginnen. Mit der
    externen URL tat ein Antippen wortlos nichts und die App blieb auf der
    Startseite stehen. Der Ratsinfo-Link gehört in den Meldungstext.

    ``tops`` nennt die Tagesordnungspunkte, um die es in der Meldung geht — die
    App springt dann nicht nur zur Sitzung, sondern zu genau diesen Zeilen. Die
    Nummern gehen **vollständig** mit (``"Ö 6"``, nicht ``"6"``): ``Ö 6`` und
    ``N 6`` sind verschiedene Punkte, ein öffentlicher und ein nichtöffentlicher.

    Spiegelt ``sessionHref`` aus web/frontend/lib/routes.ts.
    """
    ziel = f"/council?tab=sessions&ksinr={ksinr}"
    sauber = [t.strip() for t in (tops or []) if t and t.strip()]
    if sauber:
        ziel += "&top=" + quote(",".join(sauber))
    return ziel


def _public_number(item_number: str | None) -> str:
    """"Ö 6.1" → "6.1", the number the minutes use. Closed items keep their prefix."""
    return str(item_number or "").strip().removeprefix("Ö").strip()


def _by_number(council_store, ksinr: int) -> tuple[dict[str, dict], dict[str, str | None]]:
    """The decisions and the public agenda titles of a session, by item number.

    One decision can carry several items ("10.2/10.3")."""
    decisions = {_public_number(nr): d
                 for d in council_store.get_decisions(ksinr) if d.get("kind") != "subvote"
                 for nr in str(d.get("item_number") or "").split("/")}
    titles = {_public_number(i["item_number"]): i.get("title")
              for i in council_store.agenda_items(ksinr) if i.get("is_public")}
    return decisions, titles


def _matched_decisions(ratslotse_store, owner_id: int, ksinr: int, decisions: dict[str, dict],
                       titles: dict[str, str | None]) -> list[tuple[str, dict]]:
    """``[(topic name, decision)]`` for the agenda items this account was told about."""
    out = []
    for m in ratslotse_store.agenda_matches_for_owner(owner_id, [ksinr]).get(ksinr, []):
        nr = _public_number(m["item_number"])
        d = decisions.get(nr)
        if d and d.get("outcome") and course.decision_fits(titles.get(nr), d.get("title")):
            out.append(((m.get("topic_name") or "Dein Thema").strip(), d))
    return out


#: Until this moment (UTC) a result notice found no decision for a topic, but
#: set its marker all the same (#2443). Such a marker says nothing about topics.
TOPICS_NAMED_SINCE = "2026-12-26T21:18:00"


def already_reported(council_store, ratslotse_store, owner_id: int, decisions: list[dict]) -> set[int]:
    """Ids of those ``decisions`` that ``melde_ergebnisse`` already told this account about.

    The marker of a sent result notice holds for a whole session, the notice
    itself only named the matched and the bookmarked items. So the marker alone
    must not silence the other decisions of that session."""
    out: set[int] = set()
    for ksinr in {d["ksinr"] for d in decisions}:
        if not ratslotse_store.result_already_sent(ksinr, owner_id):
            continue
        if ratslotse_store.result_already_sent(ksinr, owner_id, since=TOPICS_NAMED_SINCE):
            out |= {d["id"] for _, d in _matched_decisions(
                ratslotse_store, owner_id, ksinr, *_by_number(council_store, ksinr))}
        for bookmark in ratslotse_store.bookmarks_notified(owner_id, ksinr):
            d = bookmark_logic.resolve_bookmark(bookmark, council_store).get("decision")
            if d:
                out.add(d["id"])
    return out


def melde_ergebnisse(council_store, ratslotse_store, ksinrs: list[int]) -> int:
    """Für frisch geparste Sitzungen die Ergebnis-Briefe einreihen.

    Empfänger sind die Konten, denen zu **einer dieser** Sitzungen schon ein
    Tagesordnungspunkt gemeldet wurde (aus N1/N2) oder die einen Punkt darin
    ausdrücklich gemerkt haben — der Vorgang, den sie kennen, bekommt seinen
    Abschluss. Wer nie etwas dazu gehört hat, wird nicht nachträglich
    behelligt.

    Seit dem 06.09.2026 ist es **ein Brief je Person und Lauf** (``schubbrief``),
    nicht mehr eine Meldung je Sitzung: Protokolle kommen in Schüben, und
    vier Einzelmeldungen wurden von der Tagesgrenze ohnehin zu einem
    strukturlosen Bündel. Gibt die Zahl der eingereihten Briefe zurück.
    """
    je_owner: dict[int, dict] = {}

    def eintrag(owner_id: int) -> dict:
        return je_owner.setdefault(owner_id, {
            "gruppen": {}, "ohne": [], "protokolle": [], "ksinrs": [],
            "bookmark_ids": [], "gesehen": set()})

    for ksinr in ksinrs:
        sitzung = council_store.get_session(ksinr)
        if not sitzung:
            continue
        alle, punkt_titel = _by_number(council_store, ksinr)

        # Ein ausdrücklich abonnierter Merkeintrag ist ein zweiter, engerer
        # Weg zum selben Ereignis. Beide Wege hier zusammenführen, damit ein
        # Konto mit Themen-Treffer UND gemerktem TOP nicht zweimal dieselbe
        # Protokoll-Veröffentlichung bekommt.
        bookmark_rows = ratslotse_store.bookmark_result_targets(ksinr)
        konkrete_bookmarks = []
        for row in bookmark_rows:
            resolved = bookmark_logic.resolve_bookmark(row, council_store)
            if resolved.get("agenda_group"):
                # Altbestand: Oberpunkte wurden vor der Blatt-TOP-Regel noch
                # akzeptiert. Kein Ergebnis versprechen, das es nicht gibt.
                ratslotse_store.set_bookmark_result_notification(row["owner_id"], row["id"], False)
                continue
            konkrete_bookmarks.append(row)
        bookmarks_by_owner: dict[int, list[dict]] = {}
        for row in konkrete_bookmarks:
            bookmarks_by_owner.setdefault(row["owner_id"], []).append(row)
        owners = set(ratslotse_store.owners_with_agenda_match(ksinr)) | set(bookmarks_by_owner)
        if not alle and not bookmarks_by_owner:
            continue

        for owner_id in sorted(owners):
            eigene_bookmarks = bookmarks_by_owner.get(owner_id, [])
            if ratslotse_store.result_already_sent(ksinr, owner_id):
                ratslotse_store.mark_bookmark_results_notified([b["id"] for b in eigene_bookmarks])
                continue
            e = eintrag(owner_id)
            e["ksinrs"].append(ksinr)
            e["bookmark_ids"] += [b["id"] for b in eigene_bookmarks]
            gefunden = 0
            # Themen-Treffer: je Thema eine Gruppe. Derselbe Beschluss kann
            # zu zwei Themen passen — er steht dann beim ersten.
            for name, d in _matched_decisions(ratslotse_store, owner_id, ksinr, alle, punkt_titel):
                if d["id"] in e["gesehen"]:
                    continue
                e["gruppen"].setdefault(name, {"name": name, "beschluesse": []})["beschluesse"].append(d)
                e["gesehen"].add(d["id"])
                gefunden += 1
            # Gemerkte TOPs gegen den aktuellen Stand auflösen — nicht stumpf
            # über die gespeicherte Nummer, denn die kann sich bis zur Sitzung
            # verschoben haben.
            offen = []
            for bookmark in eigene_bookmarks:
                d = bookmark_logic.resolve_bookmark(bookmark, council_store).get("decision")
                if not d or not d.get("outcome"):
                    offen.append(bookmark)
                elif d["id"] not in e["gesehen"]:
                    # Keyed apart from the topics: a topic may carry any name.
                    e["gruppen"].setdefault(("gemerkt",), {"name": "Gemerkte Punkte", "gemerkt": True,
                                                           "beschluesse": []})["beschluesse"].append(d)
                    e["gesehen"].add(d["id"])
                    gefunden += 1
            for bookmark in offen:
                # Für einen ausdrücklich gemerkten TOP ist auch „Protokoll da,
                # aber kein eigener Beschluss erkannt" eine nützliche und
                # ehrliche Antwort. Themen-Treffer allein bleiben still, wenn
                # keine belastbare Entscheidung vorliegt.
                e["ohne"].append({
                    "title": bookmark.get("title") or "Gemerkter Tagesordnungspunkt",
                    "ksinr": ksinr, "committee": sitzung["committee"],
                    "session_date": sitzung["session_date"],
                    "tops": [str(bookmark.get("item_number") or "")],
                })
            if gefunden or eigene_bookmarks:
                e["protokolle"].append((sitzung["committee"], sitzung["session_date"]))

    eingereiht = 0
    for owner_id in sorted(je_owner):
        e = je_owner[owner_id]
        gruppen = list(e["gruppen"].values())
        for g in gruppen:
            g["beschluesse"].sort(key=_tragweite, reverse=True)
        gruppen.sort(key=lambda g: _tragweite(g["beschluesse"][0]), reverse=True)
        if gruppen or e["ohne"]:
            betreff, body, ziel, push, wichtig = schubbrief(
                gruppen, e["protokolle"], e["ohne"],
                titel=kurztitel(council_store, [d for g in gruppen for d in g["beschluesse"]]))
            queued = notify.einreihen(ratslotse_store, owner_id, notify.N3_ERGEBNIS,
                                      betreff, body, ziel, push_text=push, wichtig=wichtig)
            if queued:
                eingereiht += 1
            logger.info("N3 für owner %s: %d Beschluss/Beschlüsse aus %d Sitzung(en)",
                        owner_id, len(e["gesehen"]), len(e["ksinrs"]))
        for ksinr in e["ksinrs"]:
            ratslotse_store.mark_result_sent(ksinr, owner_id)
        ratslotse_store.mark_bookmark_results_notified(e["bookmark_ids"])
    return eingereiht
