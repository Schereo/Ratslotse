// "Out of every 100 euros" — the arithmetic behind the 100-euro view, shared
// by the wide chart (components/haushalt/steuereuro.tsx) and the list on
// narrow screens (components/haushalt/area-ranking.tsx). One calculation, or
// the two would disagree about the same year.

import { bereichKanon } from "@/lib/haushalt-bereiche";
import { type HaushaltZeile, mio } from "@/lib/haushalt";

export type EuroFeld = {
  /** Name of the area in the data — `null` for the bundled small ones. */
  area: string | null;
  name: string;
  kurz: string;
  /** Exact amount in euros. */
  value: number;
  /** Whole euros out of 100. */
  euro: number;
};

/** Ganze Euro je Bereich per größtem Rest auf exakt 100 bringen —
 *  simple Rundung ergäbe je nach Jahr 98–102 Felder. */
export function verteile100<T extends { value: number }>(rows: T[], gesamt: number): (T & { euro: number })[] {
  const roh = rows.map((r) => ({ ...r, exakt: (r.value / gesamt) * 100 }));
  const basis = roh.map((r) => ({ ...r, euro: Math.floor(r.exakt) }));
  let rest = 100 - basis.reduce((s, r) => s + r.euro, 0);
  const nachRest = [...basis].sort((a, b) => (b.exakt - b.euro) - (a.exakt - a.euro));
  for (const r of nachRest) {
    if (rest <= 0) break;
    r.euro += 1;
    rest -= 1;
  }
  return basis.filter((r) => r.euro > 0);
}

/** One year's expenses as shares of 100 euros — `null` without a total. */
export function hundertEuro(zeilen: HaushaltZeile[]): {
  felder: EuroFeld[];
  /** Whole euros covered by planned income. */
  eingenommen: number;
  /** The planned deficit in million euros, rounded once from the raw values. */
  fehltMio: number;
} | null {
  const parts = zeilen.filter((z) => z.is_total !== 1);
  const gesamt = zeilen.find((z) => z.is_total === 1);
  if (!gesamt?.expenses) return null;

  // Namen aus dem Wörterbuch (`lib/haushalt-bereiche.ts`): Die Schreibweise
  // wechselt je Jahrgang, die Legende soll beim Jahreswechsel aber nicht
  // mitwandern. `kurz` trägt die Überschrift, `name` die Legende.
  const sortiert = parts
    .map((z) => {
      const kanon = bereichKanon(z.area);
      return { area: z.area as string | null, name: kanon.name, kurz: kanon.kurz, value: z.expenses ?? 0 };
    })
    .filter((r) => r.value > 0)
    .sort((a, b) => b.value - a.value);
  // Ab Platz 10 bündeln — kleiner als 1 Feld wird sonst unsichtbar.
  const gross = sortiert.slice(0, 9);
  const kleine = sortiert.slice(9);
  const rows = kleine.length
    ? [...gross, {
        area: null,
        name: `${kleine.length} kleinere Bereiche`,
        kurz: `${kleine.length} kleinere`,
        value: kleine.reduce((s, r) => s + r.value, 0),
      }]
    : gross;

  const einMio = mio(gesamt.revenues) ?? 0;
  const ausMio = mio(gesamt.expenses) ?? 0;
  return {
    felder: verteile100(rows, gesamt.expenses),
    eingenommen: Math.min(100, Math.round((einMio / ausMio) * 100)),
    // Fehlbetrag aus Rohwerten runden (812,9/883,9 ergäbe 71,0 statt 71,1).
    fehltMio: mio((gesamt.expenses ?? 0) - (gesamt.revenues ?? 0)) ?? 0,
  };
}
