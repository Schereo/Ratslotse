import { describe, expect, it } from "vitest";
import {
  abschnitteAusBausteinen, ergebnisOutcome, haltungTon, mitBeleg, sichtbareBausteine, urteil,
} from "./bausteine";

describe("sichtbareBausteine", () => {
  it("drops unknown and empty blocks and numbers the headings like the Markdown version", () => {
    const b = sichtbareBausteine([
      { typ: "verdict", titel: "soll weg", daten: { urteil: "nein", text: "Kein Verbot [5]." } },
      { typ: "timeline", titel: "Verlauf", daten: { stationen: [{ datum: "2025", text: "Bericht" }] } },
      { typ: "erfunden", titel: "x", daten: { text: "y" } },
      { typ: "figures", titel: "Leer", daten: { zahlen: [] } },
      { typ: "table", titel: "Ohne Zeilen", daten: { spalten: ["a"], zeilen: "kaputt" } },
      { typ: "next_steps", daten: { punkte: [{ text: "Haushalt" }] } },
      null, "Text",
    ]);
    expect(b.map((x) => [x.typ, x.titel, x.anker])).toEqual([
      ["verdict", "", null],
      ["timeline", "Verlauf", 0],
      ["next_steps", "Wie es weitergeht", 1],
    ]);
    expect(abschnitteAusBausteinen(b)).toEqual(["Verlauf", "Wie es weitergeht"]);
  });

  it("accepts anything without throwing", () => {
    expect(sichtbareBausteine(undefined)).toEqual([]);
    expect(sichtbareBausteine({ typ: "answer" })).toEqual([]);
    expect(sichtbareBausteine([{ typ: "answer", daten: ["x"] }])).toEqual([]);
  });
});

describe("tints and labels", () => {
  it("maps stances, verdicts and outcomes", () => {
    expect(["dafür", "dagegen", "gespalten", "offen", ""].map(haltungTon))
      .toEqual(["pos", "neg", "mix", "neutral", "neutral"]);
    expect(urteil("Nein")).toEqual({ label: "Nein", ton: "neg" });
    expect(urteil("vielleicht")).toBeNull();
    expect(["beschlossen", "einstimmig abgelehnt", "vertagt", "zur Kenntnis genommen", "beraten"]
      .map(ergebnisOutcome)).toEqual(["accepted", "rejected", "postponed", "noted", null]);
  });
});

describe("mitBeleg", () => {
  it("appends a missing source once, never twice", () => {
    expect(mitBeleg("Antrag abgelehnt.", "18358")).toBe("Antrag abgelehnt. [18358]");
    expect(mitBeleg("Antrag abgelehnt [18358].", "[18358]")).toBe("Antrag abgelehnt [18358].");
    expect(mitBeleg("Laut Protokoll dagegen.", "Protokoll vom 15.12.2025")).toBe("Laut Protokoll dagegen.");
    expect(mitBeleg("Bau begonnen.", "Pressemitteilung vom 02.10.2026"))
      .toBe("Bau begonnen. (Pressemitteilung vom 02.10.2026)");
    expect(mitBeleg("Text", "")).toBe("Text");
  });
});
