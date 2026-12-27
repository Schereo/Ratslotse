/** Numbers of an estimate question, as the player reads them. */

const nf = new Intl.NumberFormat("de-DE");
const plain = new Intl.NumberFormat("de-DE", { useGrouping: false });

/** A calendar year: unit "Jahr"/"Jahre" AND at least 100 (small values are a
 *  duration). Same rule as `_is_year` in `routers/quiz.py` — the unit is typed
 *  by a person, so the words are German. */
export function isCalendarYear(unit: string | null | undefined, value: number): boolean {
  return ["jahr", "jahre"].includes((unit ?? "").trim().toLowerCase()) && Math.abs(value) >= 100;
}

/** "172.000", but a year without a separator: "1976", not "1.976". */
export function formatEstimate(n: number | null | undefined, year = false): string {
  return n == null ? "?" : (year ? plain : nf).format(Math.round(n));
}

/** The unit behind the number — none behind a calendar year ("1976"). */
export function estimateUnit(unit: string | null | undefined, year: boolean): string {
  const word = (unit ?? "").trim();
  return year && word.toLowerCase() === "jahr" ? "" : word;
}
