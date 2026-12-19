import { api } from "./api";

/** Fired after a badge event went through, so the collection refetches. */
export const BADGES_DIRTY_EVENT = "ratslotse:badges-dirty";

type Ereignis = { type: "frage" | "sitzung" | "tour" | "analyse" | "map_place"; key?: string };

/** Who is there: `null` until `/auth/me` has answered (lib/auth.tsx). */
let konto: boolean | null = null;
let wartend: Ereignis[] = [];

function senden(e: Ereignis) {
  api
    .post("/badges/event", e)
    .then(() => window.dispatchEvent(new Event(BADGES_DIRTY_EVENT)))
    .catch(() => {});
}

/** Badges belong to an account. A guest's event went out anyway until
 *  12/2026: the server answered 401, the console logged it, and the central
 *  401 handling in lib/api.ts told the guest their session had expired.
 *  Events from before the answer to `/auth/me` wait for it; a page that
 *  reports on mount (a topic page opened directly) would otherwise lose the
 *  event of a signed-in reader. */
export function setBadgeKonto(angemeldet: boolean) {
  konto = angemeldet;
  const jetzt = wartend;
  wartend = [];
  if (angemeldet) jetzt.forEach(senden);
}

/** Ereignis melden (fire-and-forget) — Fehler stören den eigentlichen Flow nie. */
export function reportBadgeEvent(type: Ereignis["type"], key?: string) {
  const e = { type, key };
  if (konto === null) wartend.push(e);
  else if (konto) senden(e);
}
