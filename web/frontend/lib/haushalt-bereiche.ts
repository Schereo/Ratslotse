// Bereichs-Wörterbuch des Haushalts — ein Teilhaushalt, ein Schlüssel.
//
// Warum es diese Datei gibt: Die Stadt benennt ihre Teilhaushalte um, ohne den
// Zuschnitt zu ändern. Teilhaushalt 9 heißt in `council_haushalt` je nach
// Jahrgang „Umwelt, Bauordnung, Grün  u. Friedhöfe" (2020/21, mit doppeltem
// Leerzeichen), „Klima, Umwelt, Bauordnung, Grün" (2022),
// „Klima/Umwelt/Mobilität/Bau/Grün/Friedh." (2023, 2025, 2026) und
// „Umwelt, Bauordnung, Grün und Friedhöfe" (2024) — vier Schreibweisen in
// sieben Jahrgängen. Teilhaushalt 2 hat drei. Jede Map, die auf den exakten
// Namen geschlüsselt ist, verliert beim nächsten Jahrgang stillschweigend
// Zeilen: Der Bereich fällt aus der Zuordnung, die Summe schrumpft, und
// niemand sieht einen Fehler.
//
// Deshalb: Namen aus der Datenbank laufen durch `bereichKanon()`. Der
// Rückgabewert trägt den kanonischen Schlüssel, die THH-Nummer, einen kurzen
// Namen fürs Balkensegment und eine Zeile Klartext.
//
// Drei Regeln:
//  1. `bereichKanon()` gibt IMMER etwas zurück. Ein unbekannter Name fällt auf
//     sich selbst zurück (`bekannt: false`) — ein neuer Jahrgang taucht dann
//     unter seinem Rohnamen auf, statt zu verschwinden.
//  2. Slug, Link und Sortierung hängen weiter am DB-Namen (`bereichSlug()` in
//     `lib/haushalt.ts`). Der Anzeigename ist eine Anzeige, kein Schlüssel.
//  3. Wer einen Jahrgang nachzieht und einen neuen Namen sieht, trägt ihn hier
//     in `aliase` ein — nicht in seiner eigenen Komponente.
//
// Die Alias-Listen sind gegen den Bestand geprüft (`council_haushalt` 2020–2026,
// `council_ergebnisrechnung` 2017–2024, `council_produkte` 2018–2023); die
// Normalisierung fängt zusätzlich Groß-/Kleinschreibung, doppelte Leerzeichen,
// „u." gegen „und" und den Jahres-Präfix ab, den die Ergebnisrechnung für 2017
// und 2019 mitschleppt („_2019 Stadtplanung").

/** Kanonischer Schlüssel eines Teilhaushalts — stabil über alle Jahrgänge. */
export type BereichSchluessel =
  | "verwaltungsfuehrung"
  | "personal"
  | "wirtschaft"
  | "finanzen"
  | "sicherheit"
  | "kultur"
  | "stadtplanung"
  | "verkehr"
  | "umwelt"
  | "soziales"
  | "jugend"
  | "schule"
  | "stiftungen";

export type Bereich = {
  key: BereichSchluessel;
  /** Nummer des Teilhaushalts im Haushaltsplan (Reihenfolge der Übersicht). */
  sub_budget: number;
  /** Anzeigename: die jüngste amtliche Schreibweise, nicht unsere Erfindung. */
  name: string;
  /** Kurzform fürs Balkensegment und enge Spalten (höchstens 20 Zeichen). */
  kurz: string;
  /** The name as one would say it, where the official one is an enumeration
   *  with slashes or office German. Lists for reading use it through
   *  `bereichAlltag()`; without it the year's own name stands. */
  alltag?: string;
  /** Eine Zeile Klartext: was in diesem Teilhaushalt steckt. */
  klartext: string;
  /** Jede Schreibweise, die im Bestand vorkommt — jüngste zuerst. */
  aliase: string[];
};

/** Alle 13 Teilhaushalte in der Reihenfolge des Haushaltsplans.
 *
 *  Die THH-Nummern 1–12 stehen so in `council_ergebnisrechnung`. Für die
 *  nicht rechtsfähigen Stiftungen führt die Ergebnisrechnung keine Nummer —
 *  13 ist ihre Position in der Übersicht des Ergebnishaushalts (letzte Zeile
 *  vor der Summe, in jedem Jahrgang 2020–2026). */
export const BEREICHE: readonly Bereich[] = [
  {
    key: "verwaltungsfuehrung",
    sub_budget: 1,
    name: "Verwaltungsführung",
    kurz: "Verwaltungsspitze",
    // Gegen den Vorbericht gelesen (H2-13): Sitzungsdienst und Presse- und
    // Öffentlichkeitsarbeit gehören ebenfalls hierher — beides Aufgaben, die
    // von außen niemand unter „Verwaltungsführung" vermutet.
    klartext:
      "Oberbürgermeister und Dezernate, Ratsbüro und Sitzungsdienst, Presse- " +
      "und Öffentlichkeitsarbeit — dazu die örtliche Rechnungsprüfung und " +
      "die Gleichstellungsstelle.",
    aliase: ["Verwaltungsführung"],
  },
  {
    key: "personal",
    sub_budget: 2,
    name: "Personal/Organisation/Digitalisierung/IT",
    kurz: "Personal & IT",
    alltag: "Personal und IT",
    // Der Nachsatz ist die wichtigste Auskunft der Zeile (H2-13): 47 Mio. €
    // für „Personal" liest sich sonst wie die Lohnsumme der ganzen Stadt.
    klartext:
      "Personal, Organisation und IT der gesamten Verwaltung, dazu die " +
      "Pensionen — nicht aber die Gehälter aller Beschäftigten, die stehen " +
      "in ihren jeweiligen Bereichen.",
    aliase: [
      "Personal/Organisation/Digitalisierung/IT",
      "Personal- und Verwaltungsmanagement",
      "Personal- u. Verwaltungsmanagement",
    ],
  },
  {
    key: "wirtschaft",
    sub_budget: 3,
    name: "Wirtschaftsförderung, Liegenschaften",
    kurz: "Wirtschaft & Flächen",
    alltag: "Wirtschaft und Grundstücke",
    klartext:
      "Wirtschaftsförderung und Standortmarketing, dazu die Grundstücke und " +
      "Beteiligungen der Stadt.",
    aliase: ["Wirtschaftsförderung, Liegenschaften"],
  },
  {
    key: "finanzen",
    sub_budget: 4,
    name: "Finanzmanagement und Recht",
    kurz: "Finanzen",
    alltag: "Finanzen und Recht",
    klartext:
      "Kämmerei, Stadtkasse und Rechtsamt — hier laufen alle Steuern und die " +
      "allgemeinen Zuweisungen des Landes für die ganze Stadt auf.",
    aliase: ["Finanzmanagement und Recht"],
  },
  {
    key: "sicherheit",
    sub_budget: 5,
    name: "Sicherheit und Ordnung",
    kurz: "Sicherheit",
    klartext:
      "Feuerwehr, Rettungsdienst und Ordnungsverwaltung, dazu die Bürgerdienste " +
      "vom Einwohnermeldeamt bis zum Standesamt.",
    aliase: ["Sicherheit und Ordnung"],
  },
  {
    key: "kultur",
    sub_budget: 6,
    name: "Kultur, Museen, Sport",
    kurz: "Kultur & Sport",
    klartext:
      "Museen, Bibliothek, Musikschule und Stadtarchiv sowie die Kultur- und " +
      "Sportförderung.",
    // The plan for 2027 moves sport to the schools (sub-budget 12).
    aliase: ["Kultur und Museen", "Kultur, Museen, Sport"],
  },
  {
    key: "stadtplanung",
    sub_budget: 7,
    name: "Stadtplanung",
    kurz: "Stadtplanung",
    klartext:
      "Bauleitplanung, Stadtentwicklung und Stadterneuerung, dazu Vermessung " +
      "und Geoinformation.",
    aliase: ["Stadtplanung"],
  },
  {
    key: "verkehr",
    sub_budget: 8,
    name: "Verkehr und Straßenbau",
    kurz: "Verkehr & Straßen",
    klartext: "Straßen, Radwege, Brücken und der Nahverkehr.",
    aliase: ["Verkehr und Straßenbau"],
  },
  {
    key: "umwelt",
    sub_budget: 9,
    name: "Klima/Umwelt/Mobilität/Bau/Grün/Friedh.",
    kurz: "Klima & Umwelt",
    alltag: "Klima und Umwelt",
    klartext:
      "Grünflächen und Friedhöfe, Bauordnung, Natur- und Klimaschutz — der " +
      "Zuschnitt dieses Teilhaushalts wurde seit 2020 mehrfach geändert.",
    aliase: [
      "Klima/Umwelt/Mobilität/Bau/Grün/Friedh.",
      "Umwelt, Bauordnung, Grün und Friedhöfe",
      "Klima, Umwelt, Bauordnung, Grün",
      "Umwelt, Bauordnung, Grün  u. Friedhöfe",
    ],
  },
  {
    key: "soziales",
    sub_budget: 10,
    name: "Soziales und Gesundheit",
    kurz: "Soziales",
    klartext:
      "Gesetzliche Sozialleistungen von der Grundsicherung über die " +
      "Eingliederungshilfe bis zur Hilfe zur Pflege, dazu der öffentliche " +
      "Gesundheitsdienst.",
    aliase: ["Soziales und Gesundheit"],
  },
  {
    key: "jugend",
    sub_budget: 11,
    name: "Jugend und Familie",
    kurz: "Jugend & Familie",
    klartext:
      "Kindertagesbetreuung, erzieherische Hilfen und die übrige Jugendhilfe.",
    aliase: ["Jugend und Familie"],
  },
  {
    key: "schule",
    sub_budget: 12,
    name: "Schule und Bildung",
    kurz: "Schulen",
    klartext:
      "Schulgebäude, Ausstattung und Ganztagsangebote der Stadt als " +
      "Schulträgerin — die Lehrkräfte bezahlt das Land.",
    aliase: ["Schule, Bildung und Sport", "Schule und Bildung"],
  },
  {
    key: "stiftungen",
    sub_budget: 13,
    name: "nicht rechtsfähige Stiftungen",
    kurz: "Stiftungen",
    alltag: "Stiftungen",
    klartext:
      "Treuhänderisch verwaltetes Stiftungsvermögen — zweckgebunden, kein frei " +
      "verfügbares Geld der Stadt.",
    aliase: ["nicht rechtsfähige Stiftungen", "Unselbständige Stiftungen"],
  },
];

export const BEREICH_NACH_SCHLUESSEL: Record<BereichSchluessel, Bereich> =
  Object.fromEntries(BEREICHE.map((b) => [b.key, b])) as Record<
    BereichSchluessel,
    Bereich
  >;

/** Vergleichsform eines Bereichsnamens.
 *
 *  Fängt genau die Abweichungen ab, die im Bestand vorkommen und keine
 *  inhaltliche Änderung sind: Groß-/Kleinschreibung, doppelte Leerzeichen
 *  („Grün  u. Friedhöfe"), „u." gegen „und", verschiedene Bindestriche und
 *  der Jahres-Präfix der Ergebnisrechnung („_2019 Stadtplanung"). Alles
 *  andere ist ein echter neuer Name und gehört in `aliase`. */
export function normalisiereBereich(name: string): string {
  return name
    .replace(/^_\d{4}\s+/, "")
    .replace(/[‐-―]/g, "-")
    .toLowerCase()
    .replace(/\s+/g, " ")
    .trim()
    .replace(/(^|\s)u\.(\s|$)/g, "$1und$2");
}

const NACH_ALIAS: Map<string, Bereich> = new Map(
  BEREICHE.flatMap((b) =>
    b.aliase.map((a) => [normalisiereBereich(a), b] as [string, Bereich]),
  ),
);

/** Schreibweisen, hinter denen ein ANDERER ZUSCHNITT steht: Mit dem Haushalt
 *  2027 wandert der Sport von der Kultur zur Schule. Schlüssel und Nummer
 *  bleiben (Links, Jahresvergleich), Name und Klartext nicht — sonst verliert
 *  „Kultur, Museen, Sport" zwölf Millionen, die der Sport nur mitnimmt. */
const ZUSCHNITT: Map<string, Pick<Bereich, "name" | "kurz" | "klartext">> = new Map([
  {
    name: "Kultur und Museen",
    kurz: "Kultur & Museen",
    klartext: "Museen, Bibliothek, Musikschule und Stadtarchiv sowie die Kulturförderung.",
  },
  {
    name: "Schule, Bildung und Sport",
    kurz: "Schulen & Sport",
    klartext:
      "Schulgebäude, Ausstattung und Ganztagsangebote der Stadt als " +
      "Schulträgerin, dazu Sportstätten und Sportförderung — die Lehrkräfte " +
      "bezahlt das Land.",
  },
].map((z) => [normalisiereBereich(z.name), z]));

/** Steht hinter zwei Bereichsnamen derselbe Name? Reine Schreibweisen („u.",
 *  doppelte Leerzeichen) zählen als gleich, ein neuer Name nicht. */
export function gleicherBereichsname(a: string, b: string): boolean {
  return normalisiereBereich(a) === normalisiereBereich(b);
}

/** Ergebnis der Auflösung — immer gefüllt, auch für unbekannte Namen. */
export type BereichKanon = {
  /** `null`, wenn der Name im Wörterbuch fehlt (neuer Jahrgang). */
  key: BereichSchluessel | null;
  sub_budget: number | null;
  /** Anzeigename; bei unbekanntem Namen der Rohname aus der Datenbank, bei
   *  einem anderen Zuschnitt (`ZUSCHNITT`) der Name dieses Zuschnitts. */
  name: string;
  kurz: string;
  klartext: string | null;
  /** `false` heißt: Rückfall auf den Rohnamen — der Name gehört ins Wörterbuch. */
  bekannt: boolean;
};

/** Kurzform für einen unbekannten Namen: erstes Segment, hart gekappt.
 *  Lieber ein abgeschnittener Rohname als ein erfundener Kurzname. */
function notKurz(name: string): string {
  const kopf = name.split(/[,/]/)[0].trim() || name.trim();
  return kopf.length > 20 ? `${kopf.slice(0, 19)}…` : kopf;
}

/** Bereichsnamen aus der Datenbank auflösen. Unbekannte Namen fallen auf sich
 *  selbst zurück — sie verschwinden nie stillschweigend. */
export function bereichKanon(name: string): BereichKanon {
  const b = NACH_ALIAS.get(normalisiereBereich(name));
  if (!b) {
    const roh = name.trim();
    return {
      key: null,
      sub_budget: null,
      name: roh,
      kurz: notKurz(roh),
      klartext: null,
      bekannt: false,
    };
  }
  const zuschnitt = ZUSCHNITT.get(normalisiereBereich(name)) ?? b;
  return {
    key: b.key,
    sub_budget: b.sub_budget,
    name: zuschnitt.name,
    kurz: zuschnitt.kurz,
    klartext: zuschnitt.klartext,
    bekannt: true,
  };
}

/** Kurzname fürs Balkensegment („Finanzen", „Personal & IT"). */
export function bereichKurz(name: string): string {
  return bereichKanon(name).kurz;
}

/** The name for a list that is read, not looked up: everyday words where the
 *  official name is a slash enumeration, otherwise the name this very year
 *  uses — 2027 says "Kultur und Museen", 2026 "Kultur, Museen, Sport", and
 *  both are right for their year. */
export function bereichAlltag(name: string): string {
  const key = bereichKanon(name).key;
  return (key && BEREICH_NACH_SCHLUESSEL[key].alltag) || name.trim();
}

/** Eine Zeile Klartext, oder `null` bei unbekanntem Bereich. */
export function bereichKlartext(name: string): string | null {
  return bereichKanon(name).klartext;
}

/** Kanonischer Schlüssel, oder `null` — der Schlüssel für eigene Maps
 *  (Pflicht/Kür, Farben, Icons). Nie den Namen als Schlüssel nehmen. */
export function bereichSchluessel(name: string): BereichSchluessel | null {
  return bereichKanon(name).key;
}

/** Die Summenzeile trägt keinen Bereichsnamen — `is_total` der Zeile ist die
 *  belastbare Prüfung, dies hier der Notnagel für Namenslisten ohne Zeile. */
export function istSummenzeile(name: string): boolean {
  return normalisiereBereich(name) === "summe";
}
