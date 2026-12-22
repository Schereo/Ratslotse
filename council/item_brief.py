"""Prepared document brief for a single council agenda item.

Built ahead of a live council session so live claim checking can run in a
single prompt per claim without runtime retrieval or PDF parsing. Includes
related documents from four scopes (``item``, ``sibling``, ``referenced``,
``predecessor``) so speakers quoting neighbouring items, referenced templates,
or last year's version can be checked against the same brief.
"""
from __future__ import annotations

import bisect
import hashlib
import json
import re
from typing import Any

from council import fakten_abgleich, livetracker, punkt_haushalt

SCOPES: tuple[str, ...] = ("item", "sibling", "referenced", "predecessor")
_SCOPE_HEADINGS: dict[str, str] = {
    "item": "## Unterlagen dieses Punkts",
    "sibling": "## Nachbarpunkte derselben Beratung",
    "referenced": "## Verwiesene Vorlagen",
    "predecessor": "## Vorgänger (Vorjahr)",
}
_CUT_PRIORITY: tuple[str, ...] = ("predecessor", "referenced", "sibling", "item")

MAX_REFERENCED_TEMPLATES = 5
MAX_ITEMS_ASKED_ABOUT = 3
DEFAULT_MAX_CHARS = 160_000
_TRUNCATION_MARKER = "[… gekürzt …]"

_TEMPLATE_REF_RE = re.compile(r"(?<!\d)(\d{2}/\d{4}(?:/\d+)?)(?!\d)")
_QUESTION_HOUR_RE = re.compile(r"einwohner\w*frage", re.IGNORECASE)
_ITEM_REF_RE = re.compile(r"\b(?:TOP|Tagesordnungspunkt)\s*(\d+(?:\.\d+)*)")
_SUBJECT_RE = re.compile(r"Betreff der Frage:\s*(.+?)\s*(?:\d\.\s*Frage|\Z)", re.DOTALL)
#: Words in subjects and titles that say nothing about the topic.
_NO_TOPIC = {"beschluss", "antrag", "anfrage", "fraktion", "gruppe", "oldenburg", "oldenburger",
             "vorlage", "bericht", "änderung", "satzung", "bereich", "situation", "einhaltung",
             "ausschuss", "prüfung", "umsetzung", "verwaltung", "ratsherr", "ratsfrau"}
#: Compounds share their beginning: "Stadionneubau" ~ "Stadion Oldenburg GmbH".
_STEM = 7
_TEMPLATE_CODE_RE = re.compile(r"\bV\d{2}-\d{4}\b")
_YEAR_RE = re.compile(r"\b(?:19|20)\d{2}\b")
_TEMPLATE_YEAR_RE = re.compile(r"^(\d{2})/")
_PARAGRAPH_REF_RE = re.compile(
    r"§+\s*\d+[a-z]?(?:\s*(?:,|und|bis|-|–)\s*\d+[a-z]?)*"
    r"(?:\s*(?:Abs\.?|Absatz|Satz|S\.|Nr\.?|Ziff\.?)\s*\d+[a-z]?)*",
    re.IGNORECASE,
)
_PAGE_COUNTER_RE = re.compile(r"\bSeite:?\s*\d+(?:\s*(?:/|von)\s*\d+)?\b", re.IGNORECASE)
_PAGE_FURNITURE_RE = re.compile(
    r"^\s*(?:Seite:?\s*\d+(?:\s*(?:/|von)\s*\d+)?|\d+\s*/\s*\d+|Ausdruck\s+vom:\s*[\d.]+)\s*$",
    re.IGNORECASE,
)


def page_of(offsets: list[int] | None, pos: int) -> int | None:
    """Return the 1-indexed page number containing character offset ``pos``."""
    if not offsets or pos < 0:
        return None
    return max(1, bisect.bisect_right(offsets, pos))


def _parent_top(norm: str | None) -> str | None:
    if not norm or "." not in norm:
        return None
    return norm.rsplit(".", 1)[0]


def _template_year(tn: str | None) -> int | None:
    m = _TEMPLATE_YEAR_RE.match((tn or "").strip())
    return int(m.group(1)) if m else None


def _norm_template_title(title: str | None) -> str:
    t = re.sub(r"[–—−]", "-", title or "")
    t = re.sub(r"\d+", "", t)
    return " ".join(t.lower().split())


def _title_search_words(title: str) -> list[str]:
    words = [w for w in re.findall(r"[A-Za-zÄÖÜäöüß]+", title) if len(w) >= 4]
    if len(words) < 2:
        words = [w for w in re.findall(r"[A-Za-zÄÖÜäöüß]+", title) if len(w) >= 3]
    return list(dict.fromkeys(words))[:3]


def _topic_words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-zäöüß]{7,}", text.lower()) if w not in _NO_TOPIC]


def _mask_register_junk(text: str) -> str:
    """Replace template numbers, paragraph citations, and page counters with
    same-length spaces so character offsets for ``page_of`` stay exact."""
    def _blank(m: re.Match[str]) -> str:
        return " " * len(m.group(0))

    masked = _TEMPLATE_REF_RE.sub(_blank, text)
    masked = _TEMPLATE_CODE_RE.sub(_blank, masked)
    masked = _PARAGRAPH_REF_RE.sub(_blank, masked)
    masked = _PAGE_COUNTER_RE.sub(_blank, masked)
    return masked


def _extract_numbers(doc: dict[str, Any]) -> list[dict[str, Any]]:
    """Build number register entries for one document's text."""
    text = doc.get("text") or ""
    if not text.strip():
        return []
    lines = fakten_abgleich.zeilen(text)
    if not lines:
        return []
    line_starts = [ln.start for ln in lines]
    offsets = doc.get("page_offsets")
    did = int(doc["document_id"])
    label = str(doc.get("label") or "")
    scope = str(doc.get("scope") or "item")

    masked = _mask_register_junk(text)
    entries: list[dict[str, Any]] = []
    for z in fakten_abgleich.zahlen(masked):
        if z.art == "jahr":
            continue
        if z.art == "" and abs(z.wert) < 2:
            continue
        line_idx = max(0, bisect.bisect_right(line_starts, z.pos) - 1)
        line_text = lines[line_idx].text.strip()
        if not line_text or _PAGE_FURNITURE_RE.match(line_text):
            continue
        years = sorted(fakten_abgleich.jahre_der_zahl(lines, z))
        entries.append({
            "value": z.wert,
            "kind": z.art,
            "resolution": z.aufloesung,
            "years": years,
            "document_id": did,
            "label": label,
            "scope": scope,
            "page": page_of(offsets, z.pos),
            "excerpt": line_text[:200],
        })
    return entries


class _BriefCache:
    """Session-local cache so siblings and shared references hit SQLite once."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._texts: dict[int, str] = {}
        self._texts_loaded: set[int] = set()
        self._profiles: dict[int, dict[str, Any] | None] = {}
        self._item_docs: dict[tuple[int, str], list[dict[str, Any]]] = {}
        self._vorlagen: dict[str, dict[str, Any] | None] = {}
        self._template_docs: dict[str, list[dict[str, Any]]] = {}
        self._predecessor: dict[str, str | None] = {}
        self._numbers: dict[int, list[dict[str, Any]]] = {}

    def numbers_for(self, doc: dict[str, Any]) -> list[dict[str, Any]]:
        """Extract number register entries once per document id; copy with item's scope/label."""
        did = int(doc["document_id"])
        if did not in self._numbers:
            self._numbers[did] = _extract_numbers(doc)
        scope = str(doc.get("scope") or "item")
        label = str(doc.get("label") or "")
        return [{**e, "label": label, "scope": scope} for e in self._numbers[did]]

    def load_docs_meta(self, ids: list[int]) -> None:
        missing_texts = [int(i) for i in ids if i and int(i) not in self._texts_loaded]
        if missing_texts:
            fetched = self.store.document_texts(missing_texts)
            for did in missing_texts:
                self._texts_loaded.add(did)
                if did in fetched:
                    self._texts[did] = fetched[did]
        missing_profs = [int(i) for i in ids if i and int(i) not in self._profiles]
        if missing_profs:
            fetched_profs = self.store.document_profiles(missing_profs)
            for did in missing_profs:
                self._profiles[did] = fetched_profs.get(did)

    def item_docs(self, ksinr: int, item_number: str) -> list[dict[str, Any]]:
        key = (int(ksinr), item_number)
        if key not in self._item_docs:
            self._item_docs[key] = self.store.item_documents(int(ksinr), item_number)
        return self._item_docs[key]

    def hydrate(
        self,
        raw_docs: list[dict[str, Any]],
        *,
        scope: str,
        template_number: str | None,
        require_text: bool = False,
    ) -> list[dict[str, Any]]:
        ids = [int(d["document_id"]) for d in raw_docs if d.get("document_id")]
        self.load_docs_meta(ids)
        out: list[dict[str, Any]] = []
        for d in raw_docs:
            if not d.get("document_id"):
                continue
            did = int(d["document_id"])
            text = self._texts.get(did, "")
            if require_text and not text.strip():
                continue
            profile = self._profiles.get(did) or {}
            out.append({
                "document_id": did,
                "label": d.get("label") or "Dokument",
                "url": d.get("url"),
                "doc_type": d.get("doc_type") or profile.get("doc_type"),
                "source": d.get("source"),
                "n_pages": d.get("n_pages") if d.get("n_pages") is not None else profile.get("n_pages"),
                "is_scan": bool(d.get("is_scan") or profile.get("is_scan")),
                "scope": scope,
                "template_number": template_number,
                "text": text,
                "page_offsets": profile.get("page_offsets"),
            })
        return out

    def vorlage(self, tn: str) -> dict[str, Any] | None:
        if tn not in self._vorlagen:
            self._vorlagen[tn] = self.store.get_vorlage_by_nr(tn)
        return self._vorlagen[tn]

    def template_docs(self, tn: str) -> list[dict[str, Any]]:
        """Resolve template + attachments (with text) for a referenced or predecessor template."""
        if tn in self._template_docs:
            return self._template_docs[tn]

        stations = self.store.vorlage_journey(tn)
        raw: list[dict[str, Any]] = []
        if stations:
            latest = stations[-1]
            raw = self.item_docs(int(latest["ksinr"]), str(latest["item_number"]))
        if not raw:
            v = self.vorlage(tn)
            if v:
                seen: set[int] = set()
                if v.get("document_id"):
                    did = int(v["document_id"])
                    seen.add(did)
                    raw.append({
                        "document_id": did,
                        "label": f"Vorlage {v.get('template_number') or tn}",
                        "url": v.get("document_url"),
                        "doc_type": "template",
                        "source": "template",
                        "n_pages": v.get("n_pages"),
                        "is_scan": False,
                    })
                for att in self.store.anlagen_for_vorlage_nr(tn):
                    adid = att.get("document_id")
                    if adid and int(adid) not in seen:
                        seen.add(int(adid))
                        raw.append({
                            "document_id": int(adid),
                            "label": att.get("label") or "Anlage",
                            "url": att.get("url"),
                            "doc_type": None,
                            "source": "template_attachment",
                            "n_pages": None,
                            "is_scan": False,
                        })

        # Hydrate with neutral placeholder scope; caller copies with its actual scope.
        hydrated = self.hydrate(raw, scope="referenced", template_number=tn, require_text=True)
        self._template_docs[tn] = hydrated
        return hydrated

    def predecessor_tn(self, tn: str, title: str) -> str | None:
        """Find the most recent earlier-year template with the same normalised title."""
        if tn in self._predecessor:
            return self._predecessor[tn]
        own_year = _template_year(tn)
        if own_year is None or not _YEAR_RE.search(title or ""):
            self._predecessor[tn] = None
            return None
        norm_target = _norm_template_title(title)
        words = _title_search_words(title)
        if not words:
            self._predecessor[tn] = None
            return None

        best: tuple[int, int, str] | None = None
        for row in self.store.templates_with_title_words(words):
            cand_tn = (row.get("template_number") or "").strip()
            cand_year = _template_year(cand_tn)
            if cand_year is None or cand_year >= own_year:
                continue
            if _norm_template_title(row.get("title")) != norm_target:
                continue
            key = (cand_year, int(row.get("kvonr") or 0), cand_tn)
            if best is None or key > best:
                best = key

        result = best[2] if best else None
        self._predecessor[tn] = result
        return result


def _referenced_numbers(item_docs: list[dict[str, Any]], own_tn: str | None) -> list[str]:
    refs: list[str] = []
    seen: set[str] = set()
    if own_tn:
        seen.add(own_tn)
    for doc in item_docs:
        for m in _TEMPLATE_REF_RE.finditer(doc.get("text") or ""):
            tn = m.group(1)
            if tn not in seen:
                seen.add(tn)
                refs.append(tn)
    return refs


def _items_asked_about(item: dict[str, Any], item_docs: list[dict[str, Any]],
                       public_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The items of the same session that the submitted citizens' questions are about.

    A question either names the item ("zu TOP 15.5 der heutigen Ratssitzung") or shares
    a word of its subject with the title. On 21.12.2026 the question hour was 75 minutes
    about the stadium; every figure stood in the documents of item 15.5, the check had
    only the questions themselves."""
    if not _QUESTION_HOUR_RE.search(item.get("title") or ""):
        return []
    text = "\n".join(d["text"] for d in item_docs)
    named = set(_ITEM_REF_RE.findall(text))
    words = {w[:_STEM] for subject in _SUBJECT_RE.findall(text) for w in _topic_words(subject)}
    out = []
    for other in public_items:
        if other is item or not other.get("template_number"):
            continue
        if (livetracker.norm_top(str(other.get("item_number") or "")) in named
                or words & {w[:_STEM] for w in _topic_words(other.get("title") or "")}):
            out.append(other)
    # Named ones first: what is cut for length is cut from the end.
    out.sort(key=lambda o: livetracker.norm_top(str(o["item_number"])) not in named)
    return out[:MAX_ITEMS_ASKED_ABOUT]


def _build_item(
    store: Any,
    session: dict[str, Any],
    item: dict[str, Any],
    public_items: list[dict[str, Any]],
    cache: _BriefCache,
) -> dict[str, Any]:
    ksinr = int(session["ksinr"])
    item_number = str(item["item_number"])
    norm = livetracker.norm_top(item_number)
    template_number = (item.get("template_number") or "").strip() or None

    documents: list[dict[str, Any]] = []
    seen_ids: set[int] = set()

    def _add(docs: list[dict[str, Any]], *, scope: str | None = None) -> None:
        for d in docs:
            did = int(d["document_id"])
            if did in seen_ids:
                continue
            seen_ids.add(did)
            documents.append({**d, "scope": scope} if scope is not None else d)

    # 1. Item's own documents (documents without text stay for `missing`).
    item_docs = cache.hydrate(
        cache.item_docs(ksinr, item_number),
        scope="item",
        template_number=template_number,
        require_text=False,
    )
    if not item_docs and norm is not None:
        # Heading items without own documents (e.g. "Ö 12 Verkehrsausschuss"
        # while the template hangs on "Ö 12.1") inherit the documents of their
        # direct sub-items under scope "item".
        for other in public_items:
            other_nr = str(other.get("item_number") or "")
            if other_nr == item_number:
                continue
            other_norm = livetracker.norm_top(other_nr)
            if _parent_top(other_norm) != norm:
                continue
            other_tn = (other.get("template_number") or "").strip() or None
            sub_docs = cache.hydrate(
                cache.item_docs(ksinr, other_nr),
                scope="item",
                template_number=other_tn,
                require_text=False,
            )
            _add(sub_docs)
    else:
        _add(item_docs)

    # 2. Sibling items in the same session sharing parent TOP number and template office.
    vorlage = cache.vorlage(template_number) if template_number else None
    own_office = ((vorlage.get("office") or "").strip() if vorlage else "") or None
    parent = _parent_top(norm)
    if parent is not None and template_number and own_office:
        for other in public_items:
            other_nr = str(other.get("item_number") or "")
            if other_nr == item_number:
                continue
            other_norm = livetracker.norm_top(other_nr)
            if _parent_top(other_norm) != parent:
                continue
            other_tn = (other.get("template_number") or "").strip() or None
            if not other_tn:
                continue
            other_v = cache.vorlage(other_tn)
            other_office = ((other_v.get("office") or "").strip() if other_v else "") or None
            if other_office != own_office:
                continue
            sib_docs = cache.hydrate(
                cache.item_docs(ksinr, other_nr),
                scope="sibling",
                template_number=other_tn,
                require_text=True,
            )
            _add(sib_docs)

    # 3. Referenced templates named in the item's own documents (at most 5).
    ref_count = 0
    for ref_tn in _referenced_numbers(item_docs, template_number):
        if ref_count >= MAX_REFERENCED_TEMPLATES:
            break
        ref_docs = cache.template_docs(ref_tn)
        if not ref_docs:
            continue
        ref_count += 1
        _add(ref_docs, scope="referenced")

    # 4. Citizens' question hour: the documents of the items the questions are about.
    for other in _items_asked_about(item, item_docs, public_items):
        for d in _build_item(store, session, other, public_items, cache)["documents"]:
            if d["scope"] in ("item", "referenced") and d["text"]:
                _add([d], scope="sibling" if d["scope"] == "item" else "referenced")

    # 5. Predecessor template from an earlier year with identical normalised title.
    if template_number:
        tpl_title = (vorlage.get("title") if vorlage else None) or item.get("title") or ""
        pred_tn = cache.predecessor_tn(template_number, tpl_title)
        if pred_tn:
            pred_docs = cache.template_docs(pred_tn)
            if pred_docs:
                _add(pred_docs, scope="predecessor")

    missing = [d["label"] for d in documents if d["scope"] == "item" and not d["text"]]

    mat = store.item_argument_material(ksinr, item_number)
    stations = list(mat.get("stations") or []) if mat else []

    budget: dict[str, Any] | None = None
    try:
        punkt = {"item": item, "session_date": session.get("session_date")}
        budget = punkt_haushalt.item_budget_context(store, punkt, vorlage)
    except Exception:  # noqa: BLE001 — budget context is an extra and must never break the brief
        budget = None

    numbers: list[dict[str, Any]] = []
    for doc in documents:
        numbers.extend(cache.numbers_for(doc))

    pairs = sorted((int(d["document_id"]), len(d["text"])) for d in documents)
    sources_hash = hashlib.sha1(json.dumps(pairs).encode("utf-8"), usedforsecurity=False).hexdigest()

    return {
        "ksinr": ksinr,
        "item_number": item_number,
        "number": norm,
        "title": item.get("title") or "",
        "template_number": template_number,
        "committee": session.get("committee") or "",
        "session_date": session.get("session_date") or "",
        "documents": documents,
        "missing": missing,
        "stations": stations,
        "budget": budget,
        "numbers": numbers,
        "sources_hash": sources_hash,
    }


def build(store: Any, ksinr: int, item_number: str) -> dict[str, Any] | None:
    """Build the prepared brief for one public agenda item, or ``None``."""
    session = store.get_session(int(ksinr))
    if not session:
        return None
    public_items = [it for it in store.agenda_items(int(ksinr)) if it.get("is_public")]
    target = (item_number or "").strip()
    cache = _BriefCache(store)
    for item in public_items:
        if item.get("item_number") == target:
            return _build_item(store, session, item, public_items, cache)
    return None


def build_session(store: Any, ksinr: int) -> dict[str, dict[str, Any]]:
    """Build briefs for all public items of a session, keyed by ``livetracker.norm_top``."""
    session = store.get_session(int(ksinr))
    if not session:
        return {}
    public_items = [it for it in store.agenda_items(int(ksinr)) if it.get("is_public")]
    cache = _BriefCache(store)
    # Pre-warm item document metadata for the whole session in a single batch.
    all_ids: list[int] = []
    for item in public_items:
        for d in cache.item_docs(int(ksinr), str(item["item_number"])):
            if d.get("document_id"):
                all_ids.append(int(d["document_id"]))
    cache.load_docs_meta(all_ids)

    out: dict[str, dict[str, Any]] = {}
    for item in public_items:
        key = livetracker.norm_top(item.get("item_number"))
        if not key:
            continue
        out[key] = _build_item(store, session, item, public_items, cache)
    return out


def _doc_pages(doc: dict[str, Any]) -> list[tuple[int | None, str]]:
    """Split a document's text into ``(page_no, page_text)`` slices."""
    text = doc.get("text") or ""
    offsets = doc.get("page_offsets")
    if not offsets:
        stripped = text.strip()
        return [(None, stripped)] if stripped else []
    starts = [0, *offsets[1:]] if offsets[0] > 0 else list(offsets)
    bounds = [*starts, len(text)]
    pages: list[tuple[int | None, str]] = []
    for idx in range(len(starts)):
        chunk = text[bounds[idx]:bounds[idx + 1]].strip()
        if chunk:
            pages.append((idx + 1, chunk))
    return pages


def _format_page(page_no: int | None, chunk: str) -> str:
    return f"[Seite {page_no}]\n{chunk}" if page_no is not None else chunk


def _doc_header(doc: dict[str, Any]) -> str:
    label = str(doc.get("label") or "Dokument")
    scope = doc.get("scope") or "item"
    tn = (doc.get("template_number") or "").strip()
    if scope != "item" and tn and tn not in label:
        return f"### [D{doc['document_id']}] Vorlage {tn} – {label}"
    return f"### [D{doc['document_id']}] {label}"


def _render_doc(doc: dict[str, Any], limit: int | None = None) -> str:
    header = _doc_header(doc)
    pages = _doc_pages(doc)
    if not pages:
        return ""
    body_parts = [_format_page(n, chunk) for n, chunk in pages]
    full = f"{header}\n" + "\n\n".join(body_parts)
    if limit is None or len(full) <= limit:
        return full

    suffix = f"\n{_TRUNCATION_MARKER}"
    budget = limit - len(header) - 1 - len(suffix)
    if budget <= 0:
        return f"{header}{suffix}"[:limit]

    # Prefer cutting at a page boundary whenever at least one whole page fits.
    kept: list[str] = []
    used = 0
    for part in body_parts:
        sep = 2 if kept else 0
        if used + sep + len(part) <= budget:
            kept.append(part)
            used += sep + len(part)
        else:
            break
    if kept:
        return f"{header}\n" + "\n\n".join(kept) + suffix

    # Even the first page exceeds the budget: trim at a line or word boundary.
    first = body_parts[0][:budget]
    cut = max(first.rfind("\n"), first.rfind(" "))
    if cut > budget // 2:
        first = first[:cut]
    return f"{header}\n{first.rstrip()}{suffix}"


def _waterfill_cap(lengths: list[int], available: int) -> int:
    """Largest per-document cap so ``sum(min(n, cap)) <= available``."""
    if not lengths or available <= 0:
        return 0
    ordered = sorted(lengths)
    remaining = available
    for idx, length in enumerate(ordered):
        left = len(ordered) - idx
        if length * left <= remaining:
            remaining -= length
        else:
            return remaining // left
    return ordered[-1]


def _join_prompt(head: str, groups: dict[str, list[tuple[dict[str, Any], str]]]) -> str:
    sections = [head]
    for scope in SCOPES:
        pairs = groups.get(scope)
        if not pairs:
            continue
        sections.append(_SCOPE_HEADINGS[scope] + "\n\n" + "\n\n".join(r for _, r in pairs))
    return "\n\n".join(sections)


def prompt_text(brief: dict[str, Any], max_chars: int = DEFAULT_MAX_CHARS) -> str:
    """Render an item brief grouped by scope within ``max_chars``.

    When shortening is needed, trims in reverse priority: ``predecessor``,
    ``referenced``, ``sibling``, and ``item`` last (longest documents first,
    preferring page boundaries).
    """
    head_lines = [f"TOP {brief.get('item_number', '')}: {brief.get('title', '')}".strip()]
    if brief.get("template_number"):
        head_lines.append(f"Vorlage: {brief['template_number']}")
    stations = brief.get("stations") or []
    if stations:
        head_lines.append("Beratungsfolge:")
        for st in stations:
            parts = [st.get("session_date") or "", st.get("committee") or ""]
            line = " ".join(p for p in parts if p)
            if st.get("item_number"):
                line = f"{line} ({st['item_number']})" if line else f"({st['item_number']})"
            if st.get("outcome"):
                line = f"{line} – {st['outcome']}"
            if line:
                head_lines.append(f"- {line}")
    head = "\n".join(head_lines)

    groups: dict[str, list[tuple[dict[str, Any], str]]] = {}
    for d in brief.get("documents") or []:
        if not (d.get("text") or "").strip():
            continue
        rendered = _render_doc(d)
        if not rendered:
            continue
        scope = d.get("scope") if d.get("scope") in _SCOPE_HEADINGS else "item"
        groups.setdefault(scope, []).append((d, rendered))

    if not groups:
        return head[:max_chars]

    full = _join_prompt(head, groups)
    if len(full) <= max_chars:
        return full

    for scope in _CUT_PRIORITY:
        pairs = groups.get(scope)
        if not pairs:
            continue
        without = {k: v for k, v in groups.items() if k != scope}
        base_len = len(_join_prompt(head, without))
        if scope != "item" and base_len >= max_chars:
            del groups[scope]
            if base_len == max_chars:
                break
            continue

        # Space left for the documents of this scope (after heading and separators).
        heading_overhead = 2 + len(_SCOPE_HEADINGS[scope]) + 2
        sep_overhead = 2 * max(0, len(pairs) - 1)
        available = max_chars - base_len - heading_overhead - sep_overhead
        if scope != "item" and available < 200:
            del groups[scope]
            continue

        cap = _waterfill_cap([len(r) for _, r in pairs], max(0, available))
        groups[scope] = [
            (d, r if len(r) <= cap else _render_doc(d, limit=cap))
            for d, r in pairs
        ]
        out = _join_prompt(head, groups)
        if len(out) <= max_chars:
            return out

    out = _join_prompt(head, groups)
    return out[:max_chars] if len(out) > max_chars else out
