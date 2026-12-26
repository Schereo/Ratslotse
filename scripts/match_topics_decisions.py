#!/usr/bin/env python3
"""Match each user topic to the council decisions that are actually ABOUT it.

Für jedes Thema sucht der Lauf Kandidaten wie die KI-Frage (``hybrid_search``:
Vektor ∪ Vorlagen-Chunks ∪ BM25) und lässt sie vom Cross-Encoder bewerten.
Gespeichert wird in ``council_topic_matches``, was die Relevanzschwelle
schafft — nicht die ersten n einer nach Ähnlichkeit sortierten Liste. Re-run
after embed_decisions.py (the weekly enrich cron does both). fastembed is
needed (not a web dependency)::

    pip install fastembed
    python scripts/match_topics_decisions.py --schwelle -1.0 --top-k 40

Die Definition selbst („welcher Beschluss gehört zu diesem Thema") steht seit
dem 16.08.2026 nicht mehr hier, sondern in ``council.topic_intel.treffer`` —
das Bearbeiten-Blatt im Web rechnet damit vorab dasselbe aus. Vorher hatte es
eine eigene Suche mit eigener Schwelle und eigenem Deckel und zeigte deshalb
zu demselben Thema eine andere Zahl als die Themen-Karte.

Warum nicht mehr der reine Bi-Encoder mit Mindest-Cosinus: Am Bestand
gemessen (15.08.2026, 32 echte Themen) lagen ALLE 60 besten Kandidaten JEDES
Themas über der alten Schwelle 0.45 — sie hat nie etwas verworfen, und jedes
Thema bekam exakt ``--top-k`` Treffer. Die Zahl auf der Themen-Karte war
damit der Deckel, nicht der Befund. Der Grund ist bekannt (siehe
``council/embeddings.KONTEXT_RERANK_MIN``): Bi-Encoder-Cosines trennen
amtliche Kurztexte nicht, und ihr absolutes Niveau hängt am Thema (Bestwert
0.62 bei „Alte Fleiwa" gegen 0.88 bei „Stadion Oldenburg") — eine feste
Cosinus-Schwelle kann es also gar nicht geben. Der Cross-Encoder trennt mit
über einem Logit-Punkt Abstand, und dieselbe Suche findet obendrein die
Treffer, die der Vektor allein verfehlte („Vorstellung IQON" stand in keiner
der 60 besten Vektor-Kandidaten des Themas IQON, per BM25 steht es auf Platz 1).

Gemeldet wird nur, was **aktuell** ist: Ein Treffer wandert immer in die Liste
und in den Zähler, eine Mail löst er aber nur aus, wenn seine Sitzung höchstens
90 Tage zurückliegt und ihr Protokoll gerade erst angekommen ist
(``topic_intel.meldestichtage``). Sonst verschickt der Lauf Post über
Beschlüsse von 2019, sobald ein Nachlauf sie einspielt oder sie erstmals über
die Relevanzschwelle rutschen — siehe ``_notify_new_matches``.

Nach einer Neu-Extraktion der Beschlüsse einmal mit ``--ohne-meldungen``
laufen lassen: Die gespeicherten Verweise zeigen dann auf gelöschte IDs, der
Lauf legt sie neu an — und ohne den Schalter hielte er das für lauter neue
Beschlüsse und meldete sie allen Konten.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")

from council import city_topics  # noqa: E402
from council.store import CouncilStore  # noqa: E402
from council.topic_intel import DECKEL, SCHWELLE, meldestichtage, treffer  # noqa: E402
from kern.store import Store  # noqa: E402

RATSLOTSE_DB = ROOT / "data" / "ratslotse.sqlite"
COUNCIL_DB = ROOT / "data" / "council.sqlite"
RERANK_CACHE_DB = Path(os.environ.get("RERANK_CACHE_DB") or ROOT / "data" / "rerank_cache.sqlite")


def _notify_new_matches(ratslotse, council, owner_id: int,
                        themen: list[tuple[str, list[int]]], *,
                        stichtage: tuple[str, str]) -> int:
    """EIN Brief je Konto und Wochenlauf — über alle Themen mit neuen Treffern
    (Tims Wunsch 06.09.2026: „mach den Themen-Abgleich auch als Schubbrief").
    Vorher war es eine Meldung je Thema; bei fünf Themen fünf Mails, die die
    Tagesgrenze zu einem strukturlosen Bündel machte. Jetzt baut
    ``council.ergebnisse.schubbrief`` denselben Brief wie der Protokoll-Import:
    je Thema eine Gruppe, der Beschluss mit der größten Tragweite führt
    (COALESCE impact, importance — nicht der erste oder kurioseste), der Rest
    als Liste. Tap öffnet die Themen-Trefferliste.

    Geht über die Warteschlange (``notify.einreihen``), nicht direkt über
    ``deliver_message``. Vorher tat es das — und stand damit als einziger Anlass
    außerhalb aller Grenzen aus Design 30a: Es kam auch dann an, wenn jemand
    „Ergebnisse zu meinen Themen" abgeschaltet oder Benachrichtigungen ganz
    ausgestellt hatte, es zählte nicht gegen die zwei am Tag, und es hätte
    mitten in der Nachtruhe klingeln können.

    Der Anlass ist **N3**: „Der Rat hat zu deinem Thema entschieden." Dass der
    Treffer hier aus dem Ähnlichkeitsabgleich stammt statt aus dem Protokoll
    einer abonnierten Sitzung, ist eine Frage der Herkunft, nicht der Bedeutung
    — für die Person ist es dieselbe Nachricht und gehört unter denselben
    Schalter. Anders als der Protokoll-Brief darf dieser nie an der
    Tagesgrenze vorbei: Ein Treffer kann fünf Monate alt sein.

    ``themen``: ``[(themenname, [decision_id, …])]`` — je Thema die Beschlüsse,
    die letzte Woche noch nicht in der Trefferliste standen.

    ``stichtage`` (aus ``topic_intel.meldestichtage``) ist der Alters-Riegel:
    Gemeldet wird nur, was jüngst getagt hat UND dessen Protokoll gerade erst
    angekommen ist. „Neu" heißt hier nämlich bloß „stand letzte Woche
    noch nicht in der Trefferliste" — und das trifft auch uralte Beschlüsse, die
    erst jetzt über die Relevanzschwelle rutschen. Am 30.08.2026 ging so eine
    Mail zum Thema „Grundschule Krusenbusch" raus, deren Beschluss vom
    **07.03.2023** stammte: Er stand im BM25-Fenster auf Rang 44 von 45 und kam
    mit −0,985 gegen die Schwelle −1,0 durch, weil die Vorlage Krusenbusch in
    einer Aufzählung aller Grundschulen nennt. Als Treffer ist das in Ordnung —
    er bleibt in der Liste und im Zähler stehen. Als Post ist es das nicht
    (Tim: „über die Mail würde ich immer nur über aktuelle Beschlüsse
    informieren").

    Bis 28.09.2026 prüfte der Riegel nur das Sitzungsdatum (sechs Monate), und
    der Sitzungs-Nachlauf vom 23.09. schob Beschlüsse vom Juni als Neuigkeit
    durch — die Begründung steht bei ``meldestichtage``.

    Der Riegel ist Pflichtargument, kein Vorgabewert: Wer diese Funktion neu
    aufruft, soll die Grenze bewusst setzen — ein vergessener Wert wäre genau
    die Mail, die es hier abzustellen galt.
    """
    from kern import notify
    from council.ergebnisse import ANLASS_ABGLEICH, already_reported, kurztitel, schubbrief

    if not ratslotse.get_web_user_by_id(owner_id):
        return 0                      # Konto zwischenzeitlich gelöscht
    gruppen = []
    gesehen: set[int] = set()
    for topic_name, new_ids in themen:
        # get_decision liefert d.* (impact/importance/amount_eur) — die schlanke
        # Batch-Query der QA-Zitate kennt diese Spalten nicht.
        decisions = [d for d in (council.get_decision(i) for i in new_ids) if d]
        # Ohne Sitzungsdatum oder Protokoll-Eingang lieber schweigen — kein
        # Grund, jemanden zu wecken. Ein Beschluss, der zu zwei Themen passt,
        # steht beim ersten.
        aktuell = council.meldewuerdige_beschluss_ids(
            new_ids, sitzung_seit=stichtage[0], protokoll_seit=stichtage[1])
        decisions = [d for d in decisions if d["id"] in aktuell and d["id"] not in gesehen]
        # What the result notice after the minutes import already told them.
        reported = already_reported(council, ratslotse, owner_id, decisions)
        decisions = [d for d in decisions if d["id"] not in reported]
        if not decisions:
            continue
        gesehen.update(d["id"] for d in decisions)
        decisions.sort(key=lambda d: (d.get("impact") if d.get("impact") is not None
                                      else (d.get("importance") or 0)), reverse=True)
        name = " ".join(str(topic_name or "").split())[:80] or "Dein Thema"
        gruppen.append({"name": name, "beschluesse": decisions})
    if not gruppen:
        return 0
    betreff, body, ziel, push, wichtig = schubbrief(
        gruppen, [], [], anlass=ANLASS_ABGLEICH,
        titel=kurztitel(council, [d for g in gruppen for d in g["beschluesse"]]))
    return 1 if notify.einreihen(ratslotse, owner_id, notify.N3_ERGEBNIS, betreff, body, ziel,
                                 push_text=push, wichtig=wichtig) else 0


def process(top_k: int = DECKEL, threshold: float = SCHWELLE, *, ohne_meldungen: bool = False) -> dict:
    from council import embeddings
    from council.rerank_cache import RerankCache

    ratslotse = Store(RATSLOTSE_DB)
    council = CouncilStore(COUNCIL_DB)
    try:
        with RerankCache(RERANK_CACHE_DB) as rcache, embeddings.use_persistent_rerank_cache(rcache):
            # WER schon mal hingesehen hat, muss ZUERST feststehen — vor dem
            # Aufräumen. Genau nach einer Neu-Extraktion, wenn dieser Lauf am
            # nötigsten ist, zeigen ALLE Gelesen-Marken auf tote IDs; der Purge
            # räumt sie also restlos weg, und danach sähe jedes Thema aus wie eines,
            # das noch nie jemand geöffnet hat.
            gesehen_vorher = ratslotse.topics_mit_gelesen_stand() if ohne_meldungen else set()

            # Aufräumen: Verweise auf Beschlüsse, die es nicht mehr gibt, machen
            # aus jedem Zähler ein Versprechen, das die Suche nicht hält.
            gueltige = {r["id"] for r in council._conn.execute("SELECT id FROM council_decisions")}
            verwaist = ratslotse.purge_stale_topic_matches(gueltige)
            if verwaist:
                print(f"  {verwaist} tote Beschluss-Verweise entfernt "
                      f"(Treffer und Gelesen-Marken)")

            # Einmal je Lauf gerechnet, damit ein Lauf über Mitternacht nicht in der
            # Mitte die Grenze verschiebt.
            stichtage = meldestichtage()

            # Die Stadtthemen zuerst: ihre Liste (Muster ∪ semantisch) liegt danach
            # in der Rats-DB, und die Kachel im Assistenten, das Anlegen und die
            # Themen unten lesen alle dieselbe (``council.city_topics``). Wirft
            # ohne Cross-Encoder wie ``treffer`` — dann bleibt die von letzter Woche.
            stadtthemen = city_topics.abgleichen(council)
            print(f"  Stadtthemen abgeglichen: {sum(stadtthemen.values())} Treffer "
                  f"in {len(stadtthemen)} Themen")
            texte = council.decision_texts_dated()
            gespeichert = council.city_topic_decisions()

            by_owner = ratslotse.get_all_owner_topics()  # {owner_id: [TopicRow]}
            n_topics = sum(len(v) for v in by_owner.values())
            total = 0
            notified = 0
            gedeckelte = 0
            for owner_id, topics in by_owner.items():
                # Read before anything is saved: saving writes the row that says
                # "matched before".
                matched_before = set(ratslotse.topic_match_caps(owner_id))
                # Neue Treffer je Thema einsammeln — EIN Brief je Konto am Ende.
                neu_je_thema: list[tuple[str, list[int]]] = []
                for t in topics:
                    # RL-U15 (13a-D): „neu" = Diff gegen den letzten Lauf. Beim
                    # allerersten Matching eines Themas wird nicht gepusht (der
                    # „Neu"-Zähler in der App zeigt die Erst-Treffer ohnehin).
                    # Creating a topic matches it right away, so "first matching"
                    # is the missing meta row, not an empty list: a topic without
                    # any hit was matched, and its first decision is the very one
                    # the card promises to announce.
                    old_ids = {m["decision_id"] for m in ratslotse.get_topic_decision_matches(t.id)}
                    name = (t.name or "").strip()
                    text = f"{name}. {t.description}".strip()
                    # Ein unverändertes Stadtthema bekommt die Liste seiner Kachel,
                    # ohne Deckel — sonst hieße es nach dem Anlegen „55" und am
                    # Sonntag „40+", und eine neue Zeile darin bliebe ohne Meldung.
                    stadtthema = city_topics.zu_thema(t.name, t.description)
                    if stadtthema is not None:
                        hits = [(did, score) for did, score, _ in city_topics.treffer(
                            council, stadtthema, texte=texte, gespeichert=gespeichert)]
                        gedeckelt, kandidaten = False, len(hits)
                    else:
                        # Bricht der Cross-Encoder weg, wirft `treffer` — und der
                        # Lauf endet, statt Rauschen zu speichern. Die Treffer von
                        # letzter Woche sind besser als frisches Rauschen.
                        hits, gedeckelt, kandidaten = treffer(council, name, text,
                                                              deckel=top_k, schwelle=threshold)
                    # als_neu=False im Reparaturlauf: Die neu angelegten Zeilen
                    # dürfen nicht als Treffer dieser Woche gelten — sonst holt der
                    # Wochenüberblick nach, was die abgeschalteten Meldungen gerade
                    # verhindert haben.
                    ratslotse.save_topic_decision_matches(t.id, owner_id, hits,
                                                    gedeckelt=gedeckelt, kandidaten=kandidaten,
                                                    als_neu=not ohne_meldungen)
                    total += len(hits)
                    gedeckelte += 1 if gedeckelt else 0
                    # Ein Reparaturlauf ist keine Neuigkeit: Dieselben Beschlüsse
                    # tragen nach einer Neu-Extraktion neue IDs, also gälte jeder
                    # Treffer wieder als ungelesen. Wer die Liste schon einmal
                    # geöffnet hatte, bekommt sie deshalb wieder als gelesen
                    # zurück — sonst leuchtet bei JEDEM Thema wieder „n neu",
                    # obwohl der Rat nichts entschieden hat.
                    if ohne_meldungen and t.id in gesehen_vorher:
                        ratslotse.mark_topic_hits_seen(owner_id, t.id)
                    new_ids = [int(did) for did, _ in hits if int(did) not in old_ids]
                    if new_ids and t.id in matched_before and not ohne_meldungen:
                        neu_je_thema.append((t.name, new_ids))
                if neu_je_thema:
                    notified += _notify_new_matches(ratslotse, council, owner_id, neu_je_thema,
                                                    stichtage=stichtage)
            # Eingereiht ist nicht zugestellt: Ohne diesen Aufruf läge alles bis zum
            # nächsten Cron-Job (7 Uhr) still. Die Nachtruhe verschiebt ohnehin, was
            # jetzt nicht raus darf — dieser Lauf startet sonntags um 3 Uhr.
            from kern import notify

            zugestellt = notify.zustellen(ratslotse)
            pruned = rcache.prune()
            return {"topics": n_topics, "matches": total, "notified": notified,
                    "gedeckelt": gedeckelte, "zugestellt": zugestellt,
                    "stadtthemen_treffer": sum(stadtthemen.values()),
                    "rerank_hits": rcache.hits, "rerank_misses": rcache.misses,
                    "rerank_pruned": pruned}
    finally:
        ratslotse.close()
        council.close()


def main() -> int:
    os.environ.setdefault("ML_CALLER", "cron")
    ap = argparse.ArgumentParser(description=__doc__)
    # Der Deckel entscheidet nicht mehr, WAS ein Treffer ist — das tut die
    # Schwelle — sondern nur noch, wie viel je Thema gespeichert wird. Bei
    # breiten Themen („Fliegerhorst": 198 Beschlüsse im Bestand) greift er,
    # und dann sagt die Themen-Karte „40+" statt einer erfundenen Endzahl.
    ap.add_argument("--top-k", type=int, default=DECKEL)
    ap.add_argument("--schwelle", "--threshold", type=float, default=SCHWELLE,
                    dest="schwelle",
                    help="Mindest-Relevanz (Cross-Encoder-Logit), Vorgabe %(default)s")
    # Für Reparaturläufe: Nach einer Neu-Extraktion sind ALLE gespeicherten
    # Treffer neu — ohne diesen Schalter bekäme jedes Konto für jedes Thema
    # eine Meldung UND einen „n neu"-Zähler, obwohl der Rat nichts Neues
    # entschieden hat.
    ap.add_argument("--ohne-meldungen", action="store_true",
                    help="Treffer neu berechnen, ohne zu benachrichtigen — und "
                         "ohne schon gelesene Listen wieder auf ungelesen zu setzen")
    args = ap.parse_args()
    st = process(args.top_k, args.schwelle, ohne_meldungen=args.ohne_meldungen)
    print(f"=== done: {st['matches']} decision matches across {st['topics']} topic(s), "
          f"{st['gedeckelt']} gedeckelt "
          f"(rerank cache: {st['rerank_hits']} hits, {st['rerank_misses']} misses, "
          f"{st['rerank_pruned']} pruned) ===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
