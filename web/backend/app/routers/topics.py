"""Topic management and committee subscriptions for the web account.

Ownership is keyed on the web account (owner_id = web_users.id); a linked
Telegram chat is only a delivery target, so these endpoints work for web-only
users too. Topics match against council decisions (semantic); the former NWZ
article matching was removed with the NWZ scraper.

**Eine Definition von „Beschlüsse zu diesem Thema"** — sie steht in
``council.topic_intel`` (Cross-Encoder ≥ ``SCHWELLE``, höchstens ``DECKEL``
Treffer, „gedeckelt" wird als „40+" ausgewiesen). Alles, was hier eine Zahl
ausliefert, bezieht sich darauf:

* ``GET /topics`` → ``decision_count`` (+ ``decision_count_capped``): die
  gespeicherten Treffer des letzten Matching-Laufs — die Zahl auf der Karte.
* ``GET /council/decisions?topic=…`` → dieselbe Menge als Liste. Sie darf nicht
  heimlich kleiner sein als die Karte; die Liste holt sich das Thema über
  ``get_topic_decision_matches``.
* ``POST /topics/describe`` → ``matches`` (+ ``matches_capped``): dieselbe
  Rechnung, aber live auf den Text im Bearbeiten-Blatt statt auf den
  gespeicherten Stand. Die beiden Zahlen dürfen auseinandergehen (der Text ist
  noch ungespeichert) — deshalb beschriftet das Blatt seine Zahl als Vorschau
  und nicht als Bestand.
* ``POST /topics`` und ``PUT /topics/{id}`` → dieselbe Rechnung, sofort und
  gespeichert (``_erstabgleich``). Bis zum 28.08.2026 schrieb nur der
  Wochenlauf Treffer, ein neues Thema stand also bis zu sieben Tage auf 0 —
  und die Karte machte daraus „Noch keine Treffer, wir melden uns, sobald der
  Rat dazu entscheidet". Bei „Schulbegleitung" (34 Beschlüsse seit 2018) war
  das keine fehlende Zahl, sondern eine falsche Aussage über den Rat.
  **Ausnahme seit 05.12.2026:** Ein neues Viertel-Thema (Name eines
  Ortsbereichs) rechnet erst nach der Antwort (``_erstabgleich_danach``) — die
  Stellen, die ein Viertel merken, zeigen keine Zahl und sollen nicht auf den
  Cross-Encoder warten.

Bis zum 16.08.2026 waren es drei verschiedene Rechnungen mit drei
verschiedenen Ergebnissen (Tim, Build 12: „40+" / „12 Beschlüsse" / 25 Treffer
zu ein und demselben Thema).
"""
from __future__ import annotations

import re
import logging
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, cast

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, status

from kern.store import Store, TopicRow
from council import topic_page
from council.city_topics import bild_key
from council.committee_rules import RENAMED
from council.store import CouncilStore

from ..antworten import (CityTopicMatch, MarkedHits, Ok, OverviewSeen, SubscriptionRemoved,
                         SubscriptionSet, Subscriptions, TopicDecisions, TopicDescription, TopicHit, TopicHitList,
                         TopicQuestion, TopicSuggestions, UnreadTopicHits)
from .. import response_cache
from ..clients import client_kind
from ..config import get_settings
from ..deps import get_council_store, get_store, require_active
from ..ratelimit import topic_describe_limiter, topic_match_limiter
from ..schemas import (SubscriptionIn, TopicCreateIn, TopicDescribeIn, TopicHitOut, TopicIn,
                       TopicMatterOut, TopicOut, TopicSeenIn, TopicUpcomingOut)

logger = logging.getLogger("ratslotse.web.topics")

router = APIRouter(prefix="/api/topics", tags=["topics"])


def _vor_sechs_monaten(heute: date | None = None) -> date:
    """Der Stichtag hinter „n in 6 Monaten" — gerechnet wird er in
    ``council.topic_intel``, weil seit dem 30.08.2026 auch der Wochenlauf
    daran misst, ob ein neuer Treffer eine Mail wert ist. Zwei Kopien wären
    zwei Grenzen, sobald eine davon jemand anfasst.

    Absichtlich erst im Aufruf importiert, wie jede andere Berührung mit
    ``topic_intel`` in dieser Datei: Das Modul zieht ``kern.llm`` und damit das
    openai-SDK nach, und das steht in ``requirements.txt``, nicht in
    ``web/backend/requirements.txt`` — ein Import auf Modulebene machte den
    API-Start davon abhängig.
    """
    from council.topic_intel import vor_sechs_monaten

    return vor_sechs_monaten(heute)


def _is_news(decision: dict) -> bool:
    """Whether an unseen hit may be called new: its session is no older than
    the window the mails use (``topic_intel.meldestichtage``).

    ``matched_at`` alone does not say so. Re-reading old minutes gives their
    decisions new ids, and the weekly matching then stamps them with today:
    „98 neue Treffer" on 27.12.2026 were decisions from 2024 to June 2026."""
    from council.topic_intel import meldestichtage

    return (decision.get("session_date") or "")[:10] >= meldestichtage()[0]


def _new_ids(store: Store, owner_id: int, by_id: dict[int, dict]) -> dict[int, set[int]]:
    """{topic_id: the unseen hits that are news}, for the badge and the dots
    on the topic cards. ``by_id`` holds the decisions of all the hits."""
    return {topic_id: {i for i in ids if i in by_id and _is_news(by_id[i])}
            for topic_id, ids in store.unseen_hit_ids(owner_id).items()}


def _vor_zwoelf_monaten(heute: date | None = None) -> date:
    """Der Stichtag hinter „n in 12 Monaten" — das Fenster des Einrichtungs-
    Assistenten.

    Die Vorschlags-Chips dort zählen seit jeher zwölf Monate
    (``council.city_topics.WINDOW_DAYS``, dieselben 365 Tage). Daneben stand
    für dasselbe Thema die Gesamtzahl seit 2018: derselbe Klick las sich als
    „7" unten und „23" oben (Tim, 03.09.2026). Das Thema liefert seine Treffer
    deshalb zusätzlich im selben Fenster — dieselbe Definition von „Beschluss
    zu diesem Thema" wie überall (s. Modul-Kopf), nur datumsbeschnitten.
    """
    from council.city_topics import WINDOW_DAYS

    return (heute or date.today()) - timedelta(days=WINDOW_DAYS)


def _own_topic(store: Store, owner_id: int, topic_id: int):
    topic = store.get_topic_for_owner(owner_id, topic_id)
    if topic is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Thema nicht gefunden.")
    return topic


def _erstabgleich(store: Store, council: CouncilStore, topic, owner_id: int) -> tuple[int, bool, bool]:
    """Ein frisch angelegtes oder neu beschriebenes Thema sofort abgleichen —
    ``(count, gedeckelt, abgeglichen)``.

    Gerechnet wird mit ``topic_intel.treffer``, derselben Funktion wie im
    Wochenlauf: eine Definition, eine Zahl (s. Modul-Kopf). Gespeichert wird
    sie auch, denn eine Zahl ohne die zugehörigen Zeilen wäre die vierte
    Wahrheit — „alle ansehen" führte dann in eine leere Liste.

    Zwei Feinheiten sind nicht Geschmack, sondern Bedingung:

    ``als_neu=False`` — der Bestand ist keine Neuigkeit. Mit dem Zeitstempel
    von jetzt zöge ihn der Wochenüberblick (``council.abendmeldungen``, N6) in
    „Diese Woche: n Beschlüsse zu deinen Themen" und meldete sonntags
    Beschlüsse von 2019 als Nachricht der Woche. Genau das ist am 17.08.2026
    schon einmal passiert (s. ``Store.save_topic_decision_matches``).

    ``mark_topic_hits_seen`` — der ungelesen-Zähler hängt an ``topic_hits_seen``,
    nicht am Zeitstempel. Ohne den Aufruf trüge das neue Thema sofort ein
    „40 neu"-Abzeichen für Beschlüsse, die die Nutzer:in nie als neu erlebt
    hat: Sie sieht die Zahl ja gerade entstehen.

    Eine Meldung löst das nicht aus, und zwar aus demselben Grund wie im Cron:
    Der Erst-Abgleich eines Themas hat keinen Vorgänger, gegen den er sich als
    „neu" abheben könnte (``match_topics_decisions`` prüft dafür die Zeile, die
    dieser Abgleich hinterlässt: ``topic_match_caps``).

    ``abgeglichen=False`` heißt „ließ sich hier gerade nicht rechnen" — dann
    bleibt es beim Wochenlauf, und die Karte sagt „wird noch gezählt" statt
    eine 0 zu behaupten.

    **Ein unverändertes Stadtthema** bekommt die Liste, die schon an seiner
    Kachel stand (``city_topics.treffer``) — ohne Modell, ohne Deckel. Vorher
    wartete jeder Klick im Assistenten auf den Cross-Encoder, und das Thema
    trug danach eine andere Zahl als die Kachel (Tims Befund 08.11.2026). Ein
    Deckel bei 40 machte aus „55 Beschlüsse" an der Kachel „40+" am Thema.
    """
    from council import city_topics

    stadtthema = city_topics.zu_thema(topic.name, topic.description)
    if stadtthema is not None:
        hits = [(did, score) for did, score, _ in city_topics.treffer(council, stadtthema)]
        store.save_topic_decision_matches(topic.id, owner_id, hits, gedeckelt=False,
                                          kandidaten=len(hits), als_neu=False)
        store.mark_topic_hits_seen(owner_id, topic.id)
        return len(hits), False, True

    from council import topic_intel

    name = (topic.name or "").strip()
    text = f"{name}. {(topic.description or '').strip()}".strip()
    try:
        # Dieselbe Vorprüfung wie in ``zaehle_treffer``: Ohne Embedding-Bestand
        # hätte auch der Wochenlauf nie etwas gespeichert, und der Aufruf würde
        # in Tests und frischen Umgebungen nur das ~1 GB große Reranker-Modell
        # nachladen — für ein Ergebnis, das feststeht.
        if not council.embeddings_version()[0]:
            return 0, False, False
        hits, gedeckelt, kandidaten = topic_intel.treffer(council, name, text)
    except Exception:  # noqa: BLE001
        # Kein Cross-Encoder, kein Embedding-Bestand, Modell-Download klemmt:
        # Daran darf das Anlegen nie scheitern. Fehlt hier etwas, ist es die
        # Zahl — nicht das Thema.
        logger.warning("Erstabgleich für Thema %s fehlgeschlagen", topic.id, exc_info=True)
        return 0, False, False
    store.save_topic_decision_matches(topic.id, owner_id, hits, gedeckelt=gedeckelt,
                                      kandidaten=kandidaten, als_neu=False)
    store.mark_topic_hits_seen(owner_id, topic.id)
    return len(hits), gedeckelt, True


def _ist_ortsbereich(council: CouncilStore, name: str) -> bool:
    """Heißt das Thema wie ein Ortsbereich? Dieselbe Regel wie in
    ``list_topics`` (``place_id``): Name ohne Groß-/Kleinschreibung, nur
    Ortsbereiche (``is_primary``), keine Aliase."""
    wanted = (name or "").strip().lower()
    return bool(wanted) and any(p.is_primary and p.name.lower() == wanted for p in council.all_places())


def _erstabgleich_danach(owner_id: int, topic_id: int) -> None:
    """``_erstabgleich`` nach der Antwort, für ein Viertel-Thema.

    Gemessen auf dev am 05.12.2026: Der Cross-Encoder braucht für einen
    Ortsbereich warm 4–7 s (rund 100 Paare), nach einem Neustart über 10 s.
    So lange drehte sich „Zu meinen Vierteln“ auf der Tafel — für eine Zahl,
    die dort niemand sieht: Die Tafel zeigt Vorhaben, keine Trefferzahl.

    Eigene Verbindungen statt der aus dem Request: FastAPI schließt die
    ``Depends``-Stores, BEVOR die Hintergrundaufgabe läuft. Ist das Thema bis
    dahin wieder entfernt, bleibt es dabei — sonst lägen Treffer zu einem
    Thema in der Tabelle, das es nicht gibt. Scheitert der Lauf, steht das
    Thema auf „wird noch gezählt“, bis der Wochenlauf rechnet; dieselbe Lage
    wie bei einem Abgleich, der im Request ausfällt.
    """
    settings = get_settings()
    store = Store(settings.ratslotse_db, einmal=True)
    council = CouncilStore(settings.council_db, einmal=True)
    try:
        topic = store.get_topic_for_owner(owner_id, topic_id)
        if topic is not None:
            _erstabgleich(store, council, topic, owner_id)
    except Exception:  # noqa: BLE001 — nach der Antwort meldet sich niemand mehr
        logger.warning("Nachgelagerter Abgleich für Thema %s fehlgeschlagen", topic_id, exc_info=True)
    finally:
        council.close()
        store.close()


def plain_description(name: str) -> str:
    """The sentence a topic starts with until the described one is there."""
    return f"Beschlüsse und Vorhaben der Stadt Oldenburg zu „{name}“."


def describe_and_match(user_id: int, topic_id: int, name: str) -> None:
    """Background task: the sentence the topic is matched by, written from the
    decisions — what the form does while somebody waits. If the model is away,
    the plain sentence stays, and the weekly run matches with that."""
    from council import topic_intel

    settings = get_settings()
    try:
        council = CouncilStore(settings.council_db, einmal=True)
        try:
            found = topic_intel.analyse(council, name)
        finally:
            council.close()
        if found.get("description"):
            store = Store(settings.ratslotse_db, einmal=True)
            try:
                topic = store.get_topic_for_owner(user_id, topic_id)
                # Edited or renamed in the meantime: the account's own words stay.
                if topic is not None and topic.name == name and topic.description == plain_description(name):
                    store.update_topic(topic_id, name, found["description"])
            finally:
                store.close()
    except Exception:  # noqa: BLE001 — the answer is long gone
        logger.warning("no description for topic %s", topic_id, exc_info=True)
    _erstabgleich_danach(user_id, topic_id)


#: Hits the topic card looks through for its rows. Older stations of a matter
#: further down stay off the row; the full list has them.
_CARD_HITS = 20
#: Rows on the topic card.
_CARD_ROWS = 5


def _recent_matters(council: CouncilStore, hits_by_topic: dict[int, list[dict]],
                    unseen: dict[int, set[int]]) -> dict[int, list[TopicMatterOut]]:
    """The latest hits of every topic, one row per matter. One query for all
    topics together, not one per card."""
    recent = {tid: hits[:_CARD_HITS] for tid, hits in hits_by_topic.items()}
    matter_of = council.matter_by_decision(sorted({d["id"] for hits in recent.values() for d in hits}))
    out: dict[int, list[TopicMatterOut]] = {}
    for tid, hits in recent.items():
        by_id = {d["id"]: d for d in hits}
        rows = []
        for m in topic_page.matters(hits, matter_of)[:_CARD_ROWS]:
            stations = [by_id[i] for i in reversed(m["decision_ids"])]
            rows.append(TopicMatterOut(
                id=stations[0]["id"], title=m["title"] or "",
                session_date=stations[0].get("session_date") or "", outcome=stations[0].get("outcome"),
                committees=list(dict.fromkeys(d["committee"] for d in stations if d.get("committee"))),
                new_ids=[d["id"] for d in stations if d["id"] in unseen.get(tid, set())]))
        out[tid] = rows
    return out


@router.get("", response_model=list[TopicOut])
def list_topics(
    user: dict = Depends(require_active),
    store: Store = Depends(get_store),
    council: CouncilStore = Depends(get_council_store),
) -> list[TopicOut]:
    owner_id = user["id"]
    topics = store.get_topics(owner_id)
    # Gezählt wird, was die Suche auch findet. Die gespeicherten Treffer liegen
    # in ratslotse.sqlite, die Beschlüsse in council.sqlite — verschwindet ein
    # Beschluss (Neu-Extraktion vergibt neue IDs), bleibt die Zeile hier stehen
    # und der Zähler versprach Treffer, die „alle ansehen" nicht liefern konnte
    # (Tims Befund 15.08.: „8 Einträge" → Suche sagt „nichts gefunden").
    # Deshalb erst nachschlagen, dann zählen.
    cand: dict[int, list[int]] = {t.id: [m["decision_id"] for m in store.get_topic_decision_matches(t.id)]
                                  for t in topics}
    all_ids = [d for ids in cand.values() for d in ids]
    by_id = {d["id"]: d for d in council.get_decisions_by_ids(all_ids)} if all_ids else {}
    dec_counts = {tid: sum(1 for d in ids if d in by_id) for tid, ids in cand.items()}
    # Ob der Matching-Lauf gedeckelt hat, weiß nur er selbst — die Zahl der
    # gespeicherten Zeilen sieht bei „genau 40 gefunden" und „bei 40 abgeschnitten"
    # gleich aus. Fehlt die Zeile (Bestand vor dem 15.08.2026), gilt: nicht gedeckelt.
    # Die Meta-Zeile entsteht bei JEDEM Abgleich, auch bei einem mit null
    # Treffern. Ihre bloße Anwesenheit beantwortet deshalb die Frage, an der
    # die Karte bisher scheiterte: „schon gerechnet?" — und trennt damit
    # „der Rat hat dazu nichts entschieden" von „die Zahl steht noch aus".
    capped = store.topic_match_caps(owner_id)
    # Welche Treffer ungelesen sind, nicht nur wie viele: Die Karte setzt seit
    # dem Umbau vom 28.08.2026 einen Punkt vor jede neue Zeile. Beides stammt
    # aus derselben Abfrage, damit Abzeichen und Punkte nie auseinandergehen.
    unseen_ids = _new_ids(store, owner_id, by_id)
    as_of_date = _vor_sechs_monaten().isoformat()
    as_of_12m = _vor_zwoelf_monaten().isoformat()
    # Welches Thema ein Stadtteil ist: derselbe Name wie ein Ortsbereich, ohne
    # Groß-/Kleinschreibung — dieselbe Regel wie im Einrichtungs-Assistenten
    # und auf der Karte. Nur die Ortsbereiche (`is_primary`), keine Aliase:
    # „Mein Viertel" führt auf eine Tafel, und Tafeln gibt es nur für sie.
    districts = ({p.name.lower(): p.id for p in council.all_places() if p.is_primary}
                 if topics else {})
    # "Steht an": what of each topic is on a coming agenda. The matches come
    # from the agenda classification (the same rows as "n zu deinen Themen" in
    # the session list); which session is still ahead only the council store
    # knows. Two queries for all topics together, not one per card.
    tagesordnung = store.agenda_matches_by_topic(owner_id) if topics else {}
    kommend = council.kommende_punkte(sorted({k for ks in tagesordnung.values() for k in ks}))
    hits_by_topic = {t.id: sorted((by_id[d] for d in cand.get(t.id, []) if d in by_id),
                                  key=lambda d: d.get("session_date") or "", reverse=True)
                     for t in topics}
    recent_matters = _recent_matters(council, hits_by_topic, unseen_ids)
    out = []
    for t in topics:
        hits = hits_by_topic[t.id]
        last = hits[0] if hits else None
        neu = unseen_ids.get(t.id, set())
        eigene_punkte = set(tagesordnung.get(t.id, ()))
        out.append(
            TopicOut(
                id=t.id,
                name=t.name,
                description=t.description,
                created_at=t.created_at,
                image_key=bild_key(t.name),
                place_id=districts.get(t.name.lower()),
                decision_count=dec_counts.get(t.id, 0),
                decision_count_capped=capped.get(t.id, False),
                matched=t.id in capped,
                last_hit_id=last["id"] if last else None,
                last_hit_title=last["title"] if last else None,
                last_hit_date=last.get("session_date") if last else None,
                unread_count=len(neu),
                # Fünf reichen: Die Karte ist eine Vorschau, die ganze Menge
                # steht hinter „alle ansehen" — und zwar dieselbe, weil beide
                # aus `cand` stammen.
                recent_hits=[
                    TopicHitOut(
                        id=d["id"],
                        title=(d.get("title") or "").strip(),
                        committee=d.get("committee") or "",
                        session_date=d.get("session_date") or "",
                        outcome=d.get("outcome"),
                        is_new=d["id"] in neu,
                    )
                    for d in hits[:5]
                ],
                recent_matters=recent_matters[t.id],
                upcoming=[TopicUpcomingOut(**p) for p in kommend
                          if (p["ksinr"], p["item_number"]) in eigene_punkte],
                hits_6m=sum(1 for d in hits if (d.get("session_date") or "") >= as_of_date),
                hits_12m=sum(1 for d in hits if (d.get("session_date") or "") >= as_of_12m),
            )
        )
    return out


def _name_tokens(name: str) -> frozenset[str]:
    """Wort-Stämme eines Themen-/Entitätsnamens: Kleinbuchstaben, Wörter auf
    6 Zeichen gekürzt (fängt „Stadion"/„Stadionneubau"), Ziffern bleiben ganz
    (unterscheidet „Veloroute 4" von „Veloroute 2")."""
    # Zusammengeschriebenes vorher trennen: Im Ratsbestand steht „AlteFleiwa"
    # neben „Alte Fleiwa" — zwei Entitäten für dieselbe Sache, die im selben
    # Vorschlagsblock landeten, weil {altefl} und {alte, fleiwa} keine
    # Teilmenge voneinander sind. Getrennt wird nur an klein→GROSS, damit
    # „OLantis", „IQON" und „EWE ARENA" unangetastet bleiben.
    name = re.sub(r"(?<=[a-zäöüß])(?=[A-ZÄÖÜ])", " ", name)
    words = re.findall(r"\d+|[a-zäöüß]+", name.lower())
    return frozenset(w if w.isdigit() else w[:6] for w in words if w.isdigit() or len(w) >= 3)


def _similar_names(a: frozenset[str], b: frozenset[str]) -> bool:
    """Gleiches Interesse, wenn die Wortmenge des einen im anderen aufgeht."""
    return bool(a) and bool(b) and (a <= b or b <= a)


_PLANNUMMER = re.compile(r"\b(?:vorhabenbezogener\s+)?(?:bebauungs|flächennutzungs)plan\s+[\dSNOWM]", re.I)


#: Der Rest eines Titels nach der Plannummer, wenn er KEIN Ort ist: die
#: Verfahrensschritte eines Bebauungsplans und ihre üblichen Zusätze.
_VERFAHRENSSCHRITT = re.compile(
    r"^(?:(?:erneuter\s+|zweiter\s+|\d\.\s*)?"
    r"(?:aufstellungs|auslegungs|satzungs|feststellungs|veröffentlichungs|offenlegungs)?beschluss"
    r"|bericht|sachstand(?:sbericht)?|grundzüge der planung|prüfung der stellungnahmen"
    r"|verlängerung(?: der veränderungssperre)?|änderung(?: nr\.?\s*\d+)?|teil [a-z])"
    r"\b.*$", re.I)


def _ist_plannummer(name: str) -> bool:
    """„Bebauungsplan 865", „Bebauungsplan S-745 B" — ein Name, der ohne
    Einordnung niemandem etwas sagt."""
    return bool(_PLANNUMMER.search(name))


def _suggestion_context(name: str, candidate: dict) -> str | None:
    """Kurze menschliche Einordnung für Vorschlagskarten.

    Eine reine Plan-Nummer ist kein verständliches Interesse. Bei nummerierten
    Bebauungsplänen steht der konkrete Ortsbezug fast immer in Klammern im
    jüngsten Beschlusstitel; genau dieser Teil ist die hilfreichste zweite
    Zeile. Für andere Entitäten reicht die redaktionelle Kurzbeschreibung.
    """
    description = (candidate.get("description") or "").strip()
    latest_title = (candidate.get("latest_title") or "").strip()
    if _ist_plannummer(name):
        parenthetical = re.search(r"\(([^()]{4,160})\)", latest_title)
        if parenthetical:
            return re.sub(r"\s*/\s*", " / ", parenthetical.group(1)).strip()
        remainder = re.sub(re.escape(name), "", latest_title, count=1, flags=re.I)
        remainder = re.sub(
            r"^[\s:–—-]+|\s+[–—-]\s+(?:Aufstellungs|Auslegungs|Satzungs|Feststellungs).*$",
            "", remainder, flags=re.I,
        ).strip()
        # Was übrig bleibt, muss ein ORT sein, kein Verfahrensschritt. Bei
        # „Bebauungsplan 865 - Satzungsbeschluss" verschluckt der erste Zweig
        # oben den Bindestrich, der zweite sieht danach kein „ - Satzungs…"
        # mehr — und „Satzungsbeschluss" stand als Einordnung auf dem Chip.
        # Ohne Ort lieber nichts: Dann greift der Rückgriff auf einen älteren
        # Titel mit Klammer, und ohne den fällt der Vorschlag weg.
        if remainder and not _VERFAHRENSSCHRITT.match(remainder):
            return remainder[:160].rstrip(" ,;:–—-")
    if description:
        sentence = re.split(r"(?<=[.!?])\s+", description, maxsplit=1)[0].strip()
        return sentence[:160].rstrip()
    return None


#: Ein abtrennbarer Verfahrens-Schwanz am Titelende: „ - Satzungsbeschluss",
#: „ - Antrag mit mündlichem Bericht der Verwaltung". Für die Frage „warum
#: steht das unter meinem Stadtteil?" sagt er nichts. Gebaut als ein Segment
#: aus lauter Verfahrenswörtern und Füllwörtern — eine feste Liste ganzer
#: Wendungen traf „Antrag mit mündlichem Bericht der Verwaltung" nicht.
_VERFAHRENSWORT = (
    r"(?:erneuter|zweiter|mündlich(?:em|er|en)?|schriftlich(?:em|er|en)?|"
    r"(?:aufstellungs|auslegungs|satzungs|feststellungs|veröffentlichungs|offenlegungs)?"
    r"beschluss(?:antrag|vorlage|fassung)?|bericht|berichte|sachstand|sachstandsbericht|"
    r"antrag|anträge|vorlage|entscheidung|kenntnisnahme|information|informationsvorlage|"
    r"prüfung|stellungnahmen?|grundzüge|planung|veröffentlichung|"
    r"öffentlichkeitsbeteiligung|beteiligung|verwaltung|verfahren|"
    r"mit|der|des|die|den|zur|zum|und|vor|über|einer|eines|\d\.)"
)
_TITEL_ANHANG = re.compile(r"\s*[-–—]\s*" + _VERFAHRENSWORT + r"(?:\s+" + _VERFAHRENSWORT + r"){0,7}\s*$",
                           re.I)

#: Der ganze Rest besteht nur noch aus Verfahrenswörtern („Prüfung der
#: Stellungnahmen und Satzungsbeschluss") — dann erklärt er nichts. Bewusst
#: NICHT ``_VERFAHRENSSCHRITT``: Der greift schon, wenn ein Titel mit einem
#: solchen Wort ANFÄNGT, und hätte „Sachstandsbericht und weiteres Vorgehen
#: Spielbereich Schlossplatz" verschluckt.
_NUR_VERFAHREN = re.compile(r"^" + _VERFAHRENSWORT + r"(?:\s+" + _VERFAHRENSWORT + r")*$", re.I)

#: Die Herkunftsklammer: „(SPD-Fraktion vom 16.02.2026)", „(beratendes Mitglied
#: Frau …)". Sie nennt, WER etwas beantragt hat — eine andere Frage als die
#: hier. Und sie trägt Personennamen, die auf einem Chip nichts verloren haben:
#: Bei „Fällungen von Fichten im Heidbrook (beratendes Mitglied Frau Dr. …) -
#: Antrag …" stand nach dem Kürzen der halbe Name einer Person auf dem Chip.
#: Deshalb ÜBERALL entfernt, nicht nur am Ende.
_TITEL_HERKUNFT = re.compile(
    r"\s*\((?=[^()]*(?:fraktion|gruppe|mitglied|verwaltung|vom\s+\d{1,2}\.))[^()]*\)",
    re.I)


def _ortsgrund(name: str, titel: str | None, grenze: int = 72) -> str | None:
    """Warum dieser Vorschlag unter diesem Stadtteil steht — aus dem Titel des
    Beschlusses, der beide verbindet.

    **Der Name wird NUR als Präfix abgeschnitten.** Ihn mitten im Satz
    herauszuschneiden zerlegt die Grammatik: Aus „Bebauungsplan 831 (Stadion
    Maastrichter Straße) – Prüfung der Stellungnahmen" wurde so
    „Bebauungsplan 831 () – Prüfung der Stellungnahmen", aus „Erweiterung der
    Zügigkeit der Grundschule Wechloy" ein Satzfragment (am Bestand gemessen,
    03.09.2026). Steht der Name dagegen vorn und mit Doppelpunkt, ist das
    Abschneiden verlustfrei: „Kommunale Wärmeplanung: Maßnahme
    Machbarkeitsstudien" → „Maßnahme Machbarkeitsstudien".

    ``None``, wenn nichts übrig bleibt, was mehr sagt als der Name selbst —
    und ebenso, wenn nur noch der Verfahrensstand dasteht („Prüfung der
    Stellungnahmen und Satzungsbeschluss"). Lieber keine Erklärung als eine,
    die den Chip wiederholt oder nichts erklärt.
    """
    t = " ".join((titel or "").split())
    t = _TITEL_HERKUNFT.sub(" ", t)
    t = " ".join(t.split()).strip(" ,;:–—-")
    for _ in range(4):                      # geschachtelt: „… - Prüfung … - Satzungsbeschluss"
        gekuerzt = _TITEL_ANHANG.sub("", t).strip(" ,;:–—-")
        if gekuerzt == t:
            break
        t = gekuerzt
    t = re.sub(r"^" + re.escape(name) + r"\s*(?:\([^()]{0,40}\)\s*)?[:;–—-]\s*", "",
               t, flags=re.I).strip(" ,;:–—-")
    if len(t) < 5 or _NUR_VERFAHREN.match(t):
        return None
    if _name_tokens(t) == _name_tokens(name):
        return None
    if len(t) > grenze:
        t = t[:grenze].rsplit(" ", 1)[0].rstrip(" ,;:–—-") + "…"
    return t


def _kontext_orte(context: str | None) -> list[frozenset[str]]:
    """Die Ortsnamen, die in der Einordnung einer Plannummer stecken.

    „Am Schulgraben / Tweelbäker Tredde" nennt ZWEI Orte; beide können als
    eigener Vorschlag danebenstehen. Deshalb je Teil eine Wortmenge.

    Nur kurze Teile ohne Satzzeichen gelten als Ortsname. Fällt die Einordnung
    auf die redaktionelle Beschreibung zurück („Der Bebauungsplan regelt …"),
    nennt sie oft mehrere Orte im Fließtext — daraus einen Dubletten-Schluss zu
    ziehen, träfe zu viel.
    """
    if not context:
        return []
    teile = [t.strip() for t in re.split(r"\s*/\s*", context) if t.strip()]
    return [t for t in (_name_tokens(teil) for teil in teile
                        if len(teil.split()) <= 6 and not teil.endswith((".", "!", "?")))
            if t]


def _einordnung_schon_genannt(name: str, context: str | None,
                              tokenmengen: list[frozenset[str]]) -> bool:
    """Steht alles, was die zweite Zeile nennt, ohnehin schon daneben?

    Eine Plannummer trägt ihren Ort in der zweiten Zeile: „Bebauungsplan 865"
    mit „Quartier am Krusenbusch" darunter. Steht dieses Quartier daneben auch
    als eigener Chip, ist es zweimal da — einmal verständlich, einmal als
    Nummer (Tims Befund, 03.09.2026). Dann fällt die Nummer weg, nicht der
    Klartext: Das Quartier ist das Thema, „865" nur sein Aktenzeichen.

    **JEDER** genannte Ort muss gedeckt sein. „Bebauungsplan 862 (Am
    Schulgraben / Tweelbäker Tredde)" bleibt also stehen, solange nur die
    Tredde daneben steht: Über den Schulgraben sagt sonst nichts etwas.
    """
    if not _ist_plannummer(name):
        return False
    teile = _kontext_orte(context)
    return bool(teile) and all(
        any(_similar_names(teil, andere) for andere in tokenmengen) for teil in teile)


def _build_suggestions(council: CouncilStore, candidates: list[dict],
                       existing_tokens: list, chosen_tokens: list, limit: int = 6) -> list[dict]:
    """Aus Roh-Entitäten anzeigbare Vorschläge machen.

    Eigene Funktion, seit es ZWEI Listen gibt (Stadtteil und stadtweit):
    ``chosen_tokens`` wird von beiden Aufrufen geteilt und dabei fortgeschrieben
    — deshalb taucht ein Vorschlag, der schon im Stadtteil steht, in der
    stadtweiten Liste nicht noch einmal auf. Ohne das gemeinsame Gedächtnis
    stünde dieselbe Baustelle zweimal untereinander.
    """
    from council import topic_intel

    out: list[dict] = []
    # 26a-Zusage: Was hier vorgeschlagen wird, hat die Vagheits-Prüfung bestanden.
    # Zwei Stufen, damit das bezahlbar bleibt: erst der kostenlose Gattungswort-
    # Filter, dann das gecachte LLM-Urteil (je Slug genau einmal).
    verdicts = council.topic_vagueness_verdicts([c.get("slug") or "" for c in candidates])
    for e in candidates:
        name = (e.get("name") or "").strip()
        if not name or topic_intel.looks_generic(name):
            continue
        # Ähnlichkeits-Dedupe statt exaktem Namensvergleich: „Stadion
        # Maastrichter Straße", „Stadionneubau Maastrichter Straße" und
        # „Maastrichter Straße" sind EIN Interesse — der aktivste Kandidat
        # gewinnt, und wer so ein Thema schon hat, sieht keine Variante mehr.
        tokens = _name_tokens(name)
        if any(_similar_names(tokens, other) for other in existing_tokens + chosen_tokens):
            continue
        desc = (e.get("description") or "").strip()
        if desc:
            # Auf ~220 Zeichen kürzen (an Satzgrenze), damit die
            # Watcher-Beschreibung fokussiert bleibt.
            if len(desc) > 220:
                cut = desc[:220]
                desc = (cut[: cut.rfind(".") + 1] or cut).strip()
            description = f"{desc} Neue Beschlüsse, Planungen und Maßnahmen dazu."
        else:
            description = (
                f"Neue Beschlüsse, Planungen und Maßnahmen des Oldenburger "
                f"Stadtrats rund um {name}."
            )
        slug = e.get("slug") or ""
        context = _suggestion_context(name, e)
        if context is None and _ist_plannummer(name):
            # Der jüngste Titel trug keine Klammer („… - Satzungsbeschluss");
            # ein älterer fast immer. Und bleibt es bei der nackten Nummer,
            # fällt der Vorschlag weg: „Bebauungsplan 865" ohne Erklärung war
            # genau das, was Tim „kryptisch" nannte (02.09.2026).
            titel = council.entity_title_with_parenthetical(slug)
            if titel:
                context = _suggestion_context(name, {**e, "latest_title": titel})
            if context is None:
                continue
        # Plannummer und Klartext nicht nebeneinander — und das gilt über die
        # Gruppen hinweg: ``chosen_tokens`` trägt die Namen der schon
        # gezeigten Vorschläge, ``existing_tokens`` die Themen des Kontos.
        if _einordnung_schon_genannt(name, context, existing_tokens + chosen_tokens):
            continue
        verdict = verdicts.get(slug)
        if verdict is None or verdict.get("name") != name:
            # Noch nie (oder unter anderem Namen) geprüft — jetzt einmal, dann
            # gemerkt. Fällt die Prüfung aus, gilt „nicht vage": lieber ein
            # Vorschlag zu viel als eine leere Liste, weil das LLM hakt.
            verdict = topic_intel.check_vagueness(name, description)
            try:
                council.save_topic_vagueness(slug, name, verdict)
            except Exception:  # noqa: BLE001 — Cache ist Beiwerk, nie blockierend
                logger.warning("Vagheits-Urteil für %s nicht speicherbar", slug, exc_info=True)
        if verdict.get("vague"):
            continue
        # Und andersherum: Der Klartext kann NACH der Nummer kommen — dann
        # fällt die Nummer nachträglich weg. „Bebauungsplan 865" steht in der
        # rohen Reihenfolge vor „Quartier am Krusenbusch".
        out = [fertig for fertig in out
               if not _einordnung_schon_genannt(fertig["name"], fertig.get("context"),
                                                existing_tokens + chosen_tokens + [tokens])]
        chosen_tokens.append(tokens)
        out.append({
            # Der Slug ist NICHT Teil der Antwortform und wird von FastAPI
            # wieder entfernt. Er steht hier, weil die Ortsbegründung ihn
            # braucht (``_mit_ortsgrund``) — nachschlagen kann man sie erst,
            # wenn feststeht, welche Vorschläge überhaupt übrig bleiben.
            "slug": slug,
            "name": name,
            "description": description,
            "context": context,
            "n": e["n_recent"],
        })
        if len(out) >= limit:
            break
    return out


#: Zeitfenster für die Stadtteil-Vorschläge, von eng nach weit. Ein FESTES Jahr
#: reichte nicht: Am Prod-Bestand (01.09.2026 nachgemessen) lieferten 6 der 31
#: Ortsbereiche darin gar nichts und 4 weitere ein bis zwei Vorschläge — wer
#: dort wohnt, sah einen leeren Block. Mit dem gleitenden Fenster steht überall
#: etwas. Erst die Zeit lockern und nicht die Qualitätsregeln: Ein zwei Jahre
#: alter echter Vorgang ist ein besserer Vorschlag als eine Adresse von gestern.
LOCAL_WINDOW_DAYS = (365, 730, 1095)

#: Wie viele Vorschläge eines Fensters keine bloße Adresse sein müssen, damit
#: die Suche dort aufhört. Drei von sechs: Die Hälfte darf Straße sein — manche
#: Straße IST ein Vorhaben —, aber eine Liste aus lauter Adressen ist keine
#: Antwort auf „was ist bei mir los?".
TRAGENDE_MINDESTENS = 3


def _tragende(eintraege: list[dict]) -> int:
    """Wie viele der Vorschläge mehr sind als ein Straßenname."""
    return sum(1 for e in eintraege
               if not CouncilStore._looks_like_street(e.get("name") or ""))


#: Wie viele Nachbar-Ortsbereiche einen dünnen Stadtteil auffüllen dürfen. Drei
#: reichen: Damit kommen auf dem Prod-Bestand alle 31 auf sechs Vorschläge.
NEIGHBOURS = 3


def _local_suggestions(council: CouncilStore, place, existing_tokens: list,
                        chosen_tokens: list, limit: int = 6,
                        nearby: bool = True) -> tuple[list[dict], list[dict], int]:
    """Vorschläge für einen Ortsbereich: eigene, nebenan, und wie weit zurück.

    ``limit`` ist die Zielzahl je Stadtteil (Vorgabe sechs). Der Assistent
    fragt seit dem Umbau vom 03.09.2026 nur noch zwei je Stadtteil ab: Vier
    Stadtteile mit je sechs Chips plus Nachbarschaft waren eine Wand aus
    Straßennamen. ``nearby=False`` lässt das Auffüllen von nebenan weg.

    Gibt zurück, WIE WEIT gesucht wurde (in Monaten): Die Oberfläche schreibt das
    dazu. „Aus Bornhorst" über einen drei Jahre alten Vorgang wäre sonst eine
    stille Behauptung von Aktualität — und die Designsprache verlangt bei Mengen
    ohnehin Zahl **und** Zeitraum.

    **Warum es „nebenan" gibt.** Am Prod-Bestand nachgemessen (01.09.2026):
    Selbst über drei Jahre kommen 15 der 31 Ortsbereiche nicht auf sechs
    Vorschläge, zwei auf gar keinen — im Dobbenviertel oder in Nordmoslesfehn
    hat der Rat schlicht kaum etwas verhandelt. Ein leerer Block wäre dort das
    Ergebnis, und zwar dauerhaft. Mit den drei nächstgelegenen Ortsbereichen
    füllen sich **alle 31** auf sechs.

    Getrennt zurückgegeben und in der Oberfläche getrennt beschriftet: Ein
    Vorgang aus Haarenesch unter der Überschrift „Aus Dobbenviertel" wäre
    schlicht falsch. Nebenan ist eine ehrliche Auskunft, verkleidet wäre es
    eine Behauptung.
    """
    runden: list[tuple[int, list[dict]]] = []
    for tage in LOCAL_WINDOW_DAYS:
        # `chosen_tokens` NICHT je Runde mitschreiben lassen: Ein Vorschlag, den
        # das enge Fenster schon verworfen hat, würde sich sonst im weiten selbst
        # blockieren. Erst das Ergebnis der gewählten Runde zählt.
        probe = list(chosen_tokens)
        gefunden = _build_suggestions(
            council, council.suggested_entity_topics(days_back=tage, limit=16, place_id=place.id),
            existing_tokens, probe, limit=limit)
        runden.append((tage, gefunden))
        if len(gefunden) >= limit and _tragende(gefunden) >= min(TRAGENDE_MINDESTENS, limit):
            break
    # Das engste Fenster, das genug TRAGENDE Vorschläge hat — nicht einfach das
    # erste mit sechs Einträgen. Seit auch Straßen ihren Stadtteil sicher kennen,
    # füllen sie die sechs mühelos, und das enge Fenster gewann mit einer Liste
    # aus lauter Adressen: In Osternburg verdrängte die „Cloppenburger Straße"
    # die Amalienbrücke, im Ziegelhof die „Industriestraße" das IQON. Ein Jahr
    # jünger ist kein Vorteil, wenn dafür das Interessante wegfällt.
    tage, letzte = max(runden, key=lambda r: (_tragende(r[1]), len(r[1]), -r[0]))
    for eintrag in letzte:
        chosen_tokens.append(_name_tokens(eintrag["name"]))
    _mit_ortsgrund(council, letzte, place, tage)

    nebenan: list[dict] = []
    if nearby and len(letzte) < limit:
        from council import geo

        for nachbar in geo.nachbar_ortsbereiche(place.name, NEIGHBOURS):
            if len(letzte) + len(nebenan) >= limit:
                break
            nb = council.resolve_place(nachbar)
            if not nb:
                continue
            # Immer das weiteste Fenster: Nebenan ist ohnehin der Notnagel, da
            # zählt „gibt es überhaupt etwas" mehr als „ist es taufrisch".
            for eintrag in _build_suggestions(
                council,
                _ohne_eigenen_ortsbereich(
                    council,
                    council.suggested_entity_topics(days_back=LOCAL_WINDOW_DAYS[-1], limit=16,
                                                    place_id=nb.id),
                    place),
                existing_tokens, chosen_tokens, limit=limit - len(letzte) - len(nebenan),
            ):
                nebenan.append({**eintrag, "place": nb.name})
            _mit_ortsgrund(council, nebenan, nb, LOCAL_WINDOW_DAYS[-1],
                           nur=[e for e in nebenan if e["place"] == nb.name])
    return letzte, nebenan, round(tage / 30.4)


def _mit_ortsgrund(council: CouncilStore, eintraege: list[dict], place, tage: int,
                   nur: list[dict] | None = None) -> None:
    """``place_reason`` an Ort und Stelle ergänzen — ein Aufruf je Gruppe.

    Immer gesetzt, auch als ``None``: Ein fehlender Schlüssel wäre in der
    Antwortform ein 500er, kein leeres Feld.
    """
    ziel = eintraege if nur is None else nur
    if not ziel:
        return
    cutoff = (date.today() - timedelta(days=tage)).isoformat()
    titel = council.local_reason_titles([e["slug"] for e in ziel if e.get("slug")],
                                        place, cutoff)
    for e in ziel:
        # Bei einer Plannummer erklärt schon ``context`` den Ortsbezug („Am
        # Schulgraben / Tweelbäker Tredde"). Eine zweite Zeile daneben stünde
        # entweder dasselbe oder nur der Verfahrensstand.
        e["place_reason"] = (None if _ist_plannummer(e["name"])
                             else _ortsgrund(e["name"], titel.get(e.get("slug") or "")))


def _ohne_eigenen_ortsbereich(council: CouncilStore, kandidaten: list[dict], place) -> list[dict]:
    """Aus der Nachbar-Liste alles streichen, was auch im EIGENEN Bereich liegt.

    „Direkt nebenan" ist eine Behauptung über die Lage, und bei Straßen war sie
    falsch: „Tweelbäker Tredde" und „Am Schmeel" führen mitten durch
    Krusenbusch, standen dort aber unter „nebenan" — sie gehören eben AUCH zu
    Tweelbäke, und der Nachbar-Block fragt nur nach dessen Liste (Tims Befund,
    03.09.2026).

    Die Ursache war die halbe Straßen-Geometrie (s.
    ``geocode_entities._is_street``); dieser Filter ist die zweite Sperre. Er
    hält auch dann, wenn eine Geometrie wieder einmal unvollständig ist: Was
    nachweislich im eigenen Bereich liegt, steht entweder in der eigenen Liste
    oder gar nicht — aber nie unter „nebenan".
    """
    zugehoerig = council.location_districts([k.get("slug") or "" for k in kandidaten])
    eigener = place.name.casefold()
    return [k for k in kandidaten
            if eigener not in zugehoerig.get(k.get("slug") or "", set())]


@router.get("/match")
def topic_match(
    q: Annotated[str, Query(max_length=300)] = "",
    user: dict = Depends(require_active),
    store: Store = Depends(get_store),
) -> CityTopicMatch:
    """Passt eine FRAGE zu einem kuratierten Stadtthema?

    Die Brücke von „ich habe etwas gefragt" zu „das Produkt meldet sich bei
    mir". Wer nach dem Radverkehr fragt, bekommt das fertige Thema
    *Radverkehr* mit einer am Bestand kalibrierten Beschreibung — statt eines
    Formulars, in das er eine Frage tippt, die als Thema nicht funktioniert.

    **Deterministisch und ohne Modell:** ein Satz Muster aus
    ``council.city_topics`` gegen den Fragetext. Der Endpunkt darf deshalb bei
    jeder Antwort gefragt werden; er kostet eine Regex und eine Kontoabfrage.

    ``n`` und ``months`` fehlen hier bewusst — die Zahl der Beschlüsse
    berechnet ``/topics/suggestions`` mit einem Scan über den Bestand, und
    dafür ist dies der falsche Ort. Wer den Vorschlag annimmt, sieht die Zahl
    unmittelbar danach an seinem angelegten Thema.
    """
    from council.city_topics import match_question

    t = match_question(q)
    if t is None:
        return {"match": None, "already": False}
    vorhanden = any(vorhandenes.name == t.name for vorhandenes in store.get_topics(user["id"]))
    return {
        "match": {"key": t.key, "name": t.name, "description": t.description,
                  "context": t.context, "n": 0, "months": 0},
        "already": vorhanden,
    }


@router.get("/questions")
def topic_questions(
    user: dict = Depends(require_active),
    store: Store = Depends(get_store),
    council: CouncilStore = Depends(get_council_store),
) -> list[TopicQuestion]:
    """Start questions about the own topics for the empty question page — only
    topics with a coming agenda item or a fresh decision, possibly none.

    Selection and wording: ``council/topic_questions.py``. The matches are the
    same rows as on the topic cards (``list_topics``)."""
    from council import places, topic_questions as tq

    owner_id = user["id"]
    topics = store.get_topics(owner_id)
    if not topics:
        return []
    agenda = store.agenda_matches_by_topic(owner_id)
    items = {(p["ksinr"], p["item_number"]): p
             for p in council.kommende_punkte(sorted({k for ks in agenda.values() for k in ks}))}
    ids = {t.id: [m["decision_id"] for m in store.get_topic_decision_matches(t.id)] for t in topics}
    by_id = {d["id"]: d for d in council.get_decisions_by_ids([d for ks in ids.values() for d in ks])}
    catalog = council.all_places()
    return cast("list[TopicQuestion]", tq.build(
        [(t.id, t.name) for t in topics],
        {tid: [items[k] for k in ks if k in items] for tid, ks in agenda.items()},
        {tid: [by_id[d] for d in ds if d in by_id] for tid, ds in ids.items()},
        lambda name: bool(places.find_mentions(name, max_n=1, catalog_places=catalog))))


@router.get("/suggestions")
def topic_suggestions(
    district: Annotated[list[str], Query()] = [],  # noqa: B006 — FastAPI liest die Vorgabe nur
    exclude: Annotated[list[str], Query()] = [],  # noqa: B006 — dito
    citywide: bool = True,
    city: bool = True,
    limit: Annotated[int, Query(ge=1, le=6)] = 6,
    nearby: bool = True,
    user: dict = Depends(require_active),
    store: Store = Depends(get_store),
    council: CouncilStore = Depends(get_council_store),
) -> TopicSuggestions:
    """Anklickbare Themen-Vorschläge aus den echten Daten: konkrete Orte und
    Projekte mit jüngster Ratsaktivität (Entitäten) statt der häufigsten
    Schlagworte — die belohnten Verwaltungsvokabeln („Bericht", „Annahme").
    Die KI-Beschreibung der Entität wird zur Themen-Beschreibung und macht
    den Themen-Wächter treffsicherer als ein generischer Satz. Ohne Themen,
    die der Account schon angelegt hat; ein Klick legt direkt an.

    ``?district=<place_id>`` (mehrfach erlaubt) hängt je Ortsbereich eine
    **eigene** Liste davor: dieselbe Auswahl, auf diesen Ortsbereich
    eingeschränkt. Die Trennung ist der Punkt — „was ist in Osternburg los?"
    ist eine andere Frage als „was läuft gerade in der Stadt?", und wer beides
    getrennt sieht, kann wählen. Die Ortsbereiche stehen zuerst und in der
    Reihenfolge, in der sie gefragt wurden; was dort schon vorkommt,
    wiederholen weder die anderen Ortsbereiche noch die stadtweite Liste.

    ``?citywide=0`` lässt die stadtweite Liste weg. Damit kann die Oberfläche
    **je Ortsbereich einzeln** fragen und jede Gruppe zeigen, sobald sie da
    ist: Ein Aufruf beurteilt jeden noch nie gesehenen Vorschlag einmal per
    Modell, und bei zwei, drei Stadtteilen wartete man vorher auf ALLE, bevor
    der erste erschien (Tims Befund, 03.09.2026).

    ``?exclude=<name>`` (mehrfach erlaubt) reicht das gemeinsame Gedächtnis
    über die getrennten Aufrufe hinweg: Die Oberfläche schickt mit, was in den
    vorherigen Gruppen schon steht. Ohne das käme dieselbe Baustelle zweimal —
    und schlimmer: Die dünne Gruppe füllte sich nicht mehr von nebenan auf, sie
    stünde einfach kürzer da. Deshalb wirkt der Wert wie ein vorhandenes Thema
    und nicht wie ein Filter über die fertige Liste.

    ``city`` (Vorgabe an): die kuratierten Stadtthemen aus
    ``council.city_topics`` — Radverkehr, Kitas, Wohnungsbau. Sie kosten kein
    Modell, nur eine Zählung, und stehen im Assistenten ganz oben. ``?city=0``
    lässt sie weg, ``?citywide=0&city=1`` holt NUR sie.

    ``limit`` (1–6) und ``nearby`` gelten je Stadtteil-Gruppe: Der Assistent
    fragt seit dem 03.09.2026 zwei je Stadtteil ohne Nachbarschaft ab.
    """
    from council.city_topics import city_topic_suggestions

    # Stadtteil-Themen zählen beim Dedupe NICHT mit. Sie sind Ortsangaben,
    # keine Interessen: Wer „Krusenbusch" gewählt hat, bekäme sonst „Quartier
    # am Krusenbusch", „Grundschule Krusenbusch" und „Eisenbahnüberführung
    # Krusenbusch" als Dubletten weggefiltert — genau die besten Vorschläge
    # für diesen Stadtteil —, und übrig blieben Straßennamen (Tims Befund,
    # 02.09.2026: „überwiegend Straßennamen oder kryptische B-Plan-Nummern").
    ortsnamen = {p.name.casefold() for p in council.all_places() if p.is_primary}
    existing_tokens = [_name_tokens(t.name) for t in store.get_topics(user["id"])
                       if (t.name or "").strip().casefold() not in ortsnamen]
    existing_tokens += [t for t in (_name_tokens(n) for n in exclude if n.strip()) if t]
    chosen_tokens: list[frozenset[str]] = []

    gruppen = []
    for wunsch in dict.fromkeys(district):        # doppelt Gefragtes einmal
        place = council.resolve_place(wunsch)
        if not place:
            continue                              # geraten oder veraltet — still übergehen
        lokal, nebenan, fenster = _local_suggestions(
            council, place, existing_tokens, chosen_tokens, limit=limit, nearby=nearby)
        # Auch mit leerer Liste antworten: „In diesem Stadtteil war zuletzt
        # nichts" ist eine Auskunft. Ein weggelassener Block sähe aus wie ein
        # Fehler.
        gruppen.append({"place_id": place.id, "name": place.name,
                        "suggestions": lokal, "nearby": nebenan, "months": fenster})

    stadtweit = _build_suggestions(
        council, council.suggested_entity_topics(days_back=365, limit=16),
        existing_tokens, chosen_tokens, limit=6) if citywide else []
    # Die Zählung der Stadtthemen ist für alle Konten gleich und kostete je
    # Aufruf rund 110 ms (19 Muster über ein Jahr Beschlusstexte) — einmal je
    # Datenstand und Tag reicht (``app/response_cache.py``).
    stadtthemen = response_cache.cached(
        "topics.city", [council],
        lambda: city_topic_suggestions(council)) if city else []
    return {"city": stadtthemen, "suggestions": stadtweit, "districts": gruppen}


def _stadtthema_beschreiben(council: CouncilStore, stadtthema) -> TopicDescription:
    """``/topics/describe`` für ein unverändertes Stadtthema — dieselbe Liste
    wie an seiner Kachel, ohne Modell. ``matches`` ist der ganze Bestand,
    ``matches_12m`` das Fenster der Kachel; das Blatt zeigt beide mit ihrem
    Zeitraum, damit 18 an der Kachel und 35 im Blatt nicht wie ein Widerspruch
    aussehen. ``parts`` bleibt leer: „Theater, Museen und Kultur" ist eine
    kuratierte Klammer, keine Liste zum Aufteilen."""
    from council import city_topics

    liste = city_topics.treffer(council, stadtthema)
    grenze = _vor_zwoelf_monaten().isoformat()
    neueste = council.get_decisions_by_ids([did for did, _, _ in liste[:3]])
    return {
        "name": stadtthema.name,
        "description": stadtthema.description,
        "matches": len(liste),
        "matches_capped": False,
        "matches_12m": sum(1 for _, _, datum in liste if datum >= grenze),
        "parts": [],
        "examples": [(d.get("title") or "").strip() for d in neueste if d.get("title")][:2],
        "verdict": "belegt",
        "is_council_topic": True,
        "reason": "",
        "vague": False,
        "hint": "",
        "suggestion": "",
    }


@router.post("/describe")
def describe_topic(
    body: TopicDescribeIn,
    request: Request,
    user: dict = Depends(require_active),
    council: CouncilStore = Depends(get_council_store),
) -> TopicDescription:
    """Design 26a / RL-U17: aus einem Themen-*Namen* eine Beschreibung machen.

    Der Nutzer tippt nur „Cäcilienbrücke". Wir suchen die Beschlüsse dazu und
    lassen daraus einen präzisen Satz formulieren — das ist der Text, an dem der
    Themen-Wächter später jeden neuen Beschluss misst, also lohnt die Mühe.

    Nichts hier blockiert: Wer keinen Rats-Bezug hat oder zu vage schreibt,
    bekommt einen Hinweis und darf trotzdem speichern. Der Endpunkt urteilt,
    er verbietet nicht.

    A question instead of a name is turned into the name of its subject; the
    ``name`` in the answer is then another one than in the request.

    Mit ``description`` im Body wird zusätzlich die (bis 26a brachliegende)
    Vagheits-Prüfung auf den selbst getippten Text angewandt.

    ``matches``/``matches_capped`` zählen nach derselben Definition wie die
    Themen-Karte (s. Modul-Kopf), nur eben auf den Text, der gerade im Feld
    steht: Wer die Beschreibung ändert, soll vorher sehen, was das mit der
    Trefferliste macht. Vorher lief hier eine eigene Suche mit eigener
    Schwelle und einem Deckel von 12 — daher stand unter jedem breiten Thema
    „12 Beschlüsse", während die Karte „40+" sagte.

    **Ein unverändertes Stadtthema** (Name und Beschreibung wie an der Kachel)
    kommt ohne Modell zurück: dieselbe Liste wie an der Kachel, dazu
    ``matches_12m`` im Zählfenster der Kachel. Die Vagheits-Prüfung läuft
    dort nicht — sie nannte unsere eigenen, bewusst als Interessen gebauten
    Themen „zu unkonkret" (Tims Befund 08.11.2026). Wer die Beschreibung
    ändert, hat ein eigenes Thema, und dann prüft sie wie immer.
    """
    from council import city_topics

    stadtthema = (city_topics.zu_thema(body.name, body.description)
                  if (body.description or "").strip() else None)
    if stadtthema is not None:
        return _stadtthema_beschreiben(council, stadtthema)

    topic_describe_limiter.check(request)
    from council import topic_intel

    name = body.name.strip()
    own = (body.description or "").strip()
    parts = topic_intel.aufteilbar(body.name)
    # A question where the name belongs ("Daraus ein Thema machen" below an
    # answer): name its subject first and describe that. The answer carries the
    # new ``name``; without one the verdict below says what is wrong.
    if not own and not parts and topic_intel.reads_like_sentence(name):
        name = topic_intel.name_from_question(name) or name
    # Gezählt wird auf „Name. Beschreibung" — die eigene, sonst die gerade
    # erzeugte —, also auf genau den Text, den das Anlegen speichert und
    # ``_erstabgleich`` nachrechnet. Bis 11/2026 zählte das Anlegen auf den
    # Namen allein; „Entlastungsstraße" kam so auf 0 und als Thema auf 6.
    result = topic_intel.analyse(council, name, own)
    # Vagheit nur für selbst geschriebene Texte: Was wir selbst erzeugt haben,
    # ist per Konstruktion aus Beschlüssen abgeleitet und damit konkret.
    check = topic_intel.check_vagueness(name, own) if own else {"vague": False, "hint": "", "suggestion": ""}
    return {
        "name": name,
        "description": result["description"],
        "matches": result["matches"],
        "matches_capped": result["matches_capped"],
        # Eine Liste in einem Feld ist ein Bedienfehler, den das Produkt
        # bisher stillschweigend annahm (s. topic_intel.aufteilbar).
        "parts": parts,
        "examples": result["examples"],
        "verdict": result["verdict"],
        "is_council_topic": result["is_council_topic"],
        "reason": result["reason"],
        # Dasselbe Fenster wie ``hits_12m`` an der Themenzeile — fehlt nur,
        # wenn der Cross-Encoder gerade nicht zählen konnte.
        **({"matches_12m": result["matches_12m"]} if "matches_12m" in result else {}),
        **check,
    }


@router.post("", response_model=TopicOut, status_code=status.HTTP_201_CREATED)
def add_topic(
    body: TopicCreateIn,
    request: Request,
    background: BackgroundTasks,
    user: dict = Depends(require_active),
    store: Store = Depends(get_store),
    council: CouncilStore = Depends(get_council_store),
) -> TopicOut:
    # Struktur-Prüfung auch hier, nicht nur im Formular: Die Themen-Beschreibung
    # wandert später in den Wächter-Prompt, ein als „Thema" getarnter Befehl wäre
    # also eine Prompt-Injection mit Umweg. Die Prüfung ist deterministisch und
    # braucht kein LLM — sie greift daher auch bei einem direkten API-Aufruf.
    from council import topic_intel

    if topic_intel.looks_like_instruction(body.name):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "Ein Thema ist eine Sache, kein ganzer Satz — etwa „Cäcilienbrücke“ "
            "oder „Grundschule Krusenbusch“.",
        )
    if body.describe and not body.description.strip():
        return _add_and_describe(request, background, user["id"], store, body.name.strip())
    if not body.description:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Die Beschreibung fehlt.")
    if existing := _topic_named(store, user["id"], body.name):
        # Doppelt getippt oder schon gemerkt: Zwei gleiche Themen meldeten
        # alles zweimal, und „Bescheid aus“ löschte nur eines davon.
        return _stored_topic(store, council, user["id"], existing)
    # Erst die billige Struktur-Prüfung, dann die Bremse: Ein abgelehnter Satz
    # hat keine Rechnung ausgelöst und soll auch kein Kontingent kosten. Ein
    # Stadtthema kostet ebenfalls nichts (s. ``_erstabgleich``) — sonst hielte
    # die Bremse ausgerechnet die Kacheln auf, die man im Assistenten in
    # schneller Folge anklickt.
    from council import city_topics

    stadtthema = city_topics.zu_thema(body.name, body.description) is not None
    if not stadtthema:
        topic_match_limiter.check(request)
    t = store.add_topic(user["id"], body.name, body.description)
    if not stadtthema and _ist_ortsbereich(council, t.name):
        # Ein Viertel wird auf der Tafel, im Assistenten und in der App gemerkt
        # — keine dieser Stellen zeigt die Trefferzahl. Also nicht auf den
        # Cross-Encoder warten (s. ``_erstabgleich_danach``); ``matched=False``
        # heißt für jeden Client „wird noch gezählt“.
        background.add_task(_erstabgleich_danach, user["id"], t.id)
        count, gedeckelt, abgeglichen = 0, False, False
    else:
        count, gedeckelt, abgeglichen = _erstabgleich(store, council, t, user["id"])
    # Der Haken, an dem alles Weitere hängt: Ohne ein Thema (oder ein Gremium)
    # hat das Produkt keinen Anlass, sich je wieder zu melden. Deshalb ist das
    # Anlegen ein eigenes Ereignis und nicht nur eine Zeile in `topics`.
    store.record_activity(user["id"], "topic_created", client_kind(request))
    return TopicOut(id=t.id, name=t.name, description=t.description, created_at=t.created_at,
                    decision_count=count, decision_count_capped=gedeckelt, matched=abgeglichen)


def _topic_named(store: Store, owner_id: int, name: str) -> TopicRow | None:
    wanted = name.strip().casefold()
    return next((t for t in store.get_topics(owner_id) if t.name.strip().casefold() == wanted), None)


def _stored_topic(store: Store, council: CouncilStore, owner_id: int, t: TopicRow) -> TopicOut:
    """A topic with the hits as they are stored, counted the way
    ``list_topics`` does it."""
    caps = store.topic_match_caps(owner_id)
    ids = [m["decision_id"] for m in store.get_topic_decision_matches(t.id)]
    return TopicOut(id=t.id, name=t.name, description=t.description, created_at=t.created_at,
                    decision_count=len(council.get_decisions_by_ids(ids)) if ids else 0,
                    decision_count_capped=caps.get(t.id, False), matched=t.id in caps)


def _add_and_describe(request: Request, background: BackgroundTasks, owner_id: int,
                      store: Store, name: str) -> TopicOut:
    """The topic stands at once, description and hits follow after the answer.
    ``matched=False`` tells every client "still counting". A name the account
    already has comes back as it is — a bell knows no second topic."""
    t = _topic_named(store, owner_id, name)
    if t is None:
        topic_match_limiter.check(request)
        t = store.add_topic(owner_id, name, plain_description(name))
        background.add_task(describe_and_match, owner_id, t.id, name)
        store.record_activity(owner_id, "topic_created", client_kind(request))
    return TopicOut(id=t.id, name=t.name, description=t.description, created_at=t.created_at)


@router.delete("/{topic_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_topic(topic_id: int, user: dict = Depends(require_active), store: Store = Depends(get_store)) -> None:
    _own_topic(store, user["id"], topic_id)
    store.delete_topic(topic_id)


@router.put("/{topic_id}", response_model=TopicOut)
def update_topic(
    topic_id: int,
    body: TopicIn,
    request: Request,
    user: dict = Depends(require_active),
    store: Store = Depends(get_store),
    council: CouncilStore = Depends(get_council_store),
) -> TopicOut:
    owner_id = user["id"]
    own = _own_topic(store, owner_id, topic_id)
    other = _topic_named(store, owner_id, body.name)
    if other and other.id != topic_id and own.name.strip().casefold() != body.name.strip().casefold():
        raise HTTPException(status.HTTP_409_CONFLICT, f"Das Thema „{other.name}“ hast du schon.")
    from council import city_topics

    if city_topics.zu_thema(body.name, body.description) is None:
        topic_match_limiter.check(request)
    store.update_topic(topic_id, body.name, body.description)
    t = _own_topic(store, owner_id, topic_id)
    # Wer die Beschreibung ändert, ändert die Trefferliste — deshalb wird auch
    # hier sofort neu abgeglichen. Sonst zeigte das Blatt beim Tippen eine
    # Vorschau, und die Karte behielt bis Sonntag die Zahl zum alten Text.
    count, gedeckelt, abgeglichen = _erstabgleich(store, council, t, owner_id)
    caps = store.topic_match_caps(owner_id)
    if not abgeglichen:
        # Rechnung ausgefallen: Der gespeicherte Stand steht unberührt weiter
        # und wird gezählt wie in list_topics — inklusive Existenzprüfung, damit
        # die Karte keine Treffer verspricht, die „alle ansehen" nicht liefert.
        ids = [m["decision_id"] for m in store.get_topic_decision_matches(topic_id)]
        count = len(council.get_decisions_by_ids(ids)) if ids else 0
        gedeckelt = caps.get(topic_id, False)
    return TopicOut(
        id=t.id,
        name=t.name,
        description=t.description,
        created_at=t.created_at,
        decision_count=count,
        decision_count_capped=gedeckelt,
        matched=abgeglichen or topic_id in caps,
    )


def new_topic_decisions(store: Store, council: CouncilStore, owner_id: int) -> list[tuple[dict, list[int]]]:
    """What is new for the account since the last look at the overview: the
    decisions, latest first, each with the topics it matched.

    One count for the menu and for „Heute". A decision that matches two topics
    is one new thing, and one that no longer exists (re-reading the minutes
    gives new ids) is none: the number promised rows nobody could open. Nor is
    an old decision that was only read again (``_is_news``)."""
    topics_of: dict[int, list[int]] = {}
    for topic_id, decision_id in store.new_hits_since_overview(owner_id):
        topics_of.setdefault(decision_id, []).append(topic_id)
    rows = [d for d in council.get_decisions_by_ids(list(topics_of)) if _is_news(d)]
    rows.sort(key=lambda d: (d["session_date"] or "", d["id"]), reverse=True)
    return [(d, topics_of[d["id"]]) for d in rows]


@router.get("/unread-count")
def unread_count(user: dict = Depends(require_active), store: Store = Depends(get_store),
                 council: CouncilStore = Depends(get_council_store)) -> UnreadTopicHits:
    """RL-903: der Zähler an „Meine Themen" (Seitenleiste und Punkt in der
    Tab-Leiste) — Treffer, die seit dem letzten Blick auf die Übersicht
    dazugekommen sind. Die Bubble kündigt Neues an; wer nachgesehen hat, soll
    sie nicht erst durch Öffnen jedes einzelnen Themas loswerden (Tims Wunsch
    18.08.). Welches Thema neue Treffer hat, sagt weiter das „n neu" dort."""
    return {"total": len(new_topic_decisions(store, council, user["id"]))}


@router.post("/overview-seen")
def uebersicht_gesehen(user: dict = Depends(require_active),
                       store: Store = Depends(get_store)) -> OverviewSeen:
    """Die Themen-Übersicht wurde geöffnet — ab jetzt zählt für die Bubble
    nur noch, was danach dazukommt. Ältere App-Versionen rufen das nie auf;
    für sie bleibt es beim bisherigen Verhalten."""
    return {"ok": True, "previous": store.topics_uebersicht_gesehen(user["id"])}


@router.post("/overview-seen/undo")
def overview_unseen(previous: datetime | None = None, user: dict = Depends(require_active),
                    store: Store = Depends(get_store)) -> Ok:
    """Takes the last look back: the hits it silenced count as new again.
    ``previous`` is what ``POST /topics/overview-seen`` answered."""
    if previous and previous.tzinfo is None:
        raise HTTPException(422, "Der Zeitpunkt braucht eine Zeitzone.")
    store.topics_overview_unseen(
        user["id"], previous.astimezone(UTC).isoformat(timespec="seconds") if previous else None)
    return {"ok": True}


@router.post("/{topic_id}/seen")
def mark_seen(
    topic_id: int,
    body: TopicSeenIn | None = None,
    user: dict = Depends(require_active),
    store: Store = Depends(get_store),
) -> MarkedHits:
    """RL-903: Treffer eines Themas als gesehen markieren.

    Ohne ``decision_id`` alle — das ist der Weg über „alle ansehen" und über
    das „n neue"-Abzeichen, das sich selbst wegräumt. MIT ``decision_id`` nur
    dieser eine: Seit dem 28.08.2026 stehen die Treffer direkt auf der Karte,
    wer einen anklickt, hat genau den gelesen und keinen anderen — aus „2
    neue" wird dann „1 neuer" (Tims Wunsch).

    Der Body ist optional, damit ältere App-Versionen, die nur ``{}`` senden,
    unverändert alles markieren.
    """
    _own_topic(store, user["id"], topic_id)
    if body is not None and body.decision_id is not None:
        return {"marked": int(store.mark_topic_hit_seen(user["id"], topic_id, body.decision_id))}
    return {"marked": store.mark_topic_hits_seen(user["id"], topic_id)}


@router.post("/decisions/{decision_id}/seen")
def mark_decision_seen(
    decision_id: int,
    user: dict = Depends(require_active),
    store: Store = Depends(get_store),
) -> MarkedHits:
    """Ein Heute-Treffer wird in allen passenden EIGENEN Themen gelesen.

    Das Widget fasst gleiche Beschlüsse zusammen. Die Gelesen-Marke muss
    dieselbe Menge treffen, sonst taucht derselbe Beschluss erneut auf.
    """
    return {"marked": store.mark_decision_hits_seen(user["id"], decision_id)}


@router.get("/latest-hits")
def latest_hits(
    limit: int = Query(2, ge=1, le=10),
    unread_only: bool = False,
    user: dict = Depends(require_active),
    store: Store = Depends(get_store),
    council: CouncilStore = Depends(get_council_store),
) -> TopicHitList:
    """Die jüngsten Beschluss-Treffer über ALLE Themen des Kontos — für die
    „Neu zu deinen Themen"-Karte im Heute-Briefing (RL-401). Vor der
    {topic_id}-Route registriert, damit „latest-hits" nicht als ID parst.

    Dieselbe Menge wie die Themen-Karten (``list_topics``): alle Treffer,
    nach Sitzungsdatum. Bis 09/2026 nahm die Route je Thema nur die zehn
    BESTBEWERTETEN Treffer und sortierte erst die nach Datum — „neu" hieß
    damit „das Jüngste unter den Passendsten", und die Karte konnte einen
    Beschluss verschweigen, den die Themen-Seite als jüngsten führte.

    Ein Beschluss, der zu mehreren Themen passt, steht einmal da — mit dem
    Thema, in dem er noch ungelesen ist, falls es eines gibt.
    """
    owner_id = user["id"]
    topics = store.get_topics(owner_id)
    wanted = [(t, m["decision_id"]) for t in topics for m in store.get_topic_decision_matches(t.id)]
    by_id = {d["id"]: d for d in council.get_decisions_by_ids([d_id for _, d_id in wanted])}
    unseen = _new_ids(store, owner_id, by_id)
    rows: list[TopicHit] = [
        {"topic_id": t.id, "topic_name": t.name, "id": d["id"], "title": (d["title"] or "").strip(),
         "committee": d["committee"], "session_date": d["session_date"],
         "outcome": d.get("outcome"), "summary": d.get("summary") or None,
         "is_new": d["id"] in unseen.get(t.id, set())}
        for t, d_id in wanted if (d := by_id.get(d_id))
    ]
    # Jüngste zuerst; bei gleichem Beschluss gewinnt die ungelesene Zeile
    # den Doppel-Abgleich unten, damit der Punkt nicht am Thema hängt.
    rows.sort(key=lambda r: (r["session_date"] or "", r["is_new"]), reverse=True)
    seen: set[int] = set()
    out = [r for r in rows if not (r["id"] in seen or seen.add(r["id"]))]
    unread = [r for r in out if r["is_new"]]
    return {
        # Vor dem Limit filtern: Auch ein älterer ungelesener Treffer soll
        # auftauchen, wenn neuere Beschlüsse schon bekannt sind.
        "hits": (unread if unread_only else out)[:limit],
        "topic_count": len(topics),
        "total": len(out),
        # Dieselbe Zählung wie die „n neue"-Abzeichen der Themen-Karten.
        "unread_total": sum(len(ids) for ids in unseen.values()),
        "unread_decisions": len(unread),
    }


@router.get("/{topic_id}/decisions")
def topic_decisions(
    topic_id: int,
    user: dict = Depends(require_active),
    store: Store = Depends(get_store),
    council: CouncilStore = Depends(get_council_store),
) -> TopicDecisions:
    """Council decisions matched to this topic (semantic), best first.

    Dieselbe Menge, die die Karte zählt und ``/council/decisions?topic=…``
    anzeigt — ungefiltert und ohne eigenen Deckel. Wer hier filtert, baut die
    vierte Zahl.
    """
    owner_id = user["id"]
    _own_topic(store, owner_id, topic_id)
    matches = store.get_topic_decision_matches(topic_id)
    score_by = {m["decision_id"]: m["score"] for m in matches}
    decisions = council.get_decisions_by_ids([m["decision_id"] for m in matches])
    return {
        "decisions": [
            {
                "id": d["id"],
                "title": d["title"],
                "committee": d["committee"],
                "session_date": d["session_date"],
                "policy_field": d["policy_field"],
                "outcome": d["outcome"],
                "score": score_by.get(d["id"], 0.0),
            }
            for d in decisions
        ]
    }


# ---- committee subscriptions ----
sub_router = APIRouter(prefix="/api/subscriptions", tags=["subscriptions"])


@sub_router.get("")
def list_subscriptions(user: dict = Depends(require_active), store: Store = Depends(get_store)) -> Subscriptions:
    return {"subscriptions": store.get_subscriptions(user["id"])}


@sub_router.post("", status_code=status.HTTP_201_CREATED)
def subscribe(body: SubscriptionIn, user: dict = Depends(require_active), store: Store = Depends(get_store)) -> SubscriptionSet:
    # The app may still offer a former name; it would never match a session.
    name = RENAMED.get(body.committee_name, body.committee_name)
    ok = store.subscribe(user["id"], name)
    return {"subscribed": ok, "committee_name": name}


@sub_router.delete("")
def unsubscribe(body: SubscriptionIn, user: dict = Depends(require_active), store: Store = Depends(get_store)) -> SubscriptionRemoved:
    ok = store.unsubscribe(user["id"], body.committee_name)
    return {"unsubscribed": ok, "committee_name": body.committee_name}
