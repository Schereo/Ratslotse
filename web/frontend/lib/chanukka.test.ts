import { describe, expect, it } from "vitest";
import { chanukkaAbend } from "./chanukka";

/** Ortszeit — der Leuchter richtet sich nach der Uhr der lesenden Person. */
const um = (j: number, m: number, t: number, h: number) => new Date(j, m - 1, t, h);

describe("chanukkaAbend", () => {
  it("2026: erste Kerze am Abend des 4.12., achte am Abend des 11.12.", () => {
    expect(chanukkaAbend(um(2026, 12, 4, 12))).toBeNull();
    expect(chanukkaAbend(um(2026, 12, 4, 17))).toBe(1);
    expect(chanukkaAbend(um(2026, 12, 5, 12))).toBe(1);
    expect(chanukkaAbend(um(2026, 12, 5, 18))).toBe(2);
    expect(chanukkaAbend(um(2026, 12, 11, 18))).toBe(8);
    expect(chanukkaAbend(um(2026, 12, 12, 12))).toBe(8);
    expect(chanukkaAbend(um(2026, 12, 12, 17))).toBeNull();
  });

  it("2027 läuft über den Jahreswechsel", () => {
    expect(chanukkaAbend(um(2027, 12, 24, 18))).toBe(1);
    expect(chanukkaAbend(um(2027, 12, 31, 18))).toBe(8);
    expect(chanukkaAbend(um(2028, 1, 1, 12))).toBe(8);
    expect(chanukkaAbend(um(2028, 1, 1, 18))).toBeNull();
  });

  it("2025: 14. bis 22. Dezember", () => {
    expect(chanukkaAbend(um(2025, 12, 14, 18))).toBe(1);
    expect(chanukkaAbend(um(2025, 12, 22, 12))).toBe(8);
  });

  it("ein beliebiger 25. eines anderen Monats ist kein Chanukka", () => {
    expect(chanukkaAbend(um(2026, 3, 25, 12))).toBeNull();
    expect(chanukkaAbend(um(2026, 7, 1, 12))).toBeNull();
  });
});
