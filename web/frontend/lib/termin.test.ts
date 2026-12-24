import { describe, expect, it } from "vitest";
import { terminWort } from "./termin";

// Montag, 21.12.2026, mittags — der Tag, an dem Tim danach fragte.
const MO = new Date(2026, 11, 21, 12, 0);
const FR = new Date(2026, 11, 25, 12, 0);

describe("terminWort — wie weit ein Sitzungstag weg ist", () => {
  it("heute, morgen, übermorgen nach Kalendertagen", () => {
    expect(terminWort("2026-12-21", MO)).toBe("Heute");
    expect(terminWort("2026-12-22", MO)).toBe("Morgen");
    expect(terminWort("2026-12-23", MO)).toBe("Übermorgen");
  });

  it("zählt Kalenderwochen ab Montag, nicht Tage durch sieben", () => {
    expect(terminWort("2026-12-24", MO)).toBe("Diese Woche");   // Do, 3 Tage
    expect(terminWort("2026-12-27", MO)).toBe("Diese Woche");   // So, 6 Tage
    expect(terminWort("2026-12-28", MO)).toBe("Nächste Woche"); // Mo, 7 Tage
    // Freitag: der Montag in drei Tagen ist schon nächste Woche
    expect(terminWort("2026-12-28", FR)).toBe("Nächste Woche");
    expect(terminWort("2026-12-31", FR)).toBe("Nächste Woche"); // Do, 6 Tage
  });

  it("weiter weg in ganzen Wochen, auch über den Jahreswechsel", () => {
    expect(terminWort("2027-01-04", MO)).toBe("In 2 Wochen");
    expect(terminWort("2027-01-14", MO)).toBe("In 3 Wochen");
  });

  it("um Mitternacht kippt der Tag, nicht die Uhrzeit der Sitzung", () => {
    const spaet = new Date(2026, 11, 21, 23, 59);
    expect(terminWort("2026-12-22", spaet)).toBe("Morgen");
    const frueh = new Date(2026, 11, 22, 0, 1);
    expect(terminWort("2026-12-22", frueh)).toBe("Heute");
  });

  it("nichts für Vergangenes oder Unlesbares", () => {
    expect(terminWort("2026-12-20", MO)).toBeNull();
    expect(terminWort("", MO)).toBeNull();
  });
});
