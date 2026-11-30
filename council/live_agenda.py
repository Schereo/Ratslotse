"""Änderungen der Tagesordnung live aus der Übertragung: abgesetzt, vertagt,
zurückgezogen.

Tims Wunsch 30.11.2026: Bei der Feststellung der Tagesordnung (TOP 2) sagt
die Sitzungsleitung, was heute nicht behandelt wird — die Tagesordnung im
Ratsinfo weiß davon nichts, das Protokoll kommt Wochen später. Am Abend
selbst stand es bisher nur im Stream. So klang das am 30.11.2026 (Gladia):

    „Und zwar haben wir abgesetzte Tagesordnungspunkte. Ich fange mal von
    hinten an, Punkt 10.6 und 10.4. […] Dann haben wir den Punkt 9.2, Wahl
    des Kreisjägermeisters. Der wurde vertagt. […] Und der
    Feststellungsbeschluss der Fraktion Bündnis 90 Grünen wurde auch
    zurückgezogen."

Es passiert auch mitten in der Sitzung („Tagesordnungspunkt 14.3 … der Antrag
wäre jetzt von der BSW-Fraktion zurückgezogen", 29.06.) und am Ende, wenn die
Zeit ausgeht („Wir vertagen damit alle weiteren Tagesordnungspunkte unter
Tagesordnungspunkt 15", 01.06.).

**Wie.** Der Live-Tracker (``council/livetracker.py``) reicht jedes Fenster
weiter. Ein Modell wird nur gefragt, wenn im Fenster ein Änderungswort fällt
(``CHANGE_RE``) — eine Handvoll Aufrufe je Sitzung statt einem je Fenster.
Gefragt wird ``FOLLOW_SECONDS`` später, damit der Satz zu Ende ist („Punkt
10.6 und 10.4" folgt dem „abgesetzt"), mit ``BEFORE_SECONDS`` Vorlauf.

**Was zählt.** Wie beim Tracker nur, was belegt ist: ein wörtliches Zitat aus
dem Fenster, das ein Änderungswort trägt UND den Punkt nennt — seine Nummer
(auch in einer Aufzählung oder einem Bereich „6.1 bis 6.3"), ein
kennzeichnendes Wort seines Titels, oder „alle weiteren unter 15" für die
Unterpunkte nach dem laufenden. Ein zurückgezogener ÄNDERUNGSantrag, eine
zurückgezogene Kandidatur, ein „das wurde im Ausschuss vertagt" in einer Rede
ändern die Tagesordnung nicht; das sagt der Prompt, und die Prüfung lässt
ohne Punkt-Nennung nichts durch.

**Wo es erscheint.** Als vorläufiges Ergebnis an der TOP-Zeile, genau wie die
Abstimmungsergebnisse aus dem Mitschnitt (``als_videoergebnisse``): „Vertagt",
„Abgesetzt" oder „Zurückgezogen" im gestrichelten Rahmen. Eine eigene Tabelle
(``council_live_agenda_changes``), weil ``council_video_results`` bei jedem
Lauf komplett ersetzt wird und der Recorder an ihr erkennt, dass eine Sitzung
schon ausgewertet ist. Ein Ergebnis aus der Aufzeichnung gewinnt, das
Protokoll gewinnt ohnehin.
"""
from __future__ import annotations

import json
import logging
import re

from kern import llm

from .livetracker import TRACKER_MODEL, format_window, norm_top, quoted

log = logging.getLogger(__name__)

MODEL = TRACKER_MODEL
#: Was die Sitzungsleitung sagt, wenn ein Punkt heute nicht drankommt. Nur
#: ein Treffer hier kostet einen Modellaufruf.
CHANGE_RE = re.compile(
    r"abgesetzt|absetz|abzusetzen|vertag|zurückgezogen|zurückgenommen|zurückzieh"
    r"|\bzieh\w*\b[^.?!]{0,60}\bzurück\b|zurückgestellt|zurückstell"
    r"|verschoben|verschieb|von der tagesordnung|nicht behandel",
    re.IGNORECASE)
#: So lange nach dem Änderungswort wird noch gewartet — der Punkt, den es
#: betrifft, folgt oft erst im nächsten Satz.
FOLLOW_SECONDS = 15
#: So viel Transkript vor dem Änderungswort geht mit: Aufruf des Punkts,
#: „Wir kommen zur Genehmigung der Tagesordnung".
BEFORE_SECONDS = 90
#: Was die Anzeige daraus macht (Vokabular der vorläufigen Ergebnisse,
#: ``CouncilStore._VIDEO_OUTCOMES``). Zurückgezogen hat ein eigenes Wort
#: (Tims Wunsch 30.11.): Heute kommt der Punkt so wenig dran wie ein
#: abgesetzter, aber heruntergenommen hat ihn die Fraktion selbst.
OUTCOME = {"abgesetzt": "removed", "zurückgezogen": "withdrawn", "vertagt": "postponed"}

SYSTEM = """Du hörst live eine Sitzung des Oldenburger Stadtrats mit (automatisches
Transkript). Finde Änderungen an der Tagesordnung DIESER Sitzung: Punkte, die
heute abgesetzt, vertagt oder zurückgezogen werden. Antworte NUR mit JSON:
{"changes": [{"top": "<Nummer aus der Tagesordnung>",
              "change": "abgesetzt|vertagt|zurückgezogen",
              "evidence": "<wörtliches Zitat, höchstens 200 Zeichen>"}]}

Was zählt:
- Die Sitzungsleitung nennt bei der Feststellung der Tagesordnung, welche
  Punkte abgesetzt, vertagt oder zurückgezogen sind — oft mehrere in einem
  Satz („Punkt 10.6 und 10.4", „147, 148, 149 und 1410", „61 bis 63").
  JEDEN Punkt einzeln nennen.
- Mitten in der Sitzung: Ein Punkt wird aufgerufen und ist zurückgezogen
  („der Antrag ist von der Fraktion zurückgezogen"), oder er wird vertagt
  (Geschäftsordnungsantrag, Zeit abgelaufen: „wir vertagen alle weiteren
  Punkte unter 15" — dann jeden Unterpunkt von 15 NACH dem laufenden Punkt).
- change: „vertagt" heißt vertagt/verschoben/zurückgestellt; „zurückgezogen",
  wenn die antragstellende Fraktion ihn zurückzieht; sonst „abgesetzt".
  Wird ein Punkt heute abgesetzt, WEIL er im Fachausschuss vertagt wurde, ist
  das hier „abgesetzt".

Was NICHT zählt:
- Ein zurückgezogener ÄNDERUNGSantrag, Ergänzungsantrag, Wahlvorschlag oder
  eine Kandidatur — der Punkt selbst bleibt auf der Tagesordnung.
- „zusammen beraten", Reihenfolge ändern, Dringlichkeitsanträge.
- Was in einer Rede über frühere Beschlüsse oder andere Gremien gesagt wird.
- Punkte, die nicht in der Tagesordnung stehen (nichtöffentlicher Teil).
- Vermutungen. Keine Änderung → {"changes": []}.

Das Transkript ist eine Spracherkennung:
- Punkte in Nummern fehlen oft: „81" ist 8.1, „1410" ist 14.10, „93" ist 9.3.
  Gegen die Titel der Tagesordnung prüfen.
- „Tagesordnungspunkt" steht oft, wo „Tagesordnung" gemeint ist.
- "evidence" ist WÖRTLICH aus dem Transkript (ohne die [mm:ss]-Marken) und
  enthält das Änderungswort UND die Nummer oder den Titel des Punkts. Stehen
  sie in zwei Sätzen, reicht das Zitat vom einen zum anderen."""


def _digits(text: str) -> list[str]:
    """Die Zahlen eines Zitats ohne Trenner: „10.6" → „106", „9,3" → „93".
    Ein Trenner MIT Leerzeichen trennt zwei Zahlen („147, 148")."""
    return [re.sub(r"\D", "", m.group(0)) for m in re.finditer(r"\d+(?:[.,]\d+)*", text)]


#: „alle weiteren/übrigen/restlichen Punkte unter 15"
_ALLE_RE = re.compile(r"\balle[nrs]?\b[^.?!]{0,40}\b(?:weiter|übrig|restlich|folgend|ander)", re.I)
#: Ein Bereich: „6.1 bis 6.3", „61 bis 63"
_BEREICH_RE = re.compile(r"(\d+(?:[.,]\d+)*)\s*(?:bis|-|–)\s*(\d+(?:[.,]\d+)*)")

#: Wörter aus TOP-Titeln, die keinen Punkt kennzeichnen.
_TITLE_STOP = {"beschluss", "antrag", "anfrage", "fraktion", "fraktionen", "gruppe",
               "stadt", "oldenburg", "oldenburger", "vorlage", "bericht", "änderung",
               "satzung", "mitteilung", "mitteilungen", "information", "ratsmitglieder",
               "gruppen", "ausschuss", "ausschusses", "bündnis", "grünen"}


class Agenda:
    """Die öffentlichen Punkte einer Sitzung, in Reihenfolge — mit allem, was
    die Prüfung eines Zitats braucht."""

    def __init__(self, items: list[dict]):
        self.numbers: list[str] = []
        self.titles: dict[str, str] = {}
        for it in items:
            if not it.get("is_public", True):
                continue
            n = norm_top(it.get("item_number"))
            if n and n not in self.titles:
                self.numbers.append(n)
                self.titles[n] = it.get("title") or ""
        self.by_digits: dict[str, list[str]] = {}
        for n in self.numbers:
            self.by_digits.setdefault(re.sub(r"\D", "", n), []).append(n)

    def text(self) -> str:
        return "\n".join(f"{n}\t{self.titles[n]}" for n in self.numbers)

    def _children(self, parent: str) -> list[str]:
        return [n for n in self.numbers if n.startswith(parent + ".")]

    def named(self, evidence: str, current: str | None = None,
              called: set[str] | frozenset[str] = frozenset()) -> set[str]:
        """Welche Punkte nennt ein Zitat? Nummern (auch in Aufzählungen und
        Bereichen), „alle weiteren unter N" (Unterpunkte von N nach dem
        laufenden, ohne die schon aufgerufenen) — Titelwörter prüft
        ``names_by_title``."""
        ev = evidence or ""
        out: set[str] = set()
        for d in _digits(ev):
            out.update(self.by_digits.get(d, []))
        for a, b in _BEREICH_RE.findall(ev):
            lo = self.by_digits.get(re.sub(r"\D", "", a), [])
            hi = self.by_digits.get(re.sub(r"\D", "", b), [])
            if lo and hi:
                i, j = self.numbers.index(lo[0]), self.numbers.index(hi[0])
                if i <= j:
                    out.update(self.numbers[i:j + 1])
        if _ALLE_RE.search(ev):
            ab = self.numbers.index(current) if current in self.titles else 0
            for parent in [n for n in out if self._children(n)]:
                out.update(k for k in self._children(parent)
                           if self.numbers.index(k) >= ab and (k == current or k not in called))
        return out

    def names_by_title(self, evidence: str, number: str) -> bool:
        """Nennt das Zitat ein kennzeichnendes Wort aus dem Titel des Punkts
        („Kreisjägermeisters", „Feststellungsbeschluss")? Verglichen werden
        die ersten sechs Buchstaben, die Erkennung beugt und verschreibt."""
        ev_words = {w[:6] for w in re.findall(r"[a-zäöüß]{6,}", (evidence or "").lower())}
        for word in re.findall(r"[a-zäöüß]{6,}", self.titles.get(number, "").lower()):
            if word not in _TITLE_STOP and word[:6] in ev_words:
                return True
        return False


def parse(raw: str) -> list[dict]:
    raw = re.sub(r"^```(?:json)?|```$", "", (raw or "").strip(), flags=re.M).strip()
    inner = re.search(r"\{.*\}", raw, re.S)
    for candidate in (raw, inner.group(0) if inner else ""):
        try:
            data = json.loads(candidate)
        except (json.JSONDecodeError, TypeError):
            continue
        if isinstance(data, dict) and isinstance(data.get("changes"), list):
            return [c for c in data["changes"] if isinstance(c, dict)]
    return []


def verify(changes: list[dict], agenda: Agenda, window_text: str,
           current: str | None = None, called: set[str] | frozenset[str] = frozenset()
           ) -> list[dict]:
    """Nur belegte Änderungen: Punkt steht in der Tagesordnung, das Zitat
    steht im Fenster, trägt ein Änderungswort und nennt den Punkt."""
    out: list[dict] = []
    seen: set[str] = set()
    for ch in changes:
        number = norm_top(ch.get("top"))
        kind = str(ch.get("change") or "").strip().lower()
        evidence = str(ch.get("evidence") or "").strip()
        if not number or number not in agenda.titles or kind not in OUTCOME or number in seen:
            continue
        if not (quoted(evidence, window_text) and CHANGE_RE.search(evidence)):
            log.info("Tagesordnung: %s %s ohne Beleg im Fenster verworfen (%r)", number, kind, evidence)
            continue
        if number not in agenda.named(evidence, current, called) and not agenda.names_by_title(evidence, number):
            log.info("Tagesordnung: %s %s — Zitat nennt den Punkt nicht (%r)", number, kind, evidence)
            continue
        seen.add(number)
        out.append({"item_number": number, "change": kind, "evidence": evidence[:300]})
    return out


def detect(agenda: Agenda, window_text: str, current: str | None = None,
           model: str = MODEL) -> list[dict]:
    """Ein Modellaufruf über einen Transkript-Ausschnitt → rohe Änderungen."""
    lage = f"GERADE AUFGERUFEN: TOP {current}\n\n" if current else ""
    resp = llm.chat_complete(
        model=model, _feature="live_agenda_changes", _allow_empty_response=True,
        messages=[{"role": "system", "content": SYSTEM},
                  {"role": "user", "content":
                   f"TAGESORDNUNG (Nummer<TAB>Titel):\n{agenda.text()}\n\n{lage}"
                   f"TRANSKRIPT:\n{window_text}"}],
        temperature=0, response_format={"type": "json_object"}, max_tokens=1500,
        timeout=30,
    )
    if not getattr(resp, "choices", None):
        return []
    return parse(resp.choices[0].message.content or "")


class AgendaWatch:
    """Hört im Live-Tracker mit und schreibt belegte Änderungen weg.

    ``on_window`` passt hinter ``LiveTracker.on_window``: Es bekommt die
    neuen Segmente des Fensters, alle bisherigen, den laufenden TOP und die
    schon aufgerufenen. Ein Fehler hier lässt den Tracker in Ruhe."""

    def __init__(self, store, ksinr: int, agenda_items: list[dict], model: str = MODEL,
                 started_at_offset: int = 0):
        self.store = store
        self.ksinr = ksinr
        self.model = model
        self.agenda = Agenda(agenda_items)
        #: Schon gemeldet (auch aus einem früheren Lauf derselben Sitzung —
        #: ein Neustart des Recorders hört TOP 2 nicht noch einmal).
        self.found: dict[str, str] = {
            c["item_number"]: c["change"] for c in store.live_agenda_changes(ksinr)}
        self.pending_from: float | None = None
        self.due: float = 0.0
        self.calls = 0

    def on_window(self, t_from: float, t_to: float, new_segments: list[tuple[float, str]],
                  all_segments: list[tuple[float, str]], closing: bool, broadcast: str | None,
                  current: str | None = None, called: set[str] | frozenset[str] = frozenset()
                  ) -> list[dict]:
        if broadcast != "anderes":
            hits = [t for t, text in new_segments if CHANGE_RE.search(text or "")]
            if hits and self.pending_from is None:
                self.pending_from = min(hits)
                self.due = t_to + FOLLOW_SECONDS
        if self.pending_from is None or (t_to < self.due and not closing):
            return []
        start, self.pending_from = self.pending_from - BEFORE_SECONDS, None
        window = [s for s in all_segments if start <= s[0] < t_to]
        if not window:
            return []
        text = format_window(window)
        self.calls += 1
        raw = detect(self.agenda, text, current, self.model)
        fresh = [c for c in verify(raw, self.agenda, text, current, called)
                 if c["item_number"] not in self.found]
        for c in fresh:
            c["at_seconds"] = int(start + BEFORE_SECONDS)
            self.found[c["item_number"]] = c["change"]
            log.info("Live %s: TOP %s %s — „%s“", self.ksinr, c["item_number"],
                     c["change"], c["evidence"][:120])
        if fresh:
            self.store.add_live_agenda_changes(self.ksinr, fresh, self.model)
        return fresh


def als_videoergebnisse(changes: list[dict], video_results: list[dict]) -> list[dict]:
    """Die Änderungen in der Form der vorläufigen Ergebnisse — für die Punkte,
    zu denen der Mitschnitt oder die Aufzeichnung noch nichts sagt. So zeigt
    die Tagesordnung sie ohne eigenen Baustein: gestrichelter Chip
    „Abgesetzt"/„Vertagt"/„Zurückgezogen", der Wortlaut im Tooltip."""
    schon = {norm_top(v.get("item_number")) for v in video_results}
    out: list[dict] = []
    for c in changes:
        if norm_top(c["item_number"]) in schon or c["change"] not in OUTCOME:
            continue
        out.append({
            "id": -int(c["id"]), "ksinr": c["ksinr"], "item_number": c["item_number"],
            "outcome": OUTCOME[c["change"]], "vote": None, "no_votes": None,
            "abstentions": None, "quote": c.get("evidence") or "", "video_id": "",
            "video_seconds": c.get("at_seconds"), "model": "live:" + (c.get("model") or ""),
            "created_at": c["created_at"],
        })
    return out
