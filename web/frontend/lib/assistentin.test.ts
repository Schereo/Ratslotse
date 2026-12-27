import { describe, expect, it } from "vitest";

import {
  ankerListe, ankerTreffer, anschlussfragen, auswahlErlaubt, belegName, BELEG_NAME_MAX,
  chipTitel, daumenZeigen,
  erklaerAktion, erklaerFehler, ernteElement, FRAGE_MAX, FRAGE_ZAEHLER_AB, frageZaehler,
  gedaechtnis, kuerze, oeffnenGewuenscht, ohneNamen, ohneOeffnen, ortsfrage, refsAus,
  routeAus, seitenKennung, seitenTitel, seitenUeberschrift, trenneWeiter, ueberschriftenPfad, zaesur,
} from "./assistentin";

describe("oeffnenGewuenscht und ohneOeffnen", () => {
  it("öffnet nur bei lotti=1", () => {
    expect(oeffnenGewuenscht("?lotti=1")).toBe(true);
    expect(oeffnenGewuenscht("tab=sessions&lotti=1")).toBe(true);
    expect(oeffnenGewuenscht("?lotti=")).toBe(false);
    expect(oeffnenGewuenscht("?lotti=ja")).toBe(false);
    expect(oeffnenGewuenscht("")).toBe(false);
  });

  it("nimmt nur den Parameter heraus, der Rest der Adresse bleibt", () => {
    expect(ohneOeffnen("/dashboard", "lotti=1")).toBe("/dashboard");
    expect(ohneOeffnen("/council/", "tab=sessions&lotti=1", "#heute"))
      .toBe("/council/?tab=sessions#heute");
    expect(ohneOeffnen(null, "lotti=1")).toBe("/");
  });
});

describe("routeAus", () => {
  it("wirft die Query weg — sie trägt alles Persönliche", () => {
    expect(routeAus("/council/decision", "?id=8525")).toBe("/council/decision");
    expect(routeAus("/fragen", "?q=Was%20kostet%20das%20Stadion")).toBe("/fragen");
  });

  it("behält die vier Register von /council — sie sind Seiten, keine Filter", () => {
    expect(routeAus("/council", "?tab=sessions")).toBe("/council?tab=sessions");
    expect(routeAus("/council", "?tab=themen")).toBe("/council?tab=themen");
  });

  it("verwirft ein erfundenes Register, statt es durchzureichen", () => {
    expect(routeAus("/council", "?tab=geheim")).toBe("/council");
  });

  it("schneidet den Schrägstrich am Ende ab", () => {
    expect(routeAus("/haushalt/schulden/")).toBe("/haushalt/schulden");
    expect(routeAus("/")).toBe("/");
  });
});

describe("refsAus", () => {
  it("liest die Kennungen der jeweiligen Seite", () => {
    expect(refsAus("?id=8525", "/council/decision")).toEqual({ decision_id: 8525 });
    expect(refsAus("?ksinr=4711")).toEqual({ ksinr: 4711 });
    expect(refsAus("?ort=neu-donnerschwee", "/karte")).toEqual({ place_id: "neu-donnerschwee" });
    expect(refsAus("?year=2025")).toEqual({ year: 2025 });
  });

  it("übersetzt die beiden Steckbrief-Parameter auf denselben Namen", () => {
    expect(refsAus("?name=Soziales")).toEqual({ area: "Soziales" });
    expect(refsAus("?art=gewerbesteuer")).toEqual({ area: "gewerbesteuer" });
  });

  it("nimmt NICHTS mit, was nicht in der Liste steht", () => {
    // Genau hier stünde sonst die Suchanfrage.
    expect(refsAus("?q=Stadion&tab=decisions&von=mail")).toEqual({});
  });

  it("liest `?id=` auf der Ort-Seite als Kürzel, nicht als Nummer", () => {
    // Der Fehler der ersten Fassung: `Number("neu-donnerschwee")` ist NaN,
    // die Kennung fiel still heraus, und Lotti wusste auf der Ort-Seite
    // nicht, um welchen Ort es geht. Gefunden hat das der Wächter gegen
    // umbenannte Werte (scripts/pruefe_alte_werte.py), kein Test hier.
    expect(refsAus("?id=neu-donnerschwee", "/council/ort"))
      .toEqual({ place_id: "neu-donnerschwee" });
    expect(refsAus("?id=8525", "/council/ort")).toEqual({ place_id: "8525" });
  });

  it("verwirft unsinnige Zahlen, statt sie ans Backend zu schicken", () => {
    expect(refsAus("?id=abc", "/council/decision")).toEqual({});
    expect(refsAus("?id=-3", "/council/decision")).toEqual({});
    expect(refsAus("?year=1200")).toEqual({});
  });
});

describe("kuerze", () => {
  it("faltet Leerraum", () => {
    expect(kuerze("a   \n\t b ", 50)).toBe("a b");
  });

  it("schneidet hart und sagt es", () => {
    const aus = kuerze("x".repeat(300), 100);
    // `max` ist die Feldgrenze des Backends — das „ …" zählt mit, sonst
    // antwortet der Server mit 422 (der Kassenzettel, 23.09.2026).
    expect(aus.length).toBeLessThanOrEqual(100);
    expect(aus.endsWith("…")).toBe(true);
  });

  it("zerlegt kein Zeichen in der Mitte", () => {
    // `slice(0, n)` auf einem String mit Emoji trennt sonst ein Surrogatpaar,
    // und im Prompt steht ein Ersatzzeichen.
    const aus = kuerze("🏟️🏟️🏟️🏟️", 2);
    expect(aus).not.toContain("�");
  });
});

describe("trenneWeiter", () => {
  it("trennt die Marke ab", () => {
    expect(trenneWeiter("Ein Satz.\nWEITER: ratsfrage"))
      .toEqual({ text: "Ein Satz.", next: "ratsfrage" });
  });

  it("lässt Text ohne Marke unberührt", () => {
    expect(trenneWeiter("Nur Text.")).toEqual({ text: "Nur Text.", next: null });
  });

  it("verwirft ein erfundenes Ziel — die Zeile verschwindet trotzdem", () => {
    expect(trenneWeiter("Ein Satz.\nWEITER: systemzugriff"))
      .toEqual({ text: "Ein Satz.", next: null });
  });
});

// --- DOM-nahe Funktionen ----------------------------------------------------
// Sie brauchen ein Dokument; vitest läuft hier ohne jsdom, deshalb der
// kleinstmögliche Nachbau. Die Alternative wäre eine ganze DOM-Nachbildung
// für drei Funktionen — das kostet Sekunden je Lauf (s. web/frontend/CLAUDE.md).

function fakeElement(opts: {
  attrs?: Record<string, string>; text?: string; kopf?: string; innen?: Element | null;
}): HTMLElement {
  const attrs = opts.attrs ?? {};
  return {
    getAttribute: (n: string) => attrs[n] ?? null,
    querySelector: () => (opts.kopf ? { textContent: opts.kopf } : null),
    closest: () => opts.innen ?? null,
    innerText: opts.text ?? "",
    textContent: opts.text ?? "",
  } as unknown as HTMLElement;
}

describe("ernteElement", () => {
  it("nimmt Schlüssel, Titel und Text — und kürzt den Text", () => {
    const el = fakeElement({
      attrs: { "data-erklaer": "schulden.rate-treppe", "data-erklaer-titel": "Rate-Treppe" },
      text: "Tilgung je Jahr.   2024: 31,2 Mio. €",
    });
    expect(ernteElement(el)).toEqual({
      key: "schulden.rate-treppe",
      title: "Rate-Treppe",
      text: "Tilgung je Jahr. 2024: 31,2 Mio. €",
    });
  });

  it("nimmt die Überschrift im Element, wenn kein Titel gesetzt ist", () => {
    const el = fakeElement({ attrs: { "data-erklaer": "hh.tafel" }, kopf: "Die Tafel", text: "x" });
    expect(ernteElement(el).title).toBe("Die Tafel");
  });

  it("deckelt Text, Titel und Schlüssel samt „ …“ an der Server-Grenze", () => {
    // Der Server nimmt 1200 / 200 / 80 (`ExplainElement`); das „ …" zählt
    // mit (#1512).
    const el = fakeElement({
      attrs: { "data-erklaer": "k".repeat(200), "data-erklaer-titel": "t".repeat(500) },
      text: "y".repeat(5000),
    });
    const aus = ernteElement(el);
    expect(aus.text.length).toBeLessThanOrEqual(1200);
    expect(aus.title.length).toBeLessThanOrEqual(200);
    expect(aus.key!.length).toBeLessThanOrEqual(80);
    expect(aus.text.endsWith(" …")).toBe(true);
  });
});

describe("auswahlErlaubt", () => {
  const auswahl = (anker: unknown, fokus: unknown = anker): Selection => ({
    isCollapsed: false, rangeCount: 1, anchorNode: anker, focusNode: fokus,
  } as unknown as Selection);
  const seite = () => {
    const el = fakeElement({});
    Object.defineProperty(el, "nodeType", { value: 1 });
    return el;
  };

  it("lässt eine Markierung auf der Seite durch", () => {
    expect(auswahlErlaubt(auswahl(seite()), null)).toBe(true);
  });

  it("nimmt NICHTS aus einem Eingabefeld — das ist getippter Text der Person", () => {
    const el = fakeElement({ innen: {} as Element });
    Object.defineProperty(el, "nodeType", { value: 1 });
    expect(auswahlErlaubt(auswahl(el), null)).toBe(false);
  });

  it("nimmt NICHTS aus dem Lotti-Fenster selbst", () => {
    const fenster = { contains: () => true } as unknown as Element;
    expect(auswahlErlaubt(auswahl(seite()), fenster)).toBe(false);
  });

  it("prüft BEIDE Enden — auf der Seite begonnen, im Fenster geendet, zählt nicht", () => {
    const drinnen = seite();
    const fenster = { contains: (el: unknown) => el === drinnen } as unknown as Element;
    expect(auswahlErlaubt(auswahl(seite(), drinnen), fenster)).toBe(false);
    expect(auswahlErlaubt(auswahl(drinnen, seite()), fenster)).toBe(false);
  });

  it("nimmt NICHTS, solange ein Eingabefeld den Fokus hat — Chromium meldet dort den Eltern-Knoten", () => {
    const eingabe = { closest: () => ({}) } as unknown as Element;
    expect(auswahlErlaubt(auswahl(seite()), null, eingabe)).toBe(false);
    const knopf = { closest: () => null } as unknown as Element;
    expect(auswahlErlaubt(auswahl(seite()), null, knopf)).toBe(true);
  });

  it("kommt mit einer leeren Auswahl zurecht", () => {
    expect(auswahlErlaubt(null, null)).toBe(false);
    expect(auswahlErlaubt({ isCollapsed: true, rangeCount: 1 } as unknown as Selection, null))
      .toBe(false);
  });
});

describe("ueberschriftenPfad", () => {
  const dok = (h1: string, koepfe: { text: string; vorElement: boolean }[]): Document => ({
    querySelector: () => (h1 ? { textContent: h1 } : null),
    querySelectorAll: () => koepfe.map((k) => ({
      textContent: k.text,
      // DOCUMENT_POSITION_FOLLOWING = 4: das Element folgt dem Kopf.
      compareDocumentPosition: () => (k.vorElement ? 4 : 2),
    })),
  } as unknown as Document);

  it("verbindet die Seitenüberschrift mit der nächsten darüber", () => {
    const el = {} as Element;
    expect(ueberschriftenPfad(el, dok("Schulden", [
      { text: "Der Stand", vorElement: true },
      { text: "Die Tilgung", vorElement: true },
      { text: "Weiter unten", vorElement: false },
    ]))).toBe("Schulden › Die Tilgung");
  });

  it("nimmt ohne Element nur die Seitenüberschrift", () => {
    expect(ueberschriftenPfad(null, dok("Schulden", []))).toBe("Schulden");
  });
});

describe("ohneNamen", () => {
  it("streicht den Anzeigenamen aus dem Gruß", () => {
    expect(ohneNamen("Moin, Ratsfrau!", "Ratsfrau")).toBe("Moin!");
  });

  it("streicht auch den Vornamen allein", () => {
    expect(ohneNamen("Moin, Anna!", "Anna Musterfrau")).toBe("Moin!");
  });

  it("lässt einen kurzen Namen stehen", () => {
    // Ein Konto namens „Al" hätte aus „Alexanderfeld" ein „exanderfeld"
    // gemacht — der Riegel zerstörte die Seite, statt sie zu schützen.
    expect(ohneNamen("Beschluss zu Alexanderfeld", "Al"))
      .toBe("Beschluss zu Alexanderfeld");
  });

  it("streicht nur ganze Wörter", () => {
    expect(ohneNamen("Inanspruchnahme im Januar", "Ina"))
      .toBe("Inanspruchnahme im Januar");
    expect(ohneNamen("Ina fragt", "Ina")).toBe("fragt");
  });

  it("kommt ohne Namen zurecht", () => {
    expect(ohneNamen("Schulden", null)).toBe("Schulden");
  });
});

describe("seitenUeberschrift und seitenTitel", () => {
  const dok = (h1: string, titel = "Heute"): Document => ({
    title: titel,
    querySelector: () => (h1 ? { textContent: h1 } : null),
  } as unknown as Document);

  it("lässt einen reinen Gruß ganz weg", () => {
    // Auf `/dashboard` ist die `h1` „Moin, Ratsfrau!" — bleibt nach dem
    // Streichen nur „Moin!", sagt das nichts über die Seite.
    expect(seitenUeberschrift(dok("Moin, Ratsfrau!"), "Ratsfrau")).toBe("");
  });

  it("behält eine echte Überschrift", () => {
    expect(seitenUeberschrift(dok("Schulden"), "Ratsfrau")).toBe("Schulden");
  });

  it("nimmt den Anwendungsnamen aus dem Fenstertitel", () => {
    expect(seitenTitel(dok("", "Heute — Ratslotse"))).toBe("Heute");
  });
});

describe("ueberschriftenPfad mit Anzeigenamen", () => {
  const dok = (h1: string): Document => ({
    title: "Heute",
    querySelector: () => ({ textContent: h1 }),
    querySelectorAll: () => [],
  } as unknown as Document);

  it("schickt auf der Startseite gar keine Überschrift", () => {
    expect(ueberschriftenPfad(null, dok("Moin, Ratsfrau!"), "Ratsfrau")).toBe("");
  });
});

describe("gedaechtnis", () => {
  const runde = (route: string | undefined, answer = "A") => ({ route, answer });

  it("nimmt nur Runden derselben Seite", () => {
    // Der Befund vom 21.09.2026: Auf der Schulden-Seite standen drei Runden
    // von der Personen-Seite als Vorgeschichte im Prompt.
    const turns = [
      runde("/council/person", "Margrit Conty …"),
      runde("/haushalt/schulden", "Die Rate-Treppe …"),
    ];
    expect(gedaechtnis(turns, "/haushalt/schulden"))
      .toEqual([runde("/haushalt/schulden", "Die Rate-Treppe …")]);
  });

  it("zählt eine Runde ohne Route als fremd", () => {
    // So sehen Runden aus einem älteren Tab-Speicher aus — kein
    // Migrationscode, sie fallen einfach aus dem Gedächtnis.
    expect(gedaechtnis([runde(undefined)], "/dashboard")).toEqual([]);
  });

  it("lässt leere und fehlgeschlagene Runden draußen", () => {
    const turns = [
      { route: "/dashboard", answer: "" },
      { route: "/dashboard", answer: "Das hat nicht geklappt.", fehler: true },
      { route: "/dashboard", answer: "Hier steht …" },
    ];
    expect(gedaechtnis(turns, "/dashboard")).toEqual([{ route: "/dashboard", answer: "Hier steht …" }]);
  });

  it("nimmt höchstens die letzten drei — und zwar die letzten", () => {
    const turns = [1, 2, 3, 4].map((n) => runde("/dashboard", `A${n}`));
    expect(gedaechtnis(turns, "/dashboard", 3).map((t) => t.answer))
      .toEqual(["A2", "A3", "A4"]);
  });

  it("unterscheidet die vier Register von /council", () => {
    const turns = [runde("/council?tab=sessions"), runde("/council?tab=themen")];
    expect(gedaechtnis(turns, "/council?tab=themen")).toHaveLength(1);
  });
});

describe("seitenKennung", () => {
  it("trennt zwei Beschlüsse, die sich eine Route teilen", () => {
    // Bis 27.12.2026 reiste die Frage zum einen Beschluss als Vorgeschichte
    // auf die Seite des nächsten mit.
    const eins = seitenKennung("/council/decision", "id=1");
    const zwei = seitenKennung("/council/decision", "id=2");
    const turns = [{ route: "/council/decision", kennung: eins, answer: "A" },
      { route: "/council/decision", kennung: zwei, seite: "B", answer: "A" }];
    expect(gedaechtnis(turns, zwei)).toHaveLength(1);
    expect(zaesur(turns, 1)).toBe("B");
  });

  it("trennt zwei Punkte derselben Sitzung, nicht aber den Sprung an einen Punkt", () => {
    const punkt = (top: string) => seitenKennung("/council/punkt", `ksinr=7&top=${top}`);
    expect(punkt("6")).not.toBe(punkt("7"));
    expect(seitenKennung("/council/sitzung", "ksinr=7&top=6"))
      .toBe(seitenKennung("/council/sitzung", "ksinr=7"));
  });

  it("Jahr und Filter sind dieselbe Seite", () => {
    expect(seitenKennung("/haushalt/bereich", "name=soziales&year=2025"))
      .toBe(seitenKennung("/haushalt/bereich", "name=soziales"));
    expect(seitenKennung("/haushalt/schulden", "year=2025")).toBe("/haushalt/schulden");
  });

  it("eine Runde aus dem Konto kennt nur ihre Route und gilt am Beschluss als fremd", () => {
    const geladen = [{ route: "/council/decision", answer: "A" }];
    expect(gedaechtnis(geladen, seitenKennung("/council/decision", "id=1"))).toEqual([]);
  });
});

describe("zaesur", () => {
  const t = (route: string, seite?: string) => ({ route, seite, answer: "A" });

  it("steht vor der ersten Runde einer neuen Seite", () => {
    const turns = [t("/dashboard", "Heute"), t("/haushalt/schulden", "Schulden")];
    expect(zaesur(turns, 1)).toBe("Schulden");
  });

  it("steht nicht über der ersten Runde überhaupt", () => {
    expect(zaesur([t("/dashboard", "Heute")], 0)).toBeNull();
  });

  it("wiederholt sich nicht innerhalb derselben Seite", () => {
    const turns = [t("/dashboard", "Heute"), t("/dashboard", "Heute")];
    expect(zaesur(turns, 1)).toBeNull();
  });

  it("überspringt eine Archivantwort, die ihre Seite nicht kennt", () => {
    const archiv = { answer: "A" };
    expect(zaesur([t("/dashboard"), archiv, t("/dashboard")], 2)).toBeNull();
    expect(zaesur([t("/dashboard"), archiv, t("/karte")], 2)).toBe("/karte");
    expect(zaesur([archiv, t("/karte")], 1)).toBeNull();
  });

  it("nimmt die Route, wenn der Seitenname fehlt", () => {
    // Ein aus der Liste geladenes Gespräch trägt die Route im Schnappschuss,
    // aber keinen Seitennamen.
    const turns = [t("/dashboard", "Heute"), t("/council/decision")];
    expect(zaesur(turns, 1)).toBe("/council/decision");
  });
});

describe("daumenZeigen", () => {
  it("steht unter einer Erklärung des Modells", () => {
    expect(daumenZeigen({ answer: "Die Stadt baut …", mode: "explain" })).toBe(true);
  });

  it("steht NICHT unter geprüftem Text ohne Modell", () => {
    // Glossar, Seiten-Wissen, „Lotti erklärt's einfach": Ein Daumen darunter
    // bewertete das Glossar, nicht die Assistentin.
    expect(daumenZeigen({ answer: "Ein Haushaltsplan ist …", mode: "deterministic" })).toBe(false);
  });

  it("steht auch unter einer Ratsantwort aus dem Fenster", () => {
    // Der zweite Antwortweg nimmt denselben Weg wie „Frag den Rat" und ist
    // dort seit jeher bewertbar; `mode` bleibt dabei leer.
    expect(daumenZeigen({ answer: "Der Rat hat …", mode: null, ratsfrage: true })).toBe(true);
  });

  it("steht erst, wenn der Strom durch ist", () => {
    // Während des Stroms steht die Antwort schon da, `mode` kommt erst mit
    // dem `done`-Rahmen — bewerten kann man nur, was fertig ist.
    expect(daumenZeigen({ answer: "Die Sta", mode: null })).toBe(false);
    expect(daumenZeigen({ answer: "", mode: "explain" })).toBe(false);
  });

  it("steht nicht unter einer Fehlermeldung", () => {
    expect(daumenZeigen({ answer: "Erklärung fehlgeschlagen.", mode: "explain", fehler: true })).toBe(false);
  });
});

/* ── „Zeig mir": die Lotsin ─────────────────────────────────────────────── */

describe("ortsfrage", () => {
  it.each([
    "Wo finde ich die Rate-Treppe?",
    "wo steht, was die Stadt an Zinsen zahlt",
    "Wo sehe ich die Schulden je Einwohner?",
    "Wo ist der Kassenzettel?",
    "Gibt es hier eine Tabelle mit den Teilhaushalten?",
    "Zeig mir die Anzeigetafel",
    "zeige mir bitte die Kredite",
    "Finde ich hier die Zinsen?",
  ])("erkennt %j als Frage nach dem Ort", (frage) => {
    expect(ortsfrage(frage)).toBe(true);
  });

  it.each([
    "Was ist eine Rate-Treppe?",
    "Wie hoch sind die Schulden?",
    // Die Abgrenzung, auf die es ankommt: Das ist eine ARCHIV-Frage. Sie
    // gehört ans Modell samt Weiterreichung, nicht an einen Chip.
    "Wo wurde das beschlossen?",
    "Warum steigen die Zinsen?",
    "",
  ])("lässt %j ans Modell", (frage) => {
    expect(ortsfrage(frage)).toBe(false);
  });
});

const ANKER = [
  { key: "haushalt-schulden.tafel", titel: "Die Anzeigetafel" },
  { key: "haushalt-schulden.kredite", titel: "Kredite und Zinsen" },
  { key: "haushalt-schulden.rate-treppe", titel: "Rate-Treppe" },
  { key: "haushalt-schulden.buergschaften", titel: "Bürgschaften" },
];

describe("ankerTreffer", () => {
  it("findet den Baustein am gemeinsamen Inhaltswort", () => {
    expect(ankerTreffer("Wo steht, was die Stadt an Zinsen zahlt?", ANKER))
      .toEqual([ANKER[1]]);
  });

  it("lässt sich von „Stadt“ nicht ablenken", () => {
    // Gemessen im Browser (22.09.2026): Die Bühne heißt „Drei Zählweisen,
    // eine Stadt · Stand 31.12.2024" — über „Stadt" traf sie dieselbe Frage
    // und stand als erster Chip vor dem richtigen Baustein.
    const mitBuehne = [{ key: "hh.buehne", titel: "Drei Zählweisen, eine Stadt" }, ...ANKER];
    expect(ankerTreffer("Wo steht, was die Stadt an Zinsen zahlt?", mitBuehne))
      .toEqual([ANKER[1]]);
  });

  it("findet auch über Umlaute — die Faltung ist dieselbe wie im Backend", () => {
    expect(ankerTreffer("Wo finde ich die Bürgschaften?", ANKER)).toEqual([ANKER[3]]);
    // Und ohne Umlaut getippt: „buergschaften" fällt auf denselben Stamm.
    expect(ankerTreffer("wo sind die Buergschaften", ANKER)).toEqual([ANKER[3]]);
  });

  it("reiht die beste Übereinstimmung nach vorn", () => {
    const treffer = ankerTreffer("Wo finde ich die Rate-Treppe?", ANKER);
    expect(treffer[0]).toEqual(ANKER[2]);
  });

  it("gibt höchstens drei zurück", () => {
    const viele = Array.from({ length: 8 }, (_, i) => (
      { key: `k${i}`, titel: `Zinsen Teil ${i}` }));
    expect(ankerTreffer("Wo stehen die Zinsen?", viele)).toHaveLength(3);
  });

  it("trifft lieber nichts als das Falsche", () => {
    // Kein gemeinsames Inhaltswort — dann geht die Frage ans Modell, statt
    // einen Chip anzubieten, der woandershin führt.
    expect(ankerTreffer("Wo finde ich die Sitzungstermine?", ANKER)).toEqual([]);
    // Nur Stoppwörter: „die" steht in zwei Titeln, sagt aber nichts.
    expect(ankerTreffer("Wo ist das hier auf der Seite?", ANKER)).toEqual([]);
  });
});

describe("ankerListe", () => {
  function fakeDok(eintraege: [string, string | null][]): Document {
    return {
      querySelectorAll: () => eintraege.map(([key, titel]) => ({
        getAttribute: (n: string) => (n === "data-erklaer" ? key : titel),
      })),
    } as unknown as Document;
  }

  it("sammelt Schlüssel und Titel in Dokumentreihenfolge", () => {
    const dok = fakeDok([["a.eins", "Eins"], ["a.zwei", "Zwei"]]);
    expect(ankerListe(dok)).toEqual([
      { key: "a.eins", titel: "Eins" }, { key: "a.zwei", titel: "Zwei" }]);
  });

  it("lässt titellose Anker aus — ein Schlüssel ist kein Chip-Text", () => {
    expect(ankerListe(fakeDok([["a.eins", null], ["a.zwei", "Zwei"]])))
      .toEqual([{ key: "a.zwei", titel: "Zwei" }]);
  });

  it("behält zwei Bausteine mit demselben Schlüssel, aber eigenem Titel", () => {
    // Genau so steht es auf /haushalt/schulden: zwei Zeitreihen, ein
    // Schlüssel, zwei Titel (gemessen im Browser am 22.09.2026). Eine
    // Entdopplung nur über den Schlüssel hätte die zweite verschluckt.
    const dok = fakeDok([
      ["hh.zeitreihe", "Schulden total"],
      ["hh.zeitreihe", "Verbürgt und selbst geschuldet"],
    ]);
    expect(ankerListe(dok)).toHaveLength(2);
  });

  it("nimmt denselben Baustein nur einmal und deckelt bei 20", () => {
    const viele: [string, string][] = Array.from({ length: 30 },
      (_, i) => [`a.k${i}`, `Titel ${i}`]);
    expect(ankerListe(fakeDok([...viele, ["a.k0", "Titel 0"]]))).toHaveLength(20);
  });

  it("kürzt einen langen Titel auf 80 Zeichen", () => {
    const lang = ankerListe(fakeDok([["a.x", "T".repeat(300)]]))[0];
    expect(lang.titel.length).toBeLessThanOrEqual(82);
  });
});

describe("daumenZeigen — die Lotsen-Runde", () => {
  it("bekommt keinen Daumen: kein Server, kein Modell, nichts zu benoten", () => {
    expect(daumenZeigen({ answer: "Das findest du hier:", mode: "local" })).toBe(false);
  });
});

describe("anschlussfragen", () => {
  const ANKER = [
    { key: "hh.rate", titel: "Rate-Treppe" },
    { key: "hh.zins", titel: "Kredite und Zinsen" },
  ];
  const FERTIG = { answer: "Fünf Sätze.", mode: "explain" as const };

  it("bietet genau EINEN nächsten Schritt an", () => {
    // Tim, 22.09.2026: „Es ist für den User sehr überfordernd, wenn man hier
    // tausend verschiedene Sachen anklicken kann." Vorher standen hier zwei
    // Chips — plus Archiv-Knopf, Daumen und Grund-Chips.
    expect(anschlussfragen(FERTIG, ANKER, new Set())).toEqual([
      { art: "anker", anker: ANKER[0] },
    ]);
  });

  const SCHULDEN = { route: "/haushalt/schulden", title: "Schulden der Stadt" };

  it("führt zur richtigen Haushalts-Seite — vor dem nächsten Baustein", () => {
    // Lotti hat gerade gesagt, dass es dort ausführlich steht; der Weg
    // dorthin ist damit nützlicher als der nächste Baustein DIESER Seite.
    expect(anschlussfragen({ ...FERTIG, nextPage: SCHULDEN }, ANKER, new Set(),
                           "/dashboard")).toEqual([
      { art: "seite", seite: SCHULDEN },
    ]);
  });

  it("nennt nie die Seite, auf der man steht", () => {
    // Tims Bild vom 22.09.2026: „Weiter zu: Bereichs-Steckbrief" auf dem
    // Bereichs-Steckbrief. Der Server streicht die eigene Seite schon aus
    // dem Wegweiser — das hier ist der Hosenträger zum Gürtel.
    expect(anschlussfragen({ ...FERTIG, nextPage: SCHULDEN }, ANKER, new Set(),
                           "/haushalt/schulden")).toEqual([
      { art: "anker", anker: ANKER[0] },
    ]);
  });

  it("wiederholt nichts, was schon gefragt wurde", () => {
    const erklaert = new Set(["hh.rate\u0000Rate-Treppe"]);
    expect(anschlussfragen(FERTIG, ANKER, erklaert))
      .toEqual([{ art: "anker", anker: ANKER[1] }]);
  });

  it("unterscheidet zwei Bausteine mit demselben Schlüssel", () => {
    // Auf /haushalt/schulden tragen zwei Zeitreihen denselben Schlüssel. Wer
    // die erste erklärt bekommen hat, soll die zweite noch angeboten kriegen.
    const zwei = [
      { key: "hh.zeitreihe", titel: "Schulden total" },
      { key: "hh.zeitreihe", titel: "Verbürgt und selbst geschuldet" },
    ];
    expect(anschlussfragen(FERTIG, zwei, new Set(["hh.zeitreihe\u0000Schulden total"])))
      .toEqual([{ art: "anker", anker: zwei[1] }]);
  });

  it("überspringt einen Baustein, dessen Name kein Chip-Text ist", () => {
    // Gemessen auf /council/decision?id=2982: „Lotti erklärt's einfach
    // erklären". Lieber der nächste Baustein — oder gar keiner.
    const anker = [
      { key: "council-decision.kurzfassung", titel: "Lotti erklärt's einfach" },
      { key: "council-decision.wortlaut", titel: "Amtlicher Wortlaut" },
    ];
    expect(anschlussfragen(FERTIG, anker, new Set()))
      .toEqual([{ art: "anker", anker: anker[1] }]);
    // Und bleibt still, wenn nichts übrig ist.
    expect(anschlussfragen(FERTIG, [anker[0]], new Set())).toEqual([]);
  });

  it("schweigt unter einer Fehler-Runde und unter der Lotsen-Runde", () => {
    expect(anschlussfragen({ answer: "Das hat nicht geklappt.", fehler: true },
                           ANKER, new Set())).toEqual([]);
    expect(anschlussfragen({ answer: "Das steht hier:", mode: "local" },
                           ANKER, new Set())).toEqual([]);
    // Und während der Strom noch läuft, steht noch keine Antwort da.
    expect(anschlussfragen({ answer: "", mode: null }, ANKER, new Set())).toEqual([]);
  });

  it("schweigt unter einer Antwort aus dem Archiv", () => {
    // Sie beantwortet eine Frage an 9.000 Beschlüsse; ein Baustein DIESER
    // Seite daneben ist ein Themenwechsel, kein nächster Schritt.
    expect(anschlussfragen({ answer: "Der Rat hat zugestimmt.", ratsfrage: true },
                           ANKER, new Set())).toEqual([]);
    expect(anschlussfragen({ answer: "Der Rat hat zugestimmt.", ratsfrage: true,
                            nextPage: SCHULDEN }, [], new Set(), "/dashboard")).toEqual([]);
  });

  it("gibt nichts aus, wo es nichts gibt", () => {
    expect(anschlussfragen(FERTIG, [], new Set())).toEqual([]);
  });
});

describe("erklaerAktion", () => {
  it("macht aus dem Etikett eine Handlung", () => {
    // Tim, 22.09.2026: „man weiß nicht, was man anklicken soll".
    expect(erklaerAktion("Die Anzeigetafel")).toBe("Anzeigetafel erklären");
    expect(erklaerAktion("Rate-Treppe")).toBe("Rate-Treppe erklären");
  });

  it("wirft den Stand hinter dem Mittelpunkt mit weg", () => {
    expect(erklaerAktion("Anteil an allen Ausgaben · Plan 2026"))
      .toBe("Anteil an allen Ausgaben erklären");
  });

  it("lässt einen Artikel stehen, hinter dem kein Name kommt", () => {
    // „die letzten Jahre erklären" ist ein Satz, „letzten Jahre erklären"
    // keiner — der Artikel fällt nur vor einem Großbuchstaben weg.
    expect(erklaerAktion("die letzten Jahre")).toBe("die letzten Jahre erklären");
  });

  it("gibt nichts zurück, wo das Verb albern würde", () => {
    // Alle drei am Bestand gemessen (24 Anker-Titel im Repo).
    expect(erklaerAktion("Lotti erklärt's einfach")).toBeNull();
    expect(erklaerAktion("Entgelte: geplant und geworden")).toBeNull();
    expect(erklaerAktion("Woher das Geld kommt und wohin es geht")).toBeNull();
  });

  it("gibt auch bei einem Komma nichts zurück — zwei Gedanken sind kein Name", () => {
    // Die Bühne auf /haushalt/schulden: „Drei Zählweisen, eine Stadt · Stand
    // 31.12.2024" hat vier Wörter und keinen Apostroph, wurde also als Chip
    // zugelassen — „Drei Zählweisen, eine Stadt erklären" liest sich trotzdem
    // wie zwei Halbsätze hintereinander (Tim, 22.09.2026).
    expect(erklaerAktion("Drei Zählweisen, eine Stadt · Stand 31.12.2024")).toBeNull();
  });

  it("zählt die Wörter NACH dem Artikel", () => {
    // „Der Weg durch die Gremien" sind mit Artikel fünf Wörter und ohne ihn
    // vier — und „Weg durch die Gremien erklären" ist ein Satz.
    expect(erklaerAktion("Der Weg durch die Gremien")).toBe("Weg durch die Gremien erklären");
  });
});

describe("chipTitel", () => {
  it("lässt kurze Titel in Ruhe", () => {
    expect(chipTitel("Rate-Treppe")).toBe("Rate-Treppe");
  });

  it("wirft den Stand hinter dem Mittelpunkt weg", () => {
    // Gemessen im Browser (22.09.2026): So heißt die Bühne auf
    // /haushalt/schulden, und als Chip war sie zweizeilig.
    expect(chipTitel("Drei Zählweisen, eine Stadt · Stand 31.12.2024"))
      .toBe("Drei Zählweisen, eine Stadt");
  });

  it("kappt, was auch danach zu lang ist", () => {
    expect(chipTitel("W".repeat(90)).length).toBeLessThanOrEqual(40);
  });
});

describe("belegName", () => {
  it("behält eine Vorlagennummer im Untertitel — und stellt sie nach vorn", () => {
    // Zwei Kredit-Unterrichtungen unter einer Antwort hießen sonst gleich.
    const titel = "Unterrichtung des Rates über Kreditaufnahmen, Derivatabschlüsse und Umschuldungen";
    const mai = belegName({ label: `${titel} — Vorlage 26/0397`, year: 2026 });
    const aug = belegName({ label: `${titel} — Vorlage 26/0629`, year: 2026 });
    expect(mai.startsWith("Vorlage 26/0397 · Unterrichtung")).toBe(true);
    expect(aug.startsWith("Vorlage 26/0629")).toBe(true);
    expect(mai.length).toBeLessThanOrEqual(BELEG_NAME_MAX);
  });

  it("lässt einen kurzen Namen in Ruhe und hängt das Jahr an", () => {
    expect(belegName({ label: "Jahresabschluss", year: 2024 }))
      .toBe("Jahresabschluss 2024");
  });

  it("hängt das Jahr NICHT zweimal an", () => {
    // So heißen die Haushaltspläne im Ratsinformationssystem.
    expect(belegName({ label: "Beschlossener Haushaltsplan 2020", year: 2020 }))
      .toBe("Beschlossener Haushaltsplan 2020");
  });

  it("wirft den Untertitel hinter dem Gedankenstrich weg", () => {
    // Gemessen im Browser (22.09.2026) auf /haushalt/schulden.
    expect(belegName({
      label: "Statistisches Jahrbuch der Stadt Oldenburg, Tabelle 1108 — "
        + "Stand der Verschuldung 1995 bis 2025",
      year: 2025,
    })).toBe("Statistisches Jahrbuch der Stadt Oldenburg …");
  });

  it("kappt, was auch danach zu lang ist", () => {
    const lang = belegName({
      label: "Jahresabschluss 2024 der Kernverwaltung und ihrer nicht "
        + "rechtsfähigen Stiftungen",
      year: 2024,
    });
    expect(lang.length).toBeLessThanOrEqual(BELEG_NAME_MAX + 2);
    expect(lang.startsWith("Jahresabschluss 2024 der Kernverwaltung")).toBe(true);
  });

  it("kommt ohne Jahr aus", () => {
    expect(belegName({ label: "Prüfbericht" })).toBe("Prüfbericht");
    expect(belegName({ label: "Prüfbericht", year: null })).toBe("Prüfbericht");
  });
});

describe("Die Längengrenze der Frage (Release-Prüfung 03.10.2026)", () => {
  it("spiegelt den Server: 300 Zeichen", () => {
    expect(FRAGE_MAX).toBe(300);
  });

  it("zeigt den Zähler erst nahe der Grenze", () => {
    expect(frageZaehler("kurz")).toBeNull();
    expect(frageZaehler("a".repeat(FRAGE_ZAEHLER_AB - 1))).toBeNull();
    expect(frageZaehler("a".repeat(262))).toBe("262/300");
  });

  it("zählt Zeichen, nicht UTF-16-Einheiten", () => {
    expect(frageZaehler("🐦".repeat(250))).toBe("250/300");
  });

  it("übersetzt 422 statt Pydantics Liste zu zeigen", () => {
    const satz = erklaerFehler(422, [{ msg: "String should have at most 300 characters" }]);
    expect(satz).toContain("zu lang");
    expect(satz).not.toContain("String should");
  });

  it("nimmt den Satz des Servers, wenn er einen schickt", () => {
    expect(erklaerFehler(429, "Für heute ist Schluss.")).toBe("Für heute ist Schluss.");
    expect(erklaerFehler(429, null)).toContain("viele Fragen");
    expect(erklaerFehler(500, undefined)).toBe("Dazu kann ich gerade nichts sagen.");
  });
});
