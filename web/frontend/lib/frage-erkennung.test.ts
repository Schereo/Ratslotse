import { describe, expect, it } from "vitest";
import { isQuestion } from "./frage-erkennung";

describe("isQuestion", () => {
  it("recognises German questions with or without question mark", () => {
    expect(isQuestion("Hast du schon die neue Tagesordnung vom Finanzausschuss?")).toBe(true);
    expect(isQuestion("Was passiert auf dem alten Gelände der Diakonie am Schützenweg?")).toBe(true);
    expect(isQuestion("Gibt es eine Resolution gegen gutscheine")).toBe(true);
    expect(isQuestion("Wann war der letzte AWB?")).toBe(true);
    expect(isQuestion("Kita gebühren?")).toBe(true);
  });

  it("ignores plain keyword searches and single words", () => {
    expect(isQuestion("Kita gebühren")).toBe(false);
    expect(isQuestion("Wasserspender")).toBe(false);
    expect(isQuestion("Schützenweg Bplan")).toBe(false);
    expect(isQuestion("22/0730/1")).toBe(false);
    expect(isQuestion("?")).toBe(false);
    expect(isQuestion("")).toBe(false);
  });
});
