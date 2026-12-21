"""Passage recall in attachments: today's search against a probe index.

Today an attachment (expert report, concept, statement) is embedded as its
first eight chunks, and the answer prompt gets the best of those. A question
whose answer sits on page 40 of a noise report cannot find it. This script
measures that, and what a different index would find:

- **whole text**, split into passages along the chapters, with page and chapter;
- **vector windows sized to the model** (it reads 128 tokens, about 500
  characters — a 1,100-character chunk is half invisible to it);
- **full-text search** next to the vectors, because numbers and technical
  terms are what embeddings are weak at;
- **two stages**: first the documents, then passages only inside them.

The gold (``eval/cases_anlagen_stellen.json``) holds questions with the
wording that carries the fact; a passage is a hit when it contains it.

    python eval/anlagen_stellen.py bau        # probe index, stadium attachments (about 25 min)
    python eval/anlagen_stellen.py miss [-v]  # table: today against the probe
    python eval/anlagen_stellen.py zeig 304876 100 104   # passages of one attachment

The probe index lives under ``data/eval_gold/`` and is not production code;
it reads ``data/council.sqlite`` only. Results: ``docs/gold-messbuch.md``,
"Stellen in Anlagen finden".
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import os
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any

WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL))

COUNCIL_DB = os.environ.get("COUNCIL_DB") or str(WURZEL / "data" / "council.sqlite")
GOLD = WURZEL / "eval" / "cases_anlagen_stellen.json"
PROBE_DB = WURZEL / "data" / "eval_gold" / "anlagen_probe.sqlite"
PROBE_VEC = WURZEL / "data" / "eval_gold" / "anlagen_probe.npy"

STELLE = 900          # characters of one passage — what a prompt would get
UEBERLAPP = 160       # carried over into the next passage
FENSTER = 380         # characters one vector sees, after the short lead-in
SCHRITT = 300
VORSPANN = 90
KS = (1, 3, 5, 10)

#: The probe corpus: everything attached to the stadium's templates.
STADION = ("t.title like '%Stadion%' or a.label like '%Stadion%' "
           "or t.title like '%Maastrichter%' or t.title like '% 831%'")

_NUM = re.compile(r"^\d{1,2}(\.\d{1,2}){0,3}\.?$")
_KOPF = re.compile(r"^(\d{1,2}(\.\d{1,2}){0,3})\.?\s+([A-ZÄÖÜ][^.…]{3,90})$")
_PUNKTE = re.compile(r"\.{5,}|(\. ){5,}|…{3,}")
_SEITE = re.compile(r"\bSeite\s+(\d{1,4})\b")
_FUSS = re.compile(r"^(Seite|S\.)\s*\d{1,4}(\s*(von|/)\s*\d{1,4})?$|^Stand:?\s*\d{1,2}\.\d{1,2}\.\d{4}$")
_STOPP = set("""der die das den dem des ein eine einen einem einer und oder aber wie viel viele vielen
was wer wo wann warum welche welcher welches ist sind war wird werden wurde soll sollen muss müssen
darf kann für mit von vom zum zur im in am an auf aus bei bis durch nach über unter vor es sie er
man sich nicht noch schon erst jedes jahr damit dass als auch nur so dort neue neuen neues weniger
mehr sonst leute geld""".split())
#: Citizens' letters and their weighing: a third of the corpus by size, and
#: they repeat every number of the reports. Searched only when asked for.
_EINWENDUNG = re.compile(r"stellungnahmen\b|abw[aä]gung", re.I)
_FRAGT_EINWENDUNG = re.compile(
    r"stellungnahm|einwend|einwänd|abwägung|anwohner|kritik|kritisier|bedenken", re.I)


def norm(s: str) -> str:
    return " ".join(s.replace("­", "").split())


def text_hash(raw: str) -> str:
    return hashlib.sha256(norm(raw).encode()).hexdigest()[:16]


# ---- splitting ---------------------------------------------------------------
def abschnitte(raw: str) -> tuple[list[dict[str, Any]], list[str]]:
    """Raw attachment text → passages with page and chapter, and the outline.

    Running heads and footers go (the page number is kept from them), the
    table of contents becomes the outline, numbered headings open a chapter.
    """
    zeilen = [z.strip() for z in raw.replace("­", "").split("\n")]
    # A running head comes back on about every page; a table line that
    # repeats in six scenarios does not.
    zahl = collections.Counter(re.sub(r"\d+", "#", z) for z in zeilen if z)
    grenze = max(8, len(raw) // 6000)
    kopfzeile = {k for k, n in zahl.items()
                 if n >= grenze and len(k) <= 160 and sum(c.isalpha() for c in k) >= 12}
    stellen: list[dict[str, Any]] = []
    gliederung: list[str] = []
    im_verzeichnis: set[str] = set()   # chapter numbers the table of contents names
    puffer: list[str] = []
    laenge = 0
    seite: int | None = None
    kapitel = ""
    start = 0
    pos = 0
    haupt = 0                          # number of the current top-level chapter

    def folgt(nummer: str, titel: str) -> bool:
        """Is this a heading? With a table of contents: only what it lists.
        Without one: chapter numbers run upwards, and a „3“ above „Konzerte“
        in a table under chapter 10 is a cell."""
        nummer = nummer.rstrip(".")
        if len(im_verzeichnis) >= 5:
            return nummer in im_verzeichnis
        if "©" in titel or any(c.isdigit() for c in titel):
            return False
        erste = int(nummer.split(".")[0])
        if "." in nummer:
            return haupt <= erste <= haupt + 1
        return haupt < erste <= haupt + 2 and len(titel.split()) >= 2

    def merk_verzeichnis(eintrag: str) -> None:
        gliederung.append(eintrag[:90])
        m = re.match(r"^(\d{1,2}(\.\d{1,2}){0,3})\.?\s", eintrag)
        if m:
            im_verzeichnis.add(m.group(1))

    def flush(rest: bool = False) -> None:
        nonlocal puffer, laenge
        text = norm(" ".join(puffer))
        if len(text) >= (80 if rest else 1):
            stellen.append({"start": start, "seite": seite, "kapitel": kapitel, "text": text})
        puffer, laenge = [], 0

    i = 0
    while i < len(zeilen):
        z = zeilen[i]
        zpos = pos
        pos += len(z) + 1
        i += 1
        if not z:
            continue
        if re.sub(r"\d+", "#", z) in kopfzeile or _FUSS.match(z):
            m = _SEITE.search(z)
            if m:
                seite = int(m.group(1))
            continue
        if _PUNKTE.search(z):                      # a line of the table of contents
            titel = norm(_PUNKTE.split(z)[0])
            if len(titel) >= 4:
                merk_verzeichnis(titel)
            continue
        kopf = None
        if _NUM.match(z) and i < len(zeilen):
            nxt = zeilen[i]
            if nxt and _PUNKTE.search(nxt):        # contents entry split over two lines
                merk_verzeichnis(norm(z.rstrip(".") + " " + _PUNKTE.split(nxt)[0]))
                pos += len(nxt) + 1
                i += 1
                continue
            if (nxt and 3 < len(nxt) <= 100 and nxt[0].isupper() and not nxt.endswith(".")
                    and folgt(z, nxt)):
                kopf = f"{z.rstrip('.')} {nxt}"
                pos += len(nxt) + 1
                i += 1
        elif ((m := _KOPF.match(z)) and not z.endswith((",", ";", ":")) and len(z.split()) <= 12
              and not m.group(3).startswith(("Abb", "Tab")) and folgt(m.group(1), m.group(3))):
            kopf = f"{m.group(1)} {m.group(3)}"
        if kopf:
            haupt = int(kopf.split()[0].split(".")[0])
            if laenge >= 200:
                flush()
            kapitel = norm(kopf)[:80]
            if not puffer:
                start = zpos
            puffer.append(kopf)
            laenge += len(kopf) + 1
            continue
        if not puffer:
            start = zpos
        puffer.append(z)
        laenge += len(z) + 1
        if laenge >= STELLE:
            text = norm(" ".join(puffer))
            flush()
            ende = text[-UEBERLAPP:]
            ende = ende[ende.find(" ") + 1:]
            puffer, laenge, start = [ende], len(ende), max(0, pos - len(ende))
    flush(rest=True)
    return stellen, gliederung


def fenster(text: str) -> list[str]:
    """A passage in the windows its vectors see."""
    if len(text) <= FENSTER + 60:
        return [text]
    out = []
    for s in range(0, len(text) - 60, SCHRITT):
        a = s if s == 0 else text.rfind(" ", 0, s) + 1
        out.append(text[a:a + FENSTER])
    return out


def kurzlabel(label: str) -> str:
    s = re.sub(r"^\s*[\d.]+\s+", "", label or "")
    s = re.sub(r"\b(gs|geschwaerzt|aktuali?siert)\b|\b20\d{2}[-_]?\d{2}[-_]?\d{2}\b|\b\d{8}\b",
               " ", s, flags=re.I)
    return norm(s)[:55]


# ---- probe index -------------------------------------------------------------
def _lesend(pfad: str | Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{pfad}?mode=ro", uri=True)


def korpus(wo: str = STADION) -> list[dict[str, Any]]:
    """The attachments of the probe, the same text only once."""
    con = _lesend(COUNCIL_DB)
    docs: dict[str, dict[str, Any]] = {}
    for did, label, nummer, titel, raw in con.execute(
            "select a.document_id, a.label, t.template_number, t.title, a.raw_text "
            "from council_attachments a join council_templates t using(kvonr) "
            f"where length(a.raw_text) > 200 and ({wo}) order by a.document_id"):
        d = docs.setdefault(text_hash(raw), {"hash": text_hash(raw), "ids": [], "label": label or "",
                                             "vorlagen": [], "titel": titel or "", "raw": raw})
        d["ids"].append(did)
        if nummer not in d["vorlagen"]:
            d["vorlagen"].append(nummer)
    return list(docs.values())


def bau(wo: str = STADION) -> None:
    """Build the probe index. Windows already embedded are taken from the last build."""
    import numpy as np

    from council import embeddings as emb

    docs = korpus(wo)
    cache: dict[str, Any] = {}
    if PROBE_DB.exists() and PROBE_VEC.exists():
        alt = [r[0] for r in sqlite3.connect(PROBE_DB).execute("select text from fenster order by zeile")]
        cache = dict(zip(alt, np.load(PROBE_VEC)))
    PROBE_DB.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(PROBE_DB)
    db.executescript("""
      drop table if exists dok; drop table if exists stelle; drop table if exists fenster;
      drop table if exists stelle_fts;
      create table dok(hash text primary key, ids text, label text, vorlagen text, titel text,
                       zeichen int, gliederung text);
      create table stelle(id integer primary key, hash text, nr int, start int, seite int,
                          kapitel text, text text);
      create table fenster(zeile integer primary key, stelle_id int, art text, text text);
      create virtual table stelle_fts using fts5(text, kapitel, label,
                          tokenize="unicode61 remove_diacritics 2");
    """)
    texte: list[str] = []

    def merk(stelle_id: int | None, art: str, text: str) -> None:
        db.execute("insert into fenster values (?,?,?,?)", (len(texte), stelle_id, art, text))
        texte.append(text)

    for d in docs:
        stellen, gliederung = abschnitte(d["raw"])
        db.execute("insert into dok values (?,?,?,?,?,?,?)",
                   (d["hash"], json.dumps(d["ids"]), d["label"], json.dumps(d["vorlagen"]),
                    d["titel"], len(d["raw"]), json.dumps(gliederung, ensure_ascii=False)))
        # The document card: what the attachment is and what its chapters are.
        karte = norm(f"{d['label']} | Vorlage {d['vorlagen'][0]}: {d['titel']} | " + "; ".join(gliederung[:40]))
        for w in fenster(karte)[:4]:
            merk(None, f"karte:{d['hash']}", w)
        kl = kurzlabel(d["label"])
        for nr, s in enumerate(stellen):
            sid = db.execute(
                "insert into stelle(hash, nr, start, seite, kapitel, text) values (?,?,?,?,?,?)",
                (d["hash"], nr, s["start"], s["seite"], s["kapitel"], s["text"])).lastrowid
            db.execute("insert into stelle_fts(rowid, text, kapitel, label) values (?,?,?,?)",
                       (sid, s["text"], s["kapitel"], d["label"]))
            vor = (f"{kl} › {s['kapitel']}" if s["kapitel"] else kl)[:VORSPANN]
            for w in fenster(s["text"]):
                merk(sid, "stelle", f"{vor}: {w}")
    db.commit()
    offen = [t for t in dict.fromkeys(texte) if t not in cache]
    print(f"{len(docs)} Dokumente, {db.execute('select count(*) from stelle').fetchone()[0]} Stellen, "
          f"{len(texte)} Fenster — neu einzubetten: {len(offen)}", flush=True)
    for i in range(0, len(offen), 512):
        for t, v in zip(offen[i:i + 512], emb.embed_local(offen[i:i + 512])):
            cache[t] = v
        if (i // 512) % 10 == 0:
            print(f"  {i}/{len(offen)}", flush=True)
    np.save(PROBE_VEC, np.vstack([cache[t] for t in texte]))
    print("fertig", flush=True)


class Probe:
    """The probe index and the ways to search it."""

    def __init__(self) -> None:
        import numpy as np

        from council import embeddings as emb

        self.np = np
        self.emb = emb
        self.db = _lesend(PROBE_DB)
        self.vec = np.load(PROBE_VEC)
        rows = self.db.execute("select zeile, stelle_id, art from fenster order by zeile").fetchall()
        self.stelle_von = np.array([r[1] if r[1] is not None else -1 for r in rows])
        self.karte = {r[0]: r[2].split(":", 1)[1] for r in rows if r[2].startswith("karte:")}
        self.stelle: dict[int, dict[str, Any]] = {
            r[0]: {"hash": r[1], "seite": r[2], "kapitel": r[3], "text": r[4]}
            for r in self.db.execute("select id, hash, seite, kapitel, text from stelle")}
        self.dok: dict[str, dict[str, Any]] = {
            r[0]: {"label": r[1], "ids": json.loads(r[2]), "info": f"{r[1]} | {r[3]}"}
            for r in self.db.execute("select hash, label, ids, titel from dok")}

    def vektor(self, frage: str, k: int = 60, nur: set[str] | None = None) -> list[tuple[int, float]]:
        """Best passages by vector: a passage scores as its best window."""
        s = self.vec @ self.emb.embed_local([frage])[0]
        best: dict[int, float] = {}
        for z in self.np.argsort(-s)[:4000]:
            sid = int(self.stelle_von[z])
            if sid < 0 or (nur is not None and self.stelle[sid]["hash"] not in nur):
                continue
            if sid not in best:
                best[sid] = float(s[z])
                if len(best) >= k:
                    break
        return list(best.items())

    def volltext(self, frage: str, k: int = 60, nur: set[str] | None = None) -> list[tuple[int, float]]:
        woerter = [w for w in re.findall(r"[a-zäöüß0-9]+", frage.lower()) if w not in _STOPP and len(w) >= 3]
        if not woerter:
            return []
        # Prefix match on a shortened word: „Parkplätze“ also finds „Parkplatz“.
        teile = [f'"{w[:max(4, len(w) - 2)]}"*' if len(w) >= 6 else f'"{w}"' for w in woerter]
        rows = self.db.execute(
            "select rowid, bm25(stelle_fts, 1.0, 2.0, 2.0) from stelle_fts where stelle_fts match ? "
            "order by 2 limit ?", (" OR ".join(teile), k * 6)).fetchall()
        return [(r[0], -r[1]) for r in rows if nur is None or self.stelle[r[0]]["hash"] in nur][:k]

    def suche(self, frage: str, k: int = 40, nur: set[str] | None = None) -> list[int]:
        """Vector and full text, merged by rank."""
        punkte: dict[int, float] = {}
        for liste in (self.vektor(frage, 60, nur), self.volltext(frage, 60, nur)):
            for r, (sid, _s) in enumerate(liste):
                punkte[sid] = punkte.get(sid, 0.0) + 1.0 / (60 + r)
        return [sid for sid, _ in sorted(punkte.items(), key=lambda x: -x[1])][:k]

    def gereiht(self, frage: str, ids: list[int], k: int = 15) -> list[int]:
        """The cross-encoder's order."""
        paare = [(sid, f"{self.dok[self.stelle[sid]['hash']]['label']} › {self.stelle[sid]['kapitel']}: "
                       f"{self.stelle[sid]['text']}") for sid in ids]
        return [sid for sid, _s in self.emb.rerank(frage, paare, max_chars=1100)][:k]

    def gemischt(self, frage: str, ids: list[int], k: int = 15) -> list[int]:
        """Search rank and cross-encoder rank together: alone, the cross-encoder
        drops table passages that the search had found."""
        punkte = {sid: 1.0 / (10 + i) for i, sid in enumerate(ids)}
        for i, sid in enumerate(self.gereiht(frage, ids, len(ids))):
            punkte[sid] = punkte.get(sid, 0.0) + 1.0 / (10 + i)
        return [sid for sid, _ in sorted(punkte.items(), key=lambda x: -x[1])][:k]

    def fachlich(self, frage: str) -> set[str] | None:
        """All documents but the citizens' letters — unless the question is about them."""
        if _FRAGT_EINWENDUNG.search(frage):
            return None
        return {h for h, d in self.dok.items() if not _EINWENDUNG.search(d["label"])}

    def dokumente(self, frage: str, k: int = 5, nur: set[str] | None = None) -> list[str]:
        """Stage one — which documents? Card vectors, passage vectors and full text, by rank."""
        s = self.vec @ self.emb.embed_local([frage])[0]
        karten: list[str] = []
        for _wert, h in sorted(((float(s[z]), h) for z, h in self.karte.items()), reverse=True):
            if h not in karten and (nur is None or h in nur):
                karten.append(h)
        punkte: dict[str, float] = {}
        for liste in (karten[:20],
                      list(dict.fromkeys(self.stelle[sid]["hash"] for sid, _ in self.vektor(frage, 60, nur))),
                      list(dict.fromkeys(self.stelle[sid]["hash"] for sid, _ in self.volltext(frage, 60, nur)))):
            for r, h in enumerate(liste):
                punkte[h] = punkte.get(h, 0.0) + 1.0 / (20 + r)
        return [h for h, _ in sorted(punkte.items(), key=lambda x: -x[1])][:k]

    def texte(self, ids: list[int]) -> list[tuple[str, str]]:
        """Passage texts with their document; two versions of one report count once."""
        out, gesehen = [], set()
        for sid in ids:
            st = self.stelle[sid]
            key = norm(st["text"]).lower()[40:160]
            if key in gesehen:
                continue
            gesehen.add(key)
            out.append((st["text"], self.dok[st["hash"]]["info"]))
        return out


# ---- measuring ---------------------------------------------------------------
def trifft(text: str, fall: dict[str, Any], dok: str = "") -> bool:
    """Does the passage carry the fact — and come from a document that may answer?"""
    if fall.get("dok") and not re.search(fall["dok"], dok, re.I):
        return False
    t = norm(text)
    return any(re.search(rx, t, re.I) for rx in fall["stelle"])


def rang(texte: list[tuple[str, str]], fall: dict[str, Any]) -> int | None:
    for i, (t, dok) in enumerate(texte):
        if trifft(t, fall, dok):
            return i + 1
    return None


def miss(verbose: bool = False) -> dict[str, list[int | None]]:
    """Today's attachment search and the probe's ways of searching, on the gold."""
    import numpy as np

    from council import embeddings as emb
    from council import qa
    from council.store import CouncilStore
    from council.vorlagen import excerpt

    faelle = json.loads(GOLD.read_text(encoding="utf-8"))
    store = CouncilStore(COUNCIL_DB)
    db = _lesend(COUNCIL_DB)
    p = Probe()
    systeme: dict[str, list[int | None]] = {}

    def merk(name: str, r: int | None) -> None:
        systeme.setdefault(name, []).append(r)

    def anlage(did: int) -> tuple[str, str]:
        r = db.execute(
            "select a.raw_text, a.label || ' | ' || coalesce(t.title, '') from council_attachments a "
            "left join council_templates t using(kvonr) where a.document_id=?", (did,)).fetchone()
        return r[0] or "", r[1] or ""

    alle = db.execute(
        "select e.chunk_text, a.label || ' | ' || coalesce(t.title, '') "
        "from council_anlage_embeddings e join council_attachments a using(document_id) "
        "left join council_templates t using(kvonr)").fetchall()
    # Today's index cut down to the probe's documents: same haystack, old chunks.
    ids = [i for d in p.dok.values() for i in d["ids"]]
    roh = db.execute(
        "select e.chunk_text, a.label || ' | ' || coalesce(t.title, ''), e.vector "
        "from council_anlage_embeddings e join council_attachments a using(document_id) "
        "left join council_templates t using(kvonr) "
        f"where e.document_id in ({','.join('?' * len(ids))})", ids).fetchall()
    hv = np.frombuffer(b"".join(bytes(r[2]) for r in roh), dtype="float32").reshape(len(roh), -1)
    tok = emb._get_model().model.tokenizer
    im_index = gelesen = ohne = 0
    for f in faelle:
        q = f["question"]
        da = [c for c, info in alle if trifft(c, f, info)]
        im_index += bool(da)
        gelesen += any(trifft(c[:tok.encode(c).offsets[-2][1]], {"stelle": f["stelle"]}) for c in da)
        # What the prompt gets today: the best chunk of each attachment found.
        h = [(did, cit) for did, _s, cit in emb.search_anlagen(store, q, q, top_k=6)]
        ohne += not h
        merk("heute: richtige Anlage gefunden", rang([anlage(d) for d, _c in h], f))
        merk("heute: Stelle im Prompt", rang([(c, anlage(d)[1]) for d, c in h], f))
        # The research agent's way of reading a found attachment.
        merk("heute: Stichwort-Fenster im ganzen Text der Anlage",
             rang([(qa.fundstelle(excerpt(anlage(d)[0], None), q, "", breite=500), anlage(d)[1]) for d, _c in h], f))
        sc = hv @ emb.embed_local([q])[0]
        merk("heutige Abschnitte, nur Stadion-Anlagen", rang([(roh[z][0], roh[z][1]) for z in np.argsort(-sc)[:30]], f))
        merk("Probe: nur Vektor", rang(p.texte([s for s, _ in p.vektor(q, 30)]), f))
        merk("Probe: nur Volltext", rang(p.texte([s for s, _ in p.volltext(q, 30)]), f))
        flach = p.suche(q, 40)
        merk("Probe: Vektor + Volltext", rang(p.texte(flach), f))
        merk("Probe: Vektor + Volltext, neu gereiht", rang(p.texte(p.gereiht(q, flach, 15)), f))
        doks = p.dokumente(q, 5, p.fachlich(q))
        merk("Probe, Stufe 1: richtiges Dokument", rang([anlage(p.dok[h_]["ids"][0]) for h_ in doks], f))
        stufe2 = p.suche(q, 40, set(doks))
        merk("Probe, zweistufig: neu gereiht", rang(p.texte(p.gereiht(q, stufe2, 15)), f))
        merk("Probe, zweistufig: Suche + Reihung", rang(p.texte(p.gemischt(q, stufe2, 15)), f))
    n = len(faelle)
    print(f"{n} Fragen. Heute: Stelle überhaupt im Index bei {im_index}, im Teil, den das Modell liest, "
          f"bei {gelesen}; Suche ohne jede Anlage bei {ohne}.\n")
    print(f"{'':52s}" + "".join(f"  @{k:<3d}" for k in KS) + "   MRR")
    for name, rs in systeme.items():
        zeile = "".join(f"  {sum(1 for r in rs if r and r <= k):>2d}  " for k in KS)
        print(f"{name:52s}{zeile}  {sum(1 / r for r in rs if r) / n:.2f}")
    if verbose:
        print()
        for i, f in enumerate(faelle):
            print(f"{f['id']:30s}", " ".join(f"{(rs[i] or '-')!s:>3}" for rs in systeme.values()))
    return systeme


def zeig(document_id: int, von: int, bis: int) -> None:
    raw = _lesend(COUNCIL_DB).execute(
        "select raw_text from council_attachments where document_id=?", (document_id,)).fetchone()[0]
    stellen, gliederung = abschnitte(raw)
    print(f"{len(raw)} Zeichen → {len(stellen)} Stellen, {len({s['kapitel'] for s in stellen})} Kapitel, "
          f"{len(gliederung)} Einträge im Verzeichnis")
    for s in stellen[von:bis]:
        print(f"--- S. {s['seite']} | {s['kapitel']} | @{s['start']}\n{s['text'][:420]}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="was", required=True)
    sub.add_parser("bau", help="Probe-Index für die Stadion-Anlagen bauen")
    m = sub.add_parser("miss", help="heute gegen den Probe-Index messen")
    m.add_argument("-v", action="store_true", help="Rang je Frage")
    z = sub.add_parser("zeig", help="Stellen einer Anlage ansehen")
    z.add_argument("document_id", type=int)
    z.add_argument("von", type=int, nargs="?", default=0)
    z.add_argument("bis", type=int, nargs="?", default=6)
    a = ap.parse_args()
    if a.was == "bau":
        bau()
    elif a.was == "miss":
        miss(a.v)
    else:
        zeig(a.document_id, a.von, a.bis)


if __name__ == "__main__":
    main()
