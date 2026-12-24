import type { MetadataRoute } from "next";
import { SITE } from "./sitemap";

/**
 * Who may crawl what (app/robots.ts).
 *
 * **Search yes, training no** (Tim's decision 03.12.2026). Search engines and
 * the agents that look things up for a person — OAI-SearchBot, ChatGPT-User,
 * PerplexityBot, Claude-User/-SearchBot — fall under `*` and may read the
 * public council pages. The crawlers that collect training data are shut
 * out; the list is the one the city's own council information system uses
 * (ratsinfo.oldenburg.de/robots.txt).
 *
 * **Which council pages.** Exactly the ones anyone can read without an
 * account and that have content of their own: decisions, sessions, agenda
 * items, topics, people in a public function and the archive that links them (`lib/public-routes.ts`
 * lists what is open). The search without an account (`/suche`) is not under
 * `/council` and open anyway: agents fill in its address, and every result
 * page says `noindex` itself, so no search engine lists a page per query. Everything else
 * under `/council` stays closed:
 * - `/council/sitzung/mitlesen` — a live view of a session, the same content
 *   as the session page.
 * - the search, lists, map, plans, ideas, the new council — they need an
 *   account; a crawler would only see the way to the login.
 *
 * **Rule order matters.** Google and Bing take the longest matching rule
 * (`Allow: /council/decision` beats `Disallow: /council`); simpler parsers
 * take the first. Next writes `Allow` before `Disallow`, so both agree — as
 * long as there is no `Allow: /`, which would win everything for the simple
 * ones. `/` is allowed anyway when nothing forbids it.
 */

/** Crawlers that collect training data. `Google-Extended` and
 *  `Applebot-Extended` are not crawlers but switches: they keep Googlebot's
 *  and Applebot's pages out of training without touching search. The second
 *  line came on 03.12.2026 (Tim: "alle Training-Crawler sperren"); whether
 *  they listen shows in the crawler counter (`kern/traffic.py`). */
export const TRAINING_CRAWLERS = [
  "GPTBot", "ClaudeBot", "CCBot", "Google-Extended", "Applebot-Extended", "meta-externalagent",
  "Bytespider", "Amazonbot", "anthropic-ai", "cohere-training-data-crawler", "Diffbot", "AI2Bot", "PanguBot",
];

/** Council pages crawlers may read (all four render server-side). */
export const OPEN_COUNCIL_PAGES = [
  "/council/decision", "/council/sitzung", "/council/punkt", "/council/thema",
  // The archive: committees, years, sessions — the way in by links.
  "/council/archiv",
  // People in a public function (Tim, 06.12.2026: "die größten Hebel"):
  // council mandates and offices of the administration. Advisory committee
  // members say `noindex` on their page and are not in the sitemap
  // (app/(app)/council/person/page.tsx).
  "/council/person",
  // The pictures of the topic pages, the one thing under /api: a link card
  // shows them, and X fetches a card's picture only if robots.txt lets it.
  "/api/council/themenakte/*/bild/",
];

export const CLOSED_PATHS = [
  "/api/",
  // The app behind the login (app/(app)/…) — a crawler sees the way to /login.
  // `/haushalt` is open since 12/2026: public since 04.12., and its pages
  // render on the server for guests (components/haushalt/server-seite.tsx).
  "/abos", "/account", "/admin", "/bookmarks", "/council", "/dashboard", "/fragen",
  "/karte", "/notizen", "/quiz", "/topics", "/viertel", "/werkzeuge",
  // Under /council, closed although longer than an open path above.
  "/council/sitzung/mitlesen",
  // Accounts and personal links.
  "/login", "/register", "/forgot-password", "/reset-password", "/verify-email",
  "/notiz-einladung", "/abmelden", "/folgen", "/oauth",
  // The betting game: its scoreboards carry the names players gave themselves.
  "/tipp",
  // The internal twins of the open council pages (lib/full-page.ts) — the
  // same pages under a second address; crawlers get them under the first.
  "/full-page",
  // Variants of open pages that only add a parameter: the way back to the
  // search a decision was opened from (one per hit and search!), the agenda
  // item a session page jumps to. Written out per page on purpose — a short
  // `/*?*suche=` loses against the longer `Allow: /council/decision`.
  "/council/decision?*suche=", "/council/sitzung?*top=",
];

export function robotsRules(devBuild: boolean): MetadataRoute.Robots {
  // dev.ratslotse.de (built with NEXT_PUBLIC_RATSLOTSE_ENV=dev) must never be
  // indexed: since 10/2026 dev is reachable without Basic-Auth, and a crawled
  // copy would compete with ratslotse.de. Caddy additionally sends
  // `X-Robots-Tag: noindex` there.
  if (devBuild) return { rules: { userAgent: "*", disallow: "/" } };
  return {
    rules: [
      { userAgent: TRAINING_CRAWLERS, disallow: "/" },
      { userAgent: "*", allow: OPEN_COUNCIL_PAGES, disallow: CLOSED_PATHS },
    ],
    sitemap: `${SITE}/sitemap.xml`,
    host: SITE,
  };
}
