import { describe, expect, it } from "vitest";
import {
  abschnitteAusBausteinen, abstandText, ergebnisOutcome, haltungTon, mitBeleg, sichtbareBausteine, urteil,
  zahlenSpalten, zahlTeile,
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

describe("abstandText", () => {
  const heute = new Date(2026, 11, 4, 15, 30);
  it("counts calendar days from today, in words", () => {
    expect(["04.12.2026", "2026-12-05", "10.12.2026", "21.12.2026", "22.02.2027"].map((d) => abstandText(d, heute)))
      .toEqual(["heute", "morgen", "in 6 Tagen", "in 2 Wochen", "in 3 Monaten"]);
  });
  it("says nothing about the past or about no date", () => {
    expect(["03.12.2026", "offen", "", undefined].map((d) => abstandText(d, heute))).toEqual(["", "", "", ""]);
  });
});

describe("zahlTeile", () => {
  it("finds the first German number with its surroundings", () => {
    expect(zahlTeile("rund 3,3 ha")).toEqual({ vor: "rund ", wert: 3.3, nachkomma: 1, gruppiert: false, nach: " ha" });
    expect(zahlTeile("1.250.000 €")).toMatchObject({ wert: 1250000, gruppiert: true, nach: " €" });
    expect(zahlTeile("0,6")).toMatchObject({ wert: 0.6, nachkomma: 1 });
  });
  it("leaves bare years and figures without a number alone", () => {
    expect(zahlTeile("2027")).toBeNull();
    expect(zahlTeile("einstimmig")).toBeNull();
    expect(zahlTeile("ab 2027")).toMatchObject({ wert: 2027 });
  });
});

describe("zahlenSpalten", () => {
  it("marks columns that mostly hold numbers", () => {
    expect(zahlenSpalten(3, [["2025", "57,3 Mio. €", "Plan"], ["2026", "61,0 Mio. €", "Ist"]]))
      .toEqual([true, true, false]);
  });
});
