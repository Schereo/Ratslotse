import { describe, expect, it } from "vitest";
import {
  FOLGE_ABSTAND, folgtDemEnde, schrittLaeuft, schritteWeiter, type RechercheSchritt,
} from "./recherche-schritte";

describe("schritteWeiter", () => {
  it("text öffnet, detail schließt den letzten Eintrag", () => {
    let l: RechercheSchritt[] = [];
    l = schritteWeiter(l, { text: "Das Gefundene gegen die Frage halten" });
    expect(schrittLaeuft(l)).toBe(true);
    l = schritteWeiter(l, { detail: "da fehlt noch etwas" });
    l = schritteWeiter(l, { text: "Mir fehlt der Stand von 2026." });
    l = schritteWeiter(l, { detail: "2 weitere Beschlüsse" });
    expect(l).toEqual([
      { text: "Das Gefundene gegen die Frage halten", detail: "da fehlt noch etwas" },
      { text: "Mir fehlt der Stand von 2026.", detail: "2 weitere Beschlüsse" },
    ]);
    expect(schrittLaeuft(l)).toBe(false);
  });
  it("text und detail in einem Rahmen sind ein fertiger Eintrag", () => {
    expect(schritteWeiter([], { text: "Befunde notieren", detail: "3 Beschlüsse dazugekommen" }))
      .toEqual([{ text: "Befunde notieren", detail: "3 Beschlüsse dazugekommen" }]);
  });
  it("ein Ergebnis ohne offenen Eintrag und leere Rahmen ändern nichts", () => {
    expect(schritteWeiter([], { detail: "verwaist" })).toEqual([]);
    const l = [{ text: "a" }];
    expect(schritteWeiter(l, {})).toBe(l);
    expect(schritteWeiter(l, { text: 7, detail: null })).toBe(l);
  });
  it("verändert die übergebene Liste nicht", () => {
    const l: RechercheSchritt[] = [{ text: "a" }];
    schritteWeiter(l, { detail: "b" });
    expect(l).toEqual([{ text: "a" }]);
  });
});

describe("folgtDemEnde", () => {
  it("folgt, solange das Ende in Reichweite ist", () => {
    expect(folgtDemEnde(700, 800)).toBe(true);                      // sichtbar
    expect(folgtDemEnde(800 + FOLGE_ABSTAND - 1, 800)).toBe(true);  // knapp darunter
  });
  it("zieht niemanden weg, der hochgescrollt hat", () => {
    expect(folgtDemEnde(800 + FOLGE_ABSTAND, 800)).toBe(false);
    expect(folgtDemEnde(4000, 800)).toBe(false);
  });
});
