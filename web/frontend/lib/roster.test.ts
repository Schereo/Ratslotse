import { describe, expect, it } from "vitest";
import { arrange, findPeople, orderFromAddress, orderToAddress, type Mode, type Roster } from "./roster";

const member = (slug: string, name: string) => ({
  slug, name, plate: name, faction: slug === "b" ? "CDU" : "SPD", color: "#f00", color_dark: "#f00", list: "SPD", occupation: null, born: 1970,
  area: 1, area_roman: "I", area_name: "Mitte", since: 2021, years: "seit 2021", seats: [],
});
const roster: Roster = {
  term_start: "2026-11-01",
  members: [member("a", "Anna"), member("b", "Ben"), member("c", "Cem")],
  views: [
    { key: "since", sentence: "", groups: [{ key: "2026", label: "Neu dabei", note: null, slugs: ["c"], place_ids: [] }] },
    { key: "faction", sentence: "", groups: [
      { key: "spd", label: "SPD", note: null, slugs: ["a", "c"], place_ids: [] },
      { key: "cdu", label: "CDU", note: null, slugs: ["b"], place_ids: [] },
    ] },
    { key: "area", sentence: "", groups: [
      { key: "1", label: "Nord", note: "Wahlbereich I", slugs: ["a"], place_ids: ["x", "beide"] },
      { key: "2", label: "Süd", note: "Wahlbereich II", slugs: ["b", "c"], place_ids: ["y", "beide"] },
    ] },
  ],
  committees: [{ name: "Kulturausschuss", sentence: "", voting: ["a"], advisory: ["b"], chair: "a" }],
  topics: [{ key: "stadion", label: "Stadion" }],
  others: [{ slug: "d", name: "Tim Harms", kind: "former", note: "Grüne · 2021–2026", forms: ["Ebbeke Harms"] }],
};
const topic = { key: "stadion", label: "Stadion", sentence: "",
  sayings: ["b", "c"].map((slug) => ({ slug, text: "", date: "2026-06-01", committee: "Rat", ksinr: 1, decision_id: null, title: "", seat_then: null })) };

describe("the plates", () => {
  it("never lose anybody, whatever they are sorted by", () => {
    for (const [mode, at] of [["topic", "stadion"], ["area", null], ["area", "2"]] as [Mode, string | null][]) {
      const { rows } = arrange(roster, { mode, at }, topic, []);
      expect(rows.flatMap((r) => r.slugs).sort()).toEqual(["a", "b", "c"]);
    }
  });

  it("stand with their party on a topic, everybody who spoke at once", () => {
    const { rows } = arrange(roster, { mode: "topic", at: "stadion" }, topic, []);
    expect(rows.map((r) => [r.label, r.slugs, r.sayings?.map((s) => s.slug)])).toEqual([
      ["SPD", ["c"], ["c"]], ["CDU", ["b"], ["b"]], ["Übrige", ["a"], undefined]]);
  });

  it("put the constituency of the saved district first", () => {
    const rows = (id: string, name: string) => arrange(roster, { mode: "area", at: null }, null, [{ id, name }]).rows;
    expect(rows("y", "Osternburg").map((r) => r.label)).toEqual(["Süd", "Nord"]);
    expect(rows("y", "Osternburg")[0].note).toBe("2\u00a0· Wahlbereich II\u00a0· hier liegt Osternburg");
    expect(rows("beide", "Haarentor")[0].note).toContain("hier liegt ein Teil von Haarentor");
    // Tapped on the map: before one's own.
    expect(arrange(roster, { mode: "area", at: "1" }, null, [{ id: "y", name: "Osternburg" }]).rows.map((r) => r.label)).toEqual(["Nord", "Süd"]);
  });

  it("find their way back from the address, also a broken one", () => {
    const order = { mode: "committee" as const, at: "Kulturausschuss" };
    expect(orderFromAddress(new URLSearchParams(orderToAddress(new URLSearchParams("sub=personen"), order)), roster)).toEqual(order);
    expect(orderFromAddress(new URLSearchParams("nach=themen&wahl=quatsch"), roster)).toEqual({ mode: "topic", at: "stadion" });
    expect(orderFromAddress(new URLSearchParams("nach=quatsch"), roster)).toBeNull();
  });

  it("are found by an earlier spelling and by party", () => {
    expect(findPeople(roster, "ebbeke").map((h) => h.slug)).toEqual(["d"]);
    expect(findPeople(roster, "cdu").map((h) => h.slug)).toEqual(["b"]);
  });
});
