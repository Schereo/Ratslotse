"""Fundstück des Tages (RL-U11, Design 10a): der tägliche Öffnungsgrund.

Kuratiert je Kalendertag EINEN erzählenswerten Beschluss aus dem Archiv:
Jahrestage („Heute vor N Jahren") haben Vorrang, sofern sie mithalten;
sonst der beste noch nicht kürzlich gezeigte Fund. Bewertet wird aus ZWEI
Werten — Erzählbarkeit (``council/interest.py``) UND Tragweite
(``council/impact.py``). Interesse allein wählte Kuriositäten statt
Beschlüssen, über die man redet.
Ein LLM schreibt die Story in Alltagssprache, aus „Lotti erklärt's einfach" und
dem Beschlusstext; ein zweites hält sie gegen den Beschluss. Ohne brauchbare
Story gibt es für den Tag
schlicht keine Karte (das Frontend lässt sie dann ersatzlos weg).
Karten werden Tage im Voraus generiert (``scripts/generate_fundstuecke.py``)
und liegen prüfbar in ``council_daily_finds``.
"""
from __future__ import annotations

import hashlib
import os
import re
from datetime import date

from council import modell_json
from kern import llm, prompts

from .store import CouncilStore

MODEL = os.environ.get("COUNCIL_FUNDSTUECK_MODEL", "deepseek/deepseek-v4-pro")
#: Checks the text against the decision, on purpose another model than the writer.
CHECK_MODEL = os.environ.get("COUNCIL_FUNDSTUECK_CHECK_MODEL", "openai/gpt-6-luna")
#: How often a text may go back with the objections before the day stays empty.
ATTEMPTS = 3
# Decisions tried per day: some cannot be told from their text alone.
CANDIDATES_PER_DAY = 3
MAX_STORY_CHARS = 200
#: Goes up when the texts are to read differently. Cards written ahead with an
#: older one are rewritten (:func:`rewrite_outdated`), otherwise a new prompt
#: would only show after the three weeks of lead. 2 = everyday language, checked
#: (Tim, 02.01.2027: „liest sich sehr holperig“).
STORY_VERSION = 2
#: Ein Jahrestag ist ein Aufhänger, kein Freifahrtschein. Bis 20.08.26 gewann
#: JEDER Jahrestag ab Interesse 45 gegen jeden Archivfund — auch gegen einen
#: mit Bestwerten. Jetzt muss er einen ordentlichen Fundwert mitbringen, und
#: ein deutlich besserer Archivfund sticht ihn (siehe ARCHIV_STICHT_UM).
MIN_FUNDWERT_JAHRESTAG = 60
MIN_FUNDWERT_ARCHIV = 65

#: Um wie viel besser ein Archivfund sein muss, um den Datumshaken zu
#: schlagen. „Heute vor 5 Jahren" ist hübsch, aber kein Selbstzweck.
ARCHIV_STICHT_UM = 12

REUSE_BLOCK_DAYS = 180

#: Wie lange ein THEMA gesperrt bleibt. Kürzer als die ID-Sperre: Derselbe
#: Beschluss darf ein halbes Jahr nicht wieder, dasselbe Thema aber schon
#: nach anderthalb Monaten.
THEMA_BLOCK_DAYS = 45

#: Wörter, die fast jeder Ratsbeschluss trägt — sie taugen nicht, um ein
#: Thema zu erkennen, und würden alles sperren.
_ALLERWELT = {
    "oldenburg", "stadt", "staedtische", "städtische", "staedtischen", "städtischen",
    "beschluss", "beschlusses", "antrag", "antrags", "bericht", "berichts",
    "fraktion", "fraktionen", "vorlage", "satzung", "aenderung", "änderung",
    "aenderungen", "änderungen", "verwaltung", "sitzung", "gruppe", "ausschuss",
    "gemeinsamer", "gemeinsame", "weiteren", "weitere", "sachstand",
}
MAX_BESCHLUSS_CHARS = 4000


def _kernworte(title: str) -> set[str]:
    """Die eigentümlichen Wörter eines Titels — daran hängt das Thema.

    Sechs Zeichen aufwärts, ohne die Allerweltswörter: „Stadionneubau",
    „Maastrichter", „Ausfallbürgschaft" bleiben; „Beschluss", „Stadt",
    „Oldenburg" fliegen raus.
    """
    worte = re.findall(r"[A-Za-zÄÖÜäöüß]{6,}", (title or "").lower())
    return {w for w in worte if w not in _ALLERWELT}


def _thema_frei(title: str, confidential: list[set[str]]) -> bool:
    """Kein eigentümliches Wort mit einem der letzten Funde gemeinsam."""
    meine = _kernworte(title)
    return not any(meine & andere for andere in confidential)


def pick_candidate(store: CouncilStore, day: date,
                   skip: frozenset[int] = frozenset()) -> tuple[dict, int] | None:
    """Wählt den Beschluss für ``day`` → (decision, years_ago); years_ago 0 =
    kein Jahrestag. Deterministisch je Tag (Hash-Seed statt Zufall — Läufe
    sind wiederholbar, Resume-sicher und redaktionell nachvollziehbar).

    Der Jahrestag hat Vorrang, aber keinen Vorrang um jeden Preis: Ist der
    beste Archivfund deutlich stärker, gewinnt er. Vorher schlug jeder
    Jahrestag ab Interesse 45 alles andere — dadurch stand an manchen Tagen
    eine Straßenbenennung, während ein 79-Millionen-Beschluss wartete.
    """
    used = set(store.recent_fundstueck_decision_ids(REUSE_BLOCK_DAYS)) | skip
    confidential = [_kernworte(t) for t in
                store.recent_fundstueck_titles(THEMA_BLOCK_DAYS)]

    # 1) Archiv-Feld zuerst holen: Es ist der Maßstab, an dem sich der
    #    Jahrestag messen lassen muss.
    # Großzügig holen: Erst NACH der Abfrage greifen Themen-Sperre und
    # Fundwert-Schwelle. Bei 25 war das Feld nach zwei Wochen leer, und der
    # Generator ließ Tage ohne Karte (gemessen 20.08.26).
    top = [c for c in store.fundstueck_candidates(exclude_ids=used, limit=120)
           if (c.get("fundwert") or 0) >= MIN_FUNDWERT_ARCHIV
           and _thema_frei(c.get("title") or "", confidential)]

    # 2) Jahrestag: gleicher Kalendertag, früheres Jahr, ordentlicher Wert.
    mmdd = day.strftime("%m-%d")
    for c in store.fundstueck_candidates(mmdd=mmdd, exclude_ids=used, limit=5):
        if (c.get("fundwert") or 0) < MIN_FUNDWERT_JAHRESTAG:
            continue
        if not _thema_frei(c.get("title") or "", confidential):
            continue
        years = day.year - int(str(c["session_date"])[:4])
        if years < 1:
            continue
        bester = top[0]["fundwert"] if top else 0
        if bester - (c.get("fundwert") or 0) > ARCHIV_STICHT_UM:
            break                       # der Archivfund ist deutlich besser
        return c, years

    # 3) Archiv-Fund: unter den Top-Kandidaten deterministisch je Tag streuen,
    #    damit nicht wochenlang derselbe Spitzenreiter wartet, falls ein Lauf
    #    Tage überspringt. Nur die besten fünf — bei zehn landete zu oft der
    #    schwächste im Feld auf der Karte.
    if not top:
        return None
    seed = int(hashlib.sha256(day.isoformat().encode()).hexdigest(), 16)
    return top[seed % min(len(top), 5)], 0


def _ask(model: str, messages: list[dict], *, temperature: float, _feature: str) -> dict:
    resp = llm.chat_complete(
        model=model,
        response_format={"type": "json_object"},
        messages=messages,
        max_tokens=400,
        temperature=temperature,
        _feature=_feature,
        _tarif="flex",
        _geduld=True,
        _ersatz=llm.ersatz_fuer(model),
    )
    return modell_json.objekt(resp.choices[0].message.content)


def unsupported(story: str, source: str) -> list[str]:
    """What the text claims without the decision saying so. Empty = fine.

    The everyday tone tempts the model into reasons and examples of its own
    ("so the bin does not stink in summer", "the controversial plans"), and the
    card is also an Instagram post."""
    data = _ask(CHECK_MODEL, [
        {"role": "system", "content": prompts.get("daily_find_check_system")},
        {"role": "user", "content": f"DATEN:\n{source}\n\nTEXT:\n{story}"},
    ], temperature=0, _feature="daily_find_check")
    errors = data.get("fehler")
    if not isinstance(errors, list):
        raise ValueError("no verdict")
    return [str(e).strip() for e in errors if str(e).strip()]


def write_story(decision: dict) -> str | None:
    """The text of the card, checked against the decision. None = nothing
    usable after :data:`ATTEMPTS` tries (the day stays empty until the next run)."""
    source = prompts.render(
        "daily_find_story_user",
        session_date=str(decision.get("session_date") or ""),
        committee=decision.get("committee") or "",
        outcome=decision.get("outcome") or "unbekannt",
        title=(decision.get("title") or "").strip(),
        interest_reason=decision.get("interest_reason") or "",
        simple_summary=(decision.get("simple_summary") or "").strip() or "(liegt nicht vor)",
        official_text=(decision.get("official_text") or decision.get("summary") or "")[:MAX_BESCHLUSS_CHARS],
    )
    messages = [
        {"role": "system", "content": prompts.get("daily_find_story_system")},
        {"role": "user", "content": source},
    ]
    try:
        for _ in range(ATTEMPTS):
            story = modell_json.text(
                _ask(MODEL, messages, temperature=0.4, _feature="daily_find_story"), "story")
            if not story:
                return None
            errors = ([f"Der Text ist {len(story)} Zeichen lang, erlaubt sind 180."]
                      if len(story) > MAX_STORY_CHARS else unsupported(story, source))
            if not errors:
                return story
            messages += [
                {"role": "assistant", "content": story},
                {"role": "user", "content": "So geht es nicht:\n- " + "\n- ".join(errors)
                 + "\nSchreib den Text neu, nach denselben Regeln und als JSON."},
            ]
    except Exception:  # noqa: BLE001 — nächster Lauf füllt den Tag erneut
        return None
    return None


def kicker_for(years_ago: int) -> str:
    if years_ago == 1:
        return "Heute vor einem Jahr"
    if years_ago > 1:
        return f"Heute vor {years_ago} Jahren"
    return "Aus dem Archiv"


def generate_for_day(store: CouncilStore, day: date) -> bool:
    """Erzeugt (falls möglich) das Fundstück für einen Tag. True = gespeichert."""
    skip: frozenset[int] = frozenset()
    for _ in range(CANDIDATES_PER_DAY):
        picked = pick_candidate(store, day, skip)
        if not picked:
            return False
        decision, years = picked
        # interest_reason für den Story-Prompt nachladen (Kandidaten-Query ist schlank).
        full = store.get_decision(decision["id"]) or decision
        full.setdefault("committee", decision.get("committee"))
        full.setdefault("session_date", decision.get("session_date"))
        story = write_story(full)
        if story:
            store.save_fundstueck(day.isoformat(), decision["id"], kicker_for(years), story, STORY_VERSION)
            return True
        skip |= {decision["id"]}
    return False


def rewrite_outdated(store: CouncilStore, today: date) -> tuple[int, int]:
    """New texts for the cards from today on that an older prompt wrote →
    ``(rewritten, outdated)``. Same decision, same day; without a new text the
    old one stays."""
    outdated = store.outdated_daily_finds(today.isoformat(), STORY_VERSION)
    done = 0
    for card in outdated:
        decision = store.get_decision(card["decision_id"])
        story = write_story(decision) if decision else None
        if story:
            store.save_fundstueck(card["day"], card["decision_id"], card["kicker"], story, STORY_VERSION)
            done += 1
    return done, len(outdated)
