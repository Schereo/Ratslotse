import { describe, expect, it } from "vitest";
import { istWeihnachtszeit } from "./weihnachten";

/** Die Deko kommt jedes Jahr von selbst — kein Schalter, keine Jahreszahl im
 *  Code. Hält das Fenster fest, an dem Mütze, Schnee, Eiszapfen und Kugeln
 *  hängen (lib/mascot-theme.ts), für dieses und spätere Jahre. */
const am = (j: number, m: number, t: number) => new Date(j, m - 1, t, 12);

describe("istWeihnachtszeit", () => {
  it.each([2026, 2027, 2030, 2041])("%i: 1. bis 26. Dezember", (jahr) => {
    expect(istWeihnachtszeit(am(jahr, 11, 30))).toBe(false);
    expect(istWeihnachtszeit(am(jahr, 12, 1))).toBe(true);
    expect(istWeihnachtszeit(am(jahr, 12, 24))).toBe(true);
    expect(istWeihnachtszeit(am(jahr, 12, 26))).toBe(true);
    expect(istWeihnachtszeit(am(jahr, 12, 27))).toBe(false);
    expect(istWeihnachtszeit(am(jahr + 1, 1, 6))).toBe(false);
  });
});
