"""Quizfragen, die aus den eigenen Daten entstehen statt aus einem Modell.

Zwei Formen, beide mit zwei Antworten und schnell gespielt:

- **verdict** (Angenommen oder abgelehnt?): ein echter Antrag einer Fraktion
  oder Gruppe, man tippt auf den Ausgang. Quelle sind die Beschlüsse mit
  ihrem Ergebnis; der Antragsteller kommt aus dem **Titel**, den das
  Ratsinformationssystem setzt („… (Fraktion WFO-LKR vom 28.12.2018)“),
  nicht aus der Spalte ``factions`` — die füllt ein Modell beim
  Protokoll-Lesen, und dort stand beim Stadion-Rechtsgutachten, einer
  Vorlage der Verwaltung, „CDU, Bündnis 90/Die Grünen“.
- **compare** (Wofür gibt Oldenburg mehr aus?): zwei Haushaltsprodukte aus
  ``council_products`` nebeneinander. Die Produkte sind von Hand ausgesucht
  und benannt — „BgA Rettungsdienst“ oder „Unterh. von öffentlichem Grün“
  versteht niemand, und Paare wie Asylbewerberleistungen gegen Sportförderung
  gehören nicht in ein Spiel.

Beide sind deterministisch: kein Modell, keine Kosten, stabile Schlüssel. Ein
zweiter Lauf legt nichts doppelt an und frischt Texte und Zahlen auf
(``refresh_quiz_payloads``), wenn ein neues Haushaltsjahr kommt.

Die ausgelieferte iOS-App kennt ``format`` nicht und zeigt die Fragen als
Multiple Choice mit zwei Antworten — das trägt, weil beide Formen genau das
sind.
"""
from __future__ import annotations

import hashlib
import json
import os
import re

#: Gebiet der Antrags-Fragen (``_THEMA_LABELS`` in ``store_quiz`` kennt es).
VERDICT_AREA = ("topic", "antraege")
#: Die Vergleichsfragen stehen beim Haushalt, wo man sie sucht.
COMPARE_AREA = ("topic", "haushalt")

VERDICT_OPTIONS = ["Angenommen", "Abgelehnt"]

# --- Angenommen oder abgelehnt? ---------------------------------------------

#: Ab diesem Gesprächswert (``interest``, 0–100) taugt ein Antrag als Frage.
VERDICT_MIN_INTEREST = 40
#: Höchstens so viele angenommene je abgelehntem Antrag. Im Bestand werden
#: vier von fünf Anträgen angenommen (81 zu 20 ab Gesprächswert 40); wer immer
#: „angenommen“ tippt, gewönne sonst fast jede Runde.
VERDICT_ACCEPTED_PER_REJECTED = 1.5

# „(Fraktion WFO-LKR vom 28.12.2018)“, „(Antrag der Fraktion Die Linke. vom …)“,
# „(Gruppe Die Linke./Piratenpartei vom 08.01.2018, Verweisung aus Rat …)“
_PROPOSER_PAREN = re.compile(
    r"\s*\((?:Antrag (?:der |des )?)?"
    r"((?:Fraktion|Fraktionen|Gruppe|Gruppen)\b[^()]*?)"
    r"(?:,?\s+vom\s+(\d{1,2}\.\d{1,2}\.(\d{4}|\d{2}))\b[^()]*)?\)")
# „Antrag der Fraktion BSW: Einführung eines Schulfachs …“
_PROPOSER_PREFIX = re.compile(r"^Antrag (?:der |des )?((?:Fraktion|Fraktionen|Gruppe)\b[^:]*?):\s*")
# Anhängsel des RIS-Titels, die nichts über den Inhalt sagen.
_TAIL = re.compile(r"\s*[-–]\s*(Beschluss(?:antrag)?|Beschlussvorschlag|Antrag)\s*$")
_TAIL_DATED = re.compile(r"\s*[-–]\s*[^-–]{0,40}\d{1,2}\.\d{1,2}\.\d{4}\s*$")
#: Kein Spiel: Berichte zu einem Antrag (der Ausgang ist dort Kenntnisnahme),
#: Resolutionen und Solidaritätsbekundungen (die nimmt der Rat fast immer an).
_SKIP = re.compile(r"Bericht|Resolution|Solidarit|Dringlichkeitsantrag", re.IGNORECASE)


def parse_motion(title: str) -> dict | None:
    """Antragsteller, Antragsjahr und Kern aus einem RIS-Titel — oder ``None``,
    wenn der Titel keinen Antrag einer Fraktion oder Gruppe nennt."""
    if not title or _SKIP.search(title):
        return None
    year = None
    m = _PROPOSER_PAREN.search(title)
    if m:
        proposer = m.group(1).strip().rstrip(",")
        year = int(m.group(3)) if m.group(3) else None
        if year is not None and year < 100:   # „vom 18.10.18"
            year += 2000
        core = (title[:m.start()] + title[m.end():]).strip()
    else:
        m = _PROPOSER_PREFIX.match(title)
        if not m:
            return None
        proposer = m.group(1).strip()
        core = title[m.end():].strip()
    # Ein Nachsatz wie „, Verweisung aus Rat am 22.01.2018“ bleibt sonst am
    # Namen hängen.
    proposer = re.split(r",\s*(?:Verweisung|Änderung|Ergänzung)", proposer)[0].strip()
    proposer = re.sub(r"\s*/\s*", "/", proposer)  # „Bündnis 90/ Die Grünen“
    core = _TAIL.sub("", core)
    core = _TAIL_DATED.sub("", core)
    core = core.strip(" \"„“”'").strip()
    if len(core) < 12 or len(proposer) < 6:
        return None
    return {"proposer": proposer, "year": year, "core": core}


def _plural(proposer: str) -> bool:
    return bool(re.match(r"(Fraktionen|Gruppen)\b", proposer)) or " und " in proposer or "," in proposer


def _body(committee: str) -> str:
    """„der Rat“, „der Kulturausschuss“ — mit dem Artikel, den der Satz braucht."""
    if committee == "Rat":
        return "der Rat"
    if re.search(r"(kommission|konferenz|versammlung)$", committee, re.IGNORECASE):
        return f"die {committee}"
    return f"der {committee}"


def _key(*parts: object) -> str:
    """Stabiler content_hash — aus der Sache, nie aus dem Fragetext, damit ein
    Textfix dieselbe Zeile auffrischt statt eine zweite anzulegen."""
    raw = "|".join(str(p) for p in parts)
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


# --- Worum ging es? (Tims Hinweis 24.09.2026) ------------------------------
#
# „Außerordentliche Verdachtskündigung" sagt niemandem etwas; über den Ausgang
# zu entscheiden hieß dann raten. Deshalb steht unter jeder Antrags-Frage ein
# Satz, WAS beantragt wurde — geschrieben aus Beschlusstext und Wortbeiträgen,
# aber ausdrücklich OHNE Ergebnis. Die vorhandenen Kurzfassungen taugen dafür
# nicht: Sie beginnen mit „Der Rat hat beschlossen …" und verraten die Lösung.

MOTION_MODEL = os.environ.get("COUNCIL_QUIZ_MOTION_MODEL", "openai/gpt-4o-mini")
#: Verrät ein Satz den Ausgang oder die Reaktion darauf, ist er unbrauchbar.
_GIVES_AWAY = re.compile(
    r"abgelehnt|angenommen|beschlossen|vertagt|zugestimmt|einstimmig|mehrheit|"
    r"stimmte|entschied|entschieden|ablehnung|zustimmung|scheiterte|durchgesetzt",
    re.IGNORECASE)
#: Beschlusstexte, die nur das Ergebnis tragen („Der Antrag wird abgelehnt.").
_ONLY_OUTCOME = re.compile(r"^\s*(der|dem) antrag\b.{0,60}$", re.IGNORECASE | re.S)

_MOTION_SYSTEM = """Du beschreibst einen Antrag im Oldenburger Stadtrat für ein Quiz. Wer spielt, soll danach raten, wie entschieden wurde — verrate das NICHT.

Schreibe EINEN Satz (höchstens 30 Wörter), was der Antrag verlangt oder erreichen will: sachlich, konkret, ohne Wertung. Beginne mit „Der Antrag“ oder „Die Antragsteller“. Nenne kein Ergebnis, keine Abstimmung und nicht, wie Verwaltung oder andere Fraktionen reagiert haben. Lassen die Unterlagen nicht erkennen, was beantragt wurde, antworte nur mit: NICHTS"""


def motion_context(store, decision_id: int, proposer: str) -> str:
    """Beschlusstext (wenn er mehr als das Ergebnis sagt) und die Wortbeiträge,
    die der Antragsteller zuerst — wer einbringt, erklärt am ehesten, worum es
    geht."""
    raw = store.quiz_motion_context(decision_id)
    parts = []
    text = (raw["official_text"] or "").strip()
    if len(text) > 80 and not _ONLY_OUTCOME.match(text):
        parts.append(f"Beschlusstext: {text[:1200]}")
    own = [sp for sp in raw["speeches"] if sp.get("party") and sp["party"].lower() in proposer.lower()]
    rest = [sp for sp in raw["speeches"] if sp not in own]
    for sp in (own + rest)[:8]:
        who = sp.get("speaker") or "Jemand"
        party = f" ({sp['party']})" if sp.get("party") else ""
        parts.append(f"{who}{party}: {(sp.get('text') or '').strip()[:500]}")
    return "\n".join(parts)[:3500]


def describe_motion(title: str, proposer: str, context: str) -> str | None:
    """Ein Satz, was beantragt wurde — oder ``None``, wenn die Unterlagen es
    nicht hergeben oder der Satz das Ergebnis verrät."""
    if len(context) < 60:
        return None
    from kern import llm
    try:
        resp = llm.chat_complete(
            model=MOTION_MODEL, _feature="quiz_motion_context", temperature=0, max_tokens=120,
            timeout=120,
            messages=[
                {"role": "system", "content": _MOTION_SYSTEM},
                {"role": "user", "content": f"Antrag: {title} ({proposer})\n\nUnterlagen:\n{context}"},
            ],
            _tarif="flex", _geduld=True, _ersatz=llm.ersatz_fuer(MOTION_MODEL),
        )
        text = (resp.choices[0].message.content or "").strip().strip('"„“')
    except Exception:  # noqa: BLE001 — ohne Beschreibung keine Frage, kein Abbruch
        return None
    text = " ".join(text.split())
    if (len(text) < 20 or text.upper().startswith("NICHTS") or len(text) > 260
            or _GIVES_AWAY.search(text)):
        return None
    return text


def verdict_questions(store, *, describe: bool = True) -> list[dict]:
    """Die Antrags-Fragen: je Vorlage die abschließende Entscheidung (die des
    Rates, wenn es eine gibt, sonst die jüngste), ausgewogen zwischen
    angenommen und abgelehnt — und nur Anträge, zu denen es eine Beschreibung
    gibt (``hint``). Ohne ``describe`` werden nur schon gespeicherte
    Beschreibungen benutzt, kein Modell."""
    rows = store.quiz_motion_rows(VERDICT_MIN_INTEREST)
    finals: dict[object, tuple] = {}
    for r in rows:
        motion = parse_motion(r["title"])
        if not motion:
            continue
        key = r["template_number"] or f"id{r['id']}"
        rank = (r["committee"] == "Rat", r["session_date"] or "")
        if key not in finals or rank > finals[key][0]:
            finals[key] = (rank, r, motion)

    picked = sorted(finals.values(), key=lambda x: -(x[1]["interest"] or 0))
    cached = store.quiz_hints_by_hash(
        [_key("verdict", x[1]["template_number"] or x[1]["id"]) for x in picked])

    def hint_for(r, motion) -> str | None:
        h = cached.get(_key("verdict", r["template_number"] or r["id"]))
        if h or not describe:
            return h
        return describe_motion(motion["core"], motion["proposer"],
                               motion_context(store, r["id"], motion["proposer"]))

    # Derselbe Antrag steht manchmal unter zwei Titeln im RIS („Wilhem" und
    # „Wilhelm", „Glück und Lebensfreude" und „… Wohlbefinden") — eine Frage.
    from council.quiz import is_near_duplicate
    seen: list[str] = []

    def fresh(motion) -> bool:
        if is_near_duplicate(motion["core"], seen, threshold=0.5):
            return False
        seen.append(motion["core"])
        return True

    rejected: list[tuple] = []
    for _, r, motion in picked:
        if r["outcome"] == "rejected" and fresh(motion) and (h := hint_for(r, motion)):
            rejected.append((r, motion, h))
    want = max(1, round(len(rejected) * VERDICT_ACCEPTED_PER_REJECTED))
    accepted: list[tuple] = []
    for _, r, motion in picked:
        if len(accepted) >= want:
            break
        if r["outcome"] == "accepted" and fresh(motion) and (h := hint_for(r, motion)):
            accepted.append((r, motion, h))

    out = []
    for r, motion, hint in rejected + accepted:
        year = motion["year"] or int((r["session_date"] or "0000")[:4])
        verb = "beantragten" if _plural(motion["proposer"]) else "beantragte"
        body = _body(r["committee"])
        rejected_ = r["outcome"] == "rejected"
        how = "einstimmig" if r["vote"] == "unanimous" else "mehrheitlich"
        date = _german_date(r["session_date"])
        explanation = (f"{body[0].upper()}{body[1:]} hat den Antrag {date} {how} "
                       f"{'abgelehnt' if rejected_ else 'angenommen'}.")
        out.append({
            "area_type": VERDICT_AREA[0], "area_key": VERDICT_AREA[1],
            "category": "council_politics", "difficulty": "easy",
            "qtype": "mc", "format": "verdict",
            "question": (f"Die {motion['proposer']} {verb} {year}: „{motion['core']}“. "
                         f"Wie hat {body} entschieden?"),
            "options": list(VERDICT_OPTIONS), "correct_index": 1 if rejected_ else 0,
            "hint": hint,
            "explanation": explanation,
            # Die Kurzfassung nur beim angenommenen Antrag: Bei einem
            # abgelehnten beschreibt sie womöglich den Vorschlag, als gälte er
            # (council/CLAUDE.md, „Ein Text über einen Beschluss kennt dessen
            # Ergebnis").
            "detail": None if rejected_ else ((r["simple_summary"] or "").strip()[:600] or None),
            "source_type": "ratsinfo", "source_ref": f"/council/decision?id={r['id']}",
            "content_hash": _key("verdict", r["template_number"] or r["id"]),
        })
    return out


def _german_date(iso: str | None) -> str:
    if not iso or len(iso) < 10:
        return ""
    y, m, d = iso[:10].split("-")
    return f"am {int(d)}.{int(m)}.{y}"


# --- Wofür gibt Oldenburg mehr aus? -----------------------------------------

#: Haushaltsprodukt → wie man es im Gespräch nennt. Bewusst eine Auswahl: nur
#: Leistungen, unter denen sich jede*r etwas vorstellen kann, und keine Paare,
#: die Hilfen für Menschen in Not gegen Freizeitangebote ausspielen.
PRODUCTS: dict[str, tuple[str, str]] = {
    # Produkt: (Antwort auf der Karte, „bei …“ für den Nachsatz)
    "P10.360001": ("Kitas und Kindertagespflege", "bei den Kitas"),
    "P10.210000": ("Betrieb der Schulen", "beim Schulbetrieb"),
    "P10.540002": ("Straßen, Wege und Plätze", "bei Straßen, Wegen und Plätzen"),
    "P10.126001": ("Feuerwehr", "bei der Feuerwehr"),
    "P10.127000": ("Rettungsdienst", "beim Rettungsdienst"),
    "P10.420000": ("Sportförderung", "bei der Sportförderung"),
    "P10.281002": ("Kulturförderung", "bei der Kulturförderung"),
    "P10.551200": ("Pflege von Parks und Grünflächen", "bei der Grünpflege"),
    "P10.122004": ("Melde- und Passwesen", "beim Melde- und Passwesen"),
    "P10.111011": ("Ratsarbeit", "bei der Ratsarbeit"),
    "P10.561100": ("Klimaschutz", "beim Klimaschutz"),
    "P10.272001": ("Stadtbibliothek", "bei der Stadtbibliothek"),
    "P10.263001": ("Musikschule", "bei der Musikschule"),
    "P10.541100": ("Verkehrsplanung", "bei der Verkehrsplanung"),
    "P10.553000": ("Friedhöfe", "bei den Friedhöfen"),
    "P10.573000": ("Wochenmärkte und Volksfeste", "bei Märkten und Volksfesten"),
    "P10.523000": ("Denkmalschutz", "beim Denkmalschutz"),
    "P10.571001": ("Wirtschaftsförderung", "bei der Wirtschaftsförderung"),
    "P10.522000": ("Förderung von Sozialwohnungen", "bei der Wohnraumförderung"),
}

#: Ein Paar taugt, wenn der größere Posten mindestens so viel mal größer ist —
#: darunter ist es Münzwurf — und höchstens so viel, sonst ist es geschenkt.
COMPARE_RATIO = (1.4, 8.0)
#: So viele Paare höchstens, und jedes Produkt in höchstens so vielen.
COMPARE_MAX = 24
COMPARE_PER_PRODUCT = 4


def _euro(v: float) -> str:
    if v >= 1_000_000:
        return f"{v / 1_000_000:.1f}".replace(".", ",") + " Mio. €"
    return f"{round(v / 1000) * 1000:,.0f}".replace(",", ".") + " €"


def _times(r: float) -> str:
    if r < 1.9:
        return f"rund {r:.1f}-mal so viel".replace(".", ",")
    return f"rund {round(r)}-mal so viel"


def compare_questions(store) -> list[dict]:
    """Paare von Haushaltsprodukten aus dem jüngsten Planjahr. Der Schlüssel
    kennt das Jahr nicht: Kommt ein neues, frischt der nächste Lauf dieselbe
    Frage mit den neuen Zahlen auf."""
    year, rows = store.quiz_product_rows(list(PRODUCTS))
    if year is None:
        return []
    by_no = {r["product_no"]: r for r in rows}
    nos = sorted(by_no)

    pairs = []
    for i, a in enumerate(nos):
        for b in nos[i + 1:]:
            hi, lo = sorted((by_no[a]["expenses"], by_no[b]["expenses"]), reverse=True)
            if COMPARE_RATIO[0] <= hi / lo <= COMPARE_RATIO[1]:
                pairs.append((a, b))
    # Deterministisch gemischt, damit nicht immer die ersten Produkte dran sind.
    pairs.sort(key=lambda p: _key("compare-order", *p))

    used: dict[str, int] = {}
    out = []
    for a, b in pairs:
        if len(out) >= COMPARE_MAX:
            break
        if used.get(a, 0) >= COMPARE_PER_PRODUCT or used.get(b, 0) >= COMPARE_PER_PRODUCT:
            continue
        used[a] = used.get(a, 0) + 1
        used[b] = used.get(b, 0) + 1
        # Die Reihenfolge der Antworten hängt am Paar, nicht an der Größe —
        # sonst stünde die richtige immer links.
        first, second = (a, b) if int(_key("side", a, b), 16) % 2 else (b, a)
        ra, rb = by_no[first], by_no[second]
        big, small = (ra, rb) if ra["expenses"] >= rb["expenses"] else (rb, ra)
        name = {no: PRODUCTS[no][0] for no in (first, second)}
        explanation = (f"{name[big['product_no']]}: {_euro(big['expenses'])}, "
                       f"{name[small['product_no']]}: {_euro(small['expenses'])} — "
                       f"{_times(big['expenses'] / small['expenses'])}.")
        # Ein Posten, der sich über Gebühren und Erstattungen zu großen Teilen
        # selbst trägt, verdient den Nachsatz — sonst wirkt der Rettungsdienst
        # wie ein Loch im Haushalt.
        for r in (big, small):
            rev = r["revenues"] or 0
            if rev >= 0.5 * r["expenses"]:
                explanation += (f" {_cap(PRODUCTS[r['product_no']][1])} kommen davon "
                                f"{_euro(rev)} über Gebühren und Erstattungen wieder herein.")
        chart = {"type": "bars", "title": f"Geplante Ausgaben {year}", "unit": "Mio. Euro",
                 "items": [{"label": name[r["product_no"]],
                            "value": round(r["expenses"] / 1_000_000, 1),
                            **({"highlight": True} if r is big else {})}
                           for r in (big, small)]}
        out.append({
            "area_type": COMPARE_AREA[0], "area_key": COMPARE_AREA[1],
            "category": "estimation", "difficulty": "easy",
            "qtype": "mc", "format": "compare",
            "question": f"Wofür plant Oldenburg {year} mehr Geld ein?",
            "options": [name[first], name[second]],
            "correct_index": 0 if big is ra else 1,
            "explanation": explanation,
            "chart": json.dumps(chart, ensure_ascii=False),
            "source_type": "city", "source_ref": ra["source_url"],
            "content_hash": _key("compare", a, b),
        })
    return out


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:]


# --- Reihenfolge: vier Posten nach Größe (Plan Q8) --------------------------

#: Benachbarte Posten liegen mindestens so weit auseinander — darunter wäre
#: die Reihenfolge Münzwurf.
ORDER_MIN_STEP = 1.3
ORDER_MAX = 12
ORDER_PER_PRODUCT = 3


def order_questions(store) -> list[dict]:
    """Vier Haushaltsprodukte, zu sortieren vom größten zum kleinsten Posten.
    ``qtype = 'order'``; die Lösung steht im Diagramm (Balken absteigend), das
    die Auflösung ohnehin zeigt. Die App bekommt diese Fragen nicht
    (``WEB_ONLY_QTYPES``)."""
    import itertools
    year, rows = store.quiz_product_rows(list(PRODUCTS))
    if year is None:
        return []
    by_no = {r["product_no"]: r for r in rows}
    fours = []
    for combo in itertools.combinations(sorted(by_no), 4):
        vals = sorted((by_no[n]["expenses"] for n in combo), reverse=True)
        if all(a / b >= ORDER_MIN_STEP for a, b in zip(vals, vals[1:])):
            fours.append(combo)
    fours.sort(key=lambda c: _key("order-pick", *c))
    used: dict[str, int] = {}
    out = []
    for combo in fours:
        if len(out) >= ORDER_MAX:
            break
        if any(used.get(n, 0) >= ORDER_PER_PRODUCT for n in combo):
            continue
        for n in combo:
            used[n] = used.get(n, 0) + 1
        ranked = sorted(combo, key=lambda n: -by_no[n]["expenses"])
        shown = sorted(combo, key=lambda n: _key("order-side", n, *combo))
        chart = {"type": "bars", "title": f"Geplante Ausgaben {year}", "unit": "Mio. Euro",
                 "items": [{"label": PRODUCTS[n][0], "value": round(by_no[n]["expenses"] / 1_000_000, 1)}
                           for n in ranked]}
        top, low = by_no[ranked[0]], by_no[ranked[-1]]
        out.append({
            "area_type": COMPARE_AREA[0], "area_key": COMPARE_AREA[1],
            "category": "estimation", "difficulty": "medium",
            "qtype": "order", "format": "order",
            "question": f"Sortiere nach den geplanten Ausgaben {year} — der größte Posten zuerst.",
            "options": [PRODUCTS[n][0] for n in shown], "correct_index": 0,
            "explanation": (f"Vorn: {PRODUCTS[top['product_no']][0]} mit {_euro(top['expenses'])}, "
                            f"hinten: {PRODUCTS[low['product_no']][0]} mit {_euro(low['expenses'])}."),
            "chart": json.dumps(chart, ensure_ascii=False),
            "source_type": "city", "source_ref": top["source_url"],
            "content_hash": _key("order", *sorted(combo)),
        })
    return out


def correct_order(options: list[str], chart: dict) -> list[int]:
    """Die Lösung einer Reihenfolge-Frage als Indizes in ``options``, größter
    Posten zuerst — aus dem Diagramm, das die Beträge absteigend trägt."""
    return [options.index(it["label"]) for it in chart["items"]]


def order_distance(guess: list[int], right: list[int]) -> int:
    """Kendall-Abstand: wie viele Paare falsch herum liegen (0 = alles richtig)."""
    pos = {v: i for i, v in enumerate(guess)}
    return sum(1 for i in range(len(right)) for j in range(i + 1, len(right))
               if pos[right[i]] > pos[right[j]])


def build_all(store, *, describe: bool = True) -> list[dict]:
    return verdict_questions(store, describe=describe) + compare_questions(store) + order_questions(store)
