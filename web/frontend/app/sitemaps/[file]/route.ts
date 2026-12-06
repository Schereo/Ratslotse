import { themaKeys, vergleichsSlugs } from "@/lib/kommunalwahl";
import { BackendUnavailable, fetchPublic } from "@/lib/server-fetch";
import {
  SITEMAP_FILES, SITEMAP_MAX_AGE, archiveEntries, fixedPages, peopleEntries, topicEntries, urlsetXml, xmlResponse,
  yearEntries, yearOfFile, type ArchiveIndex, type SitemapPeople, type SitemapTopics, type SitemapYearPages,
} from "@/lib/sitemap";

type Props = { params: Promise<{ file: string }> };

/** One file behind `/sitemap.xml`: the fixed pages, the topics, or one
 *  council year (`council-2025.xml`). */
export async function GET(_req: Request, { params }: Props): Promise<Response> {
  const { file } = await params;
  if (file === SITEMAP_FILES.pages) {
    const devBuild = process.env.NEXT_PUBLIC_RATSLOTSE_ENV === "dev";
    const fixed = fixedPages(devBuild, themaKeys(), vergleichsSlugs());
    // The archive comes from the backend; without it the fixed pages still
    // stand (a short list beats a 503 for the start page).
    let archive: ArchiveIndex | null = null;
    try {
      archive = await fetchPublic<ArchiveIndex>("/council/archive", { revalidate: SITEMAP_MAX_AGE });
    } catch (e) {
      if (!(e instanceof BackendUnavailable)) throw e;
    }
    return xmlResponse(urlsetXml([...fixed, ...(archive ? archiveEntries(archive) : [])]));
  }
  const year = yearOfFile(file);
  if (file !== SITEMAP_FILES.topics && file !== SITEMAP_FILES.people && year === null) {
    return new Response("Not found", { status: 404 });
  }
  try {
    if (file === SITEMAP_FILES.people) {
      const people = await fetchPublic<SitemapPeople>("/council/sitemap/people", { revalidate: SITEMAP_MAX_AGE });
      return xmlResponse(urlsetXml(people ? peopleEntries(people) : []));
    }
    if (year === null) {
      const topics = await fetchPublic<SitemapTopics>("/council/sitemap/topics", { revalidate: SITEMAP_MAX_AGE });
      return xmlResponse(urlsetXml(topics ? topicEntries(topics) : []));
    }
    const pages = await fetchPublic<SitemapYearPages>(`/council/sitemap/${year}`, { revalidate: SITEMAP_MAX_AGE });
    if (!pages) return new Response("Not found", { status: 404 });
    return xmlResponse(urlsetXml(yearEntries(pages)));
  } catch (e) {
    if (e instanceof BackendUnavailable) return xmlResponse(urlsetXml([]), 503);
    throw e;
  }
}
