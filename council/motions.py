"""Änderungsanträge lesen: was ein Antrag an welcher Stelle will, alt gegen
neu, mit Belegen (docs/plan-vorlagen-aufbereiten.md, § 5, PR 9).

Tims Wunsch (12.11.2026): „bei Änderungsanträgen wäre es super, wenn man die
Änderungen zusammenfassen könnte und ohne die Unterlagen öffnen zu müssen zu
sehen."

Ein Modellaufruf je Antrag (``motion_extract``), sobald er eintrifft. Die Basis
löst der Code auf, wo er kann:

- **§-Anker:** Nennt der Antrag „§ 24 Absatz 2" und liegt das Regelwerk am
  Punkt, holt der Code den geltenden Wortlaut selbst — ``before`` ist dann
  kein Modelltext, und der Wortdiff zeigt die Änderung Wort für Wort
  („zwei Tage" → „eine Woche").
- **Beschlussvorschlag:** Ersetzt der Antrag ihn, steht er als Quelle ``V1``
  daneben.
- **Fassung:** Nennt der Antrag eine andere Vorlagennummer als die des Punkts,
  ist sie die Basis; das steht im Ergebnis (``base_template``).

Alles, was das Modell als Aussage liefert, geht durch ``council/evidence.py``.
Was nicht wörtlich belegt ist, fällt weg — lieber ein leeres Feld als ein
falsches alt/neu-Paar.
"""
from __future__ import annotations

import difflib
import json
import logging
import os
import re
from datetime import date

from council import evidence, kontaktdaten
from council.parties import parties_in_text
from kern import llm, prompts

_log = logging.getLogger(__name__)

MODEL = os.environ.get("COUNCIL_MOTIONS_MODEL", "openai/gpt-6-luna")
#: Steigt, wenn sich Prompt oder Prüfung so ändern, dass alte Auszüge neu gehören.
PROMPT_VERSION = 1
FEATURE = "motion_extract"
ANTRAG_ZEICHEN = 12_000
BASIS_ZEICHEN = 6_000
PATTERNS = ("replace", "delete", "add", "rewrite", "counter")
#: Alt und neu zeigen Wortlaut, und ein Absatz ist länger als ein Belegzitat.
WORTLAUT_MAX = 900


# ---- Basis auflösen (ohne Modell) --------------------------------------------

_PARAGRAF_RE = re.compile(r"§\s*(\d+[a-z]?)\s*(?:Abs(?:atz|\.)?\s*\(?(\d+)\)?|\((\d+)\))?", re.I)


def paragraph_refs(text: str) -> list[tuple[str, str | None]]:
    """„§ 24 Absatz 2", „§ 18 (4)", „§ 18 Abs. 4" → [("24", "2"), ("18", "4")], in Reihenfolge, ohne Dubletten."""
    out: list[tuple[str, str | None]] = []
    for m in _PARAGRAF_RE.finditer(text or ""):
        ref = (m.group(1), m.group(2) or m.group(3))
        if ref not in out:
            out.append(ref)
    return out


def paragraph_text(statute: str, section: str, paragraph: str | None) -> str | None:
    """Der Wortlaut von § ``section`` (Abs. ``paragraph``) in einem Regelwerk.

    Das Inhaltsverzeichnis führt dieselben Überschriften — genommen wird die
    Stelle, auf die ein „(1)" folgt."""
    t = statute or ""
    kopf = None
    for m in re.finditer(rf"^[^\S\n]*§[^\S\n]*{re.escape(section)}[^\S\n]*$", t, re.M):
        if re.search(r"^\s*\(1\)", t[m.end():m.end() + 400], re.M):
            kopf = m
    if not kopf:
        return None
    ende = re.search(r"^[^\S\n]*§[^\S\n]*\d+[a-z]?[^\S\n]*$", t[kopf.end():], re.M)
    abschnitt = t[kopf.end(): kopf.end() + ende.start()] if ende else t[kopf.end():]
    if not paragraph:
        return evidence.squash(abschnitt) or None
    m = re.search(rf"^[^\S\n]*\({re.escape(paragraph)}\)[^\S\n]*\n?", abschnitt, re.M)
    if not m:
        return None
    rest = abschnitt[m.end():]
    weiter = re.search(r"^[^\S\n]*\(\d+\)[^\S\n]*$", rest, re.M)
    return evidence.squash(rest[: weiter.start()] if weiter else rest) or None


#: „Änderungsantrag für die Beschlussvorlage 26/0351/1".
_SUBJECT_RE = re.compile(r"Änderungsantrag\b[^.]{0,60}vorlage\s*(?:Nr\.?\s*)?$", re.IGNORECASE)
#: „Der Ratsbeschluss vom 26. September 2016 (Vorlage 16/0667) wird wie folgt ergänzt".
_CHANGED_RE = re.compile(r"^\W{0,2}\s*(?:wird|werden)\s+(?:wie\s+folgt\s+)?(?:geändert|ergänzt|ersetzt|gestrichen|neu\s+gefasst)",
                         re.IGNORECASE)
_VORLAGE_NR_RE = re.compile(r"\b(\d{2}/\d{4}(?:/\d+)?)\b")


def base_reference(motion_text: str, item_template: str | None) -> str | None:
    """The version a motion wants to change, if it is not the one on the agenda:
    another version of the same template („26/0351/1" at 26/0351/2), or a number
    the motion itself calls its subject („Änderungsantrag zur Vorlage …",
    „… (Vorlage 16/0667) wird wie folgt ergänzt").

    Any other number is a reference, not a base. Until 12/2026 the first one
    counted, and a motion that cited an accident report (26/0602) was said to
    refer „auf die Fassung 26/0602"."""
    if not item_template:
        return None
    eigene = "/".join(item_template.split("/")[:2])
    text = evidence.squash(motion_text[:4000])
    for m in _VORLAGE_NR_RE.finditer(text):
        nr = m.group(1)
        if nr == item_template:
            continue
        if nr == eigene or nr.startswith(eigene + "/") or _SUBJECT_RE.search(text[max(0, m.start() - 90):m.start()]) \
                or _CHANGED_RE.match(text[m.end():m.end() + 60]):
            return nr
    return None


def word_diff(before: str, after: str, *, min_equal: int = 0) -> list[list[str]]:
    """Wortdiff ohne Modell: [["=", "Die Ladungsfrist beträgt"], ["-", "zwei Tage."], ["+", "eine Woche."], …].

    ``min_equal``: Unveränderte Inseln mit weniger Wörtern, die ZWISCHEN zwei
    Änderungen liegen, gehen in den Änderungen auf. Ein umformulierter Satz
    zerfiel sonst in Konfetti — „~~Dem~~ Der Wirtschaftsplan ~~2026~~ des
    Eigenbetriebes ~~„Bäderbetrieb~~ Bäder der Stadt Oldenburg …" —, weil
    Allerweltswörter zufällig an derselben Stelle stehen. Geglättet steht dort
    der alte Satz durchgestrichen und der neue daneben. Für den Vergleich
    Beschlussvorschlag ↔ Beschluss (ganze Absätze); die Änderungsanträge
    (einzelne Wörter einer Satzung) bleiben ungeglättet."""
    a, b = before.split(), after.split()
    ops: list[tuple[str, int, int, int, int]] = list(
        difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes())
    if min_equal > 0:
        letzter = len(ops) - 1
        ops = [("replace", i1, i2, j1, j2) if op == "equal" and 0 < n < letzter and i2 - i1 < min_equal
               else (op, i1, i2, j1, j2) for n, (op, i1, i2, j1, j2) in enumerate(ops)]
        # Benachbarte Änderungen zu einer zusammenziehen.
        zusammen: list[tuple[str, int, int, int, int]] = []
        for o in ops:
            if zusammen and o[0] != "equal" and zusammen[-1][0] != "equal":
                v = zusammen[-1]
                zusammen[-1] = ("replace", v[1], o[2], v[3], o[4])
            else:
                zusammen.append(o)
        ops = zusammen
    out: list[list[str]] = []
    for op, i1, i2, j1, j2 in ops:
        if op == "equal":
            out.append(["=", " ".join(a[i1:i2])])
        if op in ("replace", "delete") and i2 > i1:
            out.append(["-", " ".join(a[i1:i2])])
        if op in ("replace", "insert") and j2 > j1:
            out.append(["+", " ".join(b[j1:j2])])
    return out


def neufassung(motion_text: str, quote: str) -> str | None:
    """Der ganze neue Wortlaut, beginnend beim Zitat bis zur Begründung —
    ``None``, wenn das Zitat nicht wörtlich im Antrag steht."""
    flach = motion_text or ""
    anfang = evidence.squash(quote)[:40]
    i = evidence.squash(flach).find(anfang)
    if i < 0:
        return None
    rest = evidence.squash(flach)[i:]
    m = re.search(r"\s(?:Begründung|Mit freundlichen Grüßen|Sachverhalt)\b", rest)
    return (rest[: m.start()] if m else rest[:2000]).strip() or None


#: Joint motions name their senders anywhere in the text; the letterhead only
#: shows whose office typed it.
_JOINT_RE = re.compile(r"\bgem\.|\bgemeinsam", re.IGNORECASE)
#: Parties that sit in a council group under its name. Its letterhead lists the
#: members with their party („Zukunft Oldenburg … (Piraten)") — the sender is
#: the group.
_GROUP_MEMBERS = {"Zukunft Oldenburg": {"Piraten"}, "Für Oldenburg": {"Piraten"}}


#: How the city's file names write the group („Zukunft OL", „Zukunft für
#: Oldenburg" — the latter would count for the party Für Oldenburg).
_GROUP_SPELLING_RE = re.compile(r"\bZukunft\s+(?:für\s+)?(?:Oldenburg|Ol)\b", re.IGNORECASE)


#: The city, not the group: „… Augmented-Reality App für Oldenburg".
_CITY_RE = re.compile(r"(\b(?:Gruppe|Fraktion)\s+[„\"“]?)?\bfür\s+Oldenburg\b")
#: The motion this one answers: „Änderungsantrag zum Änderungsantrag der
#: Fraktion Die Linke zum AAA (Grüne)" — the sender is in the brackets.
_ANSWERED_RE = re.compile(
    r"\bzu[mr]?\s+(?:gemeinsamen\s+)?\w*antrag\s+(?:der|des|von)\s+.{2,60}?(?=\s+(?:zum|zur|vom|für|auf)\b|\s*[(,]|\s+[–-]\s|$)",
    re.IGNORECASE)
#: An advisory member moves alone, without a faction (agenda title).
ADVISORY_RE = re.compile(r"\bberatende[sn]?\s+Mitglied\b", re.IGNORECASE)


def _named(text: str) -> list[str]:
    text = _GROUP_SPELLING_RE.sub("Zukunft Oldenburg", text)
    return parties_in_text(_CITY_RE.sub(lambda m: m.group(0) if m.group(1) else " ", text))


def applicants(label: str | None, text: str | None, item_title: str | None = None) -> list[str]:
    """Who sends a motion. The label of the document wins. Otherwise a party
    counts only if the letterhead or the signature names it: a motion also
    mentions the factions it answers („Antrag der Grünen vom …"), and those
    were shown as senders until 12/2026. Without a party in the letterhead the
    whole beginning counts — unless the agenda says an advisory member moves
    it (``item_title``, only for the item's own motion)."""
    found = _named(_ANSWERED_RE.sub(" ", label or ""))
    if not found:
        flat = evidence.squash(evidence.zusammenziehen(text or ""))
        found = _named(flat[:4000])
        head = set(_named(flat[:300]))
        if not head and ADVISORY_RE.search(item_title or ""):
            return []
        if head and not _JOINT_RE.search(f"{label or ''} {flat[:600]}"):
            signed = head | set(_named(flat[-500:]))
            found = [p for p in found if p in signed]
    return _as_groups(found)


def _as_groups(found: list[str]) -> list[str]:
    for group, members in _GROUP_MEMBERS.items():
        if group in found:
            found = [p for p in found if p not in members]
    return found


_GREETING_RE = re.compile(r"\bMit\s+(?:freundlich|best)\w*\s+Gr(?:ü|ue)(?:ß|ss)\w*", re.IGNORECASE)


def inquirers(label: str | None, text: str | None) -> list[str]:
    """Who asks for a report. Associations ask as well (BUND, Fossil Free) and
    mention a party on the way — so only the label, the letterhead or the
    signature counts, never the text between them."""
    flat = evidence.squash(evidence.zusammenziehen(text or ""))
    signature = _GREETING_RE.split(flat)[1:]
    return _as_groups(_named(label or "") or _named(flat[:300]) or _named(signature[0][:400] if signature else ""))


#: „FDP-Fraktion im Rat …", „Ratsfraktion BÜNDNIS 90/DIE GRÜNEN", „Gruppe
#: Zukunft Oldenburg im Rat …" — also with every letter spaced out.
_LETTERHEAD_RE = re.compile(r"(?:Rats)?fraktion\b|\bGruppe\b.{0,40}\bim\s+Rat\b", re.IGNORECASE)

_CITY_LETTER_RE = re.compile(r"\W*(?:Stadt\s+Oldenburg|Der\s+Oberbürgermeister)\b", re.IGNORECASE)


def sender(label: str | None, text: str | None) -> list[str]:
    """Whose document it is, for everything that is neither motion nor
    request: named in the label, otherwise the faction on whose paper it is
    written. Any other party in the text says nothing — a list of members or
    a letter of the mayor names several, or the one it is addressed to."""
    found = _as_groups(_named(label or ""))
    if found:
        return found
    head = evidence.squash(evidence.zusammenziehen(text or ""))[:300]
    if not _LETTERHEAD_RE.search(head) or _CITY_LETTER_RE.match(head):
        return []
    found = _as_groups(_named(head))
    return found if len(found) == 1 else []


#: The heading alone on its line, or with a colon — „Beschlussantrag für die
#: Sitzung am …" is the title of the letter.
_WORDING_START_RE = re.compile(r"^\s*(?:Beschlussvorschlag|Beschlussantrag)\s*(?:$|:\s*(.*)$)", re.IGNORECASE)
_WORDING_END_RE = re.compile(r"^\s*(?:Zur\s+)?Begründung\b", re.IGNORECASE)
#: Page numbers and address lines that a page break puts into the wording.
_FURNITURE_RE = re.compile(
    r"^\s*(?:[-–]?\s*\d{1,2}\s*[-–]?|(?:Seite|S\.)\s*\d+.*|.*(?:Telefon|Telefax|E-?Mail|www\.|\d{5}\s+Oldenburg).*)\s*$",
    re.IGNORECASE)
_POINT_RE = re.compile(r"^\s*(?:\d{1,2}[.)]|[a-z][.)]|[•●▪–-]|o)(?=\s|$)")
_BARE_POINT_RE = re.compile(r"^(?:\d{1,2}[.)]|[a-z][.)]|[•●▪–-]|o)$")
#: The cut went wrong: a letterhead or contact data inside, or a PDF font
#: without ligatures („Abfallwirtscha7sbetrieb"). Then the link has to do.
_WORDING_SPOILED_RE = re.compile(
    r"Sehr geehrte|Industriestraße 1|Altes Rathaus|\bAn (?:den|die) Oberbürgermeister|\bMarkt 1\b|\bDatum \d|"
    r"Oberbürgermeister(?:in)?\s+-|" + re.escape(kontaktdaten.PLATZHALTER) + r"|-\d{1,2}[A-ZÄÖÜ]|[a-zäöüß](?:\d|E)[a-zäöüß]")
#: Stored texts have line-end hyphens joined (``kontaktdaten.entfernen``): the
#: page number „-2-" then sticks to the next line („-2Büro FDP-Fraktion").
_GLUED_PAGE_RE = re.compile(r"^\s*-\d{1,2}(?=[A-ZÄÖÜ])")
#: Bullets of the Symbol fonts Word uses; ``evidence.squash`` drops them.
_SYMBOL_BULLET_RE = re.compile(r"^(\s*)[\uf0b7\uf0a7\uf076\uf0d8\uf02d\uf0fc]")


def wording(text: str | None) -> str | None:
    """The complete text a motion puts to the vote, cut out by code: from the
    heading „Beschlussvorschlag" to the line „Begründung", one line per point.

    Both lines have to be there, otherwise ``None``: without the end the
    reasoning would read as part of the request."""
    lines = [_SYMBOL_BULLET_RE.sub(r"\1• ", _GLUED_PAGE_RE.sub("", line)) for line in (text or "").splitlines()]
    first = next((i for i, line in enumerate(lines) if _WORDING_START_RE.match(line)), None)
    if first is None:
        return None
    end = next((j for j in range(first + 1, len(lines)) if _WORDING_END_RE.match(lines[j])), None)
    if end is None:
        return None
    start = max(i for i in range(first, end) if _WORDING_START_RE.match(lines[i]))
    elsewhere = {evidence.squash(line) for line in lines[:start] + lines[end + 1:]}
    out: list[str] = []
    for line in [(_WORDING_START_RE.match(lines[start]) or [None, ""])[1] or "", *lines[start + 1:end]]:
        flat = evidence.squash(line)
        # A whole line that also stands outside the wording is a header or footer.
        if not flat or _FURNITURE_RE.match(line) or (len(flat) > 8 and flat in elsewhere):
            continue
        if not out or _POINT_RE.match(line):
            out.append(flat)
        elif _BARE_POINT_RE.match(out[-1]):
            out[-1] += f" {flat}"
        elif re.search(r"[a-zäöüß]-$", out[-1]) and flat[:1].islower() and not re.match(r"(?:und|oder|bzw|sowie)\b", flat):
            out[-1] = out[-1][:-1] + flat   # a line break of the PDF, not of the motion
        else:
            out[-1] += flat if out[-1].endswith("-") and flat[:1].isupper() else f" {flat}"
    joined = kontaktdaten.maskieren("\n".join(out)).strip()
    return None if not joined or _WORDING_SPOILED_RE.search(joined) else joined


def clean_motion_text(text: str) -> str:
    """Briefkopf in gesperrter Schrift zusammenziehen, Kontaktdaten maskieren."""
    return kontaktdaten.maskieren(evidence.zusammenziehen(text or ""))


# ---- Modellaufruf und Prüfung --------------------------------------------------

def build_input(motion: dict, template: dict | None, statutes: list[dict]) -> tuple[str, dict[str, dict], dict]:
    """Nutzertext für den Aufruf, die Quellen für die Prüfung, die vom Code
    aufgelöste Basis (``anchor``)."""
    antrag = clean_motion_text(motion["text"])[:ANTRAG_ZEICHEN]
    quellen: dict[str, dict] = {"A1": {"text": antrag, "pages": motion.get("pages"), "document_id": motion.get("document_id")}}
    teile = [f"[A1] Antrag „{motion.get('label') or 'Antrag'}“:\n{antrag}"]
    if template and (template.get("proposed_decision") or template.get("raw_text")):
        vorschlag = template.get("proposed_decision") or ""
        quellen["V1"] = {"text": template.get("raw_text") or vorschlag, "pages": template.get("pages"),
                         "document_id": template.get("document_id")}
        teile.append(f"[V1] Vorlage {template.get('template_number') or ''}, Beschlussvorschlag:\n{vorschlag[:BASIS_ZEICHEN]}")
    anchor = None
    refs = paragraph_refs(antrag[:3000])
    for i, st in enumerate(statutes, 2):
        for sec, par in refs:
            wortlaut = paragraph_text(st.get("text") or "", sec, par)
            if wortlaut:
                key = f"A{i}"
                quellen[key] = {"text": st["text"], "pages": st.get("pages"), "document_id": st.get("document_id")}
                anchor = {"source": key, "section": sec, "paragraph": par, "text": wortlaut}
                teile.append(f"[{key}] Geltender Wortlaut § {sec}{f' Abs. {par}' if par else ''} aus „{st.get('label')}“:\n{wortlaut[:BASIS_ZEICHEN]}")
                break
        if anchor:
            break
    return "\n\n".join(teile), quellen, anchor or {}


def _aussage(payload: dict, key: str, quellen: dict, dropped: list[dict], *, zitat_aus: list | None = None,
             zusatz: list[str] | None = None) -> dict | None:
    e = payload.get(key)
    if not e:
        return None
    if isinstance(e, str):
        # Ein bloßer Satz ohne Zitat: belegt wird er gegen die Zitate der
        # anderen Felder — das erste, das ihn trägt, gilt; sonst fällt er.
        satz, grund = e, "Satz ohne Zitat"
        for kandidat in [k for k in (zitat_aus or []) if isinstance(k, dict) and k.get("quote")]:
            ok, grund = evidence.check_statement({**kandidat, "text": satz}, quellen, zusatz_zitate=zusatz)
            if ok:
                return ok
        dropped.append({"field": key, "reason": grund, "entry": e})
        return None
    if key in ("before", "after") and isinstance(e, dict) and e.get("quote"):
        # Alt und neu zeigen den Wortlaut selbst; ein Umschreibsatz daneben
        # wäre nur eine zweite, ungeprüfte Fassung.
        e = {**e, "text": str(e["quote"])[:WORTLAUT_MAX]}
    wortlaut = key in ("before", "after")
    ok, grund = evidence.check_statement(e, quellen, limit=WORTLAUT_MAX if wortlaut else evidence.SATZ_MAX,
                                         zusatz_zitate=zusatz, quote_max=WORTLAUT_MAX if wortlaut else evidence.QUOTE_MAX)
    if not ok:
        dropped.append({"field": key, "reason": grund, "entry": e})
    return ok


def verify(payload: dict, quellen: dict, anchor: dict, motion: dict, item_template: str | None) -> dict:
    """Die geprüfte Fassung eines Auszugs — was nicht belegt ist, fällt weg."""
    dropped: list[dict] = []
    muster = payload.get("pattern") if payload.get("pattern") in PATTERNS else None
    before = _aussage(payload, "before", quellen, dropped)
    after = _aussage(payload, "after", quellen, dropped)
    # Alt und neu als derselbe Satz ist kein Paar, sondern die Änderungsanweisung
    # zweimal („… wird durch … ersetzt") — dann gibt es kein belegtes Alt.
    if before and after and evidence.tight(before["quote"]) == evidence.tight(after["quote"]):
        dropped.append({"field": "before", "reason": "alt gleich neu", "entry": before})
        before = None
    # §-Anker: Den geltenden Wortlaut kennt der Code — er gewinnt über das Modell.
    diff = None
    if anchor:
        before = {"text": anchor["text"][:WORTLAUT_MAX], "quote": anchor["text"][:WORTLAUT_MAX],
                  "source": anchor["source"], "page": None}
        if after:
            # Das Modell zitiert oft nur den Anfang der Neufassung. Der Wortdiff
            # braucht sie ganz — sonst sähe der Rest wie gestrichen aus.
            neu = neufassung(quellen["A1"]["text"], after["quote"])
            if neu:
                diff = word_diff(anchor["text"], neu)
    out = {
        "applicants": applicants(motion.get("label"), motion["text"]),
        "target": evidence.squash(str(payload.get("target") or ""))[:80] or None,
        "pattern": muster,
        "before": before,
        "after": after,
        "diff": diff,
        "meaning": _aussage(payload, "meaning", quellen, dropped,
                            zitat_aus=[payload.get("after"), payload.get("reason"), payload.get("before")],
                            zusatz=[x["quote"] for x in (before, after) if x]),
        "reason": _aussage(payload, "reason", quellen, dropped),
        "base_template": base_reference(motion["text"], item_template),
        "base_missing": bool(payload.get("base_missing")) and not before,
        "anchor": {k: anchor[k] for k in ("section", "paragraph")} if anchor else None,
        "dropped": dropped,
    }
    if out["target"] and evidence.satz_sauber(out["target"]):
        out["target"] = None
    return out


def extract(motion: dict, template: dict | None, statutes: list[dict], item_template: str | None,
            *, batch: bool = True) -> tuple[dict, float]:
    """Ein Antrag → geprüfter Auszug und Kosten. ``batch``: Cron (Flex, Geduld)."""
    nutzer, quellen, anchor = build_input(motion, template, statutes)
    extra = {"_geduld": True, "_ersatz": llm.ersatz_fuer(MODEL, lange_ausgabe=True), "_tarif": "flex"} if batch else {}
    resp = llm.chat_complete(
        model=MODEL, response_format={"type": "json_object"},
        messages=[{"role": "system", "content": prompts.get("motion_extract_system")},
                  {"role": "user", "content": nutzer}],
        max_tokens=4_000, _feature="motion_extract", **extra)
    try:
        payload = json.loads(resp.choices[0].message.content or "{}")
    except json.JSONDecodeError:
        payload = {}
    from council.plan_judge import cost_usd  # noqa: PLC0415 — dieselbe Rechnung wie die Pläne

    kosten = cost_usd(resp, MODEL)
    return verify(payload if isinstance(payload, dict) else {}, quellen, anchor, motion, item_template), kosten


# ---- Lauf ----------------------------------------------------------------------

def _hash(text: str | None) -> str:
    from council.unterlagen_seiten import text_hash  # noqa: PLC0415
    return text_hash(text or "")


def extract_one(store, document_id: int, ksinr: int, item_number: str, *, batch: bool = True,
                force: bool = False) -> dict | None:
    """Einen Antrag lesen und speichern — oder den gespeicherten Auszug, wenn
    Text, Basis und Prompt-Fassung gleich geblieben sind."""
    m = store.motion_material(document_id, ksinr, item_number)
    if not m:
        return None
    th = _hash(m["motion"]["text"])
    bh = _hash((m["template"] or {}).get("proposed_decision"))
    alt = store.motion_extract(document_id)
    if alt and not force and alt["text_hash"] == th and alt["base_hash"] == bh \
            and alt["prompt_version"] == PROMPT_VERSION and alt["status"] == "ok":
        return alt["payload"]
    try:
        payload, kosten = extract(m["motion"], m["template"], m["statutes"], m["item_template"], batch=batch)
    except Exception:  # noqa: BLE001 — ein Antrag kippt nicht den Lauf
        _log.exception("Antrag %s nicht gelesen", document_id)
        store.save_motion_extract(document_id, base_subject_key=m["base_subject_key"], base_hash=bh, text_hash=th,
                                  status="failed", payload=None, prompt_version=PROMPT_VERSION, model=MODEL,
                                  cost_usd=None)
        return None
    store.save_motion_extract(document_id, base_subject_key=m["base_subject_key"], base_hash=bh, text_hash=th,
                              status="ok", payload=payload, prompt_version=PROMPT_VERSION, model=MODEL, cost_usd=kosten)
    return payload


def nachziehen(store, *, tage_zurueck: int = 2, tage_voraus: int = 21, limit: int = 20, stopp=None) -> dict:
    """Anträge an Punkten kommender (und gerade vergangener) Sitzungen lesen."""
    from datetime import date, timedelta  # noqa: PLC0415

    heute = date.today()
    kandidaten = store.antraege_kommender_punkte((heute - timedelta(days=tage_zurueck)).isoformat(),
                                                 (heute + timedelta(days=tage_voraus)).isoformat())
    gelesen = 0
    for k in kandidaten:
        if gelesen >= limit or (stopp is not None and stopp.grund() is not None):
            break
        alt = store.motion_extract(k["document_id"])
        vorher = (alt or {}).get("created_at")
        extract_one(store, k["document_id"], k["ksinr"], k["item_number"])
        neu = store.motion_extract(k["document_id"])
        frisch = bool(neu and neu.get("created_at") != vorher)
        gelesen += frisch and neu.get("status") == "ok"  # ein Fehlschlag schreibt auch eine Zeile
        if frisch and stopp is not None and neu and neu.get("cost_usd"):
            stopp.ausgeben(float(neu["cost_usd"]))  # sonst deckelt die Kostengrenze den Lauf nicht
    return {"antraege": len(kandidaten), "gelesen": gelesen}


# ---- Zuordnung zur Teilabstimmung (ohne Modell) --------------------------------

_WORT_RE = re.compile(r"[a-zäöüß]{4,}")
_FUELL = {"änderungsantrag", "antrag", "fraktion", "fraktionen", "beschlussvorschlag", "oldenburg", "stadt",
          "wird", "werden", "sollen", "einer", "eines", "dieser", "durch", "sowie", "zur", "der", "die", "das"}


def _woerter(text: str | None) -> set[str]:
    return {w for w in _WORT_RE.findall((text or "").lower()) if w not in _FUELL}


_VERFAHREN_RE = re.compile(r"geschäftsordnung|vertag|verweis|zurückstell|zurückverwei|absetz|nichtbefassung|"
                           r"schluss\s+der\s+(?:debatte|aussprache|rednerliste)|unterbrech|als\s+behandelt", re.I)
_EINZELPERSON_RE = re.compile(r"\b(?:Rats(?:herr|frau|mitglied(?:s|es)?)|Bürgermeister(?:in)?|Oberbürgermeister(?:in)?)\b")


def match_subvote(motion: dict, subvotes: list[dict]) -> int | None:
    """Die Teilabstimmung im Protokoll, über die über diesen Antrag abgestimmt
    wurde — nur wenn eindeutig, lieber keine Zuordnung als eine falsche.

    ``motion``: ``{"applicants", "label", "target", "meaning"}``; ``subvotes``:
    Teilabstimmungen desselben Punkts (``title``, ``factions``, ``id``)."""
    from council.parties import normalize_party as normalize  # noqa: PLC0415

    eigene = {normalize(p) for p in motion.get("applicants") or []}
    kandidaten = []
    for sv in subvotes:
        titel = sv.get("title") or ""
        # Verfahrensanträge (Vertagung, Verweisung, „als behandelt") sind keine
        # Anträge zur Sache — am 13.11.2026 hingen so zwei Vertagungsanträge an
        # Hauptanträgen (eval/run_zuordnung.py).
        if not re.search(r"antrag", titel, re.I) or _VERFAHREN_RE.search(titel):
            continue
        titel_parteien = {normalize(p) for p in parties_in_text(titel)}
        if _EINZELPERSON_RE.search(titel):
            # „Änderungsantrag von Ratsherr …": `factions` sind dann die Fraktionen,
            # die abgestimmt haben, nicht die Antragsteller — nur der Titel zählt.
            parteien = titel_parteien
            if eigene and not (eigene & parteien):
                continue
        else:
            parteien = {normalize(p) for p in (sv.get("factions") or [])} | titel_parteien
        if eigene and parteien and not (eigene & parteien):
            continue
        kandidaten.append((sv, parteien))
    if not kandidaten:
        return None
    if len(kandidaten) == 1 and eigene and kandidaten[0][1] & eigene:
        return kandidaten[0][0]["id"]
    inhalt = _woerter(" ".join(filter(None, [motion.get("label"), motion.get("target"), motion.get("meaning")])))
    wertung = sorted(((len(inhalt & _woerter(sv.get("title"))), sv["id"]) for sv, _ in kandidaten), reverse=True)
    if wertung[0][0] >= 2 and (len(wertung) == 1 or wertung[0][0] >= wertung[1][0] + 2):
        return wertung[0][1]
    return None


_MONTHS = ("januar", "februar", "märz", "april", "mai", "juni", "juli", "august",
           "september", "oktober", "november", "dezember")
#: The day on the letterhead: "Oldenburg, den 24.09.2025", "Datum: 2025-08-25"
#: or a line that holds nothing else.
_WRITTEN_RE = re.compile(
    r"(?:\bOldenburg\s*,?\s*(?:den\s+)?|\bDatum\s*:?\s*|^[^\S\n]*)"
    r"(?:(\d{4})-(\d\d)-(\d\d)|(\d{1,2})\.\s?(?:(\d{1,2})\.\s?|(" + "|".join(_MONTHS) + r")\s+)(\d{4}))[^\S\n]*$",
    re.IGNORECASE | re.MULTILINE)
#: A letterhead with a day, in whatever spelling ("Oldenburg, 12. Dez. 26").
_LETTERHEAD_DAY_RE = re.compile(r"\bOldenburg\s*,\s*(?:den\s+)?\d{1,2}\.", re.IGNORECASE)
#: "… des Rates am⏎31.08.2026": a session the line break cut off, no letterhead.
_MID_SENTENCE_RE = re.compile(r"(?:\b(?:am|vom|zum|und|bis)|,)\s*$", re.IGNORECASE)


def written_on(text: str | None) -> str | None:
    """The day a motion was written (ISO), by its letterhead. With several days
    the earliest; ``None`` if it carries none, or one this cannot read — the
    next day in the text would be that of a session."""
    days = []
    found = list(_WRITTEN_RE.finditer(text or ""))
    if {m.start() for m in _LETTERHEAD_DAY_RE.finditer(text or "")} - {m.start() for m in found}:
        return None
    for m in found:
        if m.group(0)[:1] not in "ODod" and _MID_SENTENCE_RE.search((text or "")[max(0, m.start() - 20):m.start()]):
            continue
        y, mo, d = (m[1], m[2], m[3]) if m[1] else (m[7], m[5] or _MONTHS.index(m[6].lower()) + 1, m[4])
        try:
            days.append(date(int(y), int(mo), int(d)).isoformat())
        except ValueError:
            continue
    return min(days, default=None)


def _names_session(text: str, day: str) -> bool:
    """Whether a motion names the session of ``day`` as its own. Looking back at
    it does not count: "in der Sitzung des AFB am 27.05.26 … ergänzt wurde"."""
    _, mo, d = (int(x) for x in day.split("-"))
    named = re.compile(rf"(?<!\d)0?{d}\.\s*(?:0?{mo}\.|{_MONTHS[mo - 1]})", re.IGNORECASE)
    return any(not re.search(r"\bin\s+(?:der|ihrer|seiner)\s+(?:letzten\s+)?\w*sitzung\b[^.]*$",
                             text[max(0, m.start() - 120):m.start()], re.IGNORECASE)
               for m in named.finditer(text))


def _may_have_been_voted_on(applicants: list[str], subvotes: list[dict]) -> bool:
    """Whether one of the votes on an item can have been about a motion of these
    applicants. Wider than ``match_subvote``, which has to name the one vote: a
    title without a party ("Änderungsantrag von Ratsherr …") can be theirs."""
    from council.parties import normalize_party as normalize  # noqa: PLC0415

    own = {normalize(p) for p in applicants}
    for sv in subvotes:
        title = sv.get("title") or ""
        if _VERFAHREN_RE.search(title):
            continue
        named = {normalize(p) for p in parties_in_text(title)}
        if not own or not named or own & (named | {normalize(p) for p in sv.get("factions") or []}):
            return True
    return False


def came_later(text: str | None, applicants: list[str], day: str, attached: str, subvotes: list[dict]) -> bool:
    """Whether a motion first attached to the session of ``attached`` cannot have
    been before the earlier one of ``day``: written after it, not meant for it,
    and no vote there can have been about it. The attachment alone proves
    nothing: of the 13 amendments of 2025/26 attached only to a later session,
    seven had been before an earlier one, six of them voted on. In doubt
    ``False`` — the earlier session keeps it."""
    written = written_on(text)
    return bool(written and day < written <= attached and not _names_session(text or "", day)
                and not _may_have_been_voted_on(applicants, subvotes))
