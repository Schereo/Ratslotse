/**
 * The sitemaps: `/sitemap.xml` is an index, the files behind it live under
 * `/sitemaps/` (app/sitemap.xml/route.ts, app/sitemaps/[file]/route.ts).
 *
 * Why an index with one file per year instead of Next's `sitemap.ts`: the
 * council pages run to ~27,000 addresses (agenda items included), and Next's
 * `generateSitemaps` produces the parts but no index pointing at them. Per
 * year, a crawler can also skip the years it has already seen — `lastmod` of
 * 2019 rarely moves.
 *
 * What goes in is decided by the backend (council/store_sitemap.py): only
 * pages anyone can read without an account; of the person pages only those
 * of council mandates (`/council/sitemap/people`).
 */
import {
  archivHref, decisionHref, personHref, punktHref, ratsmitgliederHref, sitzungHref, sucheHref, themaHref,
} from "./routes";
import { bereichSeiten } from "./haushalt-bereich-urls";
import { STEUERARTEN, steuerHref } from "./haushalt-taxes";
import { HAUSHALT_SEITEN } from "./haushalt-ssr";
import type { ApiAntwort } from "./vertrag";

export const SITE = "https://ratslotse.de";

export type SitemapIndex = ApiAntwort<"/council/sitemap">;
export type SitemapYearPages = ApiAntwort<"/council/sitemap/{year}">;
export type SitemapTopics = ApiAntwort<"/council/sitemap/topics">;
export type ArchiveIndex = ApiAntwort<"/council/archive">;
export type SitemapPeople = ApiAntwort<"/council/sitemap/people">;

export type SitemapEntry = { loc: string; lastmod?: string | null };

/** How long the sitemaps may be reused — by Next's data cache and by
 *  whoever fetches them. An hour is plenty: the crons write a few times a day. */
export const SITEMAP_MAX_AGE = 3600;

const XML_ESCAPES: Record<string, string> = {
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&apos;",
};

/** XML-escape a value. The item addresses carry `&` (`?ksinr=…&top=…`) —
 *  unescaped, the whole file is invalid and a crawler drops all of it. */
export function xmlEscape(s: string): string {
  return s.replace(/[&<>"']/g, (c) => XML_ESCAPES[c]);
}

function entryXml(tag: "url" | "sitemap", e: SitemapEntry): string {
  const lastmod = e.lastmod ? `<lastmod>${xmlEscape(e.lastmod)}</lastmod>` : "";
  return `<${tag}><loc>${xmlEscape(e.loc)}</loc>${lastmod}</${tag}>`;
}

export function urlsetXml(entries: SitemapEntry[]): string {
  return '<?xml version="1.0" encoding="UTF-8"?>\n'
    + '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
    + entries.map((e) => entryXml("url", e)).join("\n")
    + (entries.length ? "\n" : "") + "</urlset>\n";
}

export function sitemapIndexXml(entries: SitemapEntry[]): string {
  return '<?xml version="1.0" encoding="UTF-8"?>\n'
    + '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
    + entries.map((e) => entryXml("sitemap", e)).join("\n")
    + (entries.length ? "\n" : "") + "</sitemapindex>\n";
}

/** The fixed pages. The election comparison (`/kommunalwahl`) sits behind the
 *  environment gate — 404 on prod, so only listed in the dev build. */
export function fixedPages(devBuild: boolean, themen: string[], listen: string[]): SitemapEntry[] {
  // The budget pages, and per area its own page instead of the bare
  // /haushalt/bereich (which shows nearly nothing without `?name=`). Per tax
  // too: /haushalt/steuer is the trade tax, the others hang on `?art=`.
  const steuern = STEUERARTEN.map(steuerHref).filter((p) => p !== "/haushalt/steuer");
  const haushalt = [...HAUSHALT_SEITEN.filter((p) => p !== "/haushalt/bereich"), ...bereichSeiten(), ...steuern];
  const pages = ["/", sucheHref(), "/analyse", ...haushalt, "/docs", "/hilfe", "/impressum", "/datenschutz"];
  if (devBuild) {
    pages.push("/kommunalwahl", "/kommunalwahl/naehe", "/kommunalwahl/check", "/kommunalwahl/methodik",
      ...themen.map((t) => `/kommunalwahl/thema/${t}`), ...listen.map((l) => `/kommunalwahl/liste/${l}`));
  }
  return pages.map((p) => ({ loc: `${SITE}${p}` }));
}

/** Every page of one council year: sessions, decisions, then agenda items. */
export function yearEntries(y: SitemapYearPages): SitemapEntry[] {
  return [
    ...y.sessions.map((s) => ({ loc: SITE + sitzungHref(s.ksinr), lastmod: s.lastmod })),
    ...y.decisions.map((d) => ({ loc: SITE + decisionHref(d.id), lastmod: d.lastmod })),
    ...y.items.map((i) => ({ loc: SITE + punktHref(i.ksinr, i.item_number), lastmod: i.lastmod })),
  ];
}

/** The council archive: its index, one page per committee and one per year
 *  — the pages that link every session (app/(app)/council/archiv). */
export function archiveEntries(a: ArchiveIndex): SitemapEntry[] {
  const newest = a.committees.reduce((m, c) => (c.last_date > m ? c.last_date : m), "");
  return [
    { loc: SITE + archivHref(), lastmod: newest || null },
    ...a.committees.map((c) => ({ loc: SITE + archivHref({ gremium: c.name }), lastmod: c.last_date })),
    // Members, but no public session: no date to give.
    ...a.closed.map((name) => ({ loc: SITE + archivHref({ gremium: name }) })),
    ...a.years.map((y) => ({ loc: SITE + archivHref({ jahr: y.year }) })),
  ];
}

/** The directory (`/council/person` without a slug), then one page per
 *  council mandate. */
export function peopleEntries(p: SitemapPeople): SitemapEntry[] {
  const newest = p.people.reduce((m, x) => (x.lastmod > m ? x.lastmod : m), "");
  return [
    { loc: SITE + ratsmitgliederHref, lastmod: newest || null },
    ...p.people.map((x) => ({ loc: SITE + personHref(x.slug), lastmod: x.lastmod })),
  ];
}

export function topicEntries(t: SitemapTopics): SitemapEntry[] {
  return t.topics.map((x) => ({ loc: SITE + themaHref(x.slug), lastmod: x.lastmod }));
}

/** The file names under `/sitemaps/`. */
export const SITEMAP_FILES = {
  pages: "pages.xml",
  topics: "topics.xml",
  people: "people.xml",
  year: (y: number) => `council-${y}.xml`,
} as const;

/** `council-2025.xml` → 2025; anything else → null. */
export function yearOfFile(file: string): number | null {
  const m = /^council-(\d{4})\.xml$/.exec(file);
  return m ? Number(m[1]) : null;
}

export function xmlResponse(body: string, status = 200): Response {
  return new Response(body, {
    status,
    headers: {
      "Content-Type": "application/xml; charset=utf-8",
      "Cache-Control": status === 200 ? `public, max-age=${SITEMAP_MAX_AGE}` : "no-store",
      ...(status === 503 ? { "Retry-After": "600" } : {}),
    },
  });
}
