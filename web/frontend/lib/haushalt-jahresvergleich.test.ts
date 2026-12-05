import { describe, expect, it } from "vitest";
import type { HaushaltZeile } from "./haushalt";
import { bereichSchluessel, gegenstueck, inReihenfolge } from "./haushalt-jahresvergleich";

const zeile = (area: string, expenses: number, is_total: 0 | 1 = 0): HaushaltZeile =>
  ({ area, revenues: 0, expenses, result: -expenses, is_total, source_url: null });

// Plan 2025 (Namen aus dem Wörterbuch) gegen den Entwurf 2027 (neue Namen,
// Teilhaushalt aus dem Entwurf selbst).
const plan2025 = [
  zeile("Summe", 817_300_000, 1),
  zeile("Soziales und Gesundheit", 268_400_000),
  zeile("Schule und Bildung", 80_000_000),
  zeile("Kultur, Museen, Sport", 40_000_000),
];
const entwurf2027 = [
  zeile("Summe", 939_100_000, 1),
  zeile("Soziales und Gesundheit", 300_900_000),
  zeile("Schule, Bildung und Sport", 88_200_000),
  zeile("Kultur und Museen", 27_400_000),
];
const thh2027 = { "Soziales und Gesundheit": 10, "Schule, Bildung und Sport": 12, "Kultur und Museen": 6 };

describe("Bereiche über den Teilhaushalt zuordnen", () => {
  it("findet einen umbenannten Bereich über seine Nummer", () => {
    expect(bereichSchluessel("Schule, Bildung und Sport", thh2027))
      .toBe(bereichSchluessel("Schule und Bildung"));
    expect(gegenstueck("Kultur und Museen", thh2027, plan2025, null)?.area)
      .toBe("Kultur, Museen, Sport");
  });

  it("fällt ohne Nummer auf den Namen zurück — und findet dann nichts Falsches", () => {
    expect(bereichSchluessel("Ein ganz neuer Bereich")).toBe("name:Ein ganz neuer Bereich");
    expect(gegenstueck("Ein ganz neuer Bereich", null, plan2025, null)).toBeNull();
  });

  it("nimmt nie die Summenzeile als Gegenstück", () => {
    expect(gegenstueck("Summe", null, plan2025, null)).toBeNull();
  });
});

describe("inReihenfolge — das Vergleichsjahr in der Reihe des gezeigten", () => {
  const reihe = (zeilen: HaushaltZeile[]) =>
    zeilen.filter((z) => !z.is_total).map((z) => ({ z, value: z.expenses ?? 0 }));

  it("ordnet nach dem gezeigten Jahr und gibt dessen Farbplatz mit", () => {
    // Gezeigt 2027 in eigener Reihenfolge: Kultur vor Schule.
    const jetzt = [reihe(entwurf2027)[0], reihe(entwurf2027)[2], reihe(entwurf2027)[1]];
    const r = inReihenfolge(jetzt, thh2027, reihe(plan2025), null);
    expect(r.map((e) => [e.eintrag.z.area, e.index])).toEqual([
      ["Soziales und Gesundheit", 0],
      ["Kultur, Museen, Sport", 1],
      ["Schule und Bildung", 2],
    ]);
  });

  it("hängt Bereiche, die es nur im Vergleichsjahr gab, ohne Farbplatz an", () => {
    const r = inReihenfolge(reihe(entwurf2027).slice(0, 1), thh2027, reihe(plan2025), null);
    expect(r[0].index).toBe(0);
    expect(r.slice(1).every((e) => e.index === null)).toBe(true);
    expect(r).toHaveLength(3);
  });
});
