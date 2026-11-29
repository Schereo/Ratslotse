import { describe, expect, it } from "vitest";
import { suchwegWeiter, type SuchwegEintrag } from "./qa-schritte";
import { FOLGE_ABSTAND, folgtDemEnde, schrittLaeuft } from "./recherche-schritte";

describe("die Rahmen des Nachfassens", () => {
  // Der Server schickt sie OHNE `step`-Kennung (anders als „Frag den Rat“) —
  // gelesen werden sie trotzdem mit demselben `suchwegWeiter`.
  it("text öffnet, detail schließt den letzten Eintrag", () => {
    let l: SuchwegEintrag[] = [];
    l = suchwegWeiter(l, { type: "step", text: "Das Gefundene gegen die Frage halten", remaining: 30 });
    expect(schrittLaeuft(l)).toBe(true);
    l = suchwegWeiter(l, { type: "step", detail: "da fehlt noch etwas" });
    l = suchwegWeiter(l, { type: "step", text: "Ich lese die Ratsdebatte nach" });
    l = suchwegWeiter(l, { type: "step", detail: "10 Wortbeiträge gelesen" });
    expect(l.map((e) => [e.text, e.detail])).toEqual([
      ["Das Gefundene gegen die Frage halten", "da fehlt noch etwas"],
      ["Ich lese die Ratsdebatte nach", "10 Wortbeiträge gelesen"],
    ]);
    expect(schrittLaeuft(l)).toBe(false);
  });
  it("text und detail in einem Rahmen sind ein fertiger Eintrag", () => {
    const l = suchwegWeiter([], { text: "Nachfassen abgeschlossen", detail: "3 Beschlüsse dazugekommen" });
    expect(l).toHaveLength(1);
    expect(schrittLaeuft(l)).toBe(false);
  });
  it("ein Rahmen ohne Text, Ergebnis und Kennung ändert nichts", () => {
    const l: SuchwegEintrag[] = [{ step: "", text: "a" }];
    expect(suchwegWeiter(l, { type: "step", remaining: 12 })).toBe(l);
    expect(suchwegWeiter([], { detail: "verwaist" })).toEqual([]);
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
