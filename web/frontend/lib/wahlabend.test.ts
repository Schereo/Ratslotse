import { describe, expect, it } from "vitest";
import { abfragePfad, bildPfad, delta, fixed, fortschritt, halbkreis, kandidatenStatus, koalitionen, mehrheit, nachStimmen, prozent, sitzband, sitzgrenze, standText, uhrzeit, vorneDrei, wahlabendZeit, zahl } from "./wahlabend";

/** Wahlschluss 13.09.2026, 18 Uhr — kommt im Betrieb aus `election.polls_close`. */
const SCHLUSS = "2026-09-13T18:00:00+02:00";

describe("Formate", () => {
  it("Zahlen und Prozente auf Deutsch, Lücken als Strich", () => {
    expect(zahl(12345)).toBe("12.345");
    expect(zahl(null)).toBe("–");
    expect(prozent(2.63)).toBe("2,6 %");
    expect(prozent(31.22, 2)).toBe("31,22 %");
    expect(prozent(undefined)).toBe("–");
  });
  it("kaufmännisch gerundet, nicht nach der Gleitkommazahl (Stichwahl 27.09.2026)", () => {
    // 51,55 ist binär 51,5499… — toFixed(1) machte daraus 51,5.
    expect(prozent(51.55)).toBe("51,6 %");
    expect(prozent(48.45)).toBe("48,5 %");
    expect(fixed(1.005, 2)).toBe("1,01");
    expect(fixed(-2.25)).toBe("-2,3");
    expect(fixed(-0.04)).toBe("0,0");
    expect(fixed(0)).toBe("0,0");
    expect(fixed(1e-7)).toBe("0,0");
    expect(delta(51.55, 30.5)).toBe("+21,1");
  });
  it("Delta in Punkten mit Vorzeichen", () => {
    expect(delta(31.2, 19.1)).toBe("+12,1");
    expect(delta(28.9, 32.7)).toBe("−3,8");
    expect(delta(5, 5.01)).toBe("±0,0");
    expect(delta(null, 3)).toBeNull();
  });
  it("Uhrzeit in deutscher Zeit", () => {
    const t = uhrzeit("2026-09-13T18:14:00Z");
    expect(t).toMatch(/^20:14/);
    expect(uhrzeit("kaputt")).toBeNull();
    expect(uhrzeit(null)).toBeNull();
  });
  it("Stand: Uhrzeit am selben Tag, sonst mit Datum", () => {
    const jetzt = new Date("2026-09-13T19:00:00Z");
    expect(standText("2026-09-13T18:14:00Z", jetzt)).toMatch(/^20:14 Uhr$/);
    expect(standText("2026-08-31T10:54:31Z", jetzt)).toMatch(/^31\.08\., 12:54 Uhr$/);
    expect(standText(null)).toBeNull();
  });
  it("Fortschritt gedeckelt", () => {
    expect(fortschritt(11, 133)).toBe(8);
    expect(fortschritt(0, 0)).toBe(0);
    expect(fortschritt(140, 133)).toBe(100);
  });
});

describe("Status einer Kandidatur", () => {
  const k = { votes: 201, elected: null, projected_elected: null, votes_to_seat: 402 };
  it("vor der Auszählung und ohne Personenstimmen sagt er genau das", () => {
    expect(kandidatenStatus(k, "before", false).ton).toBe("unknown");
    expect(kandidatenStatus({ ...k, elected: "direct" }, "counting", true, false).text).toBe("noch nichts ausgezählt");
    expect(kandidatenStatus({ ...k, votes: null }, "counting", false).text).toMatch(/Personenstimmen/);
  });
  it("drin, wackelig, Hochrechnung, knapp, offen, raus", () => {
    expect(kandidatenStatus({ ...k, elected: "list", projected_elected: "list" }, "counting", true)).toEqual({ ton: "seated", text: "drin · über die Liste" });
    expect(kandidatenStatus({ ...k, elected: "direct" }, "counting", true).ton).toBe("shaky");
    expect(kandidatenStatus({ ...k, elected: "direct" }, "complete", true).ton).toBe("seated");
    expect(kandidatenStatus({ ...k, projected_elected: "direct" }, "counting", true).ton).toBe("projected");
    expect(kandidatenStatus({ ...k, votes_to_seat: 120 }, "counting", true)).toEqual({ ton: "close", text: "120 Stimmen bis zum Sitz" });
    expect(kandidatenStatus(k, "counting", true).ton).toBe("open");
    expect(kandidatenStatus({ ...k, votes_to_seat: null }, "counting", true)).toEqual({ ton: "out", text: "derzeit ohne Sitz" });
    expect(kandidatenStatus({ ...k, votes_to_seat: null }, "complete", true)).toEqual({ ton: "out", text: "nicht gewählt" });
  });
});

describe("Sortierung und Sitzband", () => {
  it("nach Stimmen, Lücken hinten in Stimmzettel-Reihenfolge", () => {
    const s = nachStimmen([
      { index: 1, votes: 100 }, { index: 2, votes: null }, { index: 3, votes: 300 }, { index: 4, votes: null },
    ]);
    expect(s.map((p) => p.index)).toEqual([3, 1, 2, 4]);
  });
  it("Sitzband lässt Listen ohne Sitz weg", () => {
    const p = (i: number, seats: number | null) =>
      ({ index: i, slug: `p${i}`, short: `P${i}`, color: "#000", color_dark: "#fff", seats, projected_seats: seats }) as never;
    expect(sitzband([p(1, 3), p(2, 0), p(3, null)], "seats").map((x) => x.n)).toEqual([3]);
  });
  it("Abfragepfad reicht nur gültige Probe-Parameter durch", () => {
    expect(abfragePfad(null, null)).toBe("/wahlabend");
    expect(abfragePfad("2021", "60")).toBe("/wahlabend?probe=2021&counted=60");
    expect(abfragePfad("2021", "x")).toBe("/wahlabend?probe=2021");
    // Ohne die Kandidaturen je Wahlbereich — nur, wenn ausdrücklich verlangt.
    expect(abfragePfad(null, null, null, false)).toBe("/wahlabend?area_candidates=false");
    expect(abfragePfad("2021", "60", null, false)).toBe("/wahlabend?probe=2021&counted=60&area_candidates=false");
    expect(abfragePfad(null, null, "ratswahl-2026", false)).toBe("/wahlabend?wahl=ratswahl-2026&area_candidates=false");
    expect(abfragePfad(null, null, "ratswahl-2026")).toBe("/wahlabend?wahl=ratswahl-2026");
  });
});

describe("Mehrheiten und Halbkreis", () => {
  const p = (slug: string, seats: number | null) => ({ slug, seats });
  it("Mehrheit ist mehr als die Hälfte", () => {
    expect(mehrheit(52)).toBe(27);
    expect(mehrheit(50)).toBe(26);
    expect(mehrheit(53)).toBe(27);
  });
  it("nur minimale Bündnisse, nach Partnerzahl und Sitzen sortiert", () => {
    const k = koalitionen([p("a", 17), p("b", 15), p("c", 9), p("d", 5), p("e", 3), p("f", 0), p("g", null)], 52);
    expect(k[0]).toEqual({ slugs: ["a", "b"], seats: 32 });
    // a+b+c hätte die Mehrheit, ist aber nicht minimal (a+b reicht) — fehlt.
    expect(k.find((x) => x.slugs.join() === "a,b,c")).toBeUndefined();
    expect(k).toContainEqual({ slugs: ["a", "c", "d"], seats: 31 });
    expect(k.every((x) => x.seats >= 27 && x.slugs.length <= 3)).toBe(true);
    const zweier = k.filter((x) => x.slugs.length === 2).map((x) => x.seats);
    expect(zweier).toEqual([...zweier].sort((x, y) => y - x));
  });
  it("Alleinmehrheit steht vorn, Listen ohne Sitz fehlen", () => {
    const k = koalitionen([p("a", 30), p("b", 22)], 52);
    expect(k[0]).toEqual({ slugs: ["a"], seats: 30 });
    expect(k.some((x) => x.slugs.includes("b") && x.slugs.length === 1)).toBe(false);
  });
  it("Halbkreis: genau n Plätze, links nach rechts, im Kasten", () => {
    const h = halbkreis(52);
    expect(h).toHaveLength(52);
    expect(h[0].x).toBeLessThan(0.1);
    expect(h[51].x).toBeGreaterThan(1.9);
    expect(h.every((q) => q.x >= 0 && q.x <= 2 && q.y >= 0 && q.y <= 1 && q.r > 0)).toBe(true);
    expect(new Set(h.map((q) => q.reihe)).size).toBe(3);
    expect(halbkreis(0)).toEqual([]);
  });
});

describe("Kandidatenrennen und Bild", () => {
  it("Sitzgrenze ist der schwächste Personensitz, ohne Personensitz keine", () => {
    expect(sitzgrenze([{ votes: 900, elected: "direct" }, { votes: 400, elected: "direct" }, { votes: 380, elected: null }])).toBe(400);
    expect(sitzgrenze([{ votes: 213, elected: "list" }, { votes: 201, elected: null }])).toBeNull();
    expect(sitzgrenze([])).toBeNull();
  });
  it("Bildpfad trägt Feld und Probe-Parameter", () => {
    expect(bildPfad("seats", null, null)).toBe("/wahlabend/bild.png?feld=seats");
    expect(bildPfad("projected_seats", "2021", "60")).toBe("/wahlabend/bild.png?feld=projected_seats&probe=2021&counted=60");
  });
});

describe("Die drei Kandidaturen einer Wahlbereichs-Karte", () => {
  /** Zwölf Plätze, Stimmen fallend — bis auf Platz 9, der einen Listensitz hat. */
  const liste = [
    { position: 1, votes: 2193, elected: "direct", projected_elected: null, votes_to_seat: null },
    { position: 2, votes: 993, elected: null, projected_elected: null, votes_to_seat: 120 },
    { position: 3, votes: 488, elected: null, projected_elected: null, votes_to_seat: 700 },
    { position: 9, votes: 40, elected: "list", projected_elected: null, votes_to_seat: null },
  ];

  it("nimmt Gewählte mit, auch von hinten — und zeigt sie nach Listenplatz", () => {
    const { vorne, rest } = vorneDrei(liste, "complete");
    expect(vorne.map((k) => k.position)).toEqual([1, 2, 9]);
    expect(rest.map((k) => k.position)).toEqual([3]);
  });

  it("vor der Auszählung sind es die ersten drei Listenplätze", () => {
    const ohne = liste.map((k) => ({ ...k, votes: null, elected: null, votes_to_seat: null }));
    expect(vorneDrei(ohne, "before").vorne.map((k) => k.position)).toEqual([1, 2, 3]);
    // Auch mitten in der Auszählung, solange keine Personenstimmen da sind.
    expect(vorneDrei(ohne, "counting").vorne.map((k) => k.position)).toEqual([1, 2, 3]);
  });

  it("wer knapp dran ist, steht vor dem, der es nicht ist", () => {
    const knapp = [
      { position: 1, votes: 100, elected: null, projected_elected: null, votes_to_seat: 9000 },
      { position: 2, votes: 90, elected: null, projected_elected: null, votes_to_seat: 8000 },
      { position: 3, votes: 80, elected: null, projected_elected: null, votes_to_seat: 60 },
      { position: 4, votes: 70, elected: null, projected_elected: "list", votes_to_seat: null },
    ];
    expect(vorneDrei(knapp, "counting").vorne.map((k) => k.position)).toEqual([1, 3, 4]);
  });

  it("kurze Listen bleiben ganz sichtbar", () => {
    expect(vorneDrei(liste.slice(0, 3), "complete").rest).toEqual([]);
    expect(vorneDrei([], "complete")).toEqual({ vorne: [], rest: [] });
  });
});

describe("Wann ist Wahlabend", () => {
  it("zählt in deutscher Zeit herunter und kippt um 18 Uhr auf „läuft“", () => {
    expect(wahlabendZeit(SCHLUSS, new Date("2026-09-07T06:00:00Z"))).toMatchObject({ phase: "vorher", tage: 6, kicker: "Noch 6 Tage", wann: "Am Sonntag ab 18 Uhr" });
    expect(wahlabendZeit(SCHLUSS, new Date("2026-09-12T21:30:00Z"))).toMatchObject({ phase: "vorher", tage: 1, kicker: "Morgen ab 18 Uhr" });
    // 12.09. 23:30 MESZ ist noch der Samstag — in UTC schon der 12., in Berlin ebenfalls.
    expect(wahlabendZeit(SCHLUSS, new Date("2026-09-12T22:30:00Z"))).toMatchObject({ phase: "vorher", tage: 0, kicker: "Heute ab 18 Uhr" });
    expect(wahlabendZeit(SCHLUSS, new Date("2026-09-13T15:59:00Z")).phase).toBe("vorher");
    expect(wahlabendZeit(SCHLUSS, new Date("2026-09-13T16:00:00Z"))).toMatchObject({ phase: "laeuft", kicker: "Live" });
    // Der Abend endet mit dem Wahltag. Bis 09/2026 kannte die Funktion nur
    // „vorher" und „laeuft" — und am Montagmorgen stand deshalb immer noch
    // „Der Wahlabend läuft" auf der Startseite (Tims Befund, live auf Prod).
    expect(wahlabendZeit(SCHLUSS, new Date("2026-09-13T21:59:00Z")).phase).toBe("laeuft");
    expect(wahlabendZeit(SCHLUSS, new Date("2026-09-13T22:30:00Z"))).toMatchObject({ phase: "danach", kicker: "Ergebnis" });
    expect(wahlabendZeit(SCHLUSS, new Date("2026-09-14T07:00:00Z")).phase).toBe("danach");
    expect(wahlabendZeit(SCHLUSS, new Date("2026-09-20T12:00:00Z")).phase).toBe("danach");
  });
});

describe("bezirksRanglistePfad", () => {
  it("trägt Liste, Sortierung und Wahlbereich — Anteil ist die Vorgabe und fehlt im Pfad", async () => {
    const { bezirksRanglistePfad } = await import("./wahlabend");
    expect(bezirksRanglistePfad(null, null, null, "fdp", "share", null)).toBe("/wahlabend/wahlbezirke/rangliste?party=fdp");
    expect(bezirksRanglistePfad("1", "60", null, "fdp", "votes", 4)).toBe("/wahlabend/wahlbezirke/rangliste?probe=1&counted=60&party=fdp&sort=votes&area=4");
  });
});
