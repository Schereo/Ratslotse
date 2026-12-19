// Das Investitionsprogramm — Typen und Rechenwege für den Block „Die einzelnen
// Vorhaben" auf /haushalt/investitionen.
//
// Die Ebene unter `haushalt-investitionen.ts`: dort „Schule und Bildung:
// 8,3 Mio. €", hier „BBS Haarentor: Ausstattung".
//
// DREI FALLEN, die jeden Rechenweg hier betreffen:
//
// 1. DIESE ZAHLEN SIND NICHT DIE AUS `haushalt-investitionen.ts`, auch wenn
//    beide „Investitionen" heißen und dieselbe Teilhaushaltsnummer tragen. Das
//    Investitionsprogramm führt die GESAMTKOSTEN eines Vorhabens über alle
//    Jahre, der Finanzhaushalt die ZAHLUNGEN EINES JAHRES. Dazu gehören die zu
//    aktivierenden Eigenleistungen nur ins Programm — das Dokument sagt diese
//    Abweichung in einer Fußnote selbst an. Die beiden Summen nebeneinander zu
//    stellen und die Differenz zu zeigen wäre eine erfundene Aussage; die
//    Verbindung zwischen den Blöcken ist deshalb eine NAVIGATION („welche
//    Vorhaben stecken in diesem Bereich?"), keine Rechnung.
//
// 2. DIE SUMME KOMMT AUS DEM DOKUMENT, NICHT VON UNS. `teilhaushalte` ist die
//    Gesamtsumme, die der Abschnitt selbst ausweist — und das Ziel der
//    Rechenprobe beim Einlesen. Wer die Maßnahmen hier noch einmal addiert,
//    zeigt eine zweite Zahl, die dasselbe meint.
//
// 3. NEGATIVE BETRÄGE SIND NORMAL und keine Fehler: Tilgungen, Zuschüsse von
//    Land und Bund, Grundstücksverkäufe stehen mit Minus im Programm. Der
//    Teilhaushalt „Finanzmanagement und Recht" ist 2026 in der Summe
//    −121,4 Mio. €. Sie dürfen nicht als „Ausgabe" beschriftet und nicht
//    weggelassen werden — ohne sie ginge keine Probe auf.

import type { Herkunft } from "@/lib/haushalt-konzern";

export type { Herkunft };

/** Eine Zeile aus `council_investitionsmassnahmen`. */
export type ProgrammZeile = {
  year: number;
  level: "measure" | "sub_budget" | "total";
  sub_budget_no: number;
  /** IPSP-Element („I10.090126"); leer auf den beiden Summenebenen. */
  code: string;
  label: string;
  /** Gesamtinvestitionssumme — die Kosten über alle Jahre, nicht die
   *  Jahresrate. Die Jahresaufteilung liegt nicht vor. */
  grand_total: number;
  /** Die Namen der Sachkonto-Detailzeilen, „ · “-getrennt — sie sagen oft,
   *  was hinter einem generischen Namen steckt („Eig.kap. Zusch.Stadion
   *  Oldb GmbH & Co KG“). `null` bei Maßnahmen ohne Detailzeilen und in
   *  Beständen vor dem Ingest vom 26.08.2026. */
  details: string | null;
  herkunft_id: number | null;
};

export type ProgrammDaten = {
  years: number[];
  measures: ProgrammZeile[];
  sub_budgets: ProgrammZeile[];
  totals: ProgrammZeile[];
  provenance: Record<string, Herkunft>;
  /** Measures over ALL years, also in a one-year slice. */
  measure_count: number;
};

const PROGRAMM_URL = "/council/budget/investment-programme";

/** One year of the programme. All years together are 1.2 MB and sat in the
 *  HTML of /haushalt/investitionen, which shows one year at a time (12/2026);
 *  `years` and `measure_count` still cover every year. */
export function programmUrl(year: number | "latest"): string {
  return `${PROGRAMM_URL}?year=${year}`;
}

export function herkunftVon(
  daten: ProgrammDaten | null,
  id: number | null | undefined,
): Herkunft | null {
  if (!daten || id == null) return null;
  return daten.provenance[String(id)] ?? null;
}

/** Die Teilhaushalte eines Jahrgangs, nach Gesamtsumme absteigend.
 *
 *  Absteigend nach dem Betrag und nicht nach der Nummer: Die Frage ist „wo
 *  steckt das Geld?". Negative Teilhaushalte landen damit hinten — richtig so,
 *  sie sind der Sonderfall (Tilgungen, Ausleihungen). */
export function teilhaushalte(
  daten: ProgrammDaten | null,
  year: number,
): ProgrammZeile[] {
  if (!daten) return [];
  return daten.sub_budgets
    .filter((z) => z.year === year)
    .sort((a, b) => b.grand_total - a.grand_total);
}

export function gesamtJahr(
  daten: ProgrammDaten | null,
  year: number,
): ProgrammZeile | null {
  return daten?.totals.find((z) => z.year === year) ?? null;
}

/** Die Vorhaben eines Teilhaushalts, nach Gesamtsumme absteigend.
 *
 *  Die Reihenfolge des Dokuments wäre die des IPSP-Elements — für eine
 *  Verwaltung sinnvoll, für eine Leserin nicht: Sie will wissen, was das größte
 *  Vorhaben ist, nicht welches die kleinste Kontonummer hat. */
export function vorhaben(
  daten: ProgrammDaten | null,
  year: number,
  thhNr: number,
): ProgrammZeile[] {
  if (!daten) return [];
  return daten.measures
    .filter((z) => z.year === year && z.sub_budget_no === thhNr)
    .sort((a, b) => b.grand_total - a.grand_total);
}

/** Die Gesamtsumme, die das Dokument für einen Teilhaushalt ausweist. */
export function teilhaushaltSumme(
  daten: ProgrammDaten | null,
  year: number,
  thhNr: number,
): ProgrammZeile | null {
  return daten?.sub_budgets.find(
    (z) => z.year === year && z.sub_budget_no === thhNr) ?? null;
}

/** Vorhaben eines Jahrgangs, deren Bezeichnung ODER Nummer zur Suche passt.
 *
 *  Über alle Teilhaushalte hinweg — genau das ist der Zweck: „Kunstrasen" oder
 *  „Feuerwehr" steht nicht in einem Bereich allein. Ohne Suchwort kommt nichts
 *  zurück, damit die Liste nicht ungefragt 565 Zeilen lang wird.
 *
 *  Die NUMMER (`code`, „I10.180700.500") sucht seit 08/2026 mit. Sie steht an
 *  den Positionen der Änderungslisten zum Finanzhaushalt
 *  (`/haushalt/mitreden#streit`), und von dort führt jetzt ein Link hierher —
 *  ohne diese Zeile käme er auf einer leeren Trefferliste an. Wer die Nummer
 *  von Hand eintippt, findet sie damit ebenso. */
export function suche(
  daten: ProgrammDaten | null,
  year: number,
  wort: string,
): ProgrammZeile[] {
  const w = wort.trim().toLowerCase();
  if (!daten || w.length < 2) return [];
  return daten.measures
    .filter((z) => z.year === year
      && (z.label.toLowerCase().includes(w)
          || (z.code ?? "").toLowerCase().includes(w)))
    .sort((a, b) => b.grand_total - a.grand_total);
}

/** Wie viele Vorhaben ein Teilhaushalt führt — 0, wenn der Jahrgang fehlt. */
export function count(
  daten: ProgrammDaten | null,
  year: number,
  thhNr: number,
): number {
  if (!daten) return 0;
  return daten.measures.filter(
    (z) => z.year === year && z.sub_budget_no === thhNr).length;
}

/** Der Jahrgang, den der Block zeigen soll.
 *
 *  Bevorzugt den, den die Seite oben schon gewählt hat — zwei Blöcke mit
 *  verschiedenen Jahren nebeneinander liest niemand richtig. Nur wenn das
 *  Programm diesen Jahrgang nicht hat (die beiden Quellen reichen verschieden
 *  weit: Portal 2022–2025, Haushaltsplan 2019–2026), fällt es auf den
 *  jüngsten eigenen zurück. */
export function passenderJahrgang(
  years: number[],
  gewuenscht: number | null,
): number | null {
  if (!years.length) return null;
  if (gewuenscht != null && years.includes(gewuenscht)) return gewuenscht;
  return [...years].sort((a, b) => a - b)[years.length - 1];
}
