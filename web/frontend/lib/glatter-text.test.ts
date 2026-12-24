import { describe, expect, it } from "vitest";
import { sichererSchnitt } from "./glatter-text";

const ANTWORT = [
  "Der Rat hat den **Bebauungsplan 123** am 12. Mai beschlossen [4711, 4712].",
  "",
  "## Abstimmung",
  "",
  "- **SPD** und *Grüne* dafür [4711]",
  "- CDU dagegen [A2]",
  "",
  "| Jahr | Betrag |",
  "| --- | --- |",
  "| 2025 | 1,2 Mio. € |",
].join("\n");

describe("sichererSchnitt", () => {
  it("gibt den fertigen Text unverändert zurück", () => {
    expect(sichererSchnitt(ANTWORT, ANTWORT.length, true)).toBe(ANTWORT);
  });

  it("zeigt an jeder Stelle des Stroms nur einen Anfang des Textes", () => {
    for (let i = 0; i <= ANTWORT.length; i++) {
      const teil = ANTWORT.slice(0, i);
      const sichtbar = sichererSchnitt(teil, i, false);
      expect(ANTWORT.startsWith(sichtbar)).toBe(true);
    }
  });

  it("wächst nie zurück, solange der Strom nur anhängt", () => {
    let zuletzt = 0;
    for (let i = 0; i <= ANTWORT.length; i++) {
      const laenge = sichererSchnitt(ANTWORT.slice(0, i), i, false).length;
      // Ein gehaltener Rest darf stehen bleiben, aber nicht wieder verschwinden.
      expect(laenge).toBeGreaterThanOrEqual(zuletzt - 1);
      zuletzt = Math.max(zuletzt, laenge);
    }
  });

  it("hält halbe Wörter und offene Auszeichnungen zurück", () => {
    const bis = (s: string) => sichererSchnitt(s, s.length, false);
    expect(bis("Der Rat hat den Bebau")).toBe("Der Rat hat den");
    expect(bis("Der Rat hat den **Bebauungsplan ")).toBe("Der Rat hat den");
    expect(bis("Er wurde *knapp ")).toBe("Er wurde");
    expect(bis("am 12. Mai beschlossen [4711, ")).toBe("am 12. Mai beschlossen");
    expect(bis("CDU dagegen [A")).toBe("CDU dagegen");
    expect(bis("Vorab:\n\n## ")).toBe("Vorab:");
    expect(bis("| Jahr | Betrag |\n| --- | --- |\n| 2025 | 1,2 ")).toBe("| Jahr | Betrag |\n| --- | --- |");
  });

  it("lässt Sternchen und Klammern stehen, die keine Auszeichnung sind", () => {
    const bis = (s: string) => sichererSchnitt(s, s.length, false);
    expect(bis("alle Mitarbeiter*innen der Stadt ")).toBe("alle Mitarbeiter*innen der Stadt");
    expect(bis("das Amt [siehe unten] und ")).toBe("das Amt [siehe unten] und");
  });
});
