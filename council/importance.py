"""Wichtigkeit eines Ratsbeschlusses (0–100).

Ein bewusst **einfacher, transparenter** Score (kein ML) aus vier Signalen —
damit wichtige Beschlüsse im Quiz, in Beschluss-Listen und auf den Themen-Seiten
nach vorn rücken (das „Wichtigkeits"-Konzept aus dem Nutzer-Feedback):

1. **Geld** — großer €-Betrag = gewichtiger (log-skaliert).
2. **Umstrittenheit** — Gegenstimmen/Enthaltungen = politisch bedeutsam
   (Routine läuft einstimmig durch).
3. **Verbindlichkeit & Ebene** — Satzung/Bebauungsplan im **Rat** wiegt schwerer
   als eine Kenntnisnahme im Fachausschuss.
4. **Beratungsaufwand** — je mehr Stationen die Beratungsfolge durchlief, desto
   bedeutsamer/komplexer.

Jedes Signal ist **optional**: Fehlt der Rohwert (kein €-Betrag bekannt, keine
Abstimmung, Beratungsfolge noch nicht gescrapt), zählt das Signal NICHT als 0,
sondern fällt aus der Gewichtung — die verbleibenden Signale werden neu
normiert. So wird ein Beschluss nicht dafür bestraft, dass ein Datum fehlt.

Die einzelnen Beiträge sind über :func:`importance_breakdown` abrufbar, damit die
UI erklären kann, *warum* ein Beschluss als wichtig gilt.
"""
from __future__ import annotations

import math

# Gewichte der vier Signale (Summe = 1.0; werden bei fehlenden Signalen neu
# normiert).
_W_MONEY = 0.34
_W_CONTENTION = 0.24
_W_BINDING = 0.22
_W_EFFORT = 0.20

# 50 Mio € → Vollausschlag des Geld-Signals (log-skaliert: 5.000 € ≈ 0.48,
# 500.000 € ≈ 0.74, 5 Mio € ≈ 0.87). Große Hochbau-/Infrastruktur-Beschlüsse
# liegen im zweistelligen Millionenbereich. Die Kurve ist bewusst flach: schon
# fünfstellige Beträge zählen spürbar, sonst dominierten nur Großprojekte.
_MONEY_CAP = 50_000_000.0

# Titel, deren Betrag KEINE Ausgabe ist: Rechenwerke (Bilanz- und
# Haushaltssummen) und Kassengeschäfte (Umschuldung, Kreditrahmen). Bei ihnen
# stellt der Rat etwas fest oder nimmt es zur Kenntnis — er gibt kein Geld aus.
#
# Warum die Liste hier steht und nicht im Store: `importance` ist ein
# Blatt-Modul ohne Projekt-Importe und damit der Ort, an dem eine solche Regel
# ohne Zirkelschluss leben kann. `CouncilStore._NON_SPENDING_TITLES` verweist
# hierher, damit es nicht zwei Wahrheiten gibt — genau daran ist es vorher
# gescheitert: Der Store filterte an drei Stellen, das Geld-Signal an keiner.
#
# Gemessen (17.08.2026, Dev-Bestand): 259 Beschlüsse tragen einen Betrag UND
# einen dieser Titel, 122 davon über 10 Mio €. Ein „Jahresabschluss und
# Lagebericht 2024" über 580.193.969 € bekam dadurch das volle Geld-Signal
# (1,00) — und damit 34 % des Wichtig-Werts — für einen Feststellungsbeschluss.
NON_SPENDING_TITLES = (
    "jahresabschluss", "lagebericht", "gesamtabschluss", "wirtschaftsplan",
    "haushaltsplan", "haushaltssatzung", "nachtragshaushalt", "finanzbericht",
    "beteiligungsbericht", "jahresrechnung", "quartalsbericht", "zwischenbericht",
    "umschuldung", "kreditrichtlinie", "kassenkredite",
)


def ist_ausgabe(title: str | None) -> bool:
    """Steht hinter dem Betrag eine Ausgabe — oder nur ein Rechenwerk?"""
    t = (title or "").lower()
    return not any(k in t for k in NON_SPENDING_TITLES)

# Schlagworte, die auf einen verbindlichen/gewichtigen Beschluss deuten
# (rechtssetzend oder haushaltswirksam) …
_BINDING_WORDS = (
    "satzung", "bebauungsplan", "flächennutzungsplan", "haushalt",
    "doppelhaushalt", "gebühren", "verordnung", "änderungssatzung",
)
# … und solche, die typische Routine/Formalia markieren.
_ROUTINE_WORDS = (
    "kenntnisnahme", "kenntnis genommen", "niederschrift", "mitteilung",
    "anfrage", "einwohnerfrage", "einwohnerfragestunde", "resolution",
)

# Gremien-Namen des **Rates**/beschließenden Hauptausschusses — im Gegensatz zu
# Fachausschüssen/Beiräten. **Exakter** Abgleich (klein/getrimmt): in den Daten
# steht schlicht „Rat"; ein Teilstring-Abgleich verböte sich, weil „Beirat",
# „Ortsrat" oder „Integrationsbeirat" ebenfalls „rat" enthalten.
_COUNCIL_NAMES = frozenset({"rat", "rat der stadt oldenburg", "verwaltungsausschuss"})


def _is_council_level(committee: str | None) -> bool:
    """True, wenn der Beschluss im **Rat** (oder Verwaltungsausschuss als dessen
    beschließendem Hauptausschuss) gefasst wurde — nicht in einem Fachausschuss
    oder Beirat."""
    return (committee or "").strip().lower() in _COUNCIL_NAMES


def _money_signal(amount_eur: float | None, title: str | None = None) -> float | None:
    """Das Geld-Signal — nur für Beträge, hinter denen eine Ausgabe steht.

    Ein Rechenwerk liefert **kein** Signal (`None`), nicht etwa eine Null: Der
    Beschluss ist deswegen nicht unwichtig, wir wissen über sein Geld nur
    nichts. Eine Null zöge ihn aktiv nach unten, `None` nimmt das Signal aus
    der Rechnung — dieselbe Unterscheidung wie beim fehlenden Betrag."""
    if not amount_eur or amount_eur <= 0:
        return None  # kein Betrag bekannt → Signal fehlt (nicht 0!)
    if not ist_ausgabe(title):
        return None  # Bilanz-/Haushaltssumme → kein Ausgabe-Signal
    return min(1.0, math.log10(amount_eur + 1.0) / math.log10(_MONEY_CAP))


def _contention_signal(no_votes: int | None, abstentions: int | None,
                       vote: str | None, outcome: str | None,
                       outvoted: int | None = None) -> float | None:
    """``outvoted``: size of the losing side (``council.dissent.outvoted``). For a
    rejected motion the counted Gegenstimmen can be the majority itself."""
    # Nur aussagekräftig, wenn tatsächlich abgestimmt wurde.
    if outcome in (None, "no_decision", "noted", "settled"):
        return None
    g = no_votes or 0
    e = abstentions or 0
    if g > 0 or e > 0:
        # Jede Gegenstimme hebt an, Enthaltungen halb; grob gedeckelt (die
        # Ratsgröße kennen wir nicht zuverlässig, daher heuristisch).
        lost = g if outvoted is None else outvoted
        return min(1.0, 0.45 + 0.55 * min(1.0, (lost + 0.5 * e) / 10.0))
    # Keine Zahlen extrahiert → auf das (zuverlässigere) `vote`-Feld stützen.
    v = (vote or "").strip().lower()
    if v == "majority":
        return 0.6   # es gab Gegenstimmen, nur nicht als Zahl erfasst
    if v == "unanimous":
        return 0.12  # klar einstimmig → wenig umstritten
    return None      # gar keine Abstimmungsinfo → Signal fehlt (nicht 0)


def _binding_signal(title: str | None, committee: str | None,
                    kind: str | None) -> float:
    """Immer vorhanden (Titel-basiert), damit jeder Beschluss mindestens ein
    Signal hat."""
    t = (title or "").lower()
    if any(w in t for w in _BINDING_WORDS):
        score = 0.9
    elif any(w in t for w in _ROUTINE_WORDS):
        score = 0.1
    else:
        score = 0.35  # normaler Sachbeschluss
    if _is_council_level(committee):
        score = min(1.0, score + 0.25)   # im Rat gefasst → gewichtiger
    if kind == "subvote":
        score *= 0.7                     # Teil-Abstimmung eines größeren Punkts
    return score


def _effort_signal(n_beratungen: int | None) -> float | None:
    if not n_beratungen or n_beratungen <= 1:
        return None  # keine/triviale Beratungsfolge → Signal fehlt
    return min(1.0, (n_beratungen - 1) / 5.0)  # 6+ Stationen → Vollausschlag


def _contributions(parts: dict[str, tuple[float, float | None]], total_w: float,
                   score: int) -> dict[str, int | None]:
    """Punkte-Beitrag je vorhandenem Signal (0–100), **Summe = ``score``**.

    Die UI addiert diese Zahlen sichtbar zum Heuristik-Score — deshalb wird der
    Rundungsrest nach dem Größte-Reste-Verfahren verteilt statt jeden Beitrag
    einzeln zu runden (sonst ergäbe die angezeigte Spalte mal 80, mal 82)."""
    raw = {k: 100.0 * w * s / total_w for k, (w, s) in parts.items() if s is not None}
    out = {k: int(v) for k, v in raw.items()}
    rest = score - sum(out.values())
    if rest > 0:
        # Signale mit dem größten abgeschnittenen Rest bekommen den Punkt zuerst.
        for k in sorted(raw, key=lambda k: raw[k] - out[k], reverse=True)[:rest]:
            out[k] += 1
    return {k: out.get(k) if s is not None else None for k, (_, s) in parts.items()}


def importance_breakdown(decision: dict, n_beratungen: int | None = None,
                         outvoted: int | None = None) -> dict:
    """Einzelbeiträge (0–1 je vorhandenem Signal) + Gesamtscore (0–100).
    Fehlende Signale sind ``None`` und fallen aus der Gewichtung.

    ``contributions`` gibt zusätzlich den **gewichteten Punkte-Beitrag** je
    Signal (Summe = ``score``), damit die Beschluss-Seite die Rechnung zeigen
    kann statt nur nackte Balken."""
    parts = {
        "geld": (_W_MONEY, _money_signal(decision.get("amount_eur"),
                                         decision.get("title"))),
        "umstritten": (_W_CONTENTION, _contention_signal(
            decision.get("no_votes"), decision.get("abstentions"),
            decision.get("vote"), decision.get("outcome"), outvoted)),
        "verbindlich": (_W_BINDING, _binding_signal(
            decision.get("title"), decision.get("committee"), decision.get("kind"))),
        "expense": (_W_EFFORT, _effort_signal(n_beratungen)),
    }
    present = [(w, s) for w, s in parts.values() if s is not None]
    total_w = sum(w for w, _ in present) or 1.0
    score = round(100 * sum(w * s for w, s in present) / total_w)
    return {
        "score": score,
        "signals": {k: (round(s, 3) if s is not None else None) for k, (_, s) in parts.items()},
        "contributions": _contributions(parts, total_w, score),
    }


def importance_score(decision: dict, n_beratungen: int | None = None,
                     outvoted: int | None = None) -> int:
    """Wichtigkeit eines Beschlusses als ganze Zahl 0–100."""
    return importance_breakdown(decision, n_beratungen, outvoted)["score"]
