import { describe, expect, it } from "vitest";
import {
  dayWord, firstSentence, formalActTitle, groupFormalActs, listTitle, outcomeCounts,
  priorStations, roughlyIn, sessionPhase, splitNumber,
} from "./session-page";

// Die Tabelle aus Plan § 4.3: vorher, läuft, vorbei ohne Protokoll, vorbei mit.
describe("sessionPhase", () => {
  const ausschuss = { committee: "Verkehrsausschuss", session_time: "17:00", live_until: "20:00" };
  const um = (iso: string) => new Date(iso);

  it("vorher: heute oder später, nicht live", () => {
    expect(sessionPhase({ ...ausschuss, session_date: "2026-09-21" }, um("2026-09-20T10:00:00"))).toBe("before");
    expect(sessionPhase({ ...ausschuss, session_date: "2026-09-21" }, um("2026-09-21T16:29:00"))).toBe("before");
  });
  it("läuft: Startzeit erreicht, Ende nicht — 16:29 gegen 17:00", () => {
    expect(sessionPhase({ ...ausschuss, session_date: "2026-09-21" }, um("2026-09-21T17:00:00"))).toBe("live");
    expect(sessionPhase({ ...ausschuss, session_date: "2026-09-21" }, um("2026-09-21T19:59:00"))).toBe("live");
  });
  it("vorbei ohne Protokoll und mit", () => {
    expect(sessionPhase({ ...ausschuss, session_date: "2026-09-21" }, um("2026-09-22T09:00:00"))).toBe("past");
    // Am selben Abend nach dem Ende: nicht wieder „vorher“.
    expect(sessionPhase({ ...ausschuss, session_date: "2026-09-21" }, um("2026-09-21T20:00:00"))).toBe("past");
    expect(sessionPhase({ ...ausschuss, session_date: "2026-09-21", has_protocol: true }, um("2026-09-22T09:00:00")))
      .toBe("protocol");
  });
});

describe("Kicker", () => {
  it("nennt Heute und Morgen, sonst den Wochentag", () => {
    const jetzt = new Date("2026-09-20T10:00:00");
    expect(dayWord("2026-09-20", jetzt)).toBe("Heute");
    expect(dayWord("2026-09-21", jetzt)).toBe("Morgen");
    expect(dayWord("2026-09-28", jetzt)).toMatch(/^Montag$/);   // Zusage: der Wochentag, ausgeschrieben
  });
});

describe("firstSentence", () => {
  it("endet nicht an Ordnungszahl, Datum oder Abkürzung", () => {
    expect(firstSentence("Ab 1. März 2027 kostet die Stunde 2,20 Euro. Bisher waren es 1,80 Euro."))
      .toBe("Ab 1. März 2027 kostet die Stunde 2,20 Euro.");
    expect(firstSentence("Es geht z. B. um Schulen. Mehr nicht.")).toBe("Es geht z. B. um Schulen.");
    expect(firstSentence("Rund 3 Mio. Euro fehlen. Der Rat berät.")).toBe("Rund 3 Mio. Euro fehlen.");
    expect(firstSentence("Der Plan gilt bis 2027. Danach endet er.")).toBe("Der Plan gilt bis 2027.");
    expect(firstSentence("Ohne Punkt am Ende")).toBe("Ohne Punkt am Ende");
    expect(firstSentence(null)).toBeNull();
  });
});

describe("listTitle", () => {
  it.each([
    ["Änderung der \"Satzung der Stadt Oldenburg (Oldb) über die Mittagsverpflegung\": Ausgabepreis", "Änderung der „Satzung über die Mittagsverpflegung“: Ausgabepreis"],
    ["Änderung der Satzung über die Abfallwirtschaft in der Stadt Oldenburg (Oldb)", "Änderung der Satzung über die Abfallwirtschaft in der Stadt Oldenburg"],
    ["Jahresrechnung der Stadt Oldenburg (Oldb) und der selbständigen Stiftungen", "Jahresrechnung der Stadt Oldenburg und der selbständigen Stiftungen"],
    ["Feststellung des Namens Stadt Oldenburg (Oldb)", "Feststellung des Namens Stadt Oldenburg (Oldb)"],
    ["Überplanmäßige Bewilligung von Mehrauszahlungen in Höhe von 104.525,16 Euro für den Wallring", "104.525,16 € überplanmäßig für den Wallring"],
    ["Antrag FDP-Fraktion vom 12.11.2026: Ehemaliger Fliegerhorst", "Ehemaliger Fliegerhorst"],
  ])("%s", (title, short) => expect(listTitle(title, true)).toBe(short));
});

describe("Zählung und Gruppen", () => {
  it("zählt Ergebnisse von Punkten, null entfällt", () => {
    const r = outcomeCounts(["Ö 1", "Ö 5", "Ö 6", "Ö 7", "Ö 15.3"],
      { "5": "noted", "6": "accepted", "7": "accepted", "15.3": "postponed" });
    expect(r).toEqual({ counts: [["accepted", 2], ["noted", 1], ["postponed", 1]], withResult: 4 });
  });
  it("legt nur AUFEINANDERFOLGENDE Formalakte zusammen", () => {
    const formal = new Set(["Ö 5", "Ö 6", "Ö 7", "Ö 10"]);
    expect(groupFormalActs(["Ö 5", "Ö 6", "Ö 7", "Ö 8", "Ö 10"], (n) => formal.has(n)))
      .toEqual([["Ö 5", "Ö 6", "Ö 7"], ["Ö 8"], ["Ö 10"]]);
    expect(formalActTitle(["Widmung der Straße X", "Widmung Y", "Widmung Z"])).toBe("Drei Widmungen");
    expect(formalActTitle(["Widmung X", "Teileinziehung Y"])).toBe("Zwei straßenrechtliche Formalakte");
  });
  it("trennt das Präfix von der Nummer und findet frühere Stationen", () => {
    expect(splitNumber("Ö 11.1")).toEqual({ prefix: "Ö", rest: "11.1" });
    expect(splitNumber("DZT 1")).toEqual({ prefix: "DZT", rest: "1" });
    const weg = [{ ksinr: 1, session_date: "2026-06-03" }, { ksinr: 2, session_date: "2026-06-08" },
      { ksinr: 3, session_date: "2026-06-29" }];
    expect(priorStations(weg, 2, "2026-06-08")).toEqual([weg[0]]);
  });
});

describe("roughlyIn", () => {
  const jetzt = new Date("2026-11-12T09:00:00");
  it("rundet auf Wochen, nah dran auf Tage", () => {
    expect(roughlyIn("2026-11-14", jetzt)).toBe("in den nächsten Tagen");
    expect(roughlyIn("2026-11-20", jetzt)).toBe("in etwa einer Woche");
    expect(roughlyIn("2026-12-10", jetzt)).toBe("in etwa 4 Wochen");
  });
  it("sagt nichts, wenn das Datum vorbei ist", () => {
    expect(roughlyIn("2026-11-01", jetzt)).toBeNull();
  });
});
