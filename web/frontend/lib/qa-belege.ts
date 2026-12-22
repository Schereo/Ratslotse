/**
 * Beleg-Marker und Datumsformat einer „Frag den Rat"-Antwort — reine Logik,
 * bewusst OHNE "use client": Die Teilen-Seite (`app/g`) ist eine Server-
 * Komponente und kann aus einem Client-Modul zwar Komponenten rendern, aber
 * keine Funktionen aufrufen (dort kommen nur Client-Referenzen an).
 */

// Zitat-Klammern im Antworttext. Spiegelt council/qa.py (_CITE_RE /
// citation_ids) — beide Seiten MÜSSEN dieselbe Regel anwenden, sonst laufen
// Fußnoten-Nummerierung und die vom Server gemeldeten `cited` auseinander.
export const CITE_SOURCE = String.raw`\[\d[^\]\n]{0,160}\]`;
export const CITE_RE = new RegExp(CITE_SOURCE, "g");
export const CITE_EXACT_RE = new RegExp(`^${CITE_SOURCE}$`);

// Anlagen-Belege des Recherche-Berichts: „[A1]" verweist auf die Anlage mit
// nr = 1 (council/qa.py `_anlagen_block`). Bewusst ein eigener Marker — die
// Beschluss-Klammer MUSS mit einer Ziffer beginnen, sonst würde normaler
// Klammertext zur Fußnote. Gerendert wird daraus a, b, c … (Buchstaben statt
// Zahlen, damit man Gutachten und Beschluss im Text auseinanderhält).
export const ANL_SOURCE = String.raw`\[A\d{1,2}\]`;
export const ANL_RE = new RegExp(ANL_SOURCE, "g");
export const ANL_EXACT_RE = new RegExp(`^${ANL_SOURCE}$`);
export const BELEG_SPLIT_RE = new RegExp(`(${CITE_SOURCE}|${ANL_SOURCE})`, "g");

export function citationIds(bracket: string): number[] {
  const inner = bracket.slice(1, -1);
  if (/^[\d,\s]+$/.test(inner)) return (inner.match(/\d+/g) ?? []).map(Number);
  const m = /^\s*(\d+)/.exec(inner);
  return m ? [Number(m[1])] : [];
}

/** Dürfen die Belege einer Antwort schon zu sehen sein?
 *
 *  **Erst mit dem ersten Wort** (Tims Entscheidung 22.11.2026). Das
 *  `sources`-Ereignis kommt vor dem Text, und bis 11/2026 stand die
 *  Belege-Spalte am Schreibtisch, sobald es da war. Solange das Modell danach
 *  noch eine halbe Minute nachdachte, sahen die Quellen wie eine Antwort ohne
 *  Text aus. Ist der Turn vorbei, ohne dass Text kam (Stopp, Abriss), stehen
 *  sie trotzdem da — dann sind sie alles, was es gibt. */
export function belegeSichtbar(antwort: string, laeuft: boolean, gefunden: boolean): boolean {
  if (antwort.length > 0) return true;
  return !laeuft && gefunden;
}

/** Fußnoten-Nummern einer Antwort: Beschluss-id → 1, 2, 3 … in der
 *  Reihenfolge, in der der Text sie zitiert. Nur ids, die unter den Quellen
 *  stehen — eine erfundene Klammer bekommt keine Nummer. Eine Regel für das
 *  Ratsgespräch und den Chat auf der Seite eines Punkts oder Beschlusses. */
export function zitatNummern(answer: string, sourceIds: Iterable<number>): Map<number, number> {
  const valid = new Set(sourceIds);
  const map = new Map<number, number>();
  for (const g of answer.matchAll(CITE_RE)) {
    for (const id of citationIds(g[0])) {
      if (valid.has(id) && !map.has(id)) map.set(id, map.size + 1);
    }
  }
  return map;
}

/** Anlagen-Nummer aus „[A3]". */
export function anlagenNr(bracket: string): number {
  return Number(bracket.slice(2, -1));
}

/** a, b, c … — mehr als 26 Anlagen liefert die Recherche nie (top_k = 6). */
export const anlagenBuchstabe = (i: number) => String.fromCharCode(97 + (i % 26));

/** Die Beleg-Nummer einer Anlage („[A<n>]"). Das Backend schickt sie seit
 *  dem Wire-Umbau (02.09.2026) als `number`; gespeicherte Gespräche von davor
 *  tragen `nr`, ganz alte gar nichts — dann zählt die Position, wie der
 *  Server sie vergibt (1, 2, 3 …). Bis 10/2026 las das Web nur `nr` und fiel
 *  damit IMMER auf die Position zurück. */
export function anlageNummer(
  a: { number?: number | null; nr?: number | null }, index: number,
): number {
  return a.number ?? a.nr ?? index + 1;
}

/** Anlagen-Fußnoten eines Antworttexts: nr → Buchstabe, in Reihenfolge des
 *  Auftauchens. Nur Marker, zu denen es wirklich eine Anlage gibt — ein
 *  halluziniertes „[A9]" bekommt keinen Buchstaben und wird beim Rendern
 *  ersatzlos geschluckt (wie die ungültigen [id] serverseitig). */
export function anlagenBuchstaben(
  text: string,
  attachments: { number?: number | null; nr?: number | null }[] | undefined | null,
): Map<number, string> {
  const vorhanden = new Set((attachments ?? []).map(anlageNummer));
  const map = new Map<number, string>();
  for (const g of text.matchAll(ANL_RE)) {
    const nr = anlagenNr(g[0]);
    if (vorhanden.has(nr) && !map.has(nr)) map.set(nr, anlagenBuchstabe(map.size));
  }
  return map;
}

/** ISO-Daten im Antworttext eindeutschen: Der Kontext liefert die Daten zwar
 *  deutsch (council/qa.py `_datum_de`), aber das Modell rechnet gelegentlich
 *  selbst und schreibt dann „am 2026-06-01" — und alte gespeicherte Antworten
 *  tragen die ISO-Form ohnehin. Nur plausible Kalenderdaten werden angefasst. */
export function datenEindeutschen(text: string): string {
  return text.replace(/\b(\d{4})-(\d{2})-(\d{2})\b/g, (ganz, j, m, t) =>
    Number(m) >= 1 && Number(m) <= 12 && Number(t) >= 1 && Number(t) <= 31
      ? `${t}.${m}.${j}` : ganz);
}

export const fmtDatum = (d?: string | null) =>
  d ? new Date(d).toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit", year: "numeric" }) : "";

export const fmtDatumKurz = (d?: string | null) =>
  d ? new Date(d).toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit", year: "2-digit" }) : "";
