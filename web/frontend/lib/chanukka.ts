/**
 * Welcher Chanukka-Abend ist gerade? — für den Leuchter in der Seitenleiste
 * (components/festtagsschmuck.tsx).
 *
 * Chanukka beginnt am 25. Kislev des jüdischen Kalenders und dauert acht
 * Tage; im gregorianischen Kalender wandert es (2025: 14.–22.12., 2026:
 * 4.–12.12., 2027: 24.12.–1.1.). Gerechnet wird deshalb nicht mit festen
 * Daten, sondern mit dem jüdischen Kalender, den der Browser über `Intl`
 * mitbringt (`calendar: "hebrew"`).
 *
 * **Der Abend zählt.** Ein jüdischer Tag beginnt mit dem Abend davor, und die
 * Kerzen brennen ab Einbruch der Dunkelheit: Am Abend vor dem 25. Kislev
 * brennt die erste, am Abend vor dem 2. Tevet die achte. Ab 17 Uhr gilt
 * deshalb schon der nächste Tag — im Dezember ist es in Oldenburg dann
 * dunkel. Tagsüber steht der Leuchter so da, wie er am Vorabend brannte.
 *
 * **Ohne jüdischen Kalender kein Leuchter.** Kennt ein Browser ihn nicht,
 * fiele `Intl` still auf den gregorianischen zurück, und der „25. Kislev“
 * wäre irgendein 25. — dann lieber gar nichts.
 */

/** Ab dieser Stunde brennt schon die Kerze des nächsten Tages. */
export const ABEND_STUNDE = 17;

let format: Intl.DateTimeFormat | null | undefined;

function hebraeisch(): Intl.DateTimeFormat | null {
  if (format !== undefined) return format;
  try {
    const f = new Intl.DateTimeFormat("en-u-ca-hebrew", { day: "numeric", month: "long" });
    format = f.resolvedOptions().calendar === "hebrew" ? f : null;
  } catch {
    format = null;
  }
  return format;
}

function istKislev25(tag: Date, f: Intl.DateTimeFormat): boolean {
  const teile = f.formatToParts(tag);
  const monat = teile.find((t) => t.type === "month")?.value;
  const tagImMonat = teile.find((t) => t.type === "day")?.value;
  return monat === "Kislev" && tagImMonat === "25";
}

/** Der wievielte Chanukka-Abend (1–8) zu diesem Zeitpunkt — oder null. */
export function chanukkaAbend(jetzt: Date = new Date()): number | null {
  const f = hebraeisch();
  if (!f) return null;
  // Mittags rechnen: Sommerzeit und Mitternacht spielen dann keine Rolle.
  const tag = new Date(jetzt.getFullYear(), jetzt.getMonth(), jetzt.getDate(), 12);
  if (jetzt.getHours() >= ABEND_STUNDE) tag.setDate(tag.getDate() + 1);
  for (let k = 0; k < 8; k++) {
    const d = new Date(tag);
    d.setDate(d.getDate() - k);
    if (istKislev25(d, f)) return k + 1;
  }
  return null;
}
