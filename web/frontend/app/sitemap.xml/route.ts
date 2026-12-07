import { connection } from "next/server";
import { BackendUnavailable, fetchPublic } from "@/lib/server-fetch";
import {
  SITE, SITEMAP_FILES, SITEMAP_MAX_AGE, sitemapIndexXml, xmlResponse, type SitemapIndex,
} from "@/lib/sitemap";

/** The sitemap index: the fixed pages, the topics and one file per council
 *  year (lib/sitemap.ts explains why). An empty council database yields just
 *  the fixed pages and the (empty) topics file — still a valid index. */
export async function GET(): Promise<Response> {
  // At request time, never at build time: the build has no backend to ask
  // (CI) or an old one (deploy), and would bake that answer in for an hour.
  // The backend's answer itself is still cached (`revalidate`).
  await connection();
  let index: SitemapIndex | null;
  try {
    index = await fetchPublic<SitemapIndex>("/council/sitemap", { revalidate: SITEMAP_MAX_AGE });
  } catch (e) {
    // Backend away (deploy, restart): say so instead of an index without the
    // council years — a crawler retries a 503, a shorter index it believes.
    if (e instanceof BackendUnavailable) return xmlResponse(sitemapIndexXml([]), 503);
    throw e;
  }
  const years = index?.years ?? [];
  const newest = years.reduce<string | null>((m, y) => (!m || y.lastmod > m ? y.lastmod : m), null);
  return xmlResponse(sitemapIndexXml([
    { loc: `${SITE}/sitemaps/${SITEMAP_FILES.pages}` },
    { loc: `${SITE}/sitemaps/${SITEMAP_FILES.topics}`, lastmod: newest },
    { loc: `${SITE}/sitemaps/${SITEMAP_FILES.people}`, lastmod: newest },
    ...years.map((y) => ({ loc: `${SITE}/sitemaps/${SITEMAP_FILES.year(y.year)}`, lastmod: y.lastmod })),
  ]));
}
