/** German number formatting with one formatter per option set.
 *
 *  `n.toLocaleString("de-DE", { … })` builds a new `Intl.NumberFormat` on
 *  every call. Measured 12/2026: /haushalt formats about 2,100 numbers while
 *  it loads, 24 ms on a desktop and about 100 ms on a throttled phone — the
 *  largest single item of its blocking time in Lighthouse. The output is the
 *  same: `toLocaleString` uses exactly this formatter. */
const formatierer = new Map<string, Intl.NumberFormat>();

export function zahlDe(v: number, optionen?: Intl.NumberFormatOptions): string {
  const key = optionen ? JSON.stringify(optionen) : "";
  let f = formatierer.get(key);
  if (!f) {
    f = new Intl.NumberFormat("de-DE", optionen);
    formatierer.set(key, f);
  }
  return f.format(v);
}
