import { describe, expect, it } from "vitest";
import {
  ausblick, ausblickSatz, bereichsAenderungen, bewegung, bruecke, entwurfZeilen,
  ergebnisSatz, groessteMassnahmen, mioMitVorzeichen, mioStand, offenerEntwurf, sicherungsBruecke,
  sicherungsSatz, stellen, tagMonat, tarif, tarifName,
  type Entwurf, type Sicherung,
} from "@/lib/haushalt-entwurf";

const MIO = 1_000_000;

function entwurf(teil: Partial<Entwurf> = {}): Entwurf {
  return {
    year: 2027, previous_year: 2026, adopted_on: null,
    source: { label: "Gesamtergebnishaushalt 2027", url: "https://example.org/g.pdf", as_of: null },
    rows: [
      { area: "Soziales", revenues: 60 * MIO, expenses: 642 * MIO, result: -582 * MIO, is_total: 0, source_url: null },
      { area: "Summe", revenues: 610 * MIO, expenses: 740 * MIO, result: -130 * MIO, is_total: 1, source_url: null },
    ],
    totals: { revenues: 610 * MIO, expenses: 740 * MIO, result: -130 * MIO },
    previous: { revenues: 600 * MIO, expenses: 700 * MIO, result: -100 * MIO },
    areas: [
      { sub_budget_no: 4, area: "Finanzen", previous_area: null, revenues: 550 * MIO, expenses: 98 * MIO, previous_revenues: 520 * MIO, previous_expenses: 105 * MIO },
      { sub_budget_no: 10, area: "Soziales", previous_area: null, revenues: 60 * MIO, expenses: 642 * MIO, previous_revenues: 80 * MIO, previous_expenses: 590 * MIO },
    ],
    bridge: {
      start: -100 * MIO, end: -130 * MIO,
      steps: [
        { key: "taxes", side: "revenue", change: 40 * MIO },
        { key: "grants", side: "revenue", change: -10 * MIO },
        { key: "reimbursements", side: "revenue", change: -20 * MIO },
        { key: "other_revenues", side: "revenue", change: 0 },
        { key: "staff", side: "expense", change: -20 * MIO },
        { key: "transfers", side: "expense", change: -30 * MIO },
        { key: "goods_services", side: "expense", change: -5 * MIO },
        { key: "other_expenses", side: "expense", change: 15 * MIO },
      ],
    },
    movers: [],
    outlook: [
      { year: 2025, kind: "actual", result: -28.5 * MIO },
      { year: 2026, kind: "plan", result: -100 * MIO },
      { year: 2027, kind: "draft", result: -130 * MIO },
      { year: 2028, kind: "financial_plan", result: -150 * MIO },
      { year: 2029, kind: "financial_plan", result: -160 * MIO },
    ],
    upcoming: [], security: null, investments: null, staff: null, fees: null,
    ...teil,
  };
}

describe("offenerEntwurf", () => {
  it("gibt null, solange es keinen offenen Entwurf gibt", () => {
    expect(offenerEntwurf(null)).toBeNull();
    expect(offenerEntwurf(entwurf({ year: null }))).toBeNull();
    expect(offenerEntwurf(entwurf({ totals: null }))).toBeNull();
    expect(offenerEntwurf(entwurf())?.year).toBe(2027);
  });

  it("formt die Zeilen wie die des beschlossenen Plans", () => {
    const zeilen = entwurfZeilen(offenerEntwurf(entwurf())!);
    expect(zeilen.map((z) => z.is_total)).toEqual([0, 1]);
    expect(zeilen[1].expenses).toBe(740 * MIO);
  });
});

describe("ergebnisSatz", () => {
  it("nennt die Richtung, die die Zahlen haben", () => {
    expect(ergebnisSatz(-71.06 * MIO, -172.7 * MIO))
      .toBe("Das Minus wächst von 71,1 auf 172,7 Millionen Euro.");
    expect(ergebnisSatz(-96.2 * MIO, -92.2 * MIO))
      .toBe("Das Minus sinkt von 96,2 auf 92,2 Millionen Euro.");
    expect(ergebnisSatz(12 * MIO, -9.8 * MIO))
      .toBe("Aus einem Plus von 12,0 wird ein Minus von 9,8 Millionen Euro.");
    expect(ergebnisSatz(-9.8 * MIO, 3 * MIO))
      .toBe("Aus einem Minus von 9,8 wird ein Plus von 3,0 Millionen Euro.");
    expect(ergebnisSatz(3 * MIO, 5 * MIO))
      .toBe("Das Plus wächst von 3,0 auf 5,0 Millionen Euro.");
  });

  it("behauptet kein Wachstum, das die Anzeige nicht zeigt", () => {
    // 71,06 und 71,10 runden beide auf 71,1.
    expect(ergebnisSatz(-71.06 * MIO, -71.1 * MIO))
      .toBe("Das Minus bleibt bei 71,1 Millionen Euro.");
  });

  it("kennt den ausgeglichenen Plan", () => {
    expect(ergebnisSatz(0, -5 * MIO))
      .toBe("Aus einem ausgeglichenen Plan wird ein Minus von 5,0 Millionen Euro.");
    expect(ergebnisSatz(-5 * MIO, 0))
      .toBe("Aus einem Minus von 5,0 Millionen Euro wird ein ausgeglichener Plan.");
  });
});

describe("bewegung", () => {
  it("steigt, sinkt oder bleibt — gemessen an der gerundeten Zahl", () => {
    expect(bewegung(600 * MIO, 610 * MIO)).toMatch(/^steigen um 10,0/);
    expect(bewegung(610 * MIO, 600 * MIO)).toMatch(/^sinken um 10,0/);
    expect(bewegung(600 * MIO, 600.04 * MIO)).toBe("bleiben gleich");
  });
});

describe("bruecke", () => {
  it("legt acht Schritte zu sechs zusammen und geht weiter auf", () => {
    const b = bruecke(offenerEntwurf(entwurf())!)!;
    expect(b.steps.map((s) => s.label)).toEqual([
      "Steuern", "Zuweisungen, Erstattungen", "übrige Einnahmen",
      "Personal", "Sozialleistungen, Zuschüsse", "übrige Ausgaben"]);
    expect(b.steps.map((s) => s.value)).toEqual([40, -30, 0, -20, -30, 10]);
    expect(b.start).toEqual({ label: "Plan 2026", value: -100 });
    expect(b.end).toEqual({ label: "Entwurf 2027", value: -130 });
    expect(b.start.value + b.steps.reduce((n, s) => n + s.value, 0)).toBeCloseTo(b.end.value);
  });

  it("verschluckt keinen Schritt, den sie nicht kennt", () => {
    const e = entwurf();
    e.bridge!.steps.push({ key: "interest", side: "expense", change: -7 * MIO });
    e.bridge!.end = -137 * MIO;
    const b = bruecke(offenerEntwurf(e)!)!;
    expect(b.steps[5]).toEqual({ label: "übrige Ausgaben", value: 3 });
    expect(b.start.value + b.steps.reduce((n, s) => n + s.value, 0)).toBeCloseTo(b.end.value);
  });

  it("gibt null ohne Vorjahr", () => {
    expect(bruecke(offenerEntwurf(entwurf({ bridge: null }))!)).toBeNull();
  });
});

describe("bereichsAenderungen", () => {
  it("stellt die größte Bewegung nach oben, gleich in welche Richtung", () => {
    const b = bereichsAenderungen(offenerEntwurf(entwurf())!);
    expect(b.map((x) => [x.area, x.change! / MIO])).toEqual([["Soziales", 52], ["Finanzen", -7]]);
  });

  it("lässt die Reihenfolge stehen, wenn das Vorjahr fehlt", () => {
    const e = entwurf();
    e.areas[1].previous_expenses = null;
    const b = bereichsAenderungen(offenerEntwurf(e)!);
    expect(b.map((x) => x.area)).toEqual(["Finanzen", "Soziales"]);
    expect(b[1].change).toBeNull();
  });
});

describe("ausblick", () => {
  it("zeichnet den Entwurf als Plan und markiert ihn", () => {
    const a = ausblick(offenerEntwurf(entwurf())!);
    expect(a.categories).toEqual(["2025", "2026", "2027", "2028", "2029"]);
    expect(a.kinds).toEqual(["actual", "plan", "plan", "financial_plan", "financial_plan"]);
    expect(a.values[2]).toBe(-130);
    expect(a.highlight).toEqual([2]);
  });

  it("sagt, was die Finanzplanung hergibt", () => {
    expect(ausblickSatz(offenerEntwurf(entwurf())!))
      .toBe("Auch für 2028 bis 2029 rechnet die Verwaltung jedes Jahr mit einem Minus.");
    const gemischt = entwurf();
    gemischt.outlook[4].result = 20 * MIO;
    expect(ausblickSatz(offenerEntwurf(gemischt)!))
      .toBe("Für 2028 rechnet die Verwaltung mit einem Minus.");
    const ohne = entwurf();
    ohne.outlook = ohne.outlook.filter((r) => r.kind !== "financial_plan");
    expect(ausblickSatz(offenerEntwurf(ohne)!)).toBeNull();
  });
});

describe("Haushaltssicherung", () => {
  const sicherung: Sicherung = {
    statement: "Die Stadt Oldenburg wird sich daher ab dem Jahr 2027 in die Haushaltssicherung begeben müssen.",
    source: { label: "Vorbericht", url: "https://example.org/v.pdf", as_of: null },
    reserve: {
      amount: 197.8 * MIO, forecast_year: 2026, forecast_deficit: 64.9 * MIO,
      remaining: 132.9 * MIO, remaining_as_of: "2026-12-31",
      draft_deficit: 170_145_721, uncovered: 37.2 * MIO,
    },
    concept: null,
  };

  it("nennt den ungedeckten Betrag — oder nur die Feststellung", () => {
    expect(sicherungsSatz(sicherung))
      .toBe("Die Rücklage reicht nicht mehr: 37,2 Millionen Euro bleiben ungedeckt.");
    expect(sicherungsSatz({ ...sicherung, reserve: null }))
      .toBe("Die Stadt muss ein Haushaltssicherungskonzept aufstellen.");
  });

  it("führt von der Rücklage zum ungedeckten Betrag", () => {
    const b = sicherungsBruecke(sicherung, 2027)!;
    expect(b.start).toEqual({ label: "Rücklage Ende 2025", value: 197.8 });
    expect(b.steps.map((s) => s.label)).toEqual(["Minus 2026, erwartet", "Minus 2027, Entwurf"]);
    expect(b.end.label).toBe("ungedeckt");
    expect(b.end.value).toBeCloseTo(-37.2);
    // Die Rechnung des Dokuments geht innerhalb seiner Rundung auf — die
    // Grafik meldet erst ab 0,15 Mio. €, dass sie nicht aufgeht.
    const lauf = b.start.value + b.steps.reduce((n, s) => n + s.value, 0);
    expect(Math.abs(lauf - b.end.value)).toBeLessThan(0.15);
    expect(sicherungsBruecke({ ...sicherung, reserve: null }, 2027)).toBeNull();
  });

  it("nennt die größten Maßnahmen, und Zeilen plus Rest ergeben die Entlastung", () => {
    const m = (label: string, kind: "revenue" | "expense" | "receipts", a: number, b: number) => ({
      code: `HSK_${label}`, label, kind,
      amounts: [{ year: 2027, amount: a }, { year: 2030, amount: b }],
    });
    const jahr = (year: number, relief: number) => ({
      year, deficit: -170 * MIO, revenue_measures: 0, expense_measures: 0, relief,
      deficit_after: -170 * MIO + relief,
    });
    const mit: Sicherung = {
      ...sicherung,
      concept: {
        source: { label: "Konzept", url: null, as_of: null },
        years: [jahr(2027, 6_225_000), jahr(2030, 8_125_000)],
        measures: [
          m("Parkgebühren", "revenue", 1_000_000, 3_000_000),
          m("Grundsteuer", "revenue", 5_000_000, 5_000_000),
          m("Lizenzen", "expense", 120_000, 120_000),
          m("Sicherheitsdienst", "expense", 100_000, 0),
          m("Gutachten", "expense", 5_000, 5_000),
          // Der Finanzhaushalt zählt nicht zur Entlastung des Ergebnisses.
          m("Grundstücksverkauf", "receipts", 900_000, 0),
        ],
      },
    };
    const g = groessteMassnahmen(mit, 2027, 3)!;
    expect(g.top.map((x) => x.label)).toEqual(["Grundsteuer", "Parkgebühren", "Lizenzen"]);
    expect(g.top[1]).toEqual({ label: "Parkgebühren", first: 1_000_000, last: 3_000_000 });
    expect(g.rest).toMatchObject({ count: 2, first: 105_000, last: 5_000 });
    expect(g.lastYear).toBe(2030);
    const summe = g.top.reduce((n, x) => n + x.first, 0) + g.rest.first;
    expect(summe).toBe(mit.concept!.years[0].relief);
    expect(groessteMassnahmen(sicherung, 2027)).toBeNull();
  });

  it("schreibt einen Stand ohne Plus und mit echtem Minus", () => {
    expect(mioStand(197.8 * MIO)).toBe("197,8");
    expect(mioStand(-170_145_721)).toBe("−170,1");
  });
});

describe("Formate", () => {
  it("setzt ein echtes Minuszeichen", () => {
    expect(mioMitVorzeichen(27.81 * MIO)).toBe("+27,8");
    expect(mioMitVorzeichen(-5.18 * MIO)).toBe("−5,2");
    expect(mioMitVorzeichen(20_000)).toBe("±0,0");
  });

  it("liest den Tag aus den Ziffern, nicht aus einer Zeitzone", () => {
    expect(tagMonat("2026-12-01")).toBe("1. Dez.");
    expect(tagMonat("2027-03-15")).toBe("15. März");
  });

  it("zeigt halbe Stellen nur, wo es welche gibt", () => {
    expect(stellen(823)).toBe("823");
    expect(stellen(1789.5)).toBe("1.789,5");
  });

  it("schreibt Tarife mit zwei Nachkommastellen und kurzen Namen", () => {
    expect(tarif(75)).toMatch(/^75,00/);
    expect(tarifName("street_cleaning_per_metre", "Gebühr je Meter Quadratwurzel"))
      .toBe("Straßenreinigung: je Meter Quadratwurzel");
    expect(tarifName("unbekannt", "Sperrmüllkarte")).toBe("Sperrmüllkarte");
  });
});
