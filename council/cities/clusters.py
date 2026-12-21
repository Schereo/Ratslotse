"""Dieselbe Idee in mehreren Städten — als Menge, nicht als Kantenpaar.

**Warum das der stärkste Befund ist, den der Speicher hergeben kann.** Ein
einzelnes „Osnabrück hat X beschlossen, Oldenburg nicht" ist eine Beobachtung.
„Vier von sechs Städten haben X, Oldenburg nicht" ist ein Argument — und es
filtert Lokalkolorit von selbst weg: Eine Initiative, die nur in
Sachsen-Anhalt existiert, findet keine zweite Stadt.

**Warum die Instrument-Texte dafür nicht reichen.** Sie sind Freitext, und
Freitext trifft sich nicht: Von 1.461 verschiedenen Instrument-Texten im
Bestand waren am 08.09.2026 **fünf** wortgleich in zwei Städten.
„Zweckentfremdungssatzung erlassen" steht siebenmal so da — und „Satzung gegen
Zweckentfremdung von Wohnraum" daneben, ungezählt. Es braucht also einen
Vektor, keinen Vergleich.

**Warum nicht der Papier-Vektor.** Der trägt den ganzen Text: Ortsnamen,
Datum, Antragsteller, Verwaltungsprosa. Für „ist das dieselbe Idee?" ist all
das Rauschen. Eingebettet wird deshalb nur, was die Einordnung als die IDEE
bezeichnet hat — Instrument plus Zusammenfassung, sonst nichts.

**Warum Oldenburg mitgeclustert wird.** Ein Cluster mit einem Oldenburger
Mitglied ist „hat Oldenburg das schon?" **strukturell** beantwortet — nicht
als Meinung eines Modells, sondern als Nachbarschaft im selben Raum. Das ist
der zweite, unabhängige Kanal zu ``fit``, und die beiden müssen übereinstimmen.
"""
from __future__ import annotations

import logging
import os
import time
from typing import TYPE_CHECKING

from council.cities.annotators import LLM_TIMEOUT_S, USABLE
from council.cities.index import EMBED_MODEL
from council.cities.store import CitiesStore, text_hash
from kern.stopp import Stopp

if TYPE_CHECKING:
    import numpy as np

logger = logging.getLogger("council.cities.clusters")

#: Die Fassung der Cluster-Rechnung. Wie bei den Annotatoren: Eine zweite
#: Fassung liegt neben der ersten, bis die Messung entschieden hat.
CLUSTER_VERSION = "1"

#: Objektart im Vektor-Speicher. Ein IDEEN-Vektor ist etwas anderes als der
#: Vektor des Papiers, das sie trägt — deshalb ein eigener ``object_kind``
#: und keine zweite Tabelle.
IDEA_KIND = "idea"

#: Ab welcher Nähe zwei Ideen dieselbe sind. **Gemessen**, nicht geschätzt
#: (``scripts/cities_cluster_bericht.py --schwelle 0.74 0.78 0.82 0.86 0.90``,
#: 09.09.2026 über 5.187 Ideen):
#:
#: | Schwelle | Cluster | größter | ≥ 2 Städte | ohne Oldenburg |
#: |---|---:|---:|---:|---:|
#: | 0,74 | 367 | **2.607** | 108 | 46 |
#: | 0,78 | 546 | **1.247** | 157 | 56 |
#: | 0,82 | 606 | 190 | 163 | 60 |
#: | **0,86** | **536** | **18** | **108** | **31** |
#: | 0,90 | 335 | 12 | 37 | 9 |
#:
#: **Der größte Cluster ist der Präzisionstest.** Single linkage kettet: Unter
#: 0,82 wächst alles zu einem Klumpen zusammen — 2.607 „Ideen" in einer Menge
#: sind keine Idee mehr. Bei 0,86 ist der größte 18 Papiere groß und heißt
#: „Sportförderrichtlinien anpassen"; bei 0,90 zerfallen die Ketten, die
#: gerade das Interessante sind (die Verpackungssteuer läuft über fünf Städte
#: mit fünf verschiedenen Formulierungen).
#:
#: Höher als die 0,70 der Papier-Nachbarschaft, weil die Texte kürzer und
#: gleichförmiger sind: Zwei ganze Vorlagen erreichen 0,86 fast nie, zwei
#: Instrument-Sätze schon.
IDEA_THRESHOLD = 0.86

#: Kleiner als das ist kein Cluster, sondern ein Papier. Sie werden gar nicht
#: erst gespeichert — sonst stünden 5.000 Einzelmengen in der Tabelle und
#: jede Auswertung müsste sie wieder wegfiltern.
MIN_MITGLIEDER = 2


def idea_text(classification: dict) -> str:
    """Die Idee als Text — Instrument und Zusammenfassung, sonst nichts.

    Kein Titel, keine Stadt, kein Datum: Genau die trennen zwei Städte, die
    dasselbe tun.
    """
    instrument = (classification.get("instrument") or "").strip()
    if not instrument:
        return ""
    zusammenfassung = (classification.get("summary") or "").strip()
    return f"{instrument}. {zusammenfassung}".strip()


def embed_ideas(main: CitiesStore, model: str = EMBED_MODEL,
                batch: int = 256) -> int:
    """Ein Vektor je übertragbarer Idee — Oldenburg eingeschlossen.

    Übersprungen wird, was schon einen Vektor mit demselben Quell-Hash hat:
    Ändert die Einordnung ihr Instrument, wird neu gerechnet, sonst nicht.
    """
    from council.cities.index import _embed

    einordnung = main.annotations_for("classify", "2")
    bekannt = main.object_embedding_hashes(model, IDEA_KIND)
    offen: list[tuple[str, str, str]] = []
    for p in main.papers():
        klasse = einordnung.get(p["id"]) or {}
        if klasse.get("transfer") not in USABLE:
            continue
        text = idea_text(klasse)
        if not text:
            continue
        h = text_hash(text)
        if bekannt.get(p["id"]) == h:
            continue
        offen.append((p["id"], text, h))

    if not offen:
        return 0
    logger.info("%s Ideen einzubetten", len(offen))
    n = 0
    for start in range(0, len(offen), batch):
        block = offen[start:start + batch]
        vektoren = _embed([t for _id, t, _h in block])
        with main.transaction():
            for i, (kennung, _text, h) in enumerate(block):
                main.put_object_embedding(IDEA_KIND, kennung, model, h,
                                          vektoren[i].tobytes())
        n += len(block)
    return n


def _gruppen(naehe: np.ndarray, schwelle: float) -> list[list[int]]:
    """Zusammenhangskomponenten über der Schwelle — Union-Find.

    **Bewusst single linkage, nicht average.** Eine Idee wandert manchmal über
    eine Kette: Osnabrücks „Mehrwegsystem erproben" liegt nah an Münsters
    „Mehrwegpfand einführen", das nah an Potsdams „Verpackungssteuer prüfen"
    liegt — die beiden Enden aber nicht aneinander. Average linkage zerschnitte
    diese Kette; genau sie ist aber die Idee, die durch die Republik läuft.

    Der Preis ist bekannt und wird gemessen: Bei zu niedriger Schwelle wächst
    alles zu einem Riesencluster zusammen. Deshalb steht in
    ``scripts/cities_cluster_bericht.py`` die Größe des größten Clusters als
    Kennzahl neben der Trefferquote.
    """
    n = naehe.shape[0]
    eltern = list(range(n))

    def wurzel(x: int) -> int:
        while eltern[x] != x:
            eltern[x] = eltern[eltern[x]]
            x = eltern[x]
        return x

    import numpy as np_

    for i in range(n):
        # Nur die obere Dreiecksmatrix: (i,j) und (j,i) sind dieselbe Kante.
        nachbarn = np_.nonzero(naehe[i, i + 1:] >= schwelle)[0]
        for versatz in nachbarn:
            j = i + 1 + int(versatz)
            wi, wj = wurzel(i), wurzel(j)
            if wi != wj:
                eltern[wj] = wi

    gruppen: dict[int, list[int]] = {}
    for i in range(n):
        gruppen.setdefault(wurzel(i), []).append(i)
    return [g for g in gruppen.values() if len(g) >= MIN_MITGLIEDER]


def _gruppen_blockweise(matrix: np.ndarray, schwelle: float,
                        block_size: int = 256) -> list[list[int]]:
    """Zusammenhangskomponenten über der Schwelle — blockweise ohne N×N-Matrix.

    Liefert exakt dieselben Komponenten in derselben ``(i, j)``-Reihenfolge wie
    ``_gruppen(matrix @ matrix.T, schwelle)``, hält aber nur je einen Block von
    ``block_size`` Zeilen im Speicher.
    """
    import numpy as np_

    n = matrix.shape[0]
    eltern = list(range(n))

    def wurzel(x: int) -> int:
        while eltern[x] != x:
            eltern[x] = eltern[eltern[x]]
            x = eltern[x]
        return x

    for start in range(0, n, block_size):
        end = min(start + block_size, n)
        block = matrix[start:end] @ matrix[start:].T
        for bi in range(end - start):
            i = start + bi
            nachbarn = np_.nonzero(block[bi, bi + 1:] >= schwelle)[0]
            for versatz in nachbarn:
                j = i + 1 + int(versatz)
                wi, wj = wurzel(i), wurzel(j)
                if wi != wj:
                    eltern[wj] = wi

    gruppen: dict[int, list[int]] = {}
    for i in range(n):
        gruppen.setdefault(wurzel(i), []).append(i)
    return [g for g in gruppen.values() if len(g) >= MIN_MITGLIEDER]


def build_clusters(main: CitiesStore, model: str = EMBED_MODEL,
                   threshold: float = IDEA_THRESHOLD,
                   version: str = CLUSTER_VERSION) -> dict:
    """Ideen zu Clustern zusammenfassen und die Fassung ersetzen.

    **Einfach-Verknüpfung, und das bleibt so — gemessen.** Sie kettet: Cluster 1
    hat 72 Mitglieder von Sportstättensanierung über Baudenkmäler bis
    Spielstraßen (Kohäsion 0,79 gegen 0,91 im Median). Der naheliegende Fix —
    innerhalb jeder Kette streng nachclustern, mittlere oder vollständige
    Verknüpfung, ohne neue Schwelle — zerlegt ihn (72 → 6). Aber genauso die
    GUTEN großen Gruppen: Wärmeplanung 33 → 13, Verpackungssteuer 25 → 14,
    Parkgebühren 50 → 8; 247 von 1.180 Gruppen zerfielen (10.09.2026). Das
    Signal „in fünf Städten", der Kern des Features, bräche überall weg. Ein
    verketteter Cluster (3 % der Dubletten) ist der Preis für 246 richtige.
    Wer das anfasst, misst vorher die drei Genannten.

    Der Wert je Zeile ist die Nähe zum Cluster-Mittel — damit eine Oberfläche
    das typischste Mitglied zuerst zeigen kann und nicht das zufällig erste.
    """
    import numpy as np

    kennungen, hashes, roh = main.object_embeddings(model, IDEA_KIND)
    if len(kennungen) < MIN_MITGLIEDER:
        return {"ideas": len(kennungen), "clusters": 0, "members": 0}
    matrix = np.frombuffer(roh, dtype=np.float32).reshape(len(kennungen), -1)
    logger.info("%s Ideen, %s Dimensionen — Nähe rechnen", *matrix.shape)

    gruppen = _gruppen_blockweise(matrix, threshold)
    einordnung = main.annotations_for("classify", "2")
    instrumente = [_instrument_norm((einordnung.get(k) or {}).get("instrument"))
                   for k in kennungen]
    vorher = len(gruppen)
    gruppen = gleiche_ideen_vereinen(gruppen, matrix, instrumente)
    logger.info("%s Cluster mit mindestens %s Mitgliedern (%s mit gleicher Überschrift "
                "vereint)", len(gruppen), MIN_MITGLIEDER, vorher - len(gruppen))

    alte, hoechste = main.idea_cluster_ids(model, version)
    nummern = stabile_nummern([[kennungen[i] for i in g] for g in gruppen], alte, hoechste)

    zeilen: list[tuple[str, str, int, str, float]] = []
    for cluster_id, gruppe in zip(nummern, gruppen):
        mitte = matrix[gruppe].mean(axis=0)
        norm = float(np.linalg.norm(mitte)) or 1.0
        for i in gruppe:
            zeilen.append((model, version, cluster_id, kennungen[i],
                           float(matrix[i] @ mitte / norm)))
    main.replace_idea_clusters(model, version, zeilen)
    groesse = max((len(g) for g in gruppen), default=0)
    behalten = sum(1 for n in nummern if n <= hoechste)
    return {"ideas": len(kennungen), "clusters": len(gruppen),
            "members": len(zeilen), "largest": groesse,
            "merged_same_label": vorher - len(gruppen),
            "kept_ids": behalten, "new_ids": len(nummern) - behalten}


def stabile_nummern(gruppen: list[list[str]], alte: dict[str, int],
                    hoechste: int) -> list[int]:
    """Je Gruppe die Nummer, die sie schon hatte — sonst eine nie vergebene.

    **Warum das nötig ist.** Bis 10/2026 nummerierte jeder Lauf die Gruppen
    neu, nach Größe. Kam irgendwo eine Vorlage dazu, rutschten die Nummern —
    und an der Nummer hängen die Urteile: ``cluster_check`` (welche Mitglieder
    nicht dazugehören, ob die Gruppe überhaupt eine gemeinsame Sache hat),
    ``idea_fit`` (hat Oldenburg die Idee?) und die Adresse der Ideen-Seite.
    ``cluster_check`` prüft nur Gruppen OHNE Urteil; nach dem Rutschen hätte
    Gruppe 22 das Prüfurteil der früheren Gruppe 22 getragen — eine fremde
    Ausschlussliste, ein fremdes „uneins". Und ``idea_fit`` hätte jede
    verrutschte Idee neu beurteilt, drei Stimmen je Idee.

    **Wie.** Eine neue Gruppe erbt die Nummer der alten, mit der sie die
    meisten Mitglieder teilt — gierig nach Überlappung, jede alte Nummer
    höchstens einmal. Zerfällt eine Gruppe, behält der größere Teil die
    Nummer; wachsen zwei zusammen, die mit mehr gemeinsamen Mitgliedern. Was
    keine Vorgängerin hat, bekommt eine Nummer über ``hoechste`` — nie eine,
    unter der noch ein Urteil einer verschwundenen Gruppe liegt.
    """
    from collections import Counter

    paare: list[tuple[int, int, int]] = []          # (Überlappung, Gruppe, alte Nummer)
    for gi, mitglieder in enumerate(gruppen):
        for alt, n in Counter(alte[k] for k in mitglieder if k in alte).items():
            paare.append((n, gi, alt))
    # Größte Überlappung zuerst; bei Gleichstand die kleinere alte Nummer —
    # damit zwei Läufe über denselben Bestand dieselben Nummern vergeben.
    paare.sort(key=lambda t: (-t[0], t[2], t[1]))
    nummern: list[int | None] = [None] * len(gruppen)
    vergeben: set[int] = set()
    for _n, gi, alt in paare:
        if nummern[gi] is None and alt not in vergeben:
            nummern[gi] = alt
            vergeben.add(alt)
    naechste = hoechste
    # Neue Gruppen nach Größe, dann nach erster Kennung — deterministisch.
    for gi in sorted((i for i, n in enumerate(nummern) if n is None),
                     key=lambda i: (-len(gruppen[i]), min(gruppen[i]))):
        naechste += 1
        nummern[gi] = naechste
    return [int(n) for n in nummern if n is not None]


#: Ab welcher Nähe der Gruppen-MITTEN zwei Gruppen mit derselben Überschrift
#: zusammengehören (s. ``gleiche_ideen_vereinen``). Gemessen am 03.10.2026
#: über 1.439 Gruppen: 0,80 vereint 18 Paare — darunter die beiden
#: „Zweckentfremdungssatzung erlassen" (0,83) und vier Mietspiegel-Gruppen
#: (0,81–0,87). 0,85 ließe die Zweckentfremdung getrennt; 0,75 nähme Paare
#: wie „Förderrichtlinie Jugendarbeit" gegen „Ferienfreizeiten" dazu.
VEREINEN_AB = 0.80


def _instrument_norm(text: str | None) -> str:
    """Klein, ohne Satzzeichen, einfache Leerzeichen — für den Gleichheitstest."""
    import re

    t = re.sub(r"[^\wäöüß ]+", " ", (text or "").lower())
    return " ".join(t.split())


def gleiche_ideen_vereinen(gruppen: list[list[int]], matrix: np.ndarray,
                           instrumente: list[str],
                           ab: float = VEREINEN_AB) -> list[list[int]]:
    """Zwei Gruppen, die dieselbe Überschrift tragen, sind eine Idee.

    **Der Befund.** „Zweckentfremdungssatzung erlassen" stand als Idee 22 UND
    als Idee 168 auf der Liste, „Qualifizierten Mietspiegel anerkennen" als
    181 und 629. Die Gruppierung (``_gruppen``) verbindet zwei VORLAGEN, wenn
    ihre Ideen-Vektoren nah genug liegen; der Vektor trägt Instrument UND
    Zusammenfassung, und zwei Zusammenfassungen derselben Satzung können
    verschieden genug sein, dass keine einzige Kante die Schwelle von 0,86
    erreicht. Dann entstehen zwei Gruppen mit wortgleicher Überschrift.

    **Warum nicht einfach die Schwelle senken.** Unter 0,82 kettet alles zu
    einem Klumpen (s. ``IDEA_THRESHOLD``). Und eine Kante zwischen zwei
    VORLAGEN mit gleichem Instrument (statt zwischen Gruppen) vereinte
    gemessen 30 Gruppen, darunter „Bebauungsplan aufstellen" mit allem, was
    so heißt — wortgleich ist bei Allerweltsinstrumenten kein Argument.

    **Die Regel.** Zwei GRUPPEN werden eins, wenn das typischste Instrument
    der einen (nächstes am Gruppenmittel — dasselbe, das ``idea_label`` zur
    Überschrift macht) wortgleich in der anderen vorkommt UND die beiden
    Gruppenmitten mindestens ``ab`` nah liegen. Beides zusammen: Das erste
    allein vereinte Allerweltsüberschriften, das zweite allein Nachbarthemen.
    """
    import numpy as np_

    if len(gruppen) < 2:
        return gruppen
    mitten = []
    typisch = []
    menge = []
    for g in gruppen:
        mitte = matrix[g].mean(axis=0)
        mitte = mitte / (float(np_.linalg.norm(mitte)) or 1.0)
        mitten.append(mitte)
        bester = max(g, key=lambda i: float(matrix[i] @ mitte))
        typisch.append(instrumente[bester])
        menge.append({instrumente[i] for i in g if instrumente[i]})
    m = np_.vstack(mitten)
    n_gruppen = len(gruppen)
    eltern = list(range(n_gruppen))

    def wurzel(x: int) -> int:
        while eltern[x] != x:
            eltern[x] = eltern[eltern[x]]
            x = eltern[x]
        return x

    block_size = 256
    for start in range(0, n_gruppen, block_size):
        end = min(start + block_size, n_gruppen)
        block = m[start:end] @ m[start:].T
        for ba in range(end - start):
            a = start + ba
            for versatz in np_.nonzero(block[ba, ba + 1:] >= ab)[0]:
                b = a + 1 + int(versatz)
                if (typisch[a] and typisch[a] in menge[b]) or (typisch[b] and typisch[b] in menge[a]):
                    wa, wb = wurzel(a), wurzel(b)
                    if wa != wb:
                        eltern[wb] = wa
    vereint: dict[int, list[int]] = {}
    for gi, g in enumerate(gruppen):
        vereint.setdefault(wurzel(gi), []).extend(g)
    return [sorted(g) for g in vereint.values()]


def run(main: CitiesStore, model: str = EMBED_MODEL, stopp: Stopp | None = None) -> dict:
    """Alle Schritte — für den Wochen-Cron und den Backfill.

    Der Prüflauf gehört dazu und nicht daneben: Eine frisch gerechnete Gruppe
    ist ungeprüft, und ungeprüft steht sie auf der Karte als „auch in vier
    anderen Städten". Er kostet 0,3 $ über den ganzen Bestand und läuft nur
    für Gruppen, die noch kein Urteil haben.
    """
    eingebettet = embed_ideas(main, model)
    zahlen = build_clusters(main, model)
    zahlen["embedded"] = eingebettet
    for name, wert in check_clusters(main, model, stopp=stopp).items():
        zahlen[f"check_{name}"] = wert
    # Vierter Schritt, seit 10.09.2026: die Haltung je Vorlage. Sie hing bis
    # dahin an einem Handaufruf — der Cron hätte neue Vorlagen gruppiert und
    # geprüft, aber nie gefragt, ob der Rat die Sache wollte. Auf der Karte
    # stünde dann für alles Neue keine Zeile „In den anderen Räten".
    for name, wert in stance_all(main, model, stopp=stopp).items():
        zahlen[f"stance_{name}"] = wert
    # Fünfter Schritt (10.09.2026): der Mehrheits-Status je Stadt und Gruppe.
    # Er MUSS nach dem Gruppieren laufen und nach jedem `fit`-Lauf noch
    # einmal — `check_cities.py` ruft ihn deshalb auch dort.
    from council.cities.annotators import get as get_annotator
    zahlen["group_status"] = main.rebuild_group_status(
        model, CLUSTER_VERSION, get_annotator("fit").version)
    # Sechster Schritt (22.09.2026, Plan PR 47): die Idee als Ganzes —
    # Städte, Zeitleiste, Überschrift. Hängt an Gruppen und Prüfurteilen,
    # nicht an `fit`; einmal nach dem Prüflauf genügt.
    zahlen["idea_groups"] = rebuild_idea_groups(main, model)
    return zahlen


#: Ab wie vielen STÄDTEN eine Gruppe nach der Richtung gefragt wird.
#:
#: Bis 10/2026 stand hier 3, mit der Begründung, bei zwei Städten trage die
#: Angabe wenig. Seit die Richtung entscheidet, was unter „So haben die Räte
#: entschieden" mitzählt (``rebuild_idea_groups``), trägt sie auch dort: Von
#: 905 Vorlagen auf der Ideen-Liste (03.10.2026) hatten 258 keine Richtung —
#: alle in Ideen aus zwei Städten, und genau dort kippt ein einzelner
#: Gegenantrag die Bilanz. Kosten: rund 0,0002 $ je Vorlage.
STANCE_AB_STAEDTEN = 2

#: Wie viele Richtungs-Urteile gleichzeitig unterwegs sind. Dieselbe Lehre wie
#: bei `fit`: Die Arbeiter rufen das Modell, geschrieben wird im Hauptthread.
STANCE_WORKERS = int(os.environ.get("CITIES_STANCE_WORKERS", "12"))


def stance_all(main: CitiesStore, model: str = EMBED_MODEL,
               version: str = CLUSTER_VERSION, limit: int | None = None,
               workers: int = 0, stopp: Stopp | None = None) -> dict:
    """Wohin will jede Vorlage die gemeinsame Sache ihrer Gruppe bewegen?

    **Warum das nicht in ``annotate.py`` läuft.** Der übliche Lauf fragt
    Batches von Vorlagen nach einem Etikett, das nur an ihnen selbst hängt.
    Die Richtung hängt am LABEL DER GRUPPE — „Straßenausbaubeiträge
    abschaffen" ist ``introduce``, wenn die Gruppe genau das will, und
    ``stop``, wenn sie das Gegenteil will. Sechs Vorlagen aus sechs Gruppen
    in einem Aufruf hieße sechs Bezugspunkte.

    Gefragt werden nur Gruppen ab ``STANCE_AB_STAEDTEN`` Städten, und nur
    solche mit einem Label aus ``cluster_check`` — ohne Bezugspunkt gibt es
    keine Richtung. Gemessen am 09.09.2026: 81 Gruppen, 838 Vorlagen.
    """
    import threading
    from concurrent.futures import ThreadPoolExecutor

    from council.cities.annotate import call_cost, parse_json
    from council.cities.annotators import get as get_annotator
    from kern import llm, prompts

    ann = get_annotator("stance")
    gruppen = _gruppen_mit_mitgliedern(main, version)
    einordnung = main.annotations_for("classify", "2")
    auftraege: list[tuple[str, dict]] = []
    for cid, mitglieder in gruppen.items():
        if len({m["body_id"] for m in mitglieder}) < STANCE_AB_STAEDTEN:
            continue
        pruefung = main.annotation("cluster", f"{version}:{cid}",
                                   "cluster_check", "1")
        raus = set(((pruefung or {}).get("payload") or {}).get("drop") or [])
        bleibt = [m for m in mitglieder if m["paper_id"] not in raus]
        gruppe = _gruppen_text(bleibt, einordnung)
        if not gruppe:
            continue
        for m in bleibt:
            if main.annotation("paper", m["paper_id"], ann.key, ann.version):
                continue
            auftraege.append((gruppe, m))
    if limit:
        auftraege = auftraege[:limit]
    stand = {"annotated": 0, "errors": 0, "cost_usd": 0.0, "seconds": 0}
    if not auftraege:
        return stand

    logger.info("stance: %s Vorlagen in %s Gruppen", len(auftraege),
                len({m["cluster_id"] for _, m in auftraege}))
    system = prompts.get(ann.prompt_system)
    sperre = threading.Lock()
    t0 = time.time()

    def eine(auftrag: tuple[str, dict]):
        gruppe, m = auftrag
        klasse = einordnung.get(m["paper_id"]) or {}
        text = (f"Stadt: {m['body_id']}\n"
                f"Datum: {(m.get('date') or '')[:10]}\n"
                f"Titel: {m.get('name') or ''}\n"
                f"Instrument: {klasse.get('instrument') or ''}\n"
                f"Zusammenfassung: {klasse.get('summary') or ''}")
        try:
            antwort = llm.chat_complete(
                model=ann.model, response_format={"type": "json_object"},
                messages=[{"role": "system", "content": system},
                          {"role": "user", "content": prompts.render(
                              ann.prompt_user, gruppe=gruppe,
                              paper=text[:ann.input_chars * 4])}],
                temperature=ann.temperature, **ann.token_args(),
                extra_body={}, timeout=LLM_TIMEOUT_S,
                _feature=ann.feature, _tarif="flex", _ersatz=llm.ersatz_fuer(ann.model))
        except Exception as e:  # noqa: BLE001 — eine Vorlage, nicht der Lauf
            with sperre:
                stand["errors"] += 1
            logger.info("stance gescheitert (%s): %s", m["paper_id"], type(e).__name__)
            return None
        kosten = call_cost(antwort)
        try:
            nutzlast = ann.payload.model_validate(
                parse_json(antwort.choices[0].message.content or ""))
        except Exception as e:  # noqa: BLE001 — eine Vorlage, nicht der Lauf
            # Bezahlt ist der Aufruf trotzdem (s. `annotate.call_cost`). Die
            # gelungenen rechnet die Schleife unten ab; dieser hier kommt dort
            # nie an.
            with sperre:
                stand["errors"] += 1
                stand["cost_usd"] += kosten
            if stopp is not None:
                stopp.ausgeben(kosten)
            logger.info("stance gescheitert (%s): %s", m["paper_id"], type(e).__name__)
            return None
        return m["paper_id"], nutzlast.model_dump(), text_hash(gruppe + text), kosten

    # Geschrieben wird nur im Hauptthread (`council/cities/fit.py` erklärt,
    # warum: eine SQLite-Verbindung gehört dem Thread, der sie geöffnet hat).
    with ThreadPoolExecutor(workers or STANCE_WORKERS) as pool:
        puffer = []
        for ergebnis in pool.map(eine, auftraege):
            if ergebnis is None:
                continue
            puffer.append(ergebnis)
            stand["cost_usd"] += ergebnis[3]
            if stopp is not None:
                stopp.ausgeben(ergebnis[3])
            if len(puffer) >= 25:
                _stance_schreiben(main, ann, puffer)
                stand["annotated"] += len(puffer)
                puffer = []
            abbruch = stopp.grund() if stopp else None
            if abbruch:
                stand[f"abgebrochen_{abbruch.schluessel}"] = 1
                pool.shutdown(wait=False, cancel_futures=True)
                break
        if puffer:
            _stance_schreiben(main, ann, puffer)
            stand["annotated"] += len(puffer)
    stand["seconds"] = round(time.time() - t0)
    logger.info("stance fertig: %s Urteile, %s Fehler, $%.4f, %ss",
                stand["annotated"], stand["errors"], stand["cost_usd"],
                stand["seconds"])
    return stand


def _gruppen_text(mitglieder: list[dict], einordnung: dict) -> str:
    """Die Gruppe als Liste ihrer Instrumente — der Bezugspunkt der Richtung.

    **Warum nicht das Label aus ``cluster_check``.** Es ist nicht verlässlich:
    Gemessen am 09.09.2026 trug Cluster 10 — achtzehn Mitglieder, alle
    „Straßenausbaubeiträge abschaffen", so homogen wie eine Gruppe nur sein
    kann — das Label „Integrationsfonds und -budget". Ein falscher
    Bezugspunkt macht die Richtungsfrage wertlos, und zwar unbemerkt: Die
    Antwort sieht dann genauso aus wie eine richtige.

    Die Mitglieder selbst sind die Wahrheit. Doppelte Instrumente fallen
    weg — dieselbe Formulierung fünfmal sagt nicht mehr als einmal, kostet
    aber Platz, den die übrigen Städte brauchen.
    """
    gesehen: list[str] = []
    for m in mitglieder:
        instr = ((einordnung.get(m["paper_id"]) or {}).get("instrument")
                 or m.get("name") or "").strip()
        if instr and instr not in gesehen:
            gesehen.append(instr)
        if len(gesehen) >= 8:
            break
    return "\n".join(f"- {x}" for x in gesehen)


def _stance_schreiben(main: CitiesStore, ann, puffer: list) -> None:
    with main.transaction():
        for kennung, nutzlast, quelle, kosten in puffer:
            main.put_annotation("paper", kennung, ann.key, ann.version,
                                nutzlast, quelle, model=ann.model,
                                cost_usd=kosten)


#: Ab dieser Größe wird eine Gruppe geprüft. Zwei Mitglieder können nicht
#: verkettet sein — sie wurden direkt miteinander verglichen.
CHECK_AB_MITGLIEDERN = 3

#: Ab dieser Größe wird eine Gruppe DREIMAL gegengelesen statt einmal.
#: Darunter lohnt es nicht: Eine Dreiergruppe ist mit einem Blick zu
#: überschauen, und die großen sind es, die auf Seite eins landen — 1,2 % des
#: Bestands stellten am 14.09.2026 **17 %** der ersten dreißig Karten je Feld,
#: weil nach der Zahl der Städte sortiert wird.
STIMMEN_AB_MITGLIEDERN = 10

#: Wie viele Stimmen dann.
STIMMEN = 3

#: Ab welcher Uneinigkeit eine Gruppe als unbelegt gilt — gemessen als
#: Spanne zwischen der großzügigsten und der sparsamsten Stimme, in Anteilen
#: der Mitglieder.
#:
#: Gemessen am 14.09.2026 an zehn Gruppen ab elf Mitgliedern:
#:
#: ===========================  ====  ===========================  ======
#: Gruppe                          n  drei Stimmen                 Spanne
#: ===========================  ====  ===========================  ======
#: Sammelbecken (#1)              86  0 %, 83 %, 83 %               83 %
#: Kinderbetreuung (#15)          18  28 %, 33 %, 0 %               33 %
#: Jugendförderung (#6)           24  0 %, 25 %, 25 %               25 %
#: Baumfällungen (#25)            16  19 %, 0 %, 0 %                19 %
#: Straßenbauprogramm (#12)       20  0 %, 0 %, 15 %                15 %
#: Parkgebühren (#2)              55  11 %, 9 %, 11 %                2 %
#: Tempo 30 (#13)                 19  0 %, 0 %, 0 %                  0 %
#: ===========================  ====  ===========================  ======
#:
#: Der Abstand zwischen dem Sammelbecken und allem anderen ist groß genug,
#: dass die Schwelle nicht auf die Nachkommastelle ankommt. 50 % heißt: Eine
#: Stimme will die halbe Gruppe behalten, die andere sie wegwerfen — dann
#: gibt es dort keine gemeinsame Sache, über die man etwas behaupten könnte.
UNEINIG_AB = 0.5


def check_clusters(main: CitiesStore, model: str = EMBED_MODEL,
                   version: str = CLUSTER_VERSION,
                   limit: int | None = None, stopp: Stopp | None = None) -> dict:
    """Jede Gruppe ab drei Mitgliedern einmal gegenlesen lassen.

    **Warum überhaupt.** Die Gruppierung kettet (single linkage): Hält sie A
    und B für dieselbe Idee und B und C auch, landen A und C in einer Menge,
    ohne je verglichen worden zu sein. Gemessen an acht Stichproben
    (09.09.2026) war einer von acht Clustern so entstanden — er mischte
    „Lärmaktionsplan evaluieren" mit „Tempo-30-Anordnung prüfen". Eine höhere
    Schwelle behebt das nicht, sie zerreißt die Ketten, die den Wert
    ausmachen: Die Verpackungssteuer läuft über fünf Städte mit fünf
    Formulierungen.

    **Warum gerade jetzt.** Bis PR 22 war ein falscher Cluster eine Zahl in
    einem Bericht. Seitdem steht auf der Karte „auch in 4 anderen Städten" —
    ein falscher Cluster ist damit eine falsche öffentliche Aussage.

    **Was geschrieben wird und was nicht.** Die Gruppierung selbst bleibt
    unangetastet; das Urteil steht als Annotation daneben
    (``object_kind='cluster'``, Kennung ``<version>:<cluster_id>``). Schicht 1
    trägt keine Meinung — dieselbe Regel wie überall hier, und sie zahlt sich
    aus: Wer wissen will, warum ein Papier nicht mehr mitzählt, sieht beides
    nebeneinander.
    """
    from council.cities.annotate import call_cost, parse_json
    from council.cities.annotators import get as get_annotator
    from kern import llm, prompts

    ann = get_annotator("cluster_check")
    gruppen = _gruppen_mit_mitgliedern(main, version)
    offen = [(cid, m) for cid, m in gruppen.items()
             if len(m) >= CHECK_AB_MITGLIEDERN
             and main.annotation("cluster", f"{version}:{cid}", ann.key, ann.version) is None]
    if limit:
        offen = offen[:limit]
    stand = {"checked": 0, "dropped": 0, "clusters_touched": 0,
             "zu_viel": 0, "unbelegt": 0, "errors": 0, "cost_usd": 0.0}
    if not offen:
        return stand

    logger.info("cluster_check: %s Gruppen zu prüfen", len(offen))
    system = prompts.get(ann.prompt_system)

    def eine_stimme(zeilen: str, erlaubt: set[str]):
        """Ein Gegenlesen. Gibt ``(nutzlast, entfernen)`` oder wirft.

        Läuft im Hauptthread (die Schleife unten ruft sie der Reihe nach) —
        deshalb darf sie ``stand`` ohne Sperre anfassen.
        """
        antwort = llm.chat_complete(
            model=ann.model, response_format={"type": "json_object"},
            messages=[{"role": "system", "content": system},
                      {"role": "user", "content": prompts.render(
                          ann.prompt_user, items=zeilen)}],
            temperature=ann.temperature, **ann.token_args(),
            extra_body={}, timeout=LLM_TIMEOUT_S,
            _feature=ann.feature, _tarif="flex", _ersatz=llm.ersatz_fuer(ann.model))
        # Erst abrechnen, dann lesen (s. `annotate.call_cost`) — hier gleich
        # an Ort und Stelle, weil eine unlesbare Antwort unten wirft und ihr
        # Betrag sonst nie beim Aufrufer ankäme.
        kosten = call_cost(antwort)
        stand["cost_usd"] += kosten
        if stopp is not None:
            stopp.ausgeben(kosten)
        last = ann.payload.model_validate(
            parse_json(antwort.choices[0].message.content or ""))
        # Erfundene Kennungen fliegen raus — dieselbe Regel wie bei `fit`:
        # Was dem Modell nicht vorlag, kann es nicht entfernen.
        weg = {k for k in getattr(last, "drop", []) if k in erlaubt}
        return last, weg

    for cid, mitglieder in offen:
        abbruch = stopp.grund() if stopp else None
        if abbruch:
            stand[f"abgebrochen_{abbruch.schluessel}"] = 1
            break
        zeilen = "\n".join(
            f"- {m['paper_id']} ({m['body_id']}, {(m.get('date') or '')[:7]}): "
            f"{m.get('instrument') or m.get('name') or ''}"
            for m in mitglieder)
        # **Nicht mehr stumm kürzen.** Bis 14.09.2026 stand hier
        # `zeilen[:ann.input_chars * 4]`. Genau EINE von 1.439 Gruppen lief
        # dagegen — ausgerechnet das Sammelbecken mit 86 Mitgliedern, von dem
        # das Modell nur 68 Zeilen sah, die letzte mitten im Wort. Was ihm
        # nicht vorliegt, kann es nicht beanstanden; die Lücke sah aus wie
        # ein sauberes Urteil.
        if len(zeilen) > ann.input_chars * 4:
            logger.warning(
                "cluster_check: Gruppe %s ist mit %s Zeichen (%s Mitglieder) "
                "größer als der Richtwert %s — sie wird trotzdem GANZ "
                "vorgelegt, sonst urteilt das Modell über einen Ausschnitt",
                cid, len(zeilen), len(mitglieder), ann.input_chars * 4)

        # Große Gruppen bekommen DREI Stimmen, kleine eine. Der Grund steht
        # bei `STIMMEN_AB_MITGLIEDERN`: Die großen landen auf Seite eins.
        wie_oft = STIMMEN if len(mitglieder) >= STIMMEN_AB_MITGLIEDERN else 1
        erlaubt = {m["paper_id"] for m in mitglieder}
        stimmen: list[set[str]] = []
        nutzlast = None
        try:
            for _ in range(wie_oft):
                nutzlast, weg = eine_stimme(zeilen, erlaubt)
                stimmen.append(weg)
        except Exception as e:  # noqa: BLE001 — eine Gruppe, nicht der Lauf
            stand["errors"] += 1
            logger.info("cluster_check gescheitert (%s): %s", cid, type(e).__name__)
            continue
        assert nutzlast is not None

        if wie_oft > 1:
            anteile = [len(s) / len(mitglieder) for s in stimmen]
            spanne = max(anteile) - min(anteile)
            if spanne > UNEINIG_AB:
                # Keine gemeinsame Sache — also auch keine Aussage darüber.
                logger.info("cluster_check: Gruppe %s uneins (%s), gilt als "
                            "unbelegt", cid,
                            ", ".join(f"{a:.0%}" for a in anteile))
                nutzlast = nutzlast.model_copy(update={"drop": [], "stable": False})
                main.put_annotation("cluster", f"{version}:{cid}", ann.key, ann.version,
                                    nutzlast.model_dump(), text_hash(zeilen),
                                    model=ann.model, cost_usd=0.0)
                stand["checked"] += 1
                stand["unbelegt"] = stand.get("unbelegt", 0) + 1
                continue
            # Einig: nur, was ALLE Stimmen entfernen wollen. Das ersetzt die
            # Ein-Drittel-Sperre — drei übereinstimmende Stimmen sind ein
            # anderes Argument als eine einzelne, auch über einem Drittel.
            raus = sorted(set.intersection(*stimmen))
            nutzlast = nutzlast.model_copy(update={"drop": raus, "stable": True})
            main.put_annotation("cluster", f"{version}:{cid}", ann.key, ann.version,
                                nutzlast.model_dump(), text_hash(zeilen),
                                model=ann.model, cost_usd=0.0)
            stand["checked"] += 1
            if raus:
                stand["dropped"] += len(raus)
                stand["clusters_touched"] += 1
            continue

        raus = sorted(stimmen[0])
        # HÖCHSTENS EIN DRITTEL. Gemessen am ersten Lauf (09.09.2026) war das
        # die entscheidende Sicherung: Das Modell wählte für eine Gruppe das
        # zu enge Label „Klimaschutz-Berichtswesen" und warf danach 9 von 16
        # Mitgliedern hinaus — jedes, das „Konzept" oder „Maßnahmenplan" hieß,
        # obwohl das dieselbe Sache in einer anderen Stufe ist.
        #
        # Wer mehr als ein Drittel entfernen will, hat nicht die Gruppe
        # geputzt, sondern sie neu definiert. Das ist kein Putzen mehr, und
        # dann bleibt sie lieber, wie sie ist: Ein zu Unrecht entferntes
        # Mitglied nimmt einer Idee eine Stadt und macht die Aussage „auch in
        # vier anderen Städten" falsch.
        if len(raus) > len(mitglieder) // 3:
            logger.info("cluster_check: %s wollte %s von %s entfernen — zu viel, "
                        "die Gruppe bleibt", cid, len(raus), len(mitglieder))
            stand["zu_viel"] = stand.get("zu_viel", 0) + 1
            raus = []
        nutzlast = nutzlast.model_copy(update={"drop": raus, "stable": True})
        main.put_annotation("cluster", f"{version}:{cid}", ann.key, ann.version,
                            nutzlast.model_dump(), text_hash(zeilen),
                            model=ann.model, cost_usd=0.0)
        stand["checked"] += 1
        if raus:
            stand["dropped"] += len(raus)
            stand["clusters_touched"] += 1
    logger.info("cluster_check: %s geprüft, %s Mitglieder aus %s Gruppen entfernt, "
                "%s Gruppen unbelegt, $%.4f",
                stand["checked"], stand["dropped"], stand["clusters_touched"],
                stand["unbelegt"], stand["cost_usd"])
    return stand


def _gruppen_mit_mitgliedern(main: CitiesStore, version: str) -> dict[int, list[dict]]:
    """Cluster-Id → Mitglieder mit Stadt, Datum und Instrument."""
    gruppen: dict[int, list[dict]] = {}
    for zeile in main.cluster_members(version):
        gruppen.setdefault(zeile["cluster_id"], []).append(zeile)
    return gruppen


# ---------------------------------------------------------------------------
# Die Idee als Ganzes (Plan PR 47/49)
# ---------------------------------------------------------------------------

#: Wortteile, die in einer Überschrift nichts tragen. „Einführung" steht in
#: jedem zweiten Instrument; kommt ein Label nur über solche Wörter in zwei
#: Instrumenten vor, ist es trotzdem ein Oberbegriff.
_FUELLWOERTER = frozenset({
    "und", "oder", "der", "die", "das", "des", "den", "dem", "für", "fuer",
    "von", "zur", "zum", "mit", "bei", "auf", "aus", "ein", "eine", "einer",
    "einführen", "einfuehren", "einführung", "einfuehrung", "prüfen",
    "pruefen", "prüfung", "pruefung", "erstellen", "erstellung",
})


def _wortweise_in(label: str, instrument: str | None) -> bool:
    """Steckt jedes tragende Wort des Labels im Instrument?

    Als Teilzeichenkette, nicht als ganzes Wort: „Verpackungssteuer" steckt
    in „Verpackungssteuersatzung einführen", und genau das soll zählen —
    deutsche Komposita schreiben dieselbe Sache als ein Wort.
    """
    if not instrument:
        return False
    text = instrument.lower()
    woerter = [w.strip("„“\"'()[],.;:!?-–").lower() for w in label.split()]
    tragend = [w for w in woerter if len(w) >= 3 and w not in _FUELLWOERTER]
    return bool(tragend) and all(w in text for w in tragend)


def idea_label(members: list[dict], check_label: str | None, stable: bool = True) -> str:
    """Die Überschrift einer Idee — ohne Modell (Plan PR 49).

    1. Das Label aus ``cluster_check``, wenn die Gruppe stabil ist und das
       Label in mindestens ZWEI Mitglieder-Instrumenten wortweise vorkommt.
       Sonst ist es ein Oberbegriff, den keine Stadt so beschlossen hat —
       gemessen am 22.09.2026 stand bei 94 von 292 Bewegungen gar keins.
    2. Sonst das Instrument des typischsten Mitglieds: das mit dem höchsten
       ``score`` (Nähe zum Gruppenmittel, s. ``build_clusters``).
    3. Hat keins ein Instrument, der Titel des typischsten.

    ``members`` wie aus ``idea_group_candidates``: je Zeile ``instrument``,
    ``score`` und ``name``.
    """
    label = (check_label or "").strip()
    if label and stable:
        belegt = sum(1 for m in members if _wortweise_in(label, m.get("instrument")))
        if belegt >= 2:
            return label
    nach_score = sorted(members, key=lambda m: -(m.get("score") or 0.0))
    for m in nach_score:
        if (m.get("instrument") or "").strip():
            return m["instrument"].strip()
    if label:
        return label
    return (nach_score[0].get("name") or "").strip() if nach_score else ""


def rebuild_idea_groups(main: CitiesStore, model: str = EMBED_MODEL,
                        version: str = CLUSTER_VERSION) -> int:
    """``idea_groups`` aus Clustern, Prüfurteilen und Ergebnissen neu schreiben.

    Kein Modell, nur Zählen. Oldenburger Mitglieder zählen weder bei den
    Städten noch in der Zeitleiste: Eine Bewegung ist, was ANDERE Räte getan
    haben — ob Oldenburg dabei ist, beantwortet ``idea_fit``.

    Das Ergebnis je Vorlage kommt aus ``outcome_for_paper``, derselben
    Herleitung wie auf der Einzelkarte. Zwei Herleitungen liefen auseinander,
    und dann stünde auf der Übersicht „angenommen", auf der Karte „vertagt".
    """
    import json
    from collections import Counter

    from council.cities.annotators import get as get_annotator

    pruefung = main.cluster_verdicts(version, get_annotator("cluster_check").version)
    haltung = main.annotations_for("stance", get_annotator("stance").version)
    gruppen: dict[int, list[dict]] = {}
    for zeile in main.idea_group_candidates(model, version):
        gruppen.setdefault(zeile["cluster_id"], []).append(zeile)

    zeilen: list[dict] = []
    for cid, alle in gruppen.items():
        fremde = [m for m in alle if m["body_id"] != "oldenburg"]
        # **Gegenanträge zählen nicht für die Idee.** „Klimarelevanzprüfung
        # streichen!" (Magdeburg) liegt zu Recht in derselben Gruppe wie
        # „Klimawirkungsprüfung einführen" — es ist dieselbe Sache —, aber es
        # will das Gegenteil. Mitgezählt stand seine Annahme unter „So haben
        # die Räte entschieden" als Zustimmung zur Idee und seine Ablehnung als
        # Ablehnung; Potsdams „Bargeld statt Bezahlkarte" ebenso. Die Richtung
        # je Vorlage steht längst in `stance` (relativ zur Sache der Gruppe,
        # nicht zum Verb der Überschrift). Hier fällt heraus, was `against`
        # trägt — außer ALLE fremden Mitglieder wären dagegen: Dann ist die
        # Gegenrichtung die Sache selbst, und die Gruppe bleibt, wie sie ist.
        dafuer = [m for m in fremde
                  if (haltung.get(m["paper_id"]) or {}).get("stance") != "against"]
        if dafuer and len(dafuer) < len(fremde):
            fremde = dafuer
        if not fremde:
            continue
        urteil = pruefung.get(cid) or {}
        stabil = urteil.get("stable", True) is not False
        punkte = []
        je_stadt: dict[str, dict] = {}
        gesamt: Counter[str] = Counter()
        for m in sorted(fremde, key=lambda m: (m.get("date") or "", m["paper_id"])):
            ergebnis = main.outcome_for_paper(m["paper_id"])
            outcome = ergebnis["outcome"] if ergebnis else None
            if outcome:
                gesamt[outcome] += 1
            # Der Kurztitel reist mit, damit die Zeitleiste beim Überfahren
            # sagt, worum es an diesem Punkt ging — ohne eine Abfrage je Punkt.
            titel = ((m.get("instrument") or "").strip() or (m.get("name") or "").strip())[:140]
            punkte.append({"paper_id": m["paper_id"], "body_id": m["body_id"],
                           "date": (m.get("date") or "")[:10] or None,
                           "outcome": outcome, "kind": m["kind"], "title": titel})
            stadt = je_stadt.setdefault(m["body_id"], {
                "body_id": m["body_id"], "first_date": None, "members": 0,
                "outcomes": {}})
            stadt["members"] += 1
            datum = (m.get("date") or "")[:10] or None
            if datum and (stadt["first_date"] is None or datum < stadt["first_date"]):
                stadt["first_date"] = datum
            if outcome:
                stadt["outcomes"][outcome] = stadt["outcomes"].get(outcome, 0) + 1
        daten = [p["date"] for p in punkte if p["date"]]
        felder = Counter(m["field"] for m in fremde if m.get("field"))
        typisch = max(fremde, key=lambda m: m.get("score") or 0.0)
        # Das häufigste Feld; bei Gleichstand das des typischsten Mitglieds.
        feld = None
        if felder:
            hoechst = max(felder.values())
            kandidaten = {f for f, n in felder.items() if n == hoechst}
            feld = typisch.get("field") if typisch.get("field") in kandidaten \
                else sorted(kandidaten)[0]
        zeilen.append({
            "cluster_id": cid, "field": feld,
            "cities": len(je_stadt), "members": len(fremde),
            "oldenburg_members": len(alle) - len(fremde),
            "first_date": min(daten) if daten else None,
            "last_date": max(daten) if daten else None,
            "outcomes": json.dumps(dict(gesamt), sort_keys=True),
            "per_city": json.dumps(sorted(je_stadt.values(),
                                          key=lambda s: (s["first_date"] or "9999", s["body_id"]))),
            "timeline": json.dumps(punkte),
            "stable": 1 if stabil else 0,
            "label": idea_label(fremde, urteil.get("label"), stabil),
            "top_paper": typisch["paper_id"],
        })
    return main.replace_idea_groups(model, version, zeilen)


# ---------------------------------------------------------------------------
# Was hier ABSICHTLICH fehlt
# ---------------------------------------------------------------------------
#
# **Kein Modell benennt die Cluster.** Der Plan sah dafür einen Annotator
# `cluster_label` vor. Beim Bauen zeigte sich, dass die Bezeichnung längst da
# ist: Das Instrument des typischsten Mitglieds — jenes mit der größten Nähe
# zum Cluster-Mittel — ist der Name, den die Daten selbst vergeben.
# „Verpackungssteuersatzung einführen" über fünf Städte, „Tempo-30-Zonen an
# Schulwegen" über drei: Beides sind Zeilen aus der Einordnung, kein zweites
# Modell nötig.
#
# Was ein Modell besser könnte: Ein Cluster, dessen Mitglieder die Sache sehr
# verschieden nennen, bekäme einen Namen, den keine der Städte so schreibt.
# Das ist ein echter, aber kleiner Gewinn — und er kostet einen Prompt, ein
# Golden Set und einen `annotations_missing`-Zweig für `object_kind='cluster'`.
# Lesen sich die Namen im Betrieb schlecht, ist das der Ort, an dem es
# nachzuholen ist.
