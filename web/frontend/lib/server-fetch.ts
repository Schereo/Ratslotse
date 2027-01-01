/**
 * Reading public API answers on the SERVER — in route handlers (sitemap) and
 * server components (the pages that render their content for crawlers).
 *
 * Not `lib/api.ts`: that one runs in the browser, sends the session cookie
 * and handles 401 for the whole app. Here nothing personal travels — every
 * request goes out without a cookie, so whatever is cached is the same for
 * everyone. Only use it for endpoints that are public anyway.
 *
 * `BACKEND_URL` is the same variable next.config.mjs uses for the /api
 * rewrite; on the servers frontend and backend run on the same host.
 */
import "server-only";

export const BACKEND = process.env.BACKEND_URL || "http://localhost:8000";

/** The backend did not answer (network, timeout, 5xx). Not "not found". */
export class BackendUnavailable extends Error {}

type Options = {
  /** Seconds the answer may be reused from Next's data cache. */
  revalidate: number;
  /** How long the request may hold up the response. */
  timeoutMs?: number;
};

/** GET a public endpoint. `null` for what does not exist: 404, and 422 for a
 *  value from the address no record can have (a year 1900, a session number
 *  with twenty digits) — that is no outage. Throws {@link BackendUnavailable}
 *  for everything else that is not a 200. The answer type comes from the
 *  contract at the call site: `fetchPublic<ApiAntwort<"/council/sitemap">>(…)`. */
export async function fetchPublic<T>(
  path: string,
  { revalidate, timeoutMs = 3000 }: Options,
): Promise<T | null> {
  let res: Response;
  try {
    res = await fetch(`${BACKEND}/api${path}`, {
      next: { revalidate },
      signal: AbortSignal.timeout(timeoutMs),
    });
  } catch (e) {
    throw new BackendUnavailable(`${path}: ${e instanceof Error ? e.message : String(e)}`);
  }
  if (res.status === 404 || res.status === 410 || res.status === 422) return null;
  if (!res.ok) throw new BackendUnavailable(`${path}: HTTP ${res.status}`);
  return (await res.json()) as T;
}
