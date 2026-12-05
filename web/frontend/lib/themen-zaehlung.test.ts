import { describe, expect, it } from "vitest";

import { ZAEHLFENSTER_MS, wirdNochGezaehlt } from "./themen-zaehlung";

const JETZT = Date.parse("2026-12-05T10:15:30Z");

describe("wirdNochGezaehlt", () => {
  it("fragt nach, solange ein junges Thema noch nicht gezählt ist", () => {
    expect(wirdNochGezaehlt([{ matched: false, created_at: "2026-12-05T10:15:00" }], JETZT)).toBe(true);
  });

  it("hört auf, sobald die Zahl da ist", () => {
    expect(wirdNochGezaehlt([{ matched: true, created_at: "2026-12-05T10:15:00" }], JETZT)).toBe(false);
  });

  it("lässt alte ungezählte Themen dem Wochenlauf", () => {
    const alt = new Date(JETZT - ZAEHLFENSTER_MS - 1000).toISOString().slice(0, 19);
    expect(wirdNochGezaehlt([{ matched: false, created_at: alt }], JETZT)).toBe(false);
  });

  it("liest den Zeitstempel ohne Zone als UTC, nicht als Ortszeit", () => {
    // Eine Stunde früher in UTC — als Ortszeit (MEZ) gelesen läge es im Fenster.
    expect(wirdNochGezaehlt([{ matched: false, created_at: "2026-12-05T09:15:00" }], JETZT)).toBe(false);
    expect(wirdNochGezaehlt([{ matched: false, created_at: "2026-12-05T10:15:00Z" }], JETZT)).toBe(true);
  });

  it("verträgt leere und fehlerhafte Eingaben", () => {
    expect(wirdNochGezaehlt(undefined, JETZT)).toBe(false);
    expect(wirdNochGezaehlt([], JETZT)).toBe(false);
    expect(wirdNochGezaehlt([{ matched: false, created_at: "" }], JETZT)).toBe(false);
  });
});
