// Der Haushaltsentwurf als Jahr der Übersicht — die Rechen- und Satzlogik
// der Oberfläche. Die Zahlen selbst rechnet der Server
// (`council/budget_draft.py`); hier wird nur noch geformt, was gezeichnet und
// gesagt wird. Alles rein und unter Test (`haushalt-entwurf.test.ts`).

import type { ApiAntwort } from "@/lib/vertrag";
import type { HaushaltZeile } from "@/lib/haushalt";
import { deMio, mio } from "@/lib/haushalt";
import { zahlDe } from "./zahlformat";

export const ENTWURF_URL = "/council/budget/draft";

export type Entwurf = ApiAntwort<"/council/budget/draft">;
export type EntwurfBereich = Entwurf["areas"][number];
export type EntwurfKonto = Entwurf["movers"][number];

/** Der Entwurf mit seinem Jahr — `null`, solange es keinen offenen gibt.
 *  Danach sind Jahr, Vorjahr und Summen sicher da; die Seite muss sie nicht
 *  an jeder Stelle neu prüfen. */
export type OffenerEntwurf = Entwurf & {
  year: number; previous_year: number;
  totals: NonNullable<Entwurf["totals"]>;
};

export function offenerEntwurf(e: Entwurf | null | undefined): OffenerEntwurf | null {
  if (!e || e.year == null || e.previous_year == null || !e.totals) return null;
  return e as OffenerEntwurf;
}

/** Die Zeilen des Entwurfs in der Form des beschlossenen Plans — Tafel,
 *  Gegenbalken und Bereichstabelle zeichnen sie ohne Sonderweg. */
export function entwurfZeilen(e: OffenerEntwurf): HaushaltZeile[] {
  return e.rows.map((r) => ({ ...r, is_total: r.is_total ? 1 : 0 }));
}

// --- Der Satz über das Ergebnis ---------------------------------------------

const millionen = (euro: number) => deMio(mio(Math.abs(euro)));

/** Was mit dem Ergebnis passiert, in einem Satz — gerechnet, nicht
 *  geschrieben: 2021 plante die Stadt ein Plus, 2027 ein Minus, und ein
 *  fester Satz „das Minus wächst" wäre beim nächsten Jahrgang still falsch.
 *
 *  Verglichen wird auf der GERUNDETEN Anzeige: „von 71,1 auf 71,1" ist kein
 *  Wachstum, auch wenn dahinter 40.000 € liegen. */
export function ergebnisSatz(vorher: number, nachher: number): string {
  const a = mio(vorher) ?? 0;
  const b = mio(nachher) ?? 0;
  if (a < 0 && b < 0) {
    if (a === b) return `Das Minus bleibt bei ${millionen(nachher)} Millionen Euro.`;
    return `Das Minus ${b < a ? "wächst" : "sinkt"} von ${millionen(vorher)} auf `
      + `${millionen(nachher)} Millionen Euro.`;
  }
  if (a >= 0 && b < 0) {
    return a === 0
      ? `Aus einem ausgeglichenen Plan wird ein Minus von ${millionen(nachher)} Millionen Euro.`
      : `Aus einem Plus von ${millionen(vorher)} wird ein Minus von `
        + `${millionen(nachher)} Millionen Euro.`;
  }
  if (a < 0 && b >= 0) {
    return b === 0
      ? `Aus einem Minus von ${millionen(vorher)} Millionen Euro wird ein ausgeglichener Plan.`
      : `Aus einem Minus von ${millionen(vorher)} wird ein Plus von `
        + `${millionen(nachher)} Millionen Euro.`;
  }
  if (a === b) return `Das Plus bleibt bei ${millionen(nachher)} Millionen Euro.`;
  return `Das Plus ${b > a ? "wächst" : "sinkt"} von ${millionen(vorher)} auf `
    + `${millionen(nachher)} Millionen Euro.`;
}

/** „steigen um 58,2" / „sinken um 3,1" / „bleiben gleich" — für Einnahmen
 *  und Ausgaben im selben Satzbau. */
export function bewegung(vorher: number, nachher: number): string {
  const d = mio(nachher - vorher) ?? 0;
  if (d === 0) return "bleiben gleich";
  return `${d > 0 ? "steigen" : "sinken"} um ${deMio(Math.abs(d))} Mio. €`;
}

// --- Die Brücke -------------------------------------------------------------

/** Wie die Schritte heißen. Sechs statt der acht des Servers: Auf einem
 *  Telefon stehen sonst zehn Säulen auf 300 px. Zusammengelegt wird, was
 *  dieselbe Frage beantwortet — Geld von Land und Bund, und der Rest der
 *  Ausgaben. */
const SCHRITTE: { label: string; keys: string[] }[] = [
  { label: "Steuern", keys: ["taxes"] },
  { label: "Zuweisungen, Erstattungen", keys: ["grants", "reimbursements"] },
  { label: "übrige Einnahmen", keys: ["other_revenues"] },
  { label: "Personal", keys: ["staff"] },
  { label: "Sozialleistungen, Zuschüsse", keys: ["transfers"] },
  { label: "übrige Ausgaben", keys: ["goods_services", "other_expenses"] },
];

export type BrueckenDaten = {
  start: { label: string; value: number };
  steps: { label: string; value: number }[];
  end: { label: string; value: number };
};

/** Die Brücke in Mio. € — vom Plan des Vorjahres zum Entwurf.
 *
 *  Die Werte bleiben UNGERUNDET (die Grafik rundet beim Beschriften), sonst
 *  gingen sechs gerundete Schritte nicht mehr auf das gerundete Ende auf. Ein
 *  Schlüssel, den diese Tabelle nicht kennt, fällt nicht weg, sondern in den
 *  Rest seiner Seite: Eine Brücke, die einen Schritt verschluckt, ginge nicht
 *  mehr auf. */
export function bruecke(e: OffenerEntwurf): BrueckenDaten | null {
  if (!e.bridge) return null;
  const bekannt = new Set(SCHRITTE.flatMap((s) => s.keys));
  const summe = (keys: string[], rest?: "revenue" | "expense") =>
    e.bridge!.steps
      .filter((s) => keys.includes(s.key) || (rest && s.side === rest && !bekannt.has(s.key)))
      .reduce((n, s) => n + s.change, 0) / 1e6;
  return {
    start: { label: `Plan ${e.previous_year}`, value: e.bridge.start / 1e6 },
    steps: SCHRITTE.map((s) => ({
      label: s.label,
      value: summe(s.keys,
        s.keys.includes("other_revenues") ? "revenue"
          : s.keys.includes("other_expenses") ? "expense" : undefined),
    })),
    end: { label: `Entwurf ${e.year}`, value: e.bridge.end / 1e6 },
  };
}

// --- Die Bereiche -----------------------------------------------------------

export type BereichsAenderung = EntwurfBereich & { change: number | null };

/** Die Teilhaushalte, die größte Veränderung der Ausgaben zuerst.
 *  Ohne Vorjahresspalte bleibt die Reihenfolge des Servers (nach Größe). */
export function bereichsAenderungen(e: OffenerEntwurf): BereichsAenderung[] {
  const mit = e.areas.map((a) => ({
    ...a,
    change: a.previous_expenses == null ? null : a.expenses - a.previous_expenses,
  }));
  if (mit.some((a) => a.change == null)) return mit;
  return [...mit].sort((x, y) => Math.abs(y.change!) - Math.abs(x.change!));
}

// --- Der Ausblick -----------------------------------------------------------

export type AusblickArt = "actual" | "plan" | "financial_plan";

/** Die Reihe für `<VorzeichenSaeulen>`: Jahre, Art je Säule, Werte in Mio. €
 *  und die Stelle des Entwurfs (sie bekommt die Signal-Marke).
 *
 *  Der Entwurf zeichnet sich wie ein Plan — er IST einer, nur noch nicht
 *  beschlossen. Dass die markierte Säule der Entwurf ist, sagt die Zeile
 *  über der Grafik; eine fünfte Füllung dafür wäre eine zu viel. */
export function ausblick(e: OffenerEntwurf): {
  categories: string[]; kinds: AusblickArt[]; values: number[]; highlight: number[];
} {
  const reihe = [...e.outlook].sort((a, b) => a.year - b.year);
  return {
    categories: reihe.map((r) => String(r.year)),
    kinds: reihe.map((r) => (r.kind === "draft" ? "plan" : r.kind)),
    values: reihe.map((r) => r.result / 1e6),
    highlight: reihe.flatMap((r, i) => (r.kind === "draft" ? [i] : [])),
  };
}

/** Der Satz zum Ausblick — wie viele der Finanzplanungsjahre im Minus stehen. */
export function ausblickSatz(e: OffenerEntwurf): string | null {
  const fp = e.outlook.filter((r) => r.kind === "financial_plan").sort((a, b) => a.year - b.year);
  if (!fp.length) return null;
  const bis = fp[fp.length - 1].year;
  const minus = fp.filter((r) => (mio(r.result) ?? 0) < 0);
  if (minus.length === fp.length) {
    return `Auch für ${fp[0].year} bis ${bis} rechnet die Verwaltung jedes Jahr mit einem Minus.`;
  }
  if (!minus.length) {
    return `Für ${fp[0].year} bis ${bis} rechnet die Verwaltung ohne Minus.`;
  }
  return `Für ${minus.map((r) => r.year).join(", ")} rechnet die Verwaltung mit einem Minus.`;
}

// --- Haushaltssicherung -----------------------------------------------------

export type Sicherung = NonNullable<Entwurf["security"]>;

/** Der Satz über der Karte. Mit der Rechnung des Vorberichts nennt er den
 *  ungedeckten Betrag; ohne sie nur, was der Vorbericht feststellt. */
export function sicherungsSatz(s: Sicherung): string {
  return s.reserve
    ? `Die Rücklage reicht nicht mehr: ${millionen(s.reserve.uncovered)} Millionen Euro bleiben ungedeckt.`
    : "Die Stadt muss ein Haushaltssicherungskonzept aufstellen.";
}

/** Die Rechnung des Vorberichts als Brücke: Rücklage, das erwartete Minus
 *  des laufenden Jahres, das Minus des Entwurfs — und was offen bleibt.
 *
 *  Die Werte sind die des Dokuments, nicht nachgerechnet: Der Text rundet auf
 *  eine Nachkommastelle (197,8 − 64,9 − 170,1 = −37,2), der Entwurf nennt
 *  170.145.721 €. Die Grafik duldet diese Rundung (0,15 Mio. €). */
export function sicherungsBruecke(s: Sicherung, year: number): BrueckenDaten | null {
  const r = s.reserve;
  if (!r) return null;
  return {
    start: { label: `Rücklage Ende ${r.forecast_year - 1}`, value: r.amount / 1e6 },
    steps: [
      { label: `Minus ${r.forecast_year}, erwartet`, value: -r.forecast_deficit / 1e6 },
      { label: `Minus ${year}, Entwurf`, value: -r.draft_deficit / 1e6 },
    ],
    end: { label: "ungedeckt", value: -r.uncovered / 1e6 },
  };
}

type Massnahme = NonNullable<Sicherung["concept"]>["measures"][number];
export type SicherungsMassnahme = { label: string; first: number; last: number };

/** Die größten Maßnahmen des Konzepts im Entwurfsjahr — und was die übrigen
 *  zusammen bringen. Gezählt werden die Maßnahmen des ERGEBNIShaushalts
 *  (Erträge und Aufwendungen): Nur sie stehen in der Entlastung der Tabelle
 *  darüber, und so ergeben Zeilen plus Rest genau deren Zahl. `first` ist das
 *  Entwurfsjahr, `last` das letzte Jahr des Konzepts. */
export function groessteMassnahmen(s: Sicherung, year: number, anzahl = 4): {
  top: SicherungsMassnahme[]; rest: SicherungsMassnahme & { count: number }; lastYear: number;
} | null {
  const jahre = s.concept?.years.map((z) => z.year) ?? [];
  const lastYear = jahre[jahre.length - 1];
  if (!s.concept?.measures?.length || lastYear == null) return null;
  const wert = (m: Massnahme, y: number) => m.amounts.find((a) => a.year === y)?.amount ?? 0;
  const alle = s.concept.measures
    .filter((m) => m.kind === "revenue" || m.kind === "expense")
    .map((m) => ({ label: m.label, first: wert(m, year), last: wert(m, lastYear) }))
    .sort((a, b) => b.first - a.first);
  if (!alle.length) return null;
  const uebrige = alle.slice(anzahl);
  return {
    top: alle.slice(0, anzahl),
    rest: {
      label: "", count: uebrige.length,
      first: uebrige.reduce((n, m) => n + m.first, 0),
      last: uebrige.reduce((n, m) => n + m.last, 0),
    },
    lastYear,
  };
}

/** Ein Stand in Mio. — „197,8" oder „−170,1", ohne Plus: Ein Bestand ist
 *  keine Veränderung. */
export function mioStand(euro: number): string {
  const v = mio(euro) ?? 0;
  return `${v < 0 ? "−" : ""}${deMio(Math.abs(v))}`;
}

// --- Kleine Formate ---------------------------------------------------------

const MONAT = ["Jan.", "Feb.", "März", "Apr.", "Mai", "Juni", "Juli", "Aug.", "Sept.",
  "Okt.", "Nov.", "Dez."];

/** „1. Dez." aus „2026-12-01" — aus den Ziffern gelesen, nicht über `Date`:
 *  Ein Datum ohne Uhrzeit ist kein Zeitpunkt, und `new Date("2026-12-01")`
 *  rutscht westlich von Greenwich auf den Vortag. */
export function tagMonat(iso: string): string {
  const [, m, d] = iso.split("-").map(Number);
  return `${d}. ${MONAT[m - 1] ?? ""}`.trim();
}

/** „+12,5" / „−3,1" in Mio. — das Minus als echtes Minuszeichen. */
export function mioMitVorzeichen(euro: number): string {
  const v = mio(euro) ?? 0;
  if (v === 0) return "±0,0";
  return `${v > 0 ? "+" : "−"}${deMio(Math.abs(v))}`;
}

/** Wie die Tarife auf der Kachel heißen. Die Unterlage schreibt „Gebühr je
 *  Meter Quadratwurzel bei wöchentlicher Reinigung" — richtig, aber drei
 *  Zeilen lang. Ein Schlüssel ohne Eintrag behält den Namen der Unterlage. */
const TARIF_NAME: Record<string, string> = {
  base_fee: "Abfall: Grundgebühr",
  per_litre_fee: "Abfall: je Liter Behälter",
  street_cleaning_per_metre: "Straßenreinigung: je Meter Quadratwurzel",
};

export function tarifName(key: string, label: string): string {
  return TARIF_NAME[key] ?? label;
}

/** Stellen: „823" oder „1.789,5" — Nachkommastelle nur, wo es eine gibt. */
export function stellen(v: number): string {
  return zahlDe(v, { maximumFractionDigits: 2 });
}

/** Ein Tarif in Euro: „75,00 €". */
export function tarif(v: number): string {
  return `${zahlDe(v, { minimumFractionDigits: 2, maximumFractionDigits: 2 })} €`;
}
