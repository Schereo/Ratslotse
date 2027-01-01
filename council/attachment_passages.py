"""Passages of attachments: the whole text of every report, findable by place.

The older attachment channel (``embeddings.search_anlagen``) embeds the first
eight chunks of an attachment — about 8,700 characters, a fifth of the text,
and of a 650,000-character noise report its cover and table of contents. A
fact on page 40 cannot be found there. This index holds the **whole text**:

- split along the chapters into passages of about 900 characters, each with
  its page and chapter; running heads and footers go, the table of contents
  becomes the document's outline (:func:`split`);
- a **full-text index** (FTS5) over the passages;
- a **card** per document (label, template, outline) as a vector;
- optionally **vectors per passage**, cut to what the embedding model reads
  (128 tokens, about 500 characters): windows of 380 characters, stored as
  int8. Off by default: measured on the 51 gold questions (21.12.2026) they
  find no more (passage @5: 25 with, 26 without), cost hours of embedding,
  about 360 MB on disk and 1.5 GB of memory, and slow a search from about 3.5
  to 5 seconds. ``use_vectors=True`` keeps them measurable.

The same text attached to several templates is indexed once (``text_hash``);
``council_attachment_doc_ids`` maps every document number to it.

Search runs in two stages (:func:`search`): first the documents, then the
passages inside them, ordered by the cross-encoder.
Of a statute, tariff or yearly report the holdings carry every version since
2006, worded alike; the newest one goes first unless the question names a year
or asks how it used to be (:func:`asks_history`, :func:`_prefer_newest`).
Citizens' letters and their weighing only come in when the question asks for
objections — they are a third of a planning procedure's text and repeat every
number of the reports.

Built by ``scripts/attachment_passages.py`` (resumable, in batches); measured
by ``eval/anlagen_stellen.py``. Used behind the flag ``anlagen-stellen`` in the
thorough research.
"""
from __future__ import annotations

import collections
import hashlib
import json
import re
import threading
from collections.abc import Callable
from itertools import zip_longest
from datetime import datetime
from typing import TYPE_CHECKING, Any

from council.kontaktdaten import maskieren

if TYPE_CHECKING:
    import numpy as np

#: Bump when :func:`split` changes in a way that should rebuild the passages.
VERSION = 3

PASSAGE = 900         # characters of one passage — what a prompt gets
OVERLAP = 160         # carried over into the next passage
WINDOW = 380          # characters one vector sees, after the short lead-in
STEP = 300
LEAD = 90
CARD_WINDOWS = 4
MIN_TEXT = 200

_NUM = re.compile(r"^\d{1,2}(\.\d{1,2}){0,3}\.?$")
_HEAD = re.compile(r"^(\d{1,2}(\.\d{1,2}){0,3})\.?\s+([A-ZÄÖÜ][^.…]{3,90})$")
_DOTS = re.compile(r"\.{5,}|(\. ){5,}|…{3,}")
_PAGE = re.compile(r"\bSeite\s+(\d{1,4})\b")
_FOOT = re.compile(r"^(Seite|S\.)\s*\d{1,4}(\s*(von|/)\s*\d{1,4})?$|^Stand:?\s*\d{1,2}\.\d{1,2}\.\d{4}$")
_STOP = set("""der die das den dem des ein eine einen einem einer und oder aber wie viel viele vielen
was wer wo wann warum welche welcher welches ist sind war wird werden wurde soll sollen muss müssen
darf kann für mit von vom zum zur im in am an auf aus bei bis durch nach über unter vor es sie er
man sich nicht noch schon erst jedes jahr damit dass als auch nur so dort neue neuen neues weniger
mehr sonst leute geld gibt gab laut steht stadt oldenburg oldenburger""".split())
#: Citizens' letters and their weighing, by label.
_OBJECTIONS = re.compile(
    r"stellungnahmen\b|abw[aä]gung|einwendung|beitr[aä]ge der [öo]ffentlichkeit", re.I)
#: A question that asks for them.
_ASKS_OBJECTIONS = re.compile(
    r"stellungnahm|einwend|einwänd|abwägung|anwohner|kritik|kritisier|bedenken|"
    r"beteiligung der öffentlichkeit|bürgerbeteiligung", re.I)


def norm(s: str) -> str:
    return " ".join(s.replace("\xad", "").split())


def text_hash(raw: str) -> str:
    return hashlib.sha256(norm(raw).encode()).hexdigest()[:16]


# ---- splitting ---------------------------------------------------------------
#: A table caption: its words say what the numbers below are about.
_CAPTION = re.compile(r"(?i)^tab(?:elle|\.)\s*\d+\s*[:.]\s*\S")


def split(raw: str) -> tuple[list[dict[str, Any]], list[str]]:
    """Raw attachment text → passages with page and chapter, and the outline.

    Running heads and footers go (the page number is kept from them), the
    table of contents becomes the outline, numbered headings open a chapter.
    """
    lines = [z.strip() for z in raw.replace("\xad", "").split("\n")]
    # A running head comes back on about every page; a table line that
    # repeats in six scenarios does not.
    count = collections.Counter(re.sub(r"\d+", "#", z) for z in lines if z)
    limit = max(8, len(raw) // 6000)
    running = {k for k, n in count.items()
               if n >= limit and len(k) <= 160 and sum(c.isalpha() for c in k) >= 12}
    passages: list[dict[str, Any]] = []
    outline: list[str] = []
    in_contents: set[str] = set()    # chapter numbers the table of contents names
    buf: list[str] = []
    length = 0
    page: int | None = None
    first_page: int | None = None    # the page the current passage starts on
    chapter = ""
    start = 0
    pos = 0
    top = 0                          # number of the current top-level chapter
    only_tail = False                # the buffer holds nothing but the overlap
    caption = ""                     # the last table caption of this chapter

    def follows(number: str, title: str) -> bool:
        """Is this a heading? With a table of contents: only what it lists.
        Without one: chapter numbers run upwards, and a „3“ above „Konzerte“
        in a table under chapter 10 is a cell."""
        number = number.rstrip(".")
        if len(in_contents) >= 5:
            return number in in_contents
        if "©" in title or any(c.isdigit() for c in title):
            return False
        first = int(number.split(".")[0])
        if "." in number:
            return top <= first <= top + 1
        return top < first <= top + 2 and len(title.split()) >= 2

    def contents_entry(entry: str) -> None:
        outline.append(entry[:90])
        m = re.match(r"^(\d{1,2}(\.\d{1,2}){0,3})\.?\s", entry)
        if m:
            in_contents.add(m.group(1))

    def flush(rest: bool = False) -> None:
        nonlocal buf, length
        text = norm(" ".join(buf))
        if len(text) >= (80 if rest else 1):
            # A sheet of numbers matches no question. Giving it its caption
            # („Tabelle 2: Armutsschwellen 2021 …“) hands full text and
            # cross-encoder the words the numbers are about.
            if caption and caption.lower() not in text.lower():
                digits = sum(c.isdigit() for c in text)
                if digits >= 50 and digits > sum(c.isalpha() for c in text) // 4:
                    text = f"{caption} — {text}"
            passages.append({"start": start, "page": first_page, "chapter": chapter, "text": text})
        buf, length = [], 0

    i = 0
    while i < len(lines):
        z = lines[i]
        zpos = pos
        pos += len(z) + 1
        i += 1
        if not z:
            continue
        if re.sub(r"\d+", "#", z) in running or _FOOT.match(z):
            m = _PAGE.search(z)
            if m:
                page = int(m.group(1))
            continue
        if _DOTS.search(z):                        # a line of the table of contents
            title = norm(_DOTS.split(z)[0])
            if len(title) >= 4:
                contents_entry(title)
            continue
        head = None
        if _NUM.match(z) and i < len(lines):
            nxt = lines[i]
            if nxt and _DOTS.search(nxt):          # contents entry split over two lines
                contents_entry(norm(z.rstrip(".") + " " + _DOTS.split(nxt)[0]))
                pos += len(nxt) + 1
                i += 1
                continue
            if (nxt and 3 < len(nxt) <= 100 and nxt[0].isupper() and not nxt.endswith(".")
                    and follows(z, nxt)):
                head = f"{z.rstrip('.')} {nxt}"
                pos += len(nxt) + 1
                i += 1
        elif ((m := _HEAD.match(z)) and not z.endswith((",", ";", ":")) and len(z.split()) <= 12
              and not m.group(3).startswith(("Abb", "Tab")) and follows(m.group(1), m.group(3))):
            head = f"{m.group(1)} {m.group(3)}"
        if head:
            top = int(head.split()[0].split(".")[0])
            if only_tail:
                # The overlap carried over is already in the passage before;
                # a chapter starts clean, on its own page.
                buf, length = [], 0
            if length >= 200:
                flush()
            chapter = norm(head)[:80]
            caption = ""
            if not buf:
                start, first_page = zpos, page
            buf.append(head)
            length += len(head) + 1
            only_tail = False
            continue
        if not buf:
            start, first_page = zpos, page
        if _CAPTION.match(z):
            caption = norm(z)[:120]
        buf.append(z)
        length += len(z) + 1
        only_tail = False
        if length >= PASSAGE:
            text = norm(" ".join(buf))
            flush()
            tail = text[-OVERLAP:]
            tail = tail[tail.find(" ") + 1:]
            buf, length, start, first_page = [tail], len(tail), max(0, pos - len(tail)), page
            only_tail = True
    flush(rest=True)
    return passages, outline


def windows(text: str) -> list[str]:
    """A passage in the windows its vectors see."""
    if len(text) <= WINDOW + 60:
        return [text]
    out = []
    for s in range(0, len(text) - 60, STEP):
        a = s if s == 0 else text.rfind(" ", 0, s) + 1
        out.append(text[a:a + WINDOW])
    return out


def short_label(label: str) -> str:
    s = re.sub(r"^\s*[\d.]+\s+", "", label or "")
    s = re.sub(r"\b(gs|geschwaerzt|aktuali?siert)\b|\b20\d{2}[-_]?\d{2}[-_]?\d{2}\b|\b\d{8}\b",
               " ", s, flags=re.I)
    return norm(s)[:55]


def card(label: str, number: str, title: str, outline: list[str]) -> str:
    """What the attachment is and what its chapters are."""
    return norm(f"{label} | Vorlage {number}: {title} | " + "; ".join(outline[:40]))


def is_objections(label: str) -> bool:
    return bool(_OBJECTIONS.search(label or ""))


def asks_objections(question: str) -> bool:
    return bool(_ASKS_OBJECTIONS.search(question or ""))


# ---- versions of the same paper ------------------------------------------------
#: A question about a certain year or about how things used to be: there the
#: older version is the answer, and nothing is reordered.
_ASKS_HISTORY = re.compile(
    r"\b(19|20)\d\d\b|früher|damals|ursprünglich|entwickel|entwicklung|verlauf|"
    r"im laufe|seit wann|zeitreihe|verändert|gestiegen|gesunken|geschichte|alte fassung", re.I)
#: Words of a template's title that say what happens to a paper, not which
#: paper it is.
_PROCEDURE = set("""der die das den dem des ein eine einer eines und oder über zur zum für von vom im in am an auf mit
nach bei aus als gemäß ab per hier stadt oldenburg oldb oldenburger änderung änderungen neufassung neufestsetzung
neuaufstellung aufstellung anpassung fortschreibung aktualisierung überarbeitung erlass festsetzung beschluss
beschlussvorlage satzungsbeschluss auslegungsbeschluss aufstellungsbeschluss feststellungsbeschluss prüfung
stellungnahmen erneute erneuten öffentliche öffentlichen auslegung nr nummer entwurf bericht berichtsvorlage
sachstand sachstandsbericht vorlage antrag satzung erhebung höhe jahr jahre haushaltsjahr wirtschaftsjahr
kenntnisnahme quartal januar februar märz april mai juni juli august september oktober november dezember""".split())
#: The name of a statute in one word („Marktgebührensatzung“) — it stays when
#: the title around it is reworded.
_STATUTE = re.compile(r"\b[a-zäöüß]{4,}(?:satzung|ordnung|richtlinien?)\b")
_NO_STATUTE = re.compile(r"^(änderungs|nachtrags|haushalts|gebühren|tarif|sonder|tages|neu|bau|vereins|"
                         r"betriebs|entgelt|nutzungs|förder|benutzungs|durchführungs|gestaltungs|erhaltungs|vergabe|neuver|"
                         r"nachtragshaushalts|änderungsver|nachtragsver|verwaltungs|handlungs|ver)"
                         r"(satzung|ordnung|richtlinien?)$")
#: How far (cross-encoder score) a newer version may lie behind an older one
#: and still go first. Beyond that the newer paper does not answer the
#: question — a list of donations does not replace last year's. Between 0.6
#: and 2.0 the version questions come out the same (22.12.2026).
VERSION_MARGIN = 1.0
#: Share of words (of the shorter passage) two versions of one paragraph have
#: in common. A follow-up paper under the same title that says something else
#: supersedes nothing.
VERSION_OVERLAP = 0.35
#: The newest versions looked at per paper: more than one, because one name can
#: stand for two papers (the council's and a company's rules of procedure).
NEWEST_VERSIONS = 3
#: Superseded passages of one paper kept behind its newest version.
KEEP_OLDER = 2


def asks_history(question: str) -> bool:
    return bool(_ASKS_HISTORY.search(question or ""))


def version_of(number: str) -> tuple[int, int, int]:
    """„26/0743/1“ → (2026, 743, 1): template numbers sort by age."""
    m = re.match(r"^(\d{2})/(\d+)(?:/(\d+))?", number or "")
    return (2000 + int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)) if m else (0, 0, 0)


def subjects(title: str) -> set[str]:
    """What a template is about, without year and procedure: its title's
    remaining words as one key, and the statute it names. Two templates that
    share a key are versions of one paper."""
    t = re.sub(r"\(oldb\.?\)", " ", (title or "").lower())
    t = re.sub(r"\b\d{1,2}\.\s*(\d{1,2}\.\s*(\d{2,4})?|(?=quartal|jan|feb|mär|apr|mai|jun|jul|aug|sep|okt|nov|dez))", " ", t)
    t = re.sub(r"\b(19|20)\d\d\b", " ", t)
    words = {w for w in re.findall(r"[a-zäöüß]+(?:-?\d+[a-z]?)?|\d+", t)} - _PROCEDURE
    keys = {" ".join(sorted(words))} if any(len(w) >= 5 for w in words) else set()
    return keys | {w for w in _STATUTE.findall(t) if not _NO_STATUTE.match(w)}


_family_cache: dict[str, Any] = {}


def _families(store: Any) -> dict[str, Any]:
    """Per document its version and subjects, per subject the newest templates.
    Cached until the number of documents changes."""
    n = store._conn.execute("SELECT COUNT(*), MAX(built_at) FROM council_attachment_docs").fetchone()
    with _lock:
        if _family_cache.get("n") != tuple(n):
            docs: dict[str, tuple[tuple[int, int, int], set[str]]] = {}
            newest: dict[str, set[tuple[int, int, int]]] = {}
            of_template: dict[tuple[int, int, int], list[str]] = {}
            keys: dict[str, set[str]] = {}
            for h, number, title in store._conn.execute(
                    "SELECT text_hash, template_number, template_title FROM council_attachment_docs"):
                v = version_of(number)
                if not v[0]:
                    continue
                ks = keys.setdefault(title, subjects(title))
                docs[h] = (v, ks)
                of_template.setdefault(v, []).append(h)
                for k in ks:
                    newest.setdefault(k, set()).add(v)
            _family_cache.clear()
            _family_cache.update(n=tuple(n), docs=docs, of_template=of_template,
                                 newest={k: sorted(vs)[-NEWEST_VERSIONS:] for k, vs in newest.items()})
        return dict(_family_cache)


def _newer_documents(store: Any, question: str, terms: str, chosen: list[str]) -> set[str]:
    """For each chosen document that has been superseded: the documents of
    the newest versions that match the question (two each)."""
    fam = _families(store)
    out: set[str] = set()
    seen: set[tuple[int, int, int]] = set()
    for h in chosen:
        v, ks = fam["docs"].get(h, ((0, 0, 0), set()))
        for top in {t for k in ks for t in fam["newest"][k]} - seen:
            seen.add(top)
            if top <= v:
                continue
            siblings = set(fam["of_template"][top]) - set(chosen)
            hits = dict.fromkeys(x for _p, x in full_text(store, f"{question} {terms}", 20, siblings))
            out |= set(list(hits)[:2])
    return out


def _worded_alike(a: set[str], b: set[str]) -> bool:
    return len(a & b) >= VERSION_OVERLAP * max(1, min(len(a), len(b)))


def _prefer_newest(store: Any, ranked: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Newer versions before older ones, where the newer passage is worded
    alike and answers the question too (it scores within
    :data:`VERSION_MARGIN`). The rest keeps its order."""
    docs = _families(store)["docs"]
    words = {p["id"]: set(re.findall(r"[a-zäöüß]{4,}", p["text"].lower())) for p in ranked}
    none: tuple[tuple[int, int, int], set[str]] = ((0, 0, 0), set())
    place: list[tuple[float, tuple[int, int, int], dict[str, Any]]] = []
    behind: dict[str, int] = {}
    for p in ranked:
        v, ks = docs.get(p["text_hash"], none)
        own = p.get("relevance", 0.0)
        newer = [q.get("relevance", 0.0) for q in ranked
                 for w, qs in (docs.get(q["text_hash"], none),)
                 if w > v and ks & qs and q.get("relevance", 0.0) >= own - VERSION_MARGIN
                 and _worded_alike(words[p["id"]], words[q["id"]])]
        if newer:
            key = min(ks)
            behind[key] = behind.get(key, 0) + 1
            if behind[key] > KEEP_OLDER:
                continue
        place.append((min(own, *newer) - 0.001 if newer else own, v, p))
    place.sort(key=lambda x: (-x[0], [-n for n in x[1]]))
    return [p for _s, _v, p in place]


# ---- vectors as int8 ---------------------------------------------------------
def pack(vecs: np.ndarray) -> list[bytes]:
    """Unit vectors → int8 with one float32 scale each (388 bytes at 384 dims)."""
    import numpy as np

    scale = np.abs(vecs).max(axis=1, keepdims=True) / 127.0
    scale[scale == 0] = 1.0
    q = np.round(vecs / scale).astype(np.int8)
    return [q[i].tobytes() + scale[i].astype(np.float32).tobytes() for i in range(len(q))]


def unpack(blobs: list[bytes]) -> np.ndarray:
    q, scale = unpack_int8(blobs)
    return q.astype("float32") * scale[:, None] if len(q) else q.astype("float32")


def unpack_int8(blobs: list[bytes]) -> tuple[np.ndarray, np.ndarray]:
    """int8 matrix and scales — a quarter of the memory of float32."""
    import numpy as np

    if not blobs:
        return np.zeros((0, 0), dtype=np.int8), np.zeros(0, dtype=np.float32)
    raw = np.frombuffer(b"".join(blobs), dtype=np.uint8).reshape(len(blobs), -1)
    return raw[:, :-4].view(np.int8).copy(), raw[:, -4:].copy().view(np.float32).ravel()


def scores_int8(q: np.ndarray, scale: np.ndarray, qv: np.ndarray, chunk: int = 65536) -> np.ndarray:
    """Cosine of every int8 vector with ``qv``, in chunks: a float32 copy of
    the whole matrix would cost 1.4 GB for the holdings."""
    import numpy as np

    out = np.empty(len(q), dtype=np.float32)
    qv = qv.astype(np.float32)
    for i in range(0, len(q), chunk):
        out[i:i + chunk] = (q[i:i + chunk].astype(np.float32) @ qv) * scale[i:i + chunk]
    return out


# ---- building ----------------------------------------------------------------
def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def build_texts(store: Any, *, stop: Callable[[], bool] | None = None,
                limit: int | None = None, batch: int = 200,
                progress: Callable[[str], None] | None = None) -> dict[str, int]:
    """Passages and full text for every attachment whose text is new or changed.

    Resumable: what is written stays written; a stopped run continues where it
    left off. Texts no attachment points to any more are removed."""
    con = store._conn
    known = {r[0]: (r[1], r[2]) for r in con.execute(
        "SELECT document_id, text_hash, chars FROM council_attachment_doc_ids")}
    have = {r[0] for r in con.execute(
        "SELECT text_hash FROM council_attachment_docs WHERE version = ?", (VERSION,))}
    rows = con.execute(
        "SELECT a.document_id, length(a.raw_text) FROM council_attachments a "
        "WHERE a.status = 'ok' AND length(a.raw_text) > ? ORDER BY a.document_id DESC",
        (MIN_TEXT,)).fetchall()
    todo = [did for did, n in rows if did not in known or known[did][1] != n
            or known[did][0] not in have]
    live = {did for did, _n in rows}
    # The length as SQL counts it. A text read comes without the names of
    # locked people and would look changed on every run.
    lengths = dict(tuple(r) for r in rows)
    stats = {"documents": 0, "texts": 0, "passages": 0, "removed": 0}
    if limit:
        todo = todo[:limit]
    for i in range(0, len(todo), batch):
        if stop and stop():
            break
        ids = todo[i:i + batch]
        got = con.execute(
            "SELECT a.document_id, a.label, a.raw_text, t.template_number, t.title "
            "FROM council_attachments a LEFT JOIN council_templates t ON t.kvonr = a.kvonr "
            f"WHERE a.document_id IN ({','.join('?' * len(ids))})", ids).fetchall()
        with con:
            for did, label, raw, number, title in got:
                raw = raw or ""
                h = text_hash(raw)
                con.execute(
                    "INSERT OR REPLACE INTO council_attachment_doc_ids (document_id, text_hash, chars) "
                    "VALUES (?, ?, ?)", (did, h, lengths[did]))
                stats["documents"] += 1
                if h in have:
                    continue
                passages, outline = split(maskieren(raw))
                _drop_text(con, h)
                con.execute(
                    "INSERT INTO council_attachment_docs (text_hash, label, template_number, "
                    "template_title, chars, outline, card, version, built_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (h, label or "", number or "", title or "", len(raw),
                     json.dumps(outline, ensure_ascii=False),
                     card(label or "", number or "", title or "", outline), VERSION, _now()))
                kl = short_label(label or "")
                for nr, p in enumerate(passages):
                    pid = con.execute(
                        "INSERT INTO council_attachment_passages (text_hash, nr, start, page, chapter, "
                        "label, text) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (h, nr, p["start"], p["page"], p["chapter"], kl, p["text"])).lastrowid
                    con.execute(
                        "INSERT INTO council_attachment_passages_fts (rowid, text, chapter, label) "
                        "VALUES (?, ?, ?, ?)", (pid, p["text"], p["chapter"], kl))
                have.add(h)
                stats["texts"] += 1
                stats["passages"] += len(passages)
        if progress:
            progress(f"{min(i + batch, len(todo))}/{len(todo)} Anlagen, "
                     f"{stats['texts']} neue Texte, {stats['passages']} Stellen")
    if not limit and not (stop and stop()):
        stats["removed"] = _prune(con, live)
    return stats


def _drop_text(con: Any, h: str, *, index: bool = True) -> None:
    """Remove one text with everything built from it. ``index=False`` leaves the
    full-text rows alone — for callers that rebuild the index afterwards."""
    ids = [r[0] for r in con.execute(
        "SELECT id FROM council_attachment_passages WHERE text_hash = ?", (h,))]
    for pid in ids if index else ():
        con.execute(
            "INSERT INTO council_attachment_passages_fts (council_attachment_passages_fts, rowid, "
            "text, chapter, label) SELECT 'delete', id, text, chapter, label "
            "FROM council_attachment_passages WHERE id = ?", (pid,))
    if ids:
        con.execute(f"DELETE FROM council_attachment_vectors WHERE passage_id IN "
                    f"({','.join('?' * len(ids))})", ids)
    con.execute("DELETE FROM council_attachment_passages WHERE text_hash = ?", (h,))
    con.execute("DELETE FROM council_attachment_cards WHERE text_hash = ?", (h,))
    con.execute("DELETE FROM council_attachment_docs WHERE text_hash = ?", (h,))


def _prune(con: Any, live: set[int]) -> int:
    gone = [r[0] for r in con.execute("SELECT document_id FROM council_attachment_doc_ids")
            if r[0] not in live]
    with con:
        for did in gone:
            con.execute("DELETE FROM council_attachment_doc_ids WHERE document_id = ?", (did,))
        orphans = [r[0] for r in con.execute(
            "SELECT text_hash FROM council_attachment_docs WHERE text_hash NOT IN "
            "(SELECT text_hash FROM council_attachment_doc_ids)")]
        for h in orphans:
            _drop_text(con, h)
    return len(orphans)


def build_cards(store: Any, embed: Callable[[list[str]], np.ndarray], *,
                stop: Callable[[], bool] | None = None, batch: int = 100) -> int:
    """Card vectors for documents that have none."""
    con = store._conn
    todo = con.execute(
        "SELECT text_hash, card FROM council_attachment_docs WHERE text_hash NOT IN "
        "(SELECT text_hash FROM council_attachment_cards)").fetchall()
    n = 0
    for i in range(0, len(todo), batch):
        if stop and stop():
            break
        rows = [(h, nr, w) for h, c in todo[i:i + batch] for nr, w in enumerate(windows(c)[:CARD_WINDOWS])]
        blobs = pack(embed([w for _h, _nr, w in rows]))
        with con:
            con.executemany("INSERT OR REPLACE INTO council_attachment_cards (text_hash, nr, vector) "
                            "VALUES (?, ?, ?)", [(h, nr, b) for (h, nr, _w), b in zip(rows, blobs)])
        n += len(rows)
    return n


def build_vectors(store: Any, embed: Callable[[list[str]], np.ndarray], *,
                  stop: Callable[[], bool] | None = None, batch: int = 256,
                  progress: Callable[[str], None] | None = None) -> int:
    """Window vectors for passages that have none — the long part (hours)."""
    con = store._conn
    todo = [r[0] for r in con.execute(
        "SELECT id FROM council_attachment_passages WHERE id NOT IN "
        "(SELECT DISTINCT passage_id FROM council_attachment_vectors) ORDER BY id")]
    n = 0
    for i in range(0, len(todo), batch):
        if stop and stop():
            break
        ids = todo[i:i + batch]
        got = con.execute(
            "SELECT id, label, chapter, text FROM council_attachment_passages "
            f"WHERE id IN ({','.join('?' * len(ids))})", ids).fetchall()
        rows = []
        for pid, label, chapter, text in got:
            lead = (f"{label} › {chapter}" if chapter else label)[:LEAD]
            rows += [(pid, nr, f"{lead}: {w}") for nr, w in enumerate(windows(text))]
        blobs = pack(embed([w for _p, _nr, w in rows]))
        with con:
            con.executemany("INSERT OR REPLACE INTO council_attachment_vectors (passage_id, nr, vector) "
                            "VALUES (?, ?, ?)", [(p, nr, b) for (p, nr, _w), b in zip(rows, blobs)])
        n += len(rows)
        if progress and (i // batch) % 20 == 0:
            progress(f"{min(i + batch, len(todo))}/{len(todo)} Stellen, {n} Fenster")
    return n


# ---- searching ---------------------------------------------------------------
_lock = threading.Lock()
#: One cache with the passage vectors, one without (cards only).
_caches: dict[bool, dict[str, Any]] = {True: {}, False: {}}
_allowed_cache: dict[str, Any] = {}


def _version(store: Any, vectors: bool) -> tuple:
    con = store._conn
    return (con.execute("SELECT COUNT(*) FROM council_attachment_cards").fetchone()[0],
            con.execute("SELECT MAX(rowid) FROM council_attachment_vectors").fetchone()[0]
            if vectors else None)


def _matrices(store: Any, vectors: bool = True) -> dict[str, Any]:
    """Card vectors always; passage vectors when asked for and built. Cached
    until the index changes."""
    import numpy as np

    v = _version(store, vectors)
    with _lock:
        cache = _caches[vectors]
        if cache.get("version") == v:
            return cache
        con = store._conn
        cards = con.execute("SELECT text_hash, vector FROM council_attachment_cards").fetchall()
        pids: list[int] = []
        codes: list[int] = []
        blobs: list[bytes] = []
        code_of: dict[str, int] = {}
        for p, h, b in con.execute(
                "SELECT v.passage_id, p.text_hash, v.vector FROM council_attachment_vectors v "
                "JOIN council_attachment_passages p ON p.id = v.passage_id") if vectors else ():
            pids.append(p)
            codes.append(code_of.setdefault(h, len(code_of)))
            blobs.append(b)
        q8, scale = unpack_int8(blobs)
        del blobs
        cache.clear()
        cache.update({
            "version": v,
            "card_hash": [h for h, _b in cards],
            "cards": unpack([b for _h, b in cards]),
            "vec_pid": np.array(pids, dtype=np.int64),
            "vecs": q8, "vec_scale": scale,
            "vec_code": np.array(codes, dtype=np.int32), "code_of": code_of,
            "hash_of_code": list(code_of),
        })
        return cache


def has_index(store: Any) -> bool:
    try:
        return store._conn.execute(
            "SELECT 1 FROM council_attachment_docs LIMIT 1").fetchone() is not None
    except Exception:  # noqa: BLE001 — table missing on an old database
        return False


def _fts_query(question: str) -> str:
    words = [w for w in re.findall(r"[a-zäöüß0-9]+", question.lower()) if w not in _STOP and len(w) >= 3]
    # Prefix match on a shortened word: „Parkplätze“ also finds „Parkplatz“.
    parts = [f'"{w[:max(4, len(w) - 2)]}"*' if len(w) >= 6 else f'"{w}"' for w in words]
    return " OR ".join(dict.fromkeys(parts))


def full_text(store: Any, question: str, k: int = 60,
              hashes: set[str] | None = None) -> list[tuple[int, str]]:
    """Best passages by BM25 → ``[(passage_id, text_hash)]``."""
    q = _fts_query(question)
    if not q:
        return []
    con = store._conn
    if hashes is not None:
        if not hashes:
            return []
        hs = sorted(hashes)
        rows = con.execute(
            "SELECT p.id, p.text_hash FROM council_attachment_passages_fts f "
            "JOIN council_attachment_passages p ON p.id = f.rowid "
            f"WHERE council_attachment_passages_fts MATCH ? AND p.text_hash IN ({','.join('?' * len(hs))}) "
            "ORDER BY bm25(council_attachment_passages_fts, 1.0, 2.0, 2.0) LIMIT ?",
            (q, *hs, k)).fetchall()
    else:
        rows = con.execute(
            "SELECT f.rowid, p.text_hash FROM council_attachment_passages_fts f "
            "JOIN council_attachment_passages p ON p.id = f.rowid "
            "WHERE council_attachment_passages_fts MATCH ? "
            "ORDER BY bm25(council_attachment_passages_fts, 1.0, 2.0, 2.0) LIMIT ?",
            (q, k)).fetchall()
    return [(r[0], r[1]) for r in rows]


def _allowed(store: Any, question: str) -> set[str] | None:
    """All documents but the citizens' letters — unless the question is about them."""
    if asks_objections(question):
        return None
    n = store._conn.execute("SELECT COUNT(*) FROM council_attachment_docs").fetchone()[0]
    if _allowed_cache.get("n") != n:
        rows = store._conn.execute("SELECT text_hash, label FROM council_attachment_docs").fetchall()
        _allowed_cache.update(n=n, allowed={h for h, label in rows if not is_objections(label)})
    return _allowed_cache["allowed"]


def _vector_passages(m: dict[str, Any], qv: np.ndarray, k: int,
                     hashes: set[str] | None) -> list[tuple[int, str]]:
    """Best passages by vector (a passage scores as its best window) →
    ``[(passage_id, text_hash)]``."""
    import numpy as np

    if not len(m["vec_pid"]):
        return []
    codes = None if hashes is None else np.array(
        [m["code_of"][h] for h in hashes if h in m["code_of"]], dtype=np.int32)
    if codes is not None and len(codes) <= 500:
        # A few documents: score only their rows (a small copy).
        rows = np.nonzero(np.isin(m["vec_code"], codes))[0]
        if not len(rows):
            return []
        s = scores_int8(m["vecs"][rows], m["vec_scale"][rows], qv)
        codes = None
    else:
        rows = np.arange(len(m["vec_pid"]))
        s = scores_int8(m["vecs"], m["vec_scale"], qv)
    n = min(len(s) - 1, 40 * k)
    top = np.argpartition(-s, n)[:n + 1]
    keep = None if codes is None else set(codes.tolist())
    best: dict[int, str] = {}
    for z in top[np.argsort(-s[top])]:
        r = rows[z]
        if keep is not None and int(m["vec_code"][r]) not in keep:
            continue
        pid = int(m["vec_pid"][r])
        if pid not in best:
            best[pid] = m["hash_of_code"][m["vec_code"][r]]
            if len(best) >= k:
                break
    return list(best.items())


#: The cross-encoder's floor for a passage in the report. Measured on
#: 21.12.2026: all 42 gold passages found score above −1.0 (lowest −0.58);
#: of the passages for 179 eval questions that are not about attachments,
#: 18 % score below it. −0.5 would drop 40 % of those but one gold passage.
MIN_RELEVANCE = -1.0

#: Stage one hands the cross-encoder this many candidate documents.
DOC_POOL = 30


def documents(store: Any, question: str, k: int = 5, *, use_vectors: bool = False,
              qv: np.ndarray | None = None, terms: str = "", rerank: bool = True) -> list[str]:
    """Stage one — which documents? Cards, full text and (if built) passage
    vectors, merged by rank; then the cross-encoder reads each candidate's
    best passage and its rank joins in. ``terms`` (the research's expanded
    words in the language of the reports) widen the full text."""
    from council import embeddings as emb

    m = _matrices(store, use_vectors)
    allowed = _allowed(store, question)
    if qv is None:
        qv = emb.embed([question])[0]
    lists: list[list[str]] = []
    if len(m["card_hash"]):
        order = (m["cards"] @ qv).argsort()[::-1]
        cards: list[str] = []
        for z in order:
            h = m["card_hash"][z]
            if h not in cards and (allowed is None or h in allowed):
                cards.append(h)
                if len(cards) >= 20:
                    break
        lists.append(cards)
    if use_vectors and qv is not None and len(m["vec_pid"]):
        lists.append(list(dict.fromkeys(h for _p, h in _vector_passages(m, qv, 60, allowed))))
    hits = [(p, h) for p, h in full_text(store, f"{question} {terms}", 360)
            if allowed is None or h in allowed]
    lists.append(list(dict.fromkeys(h for _p, h in hits))[:60])
    score: dict[str, float] = {}
    for lst in lists:
        for r, h in enumerate(lst):
            score[h] = score.get(h, 0.0) + 1.0 / (20 + r)
    order = [h for h, _ in sorted(score.items(), key=lambda x: -x[1])]
    if rerank and len(order) > k:
        order = _rerank_documents(store, question, order[:DOC_POOL], hits) + order[DOC_POOL:]
    return order[:k]


def _rerank_documents(store: Any, question: str, order: list[str],
                      hits: list[tuple[int, str]]) -> list[str]:
    """The fused order and the cross-encoder's order, together. Each document
    is read by its best full-text passage, or by its card."""
    from council import embeddings as emb

    best: dict[str, int] = {}
    for pid, h in hits:
        best.setdefault(h, pid)
    passages = {p["id"]: p for p in passages_by_ids(store, [best[h] for h in order if h in best])}
    cards = dict(store._conn.execute(
        f"SELECT text_hash, card FROM council_attachment_docs WHERE text_hash IN "
        f"({','.join('?' * len(order))})", order).fetchall())
    pairs = []
    for h in order:
        p = passages.get(best.get(h, -1))
        text = (f"{short_label(p['label'])} › {p['chapter']}: {p['text']}" if p
                else cards.get(h, ""))
        pairs.append((h, text))
    score = {h: 1.0 / (10 + i) for i, h in enumerate(order)}
    try:
        for i, (h, _s) in enumerate(emb.rerank(question, pairs, max_chars=900)):
            score[h] = score.get(h, 0.0) + 1.0 / (10 + i)
    except Exception:  # noqa: BLE001 — without the reranker the fused order stays
        return order
    return [h for h, _ in sorted(score.items(), key=lambda x: -x[1])]


def passages_by_ids(store: Any, ids: list[int]) -> list[dict[str, Any]]:
    """Passages with their document: label, template, the first document number."""
    if not ids:
        return []
    rows = store._conn.execute(
        "SELECT p.id, p.text_hash, p.nr, p.page, p.chapter, p.text, d.label, d.template_number, "
        "d.template_title, (SELECT MIN(document_id) FROM council_attachment_doc_ids i "
        "WHERE i.text_hash = p.text_hash) FROM council_attachment_passages p "
        "JOIN council_attachment_docs d ON d.text_hash = p.text_hash "
        f"WHERE p.id IN ({','.join('?' * len(ids))})", ids).fetchall()
    by = {r[0]: {"id": r[0], "text_hash": r[1], "nr": r[2], "page": r[3], "chapter": r[4] or "",
                 "text": r[5], "label": r[6], "template_number": r[7], "template_title": r[8],
                 "document_id": r[9]} for r in rows}
    return [by[i] for i in ids if i in by]


def _ordered(question: str, passages: list[dict[str, Any]], k: int) -> list[dict[str, Any]]:
    """The cross-encoder's order. On the Stadion probe the search rank mixed
    in had helped table passages; on the whole holdings with two full-text
    queries the cross-encoder alone finds more (25 against 22 of 51 in the
    top five, 21.12.2026)."""
    from council import embeddings as emb

    pairs = [(p["id"], f"{short_label(p['label'])} › {p['chapter']}: {p['text']}") for p in passages]
    by = {p["id"]: p for p in passages}
    try:
        ranked = emb.rerank(question, pairs, max_chars=1100)
    except Exception:  # noqa: BLE001 — without the reranker the search order stays
        return passages[:k]
    for pid, s in ranked:
        by[pid]["relevance"] = round(float(s), 3)
    return [by[pid] for pid, _s in ranked][:k]


def _unique(passages: list[dict[str, Any]], newest: bool = False) -> list[dict[str, Any]]:
    """Two versions of one report count once — with ``newest`` the later one."""
    out: dict[str, dict[str, Any]] = {}
    for p in passages:
        key = norm(p["text"]).lower()[40:160]
        if key not in out or (newest and version_of(p["template_number"]) >
                              version_of(out[key]["template_number"])):
            out[key] = p
    return list(out.values())


#: The neighbours of this many best passages are read as well.
NEIGHBOURS_OF = 8


def _with_neighbours(store: Any, question: str, ranked: list[dict[str, Any]],
                     best: list[dict[str, Any]], newest: bool) -> list[dict[str, Any]]:
    """The passages before and after the ``best`` hits join the ranking. The full
    text finds the paragraph that names the thing; the number asked for often
    stands in the next one, in words the question does not use."""
    have = {p["id"] for p in ranked}
    if not best:
        return ranked
    ids = [i for (i,) in store._conn.execute(
        "SELECT id FROM council_attachment_passages WHERE (text_hash, nr) IN (VALUES "
        + ",".join(["(?, ?)"] * (2 * len(best))) + ") ORDER BY id",
        [x for p in best for nr in (p["nr"] - 1, p["nr"] + 1) for x in (p["text_hash"], nr)])
        if i not in have]
    more = _ordered(question, _unique(passages_by_ids(store, ids), newest), len(ids))
    return sorted([*ranked, *more], key=lambda p: -p.get("relevance", -99.0))


def search(store: Any, question: str, *, k: int = 8, docs: int = 8,
           use_vectors: bool = False, hashes: set[str] | None = None,
           pool: int = 60, terms: str = "", rerank_docs: bool = True,
           min_relevance: float | None = None,
           prefer_newest: bool = True, neighbours: bool = True) -> list[dict[str, Any]]:
    """The passages that answer ``question`` → dicts with ``document_id``,
    ``label``, ``template_number``, ``page``, ``chapter``, ``text``.

    ``hashes`` restricts the search to given documents (the research agent's
    "search in this attachment"); otherwise stage one chooses ``docs``.
    ``min_relevance`` drops what the cross-encoder scores below it
    (:data:`MIN_RELEVANCE`). ``prefer_newest`` puts the current version of a
    statute or yearly report before the older ones, unless the question asks
    for them."""
    from council import embeddings as emb

    if not has_index(store):
        return []
    qv = emb.embed([question])[0]
    versions = prefer_newest and hashes is None and not asks_history(question)
    newer: set[str] = set()
    if hashes is None:
        chosen = documents(store, question, docs, use_vectors=use_vectors, qv=qv,
                           terms=terms, rerank=rerank_docs)
        hashes = set(chosen)
        if versions:
            newer = _newer_documents(store, question, terms, chosen)
    if not hashes:
        return []
    # The pool: the question's own words and the research's terms, each
    # their own full-text query (the terms alone drown a question's rare
    # word), and the vectors when built — taken in turns.
    lists: list[list[int]] = [[p for p, _h in full_text(store, question, pool // 2, hashes)]]
    if terms:
        lists.append([p for p, _h in full_text(store, f"{question} {terms}", pool // 2, hashes)])
    m = _matrices(store, use_vectors)
    if use_vectors and len(m["vec_pid"]):
        lists.append([p for p, _h in _vector_passages(m, qv, pool // 2, hashes)])
    if newer:   # on top of the pool, so that they push nothing out
        lists.append([p for p, _h in full_text(store, f"{question} {terms}", pool // 3, newer)])
    ids = list(dict.fromkeys(pid for row in zip_longest(*lists) for pid in row if pid is not None))
    found = _ordered(question, _unique(passages_by_ids(store, ids), versions), len(ids))
    if neighbours:
        first = _prefer_newest(store, found) if versions else found
        found = _with_neighbours(store, question, found, first[:NEIGHBOURS_OF], versions)
    if min_relevance is not None:
        found = [p for p in found if p.get("relevance", min_relevance) >= min_relevance]
    return (_prefer_newest(store, found) if versions else found)[:k]


# ---- reading (the research agent's tools) ------------------------------------
def hash_for_document(store: Any, document_id: int) -> str | None:
    r = store._conn.execute("SELECT text_hash FROM council_attachment_doc_ids WHERE document_id = ?",
                            (document_id,)).fetchone()
    return r[0] if r else None


def outline(store: Any, document_id: int) -> dict[str, Any] | None:
    """Label, template, size and chapters of one attachment."""
    h = hash_for_document(store, document_id)
    if not h:
        return None
    r = store._conn.execute(
        "SELECT label, template_number, template_title, chars, outline FROM council_attachment_docs "
        "WHERE text_hash = ?", (h,)).fetchone()
    if not r:
        return None
    chapters = json.loads(r[4] or "[]")
    if not chapters:
        chapters = [c for (c,) in store._conn.execute(
            "SELECT chapter FROM council_attachment_passages WHERE text_hash = ? AND chapter != '' "
            "GROUP BY chapter ORDER BY MIN(nr)", (h,))]
    pages = store._conn.execute("SELECT MAX(page), COUNT(*) FROM council_attachment_passages "
                                "WHERE text_hash = ?", (h,)).fetchone()
    return {"document_id": document_id, "label": r[0], "template_number": r[1],
            "template_title": r[2], "chars": r[3], "chapters": chapters,
            "pages": pages[0], "passages": pages[1]}


def read(store: Any, passage_id: int, around: int = 1) -> list[dict[str, Any]]:
    """A passage with its neighbours in the same document."""
    r = store._conn.execute("SELECT text_hash, nr FROM council_attachment_passages WHERE id = ?",
                            (passage_id,)).fetchone()
    if not r:
        return []
    ids = [i for (i,) in store._conn.execute(
        "SELECT id FROM council_attachment_passages WHERE text_hash = ? AND nr BETWEEN ? AND ? "
        "ORDER BY nr", (r[0], r[1] - around, r[1] + around))]
    return passages_by_ids(store, ids)


def where(p: dict[str, Any]) -> str:
    """„S. 101 · 5.2 Kreyenbrück“ — the place of a passage, for people and prompts."""
    return " · ".join(t for t in (f"S. {p['page']}" if p.get("page") else "", p.get("chapter") or "") if t)


def attachment_rows(store: Any, passages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Passages as rows of the attachment channel (``store.anlagen_by_ids`` plus
    ``citation``): one row per passage, so two places in one report are two
    sources. The label carries the place and the year — they tell the rows
    apart, and versions of one statute from each other."""
    meta = {a["document_id"]: a for a in store.anlagen_by_ids(
        list(dict.fromkeys(p["document_id"] for p in passages if p.get("document_id"))))}
    rows = []
    for p in passages:
        a = meta.get(p.get("document_id"))
        if not a:
            continue
        ort = where(p)
        label = a.get("label") or "Anlage"
        year = version_of(p["template_number"])[0]
        if year and str(year) not in label:
            label = f"{label} ({year})"
        rows.append({**a,
                     "label": f"{ort} | {label}" if ort else label,
                     "citation": p["text"], "passage_id": p["id"],
                     "page": p.get("page"), "chapter": p.get("chapter") or ""})
    return rows
