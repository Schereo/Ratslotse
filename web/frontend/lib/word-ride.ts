/** The road over the columns of a word: high enough to clear each of them,
 *  smooth enough to ride a bike on. `values` per year; the answer holds the
 *  height of the road (1 = the tallest column) at evenly spaced points. */
const POINTS_PER_YEAR = 12;
/** How fast the road falls off beside a column, and the widest smoothing. */
const SLOPE = 0.1, REACH = 11;

export function roadOver(values: number[]): number[] {
  const top = Math.max(1, ...values);
  const n = values.length * POINTS_PER_YEAR + 1;
  const rough = Array.from({ length: n }, (_, i) =>
    Math.max(0, ...values.map((v, k) => v / top - ((i / POINTS_PER_YEAR - k - 0.5) ** 2) * SLOPE)));
  return rough.map((_, i) => {
    let sum = 0, weight = 0;
    for (let d = -REACH; d <= REACH; d++) {
      const w = 1 - Math.abs(d) / (REACH + 1);
      sum += rough[Math.min(n - 1, Math.max(0, i + d))] * w;
      weight += w;
    }
    // Smoothing cuts the peak; the road stays on or above every column.
    return Math.max(sum / weight, rough[i]);
  });
}

/** The height of the road at `x` (0 = left edge, 1 = right edge). */
export function roadAt(road: number[], x: number): number {
  const at = Math.min(1, Math.max(0, x)) * (road.length - 1), i = Math.min(road.length - 2, Math.floor(at));
  return road[i] + (road[i + 1] - road[i]) * (at - i);
}

/** The year a word was on the agenda most often, the first of them if several
 *  are level; `null` if it never was. */
export function recordYear(values: number[]): number | null {
  const top = Math.max(0, ...values);
  return top > 0 ? values.indexOf(top) : null;
}

/** "2008", "2008 und 2011"; from three level years on `null` — a list of years
 *  is no record. */
export function recordYears(values: number[], first: number): string | null {
  const top = Math.max(...values), years = values.flatMap((v, i) => (v === top ? [first + i] : []));
  return years.length > 2 ? null : years.join(" und ");
}
