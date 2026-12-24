/**
 * The answers a budget page renders with, between the server and the browser
 * (components/haushalt/saat.tsx).
 *
 * The server needs them to render the page for guests and crawlers; the
 * browser needs the same answers to hydrate. Until 12/2026 they travelled as
 * props through the RSC payload — so every budget page carried its data
 * twice in the HTML: once as markup, once as escaped JSON (on the overview
 * 61 of 102 KB gzip). Lighthouse charges the whole document to the first
 * paint, and the six heaviest pages sat at FCP 1.4–1.5 s and a performance
 * score that tipped between 99 and 100 with every run.
 *
 * Now the payload carries only an id and the list of addresses:
 *
 * - the server render keeps the answers in this process for the moment
 *   between the RSC render (server-seite.tsx loads them) and the SSR render
 *   of the client tree in the same request (`saatAbholen`);
 * - the browser loads them in ONE request from `/haushalt-daten`
 *   (app/haushalt-daten/route.ts), announced in the head as a preload, and
 *   hydrates once it is there. The route reads Next's data cache with the same
 *   lifetime as the page, so both see the same answers.
 *
 * No React in here: the route handler imports it as well.
 */

/** Seconds a budget answer may come from Next's data cache — figures change
 *  with a document run, a few times a month. The page and `/haushalt-daten`
 *  must use the same value, otherwise they could see two different states. */
export const SAAT_FRISCH = 600;

/** More addresses than any page loads in its first wave (labor: 9). */
export const SAAT_MAX = 16;

export const SAAT_ROUTE = "/haushalt-daten";

/** The one address the browser loads the answers from. The preload in the
 *  head and the `fetch` must build it identically, or the browser loads twice. */
export function saatUrl(pfade: readonly string[]): string {
  return `${SAAT_ROUTE}?${pfade.map((p) => `p=${encodeURIComponent(p)}`).join("&")}`;
}

/** Only public budget endpoints — the route is no general proxy to the API.
 *
 *  Compared after the URL parser has had its say, not on the raw string:
 *  `fetch` resolves `..` and its encoded form `%2e%2e` on its own, so
 *  `/council/budget/%2e%2e/%2e%2e/auth/me` would have reached `/api/auth/me`.
 *  A path the parser changes in any way is refused. */
export function saatPfadErlaubt(p: string): boolean {
  if (p.length > 600 || !p.startsWith("/")) return false;
  let u: URL;
  try {
    u = new URL(p, "http://saat.invalid");
  } catch {
    return false;
  }
  const roh = p.split(/[?#]/)[0];
  return u.origin === "http://saat.invalid" && u.pathname === roh && !u.hash
    && /^\/council\/budget(?:\/|$)/.test(u.pathname);
}

type Saat = Record<string, unknown>;
type Lager = Map<string, { daten: Saat; bis: number }>;

/** On globalThis, not in a module variable: the RSC render and the SSR render
 *  load this module in two different layers of the same process. */
const LAGER = Symbol.for("ratslotse.haushalt-saat");

function lager(): Lager {
  const g = globalThis as unknown as Record<symbol, Lager | undefined>;
  return (g[LAGER] ??= new Map());
}

/** How long an entry waits for its SSR render. A client-side navigation
 *  renders only the RSC payload — its entry is never picked up and expires. */
const WARTEN_MS = 15_000;

/** More entries than renders in flight ever need. The oldest goes first; under
 *  a flood of navigations the store stays bounded instead of holding 15 s of
 *  answers. */
const LAGER_MAX = 256;

/** The addresses pages rendered lately: `/haushalt-daten` answers only these.
 *  Without the list the route took any budget address with any query — 16
 *  backend requests per call, each a new entry in Next's data cache, and none
 *  counted against the caller's request limit (the backend sees this server,
 *  not the browser). */
const ANGEKUENDIGT = Symbol.for("ratslotse.haushalt-saat.pfade");
const ANGEKUENDIGT_MAX = 4096;

function angekuendigt(): Map<string, number> {
  const g = globalThis as unknown as Record<symbol, Map<string, number> | undefined>;
  return (g[ANGEKUENDIGT] ??= new Map());
}

/** Keeps the answers for the SSR render of this request; returns the key. */
export function saatAblegen(daten: Saat): string {
  const l = lager();
  const jetzt = Date.now();
  for (const [k, v] of l) if (v.bis < jetzt) l.delete(k);
  while (l.size >= LAGER_MAX) l.delete(l.keys().next().value!);
  const id = crypto.randomUUID();
  l.set(id, { daten, bis: jetzt + WARTEN_MS });
  const a = angekuendigt();
  for (const pfad of Object.keys(daten)) {
    a.delete(pfad); // re-insert: the Map's order is the eviction order
    a.set(pfad, jetzt + SAAT_FRISCH * 1000);
  }
  while (a.size > ANGEKUENDIGT_MAX) a.delete(a.keys().next().value!);
  return id;
}

/** Whether a page of this process rendered with `pfad` within the last
 *  `SAAT_FRISCH` seconds. After a deploy the other colour knows none yet —
 *  the browser then loads those answers itself, as without a seed. */
export function saatAngekuendigt(pfad: string): boolean {
  return (angekuendigt().get(pfad) ?? 0) > Date.now();
}

/** The answers of this request on the server; `undefined` in the browser.
 *  The entry lives on for two seconds instead of going at once: should React
 *  render the component a second time, it must find the same answers. */
export function saatAbholen(id: string): Saat | undefined {
  const eintrag = lager().get(id);
  if (!eintrag) return undefined;
  eintrag.bis = Math.min(eintrag.bis, Date.now() + 2_000);
  return eintrag.daten;
}
