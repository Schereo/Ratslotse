/** Wird an einem frisch angelegten Thema gerade noch gezählt?
 *
 *  Ein Viertel-Thema gleicht der Server seit 12/2026 erst NACH der Antwort ab
 *  (`_erstabgleich_danach` in `web/backend/app/routers/topics.py`): Der
 *  Cross-Encoder braucht dafür einige Sekunden, und auf die soll „Zu meinen
 *  Vierteln" nicht warten. Bis dahin trägt das Thema `matched: false`, die
 *  Karte sagt „wird noch gezählt". Die Liste fragt in dieser Zeit nach, damit
 *  die Zahl von selbst erscheint.
 *
 *  Nur bei JUNGEN Themen: `matched: false` heißt auch „ließ sich nicht
 *  rechnen, der Wochenlauf holt es nach" — dann wäre ein Takt bis Sonntag
 *  vergeblich. */
export const ZAEHLFENSTER_MS = 2 * 60 * 1000;

/** Der Server schreibt `created_at` als UTC ohne Zonenangabe
 *  („2026-12-05T10:15:00"). Ohne das angehängte „Z" läse der Browser die
 *  Ortszeit und verschöbe das Fenster um eine Stunde. */
function erstelltUm(createdAt: string): number {
  const iso = /[zZ]|[+-]\d\d:?\d\d$/.test(createdAt) ? createdAt : `${createdAt}Z`;
  return Date.parse(iso);
}

export function wirdNochGezaehlt(
  topics: readonly { matched?: boolean; created_at: string }[] | undefined,
  jetzt: number = Date.now(),
): boolean {
  return (topics ?? []).some((t) => {
    if (t.matched) return false;
    const um = erstelltUm(t.created_at);
    return Number.isFinite(um) && jetzt - um < ZAEHLFENSTER_MS;
  });
}
