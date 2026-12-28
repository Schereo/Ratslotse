import type { ArchiveSessions } from "./page-data";

type Session = ArchiveSessions["sessions"][number];

/** The session someone asks for who asks for "the council session": the next
 *  one with an agenda, else the latest. `sessions` as the archive has them,
 *  newest first; `today` as YYYY-MM-DD in Oldenburg. */
export function currentSession(sessions: Session[], today: string): Session | null {
  const known = sessions.filter((s) => s.items > 0);
  return known.findLast((s) => s.session_date >= today) ?? known[0] ?? null;
}
