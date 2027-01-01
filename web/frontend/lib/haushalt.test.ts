import { describe, expect, it } from "vitest";
import {
  abschluss, abschlussSatz, amount, deMio, haushaltUrl, herkunftVon, jahreSortiert, mio,
} from "./haushalt";

describe("herkunftVon — die Funktion aus dem Vorfall", () => {
  // #970: Die Antwortform war geschlossen und trug `provenance` nicht mehr.
  // Die Haushalts-Seite blieb daraufhin LEER statt nur ohne Beleg. Die Regel
  // steht seither im Docstring: Eine fehlende Karte ist kein Fehler.
  const daten = { provenance: { "7": { document: "Haushaltsplan 2026" } as never } };

  it("findet über die Zahl wie über die Zeichenkette", () => {
    expect(herkunftVon(daten, 7)).toBe(daten.provenance["7"]);
  });

  it("liefert null statt zu werfen, wenn die Karte gar nicht dabei ist", () => {
    for (const d of [undefined, null, {}, { provenance: undefined }]) {
      expect(herkunftVon(d as never, 7)).toBeNull();
    }
  });

  it("liefert null für eine unbekannte oder fehlende ID", () => {
    expect(herkunftVon(daten, 999)).toBeNull();
    expect(herkunftVon(daten, null)).toBeNull();
    expect(herkunftVon(daten, undefined)).toBeNull();
  });

  it("verwechselt die ID 0 nicht mit „keine ID“", () => {
    const mitNull = { provenance: { "0": { document: "x" } as never } };
    expect(herkunftVon(mitNull, 0)).not.toBeNull();
  });
});

describe("amount — die Einheit passt zur Größenordnung", () => {
  // Die Produktebene spannt vier Größenordnungen. Alles starr in Mio.
  // anzugeben macht aus dem halben Bestand „0,0 Mio. €".
  it.each([
    [58_600_000, "58,6", "Mio. €"],
    [1_000_000, "1,0", "Mio. €"],
    [999_999, "1.000", "Tsd. €"],
    [10_000, "10", "Tsd. €"],
    [9_999, "9.999", "€"],
    [4_206, "4.206", "€"],
    [0, "0", "€"],
  ])("%s €", (wert, zahl, einheit) => {
    expect(amount(wert)).toEqual({ value: zahl, unit: einheit });
  });

  it("wählt die Einheit nach dem BETRAG, nicht nach dem Vorzeichen", () => {
    expect(amount(-58_600_000)).toEqual({ value: "-58,6", unit: "Mio. €" });
    expect(amount(-4_206)).toEqual({ value: "-4.206", unit: "€" });
    // Half a thousand rounds away from zero, for a deficit as well.
    expect(amount(-991_500)).toEqual({ value: "-992", unit: "Tsd. €" });
  });

  it("zeigt für „kein Wert“ einen Strich und keine Einheit", () => {
    // Eine Einheit ohne Zahl liest sich wie „0 €" — sichtbar falsch wäre
    // schlimmer als knapp.
    expect(amount(null)).toEqual({ value: "—", unit: "" });
    expect(amount(undefined)).toEqual({ value: "—", unit: "" });
  });

  it("gruppiert deutsch mit Punkt", () => {
    expect(amount(1_234_567).value).toBe("1,2");
    expect(amount(123_456).value).toBe("123");
    expect(amount(1_234).value).toBe("1.234");
  });
});

describe("mio und deMio", () => {
  it("rundet auf eine Nachkommastelle", () => {
    expect(mio(283_140_000)).toBe(283.1);
    expect(mio(283_160_000)).toBe(283.2);
    expect(mio(49_999)).toBe(0);
  });

  it("reicht „kein Wert“ durch", () => {
    expect(mio(null)).toBeNull();
    expect(mio(undefined)).toBeNull();
    expect(deMio(null)).toBe("—");
  });

  it("schreibt deutsch, immer mit einer Nachkommastelle", () => {
    expect(deMio(283.1)).toBe("283,1");
    expect(deMio(1000)).toBe("1.000,0");
    expect(deMio(0)).toBe("0,0");
  });
});

describe("haushaltUrl", () => {
  it("reiht die Felder mit Komma", () => {
    expect(haushaltUrl(["years", "reserves"])).toBe("/council/budget?felder=years,reserves");
  });

  it("hängt die Teilhaushalts-Auswahl nur an, wenn sie gesetzt ist", () => {
    expect(haushaltUrl(["years"])).not.toContain("sub_budget_item");
    expect(haushaltUrl(["years"], "keine")).toContain("sub_budget_item=keine");
    // „20" ist ein gültiger Wert und darf nicht als leer durchfallen.
    expect(haushaltUrl(["years"], "20")).toContain("sub_budget_item=20");
  });
});

describe("jahreSortiert", () => {
  it("sortiert numerisch, nicht alphabetisch", () => {
    // Der Fehler, gegen den das steht: Objekt-Schlüssel sind Zeichenketten,
    // und „2009" < „999" wäre alphabetisch falsch herum.
    const daten = { years: { "2026": {}, "999": {}, "2009": {} } as never };
    expect(jahreSortiert(daten)).toEqual([999, 2009, 2026]);
  });

  it("verträgt einen leeren Jahrgang", () => {
    expect(jahreSortiert({ years: {} } as never)).toEqual([]);
  });
});

describe("abschluss — das Ist eines Jahres für die Tafel", () => {
  const zeile = (year: number, nr: number, result: number | null, sub: number | null = null) =>
    ({ year, nr, result, sub_budget_no: sub });
  // Jahresabschluss 2025, Ergebnisrechnung (Euro).
  const daten = {
    income_statement: [
      zeile(2025, 12, 821_098_000), zeile(2025, 20, 849_651_000), zeile(2025, 21, -28_543_000),
      // Ein Teilhaushalt mit denselben Posten darf die Summe nicht stellen.
      zeile(2025, 12, 5_000_000, 3),
      zeile(2024, 12, 799_100_000), zeile(2024, 20, 764_400_000),
    ],
  } as never;

  it("nimmt die Summenzeilen und das ordentliche Ergebnis des Abschlusses", () => {
    expect(abschluss(daten, 2025)).toEqual({ revenues: 821.1, expenses: 849.7, result: -28.5 });
  });

  it("rechnet das Ergebnis aus den Rohwerten, wenn Posten 21 fehlt", () => {
    expect(abschluss(daten, 2024)).toEqual({ revenues: 799.1, expenses: 764.4, result: 34.7 });
  });

  it("gibt null für ein Jahr ohne Abschluss", () => {
    expect(abschluss(daten, 2026)).toBeNull();
    expect(abschluss({} as never, 2025)).toBeNull();
  });
});

describe("abschlussSatz — geplant gegen tatsächlich", () => {
  it("nennt den Wechsel vom geplanten Minus zum Plus", () => {
    expect(abschlussSatz(-34.2, 34.6)).toBe(
      "Geplant war ein Minus von 34,2 Millionen Euro, am Jahresende stand ein Plus von 34,6.");
    expect(abschlussSatz(6.3, -2.1)).toBe(
      "Geplant war ein Plus von 6,3 Millionen Euro, am Jahresende stand ein Minus von 2,1.");
  });

  it("nennt bei gleichem Vorzeichen beide Beträge", () => {
    expect(abschlussSatz(-96.2, -28.5)).toBe(
      "Geplant war ein Minus von 96,2 Millionen Euro, am Jahresende waren es 28,5.");
    expect(abschlussSatz(6.3, 44.2)).toBe(
      "Geplant war ein Plus von 6,3 Millionen Euro, am Jahresende waren es 44,2.");
    expect(abschlussSatz(-10, -10)).toBe("Das Minus lag wie geplant bei 10,0 Millionen Euro.");
  });

  it("kennt den ausgeglichenen Haushalt auf beiden Seiten", () => {
    expect(abschlussSatz(0, 0)).toBe("Der Haushalt war am Jahresende wie geplant ausgeglichen.");
    expect(abschlussSatz(-3, 0)).toBe(
      "Geplant war ein Minus von 3,0 Millionen Euro, am Jahresende war der Haushalt ausgeglichen.");
    expect(abschlussSatz(0, 4.5)).toBe(
      "Geplant war ein ausgeglichener Haushalt, am Jahresende stand ein Plus von 4,5 Millionen Euro.");
  });
});
