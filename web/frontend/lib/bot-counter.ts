/**
 * Count crawler requests in the proxy and hand them to the backend once a
 * minute (`POST /api/page-views/bots`).
 *
 * **Why here.** Crawlers run no JavaScript, so the browser-side counter
 * (`lib/aufrufe-melden.ts`) never sees them, and the reverse proxy keeps no
 * access log. The Next.js proxy is the one place that sees every request to
 * the public pages, robots.txt, the sitemaps and llms.txt — `proxy.ts` lists
 * them in its matcher.
 *
 * **What leaves this process.** Only user agents that look like a bot
 * (`BOT_HINT`), with the path and a count, summed per minute. The backend
 * maps them onto a category (`kern/traffic.py`) and drops the string; a user
 * agent without a category is not counted. A person's browser never matches
 * `BOT_HINT`, so it is not even held in memory here.
 *
 * **It never gets in the way.** Counting is a Map increment; sending happens
 * on a timer, outside any request, and a failed send loses one minute of
 * numbers — nothing else.
 */

/** A coarse gate, deliberately wider than the categories: the backend
 *  decides, this only keeps browsers out. */
const BOT_HINT = /bot\b|bot\/|crawl|spider|slurp|-user\b|externalhit|externalagent|externalfetcher|whatsapp|bluesky|mastodon|skypeuripreview/i;

const FLUSH_MS = 60_000;
/** Distinct user-agent/path pairs held at most between two sends. */
const MAX_KEYS = 500;

const pending = new Map<string, number>();
let timer: ReturnType<typeof setInterval> | null = null;

function flush(backend: string): void {
  if (pending.size === 0) return;
  const hits = [...pending.entries()].map(([key, n]) => {
    const [ua, path] = key.split("\t");
    return { ua, path, n };
  });
  pending.clear();
  // No cookie, no forwarded headers: the backend accepts this only from the
  // host it runs on (`_from_this_host` in routers/feedback.py).
  fetch(`${backend}/api/page-views/bots`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ hits }),
    cache: "no-store",
    signal: AbortSignal.timeout(5_000),
  }).catch(() => {
    /* one lost minute of crawler counts costs nothing */
  });
}

/** Note one request if its user agent looks like a bot. Never throws. */
export function countBotRequest(userAgent: string | null, path: string, backend: string): void {
  try {
    const ua = (userAgent ?? "").slice(0, 400);
    if (!ua || !BOT_HINT.test(ua)) return;
    const key = `${ua.replace(/\t/g, " ")}\t${path.slice(0, 200)}`;
    if (!pending.has(key) && pending.size >= MAX_KEYS) return;
    pending.set(key, (pending.get(key) ?? 0) + 1);
    if (!timer) {
      timer = setInterval(() => flush(backend), FLUSH_MS);
      // Do not keep the server process alive for the counter's sake.
      (timer as { unref?: () => void }).unref?.();
    }
  } catch {
    /* counting must never break a request */
  }
}
