/**
 * Markdown tables in the answer of „Frag den Rat“ (flag `antwort-tabellen`,
 * Tim's trial 08.12.2026). The server only lets the model write one for web
 * clients (`qa.TABELLEN_REGEL`); `AntwortText` draws it, the read-aloud button
 * turns it back into sentences.
 *
 * Streaming-safe: while the answer arrives, the separator row or the last row
 * may be half there. A line made only of `|`, `:` and `-` counts as separator
 * from its first dash, and a short row is padded instead of dropped — the
 * table grows row by row instead of flashing raw pipes.
 */

export type AntwortTabelle = { kopf: string[]; zeilen: string[][] };

/** A line that belongs to a table: it starts with a pipe. */
export function istTabellenZeile(zeile: string): boolean {
  return zeile.trim().startsWith("|");
}

function istTrennzeile(zeile: string): boolean {
  const t = zeile.trim();
  return t.includes("-") && /^[|:\-\s]+$/.test(t);
}

function zellen(zeile: string): string[] {
  let t = zeile.trim();
  if (t.startsWith("|")) t = t.slice(1);
  if (t.endsWith("|")) t = t.slice(0, -1);
  return t.split("|").map((z) => z.trim());
}

/** The lines of one table block → head and rows, every row as wide as the head. */
export function leseTabelle(zeilen: string[]): AntwortTabelle | null {
  const echte = zeilen.map((z) => z.trim()).filter(Boolean);
  if (echte.length === 0 || istTrennzeile(echte[0])) return null;
  const kopf = zellen(echte[0]);
  const breite = kopf.length;
  const reihen = echte.slice(1).filter((z) => !istTrennzeile(z)).map((z) => {
    const r = zellen(z);
    return r.length >= breite ? r.slice(0, breite) : [...r, ...Array<string>(breite - r.length).fill("")];
  });
  return { kopf, zeilen: reihen };
}

/**
 * For reading aloud: each row as a sentence („Datum: 12. Januar, Gremium:
 * AFB.“) instead of pipes and dashes the speech engine would spell out.
 */
export function tabellenAlsSaetze(text: string): string {
  const aus: string[] = [];
  let block: string[] = [];
  const schliessen = () => {
    const t = leseTabelle(block);
    if (t) {
      for (const r of t.zeilen) {
        aus.push(r.map((w, j) => (t.kopf[j] ? `${t.kopf[j]}: ${w}` : w)).filter((x) => x.trim()).join(", ") + ".");
      }
    }
    block = [];
  };
  for (const z of text.split("\n")) {
    if (istTabellenZeile(z)) { block.push(z); continue; }
    if (block.length) schliessen();
    aus.push(z);
  }
  if (block.length) schliessen();
  return aus.join("\n");
}
