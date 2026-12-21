/** Wie weit ein Sitzungstag entfernt ist — in Worten, nach Kalenderwochen.
 *
 *  Für „Steht an" auf den Themenkarten: Ein nacktes Datum („Do 08.01.")
 *  lässt rechnen, ob das diese oder nächste Woche ist (Tim, 21.12.2026). Das
 *  Wort steht deshalb vorn, das Datum darunter.
 *
 *  Gezählt wird in Kalenderwochen ab Montag, nicht in Tagen durch sieben: Am
 *  Freitag ist der Montag in drei Tagen „nächste Woche", der Donnerstag in
 *  sechs Tagen auch — „in etwa einer Woche" wäre für beide falsch.
 */

/** Mitternacht des Kalendertags, ohne Uhrzeit und ohne Zeitzonen-Versatz. */
function tag(d: Date): number {
  return Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()) / 86_400_000;
}

/** Montag derselben Kalenderwoche, als Tageszahl. */
function montag(t: number): number {
  // 1970-01-01 war ein Donnerstag: (t + 3) % 7 ist 0 am Montag.
  return t - (((t + 3) % 7) + 7) % 7;
}

/** „Heute", „Morgen", „Übermorgen", „Diese Woche", „Nächste Woche",
 *  „In 3 Wochen" — `null` für einen vergangenen Tag oder ein unlesbares Datum. */
export function terminWort(datum: string, now: Date = new Date()): string | null {
  const [j, m, d] = String(datum).slice(0, 10).split("-").map(Number);
  if (!j || !m || !d) return null;
  const ziel = Date.UTC(j, m - 1, d) / 86_400_000;
  const heute = tag(now);
  const tage = ziel - heute;
  if (tage < 0) return null;
  if (tage === 0) return "Heute";
  if (tage === 1) return "Morgen";
  if (tage === 2) return "Übermorgen";
  const wochen = (montag(ziel) - montag(heute)) / 7;
  if (wochen === 0) return "Diese Woche";
  if (wochen === 1) return "Nächste Woche";
  return `In ${wochen} Wochen`;
}

/** „Do 24.12.“ — das Datum neben dem Wort. */
export function kurzDatum(datum: string): string {
  const iso = datum.slice(0, 10);
  const [, m, d] = iso.split("-");
  const wt = new Date(`${iso}T12:00:00`).toLocaleDateString("de-DE", { weekday: "short" }).replace(/\.$/, "");
  return `${wt} ${d}.${m}.`;
}
