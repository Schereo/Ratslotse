import { themaKeys, vergleichsSlugs } from "@/lib/kommunalwahl";
import { BackendUnavailable, fetchPublic } from "@/lib/server-fetch";
import {
  SITEMAP_FILES, SITEMAP_MAX_AGE, fixedPages, topicEntries, urlsetXml, xmlResponse, yearEntries, yearOfFile,
  type SitemapTopics, type SitemapYearPages,
} from "@/lib/sitemap";

type Props = { params: Promise<{ file: string }> };

/** One file behind `/sitemap.xml`: the fixed pages, the topics, or one
 *  council year (`council-2025.xml`). */
export async function GET(_req: Request, { params }: Props): Promise<Response> {
  const { file } = await params;
  if (file === SITEMAP_FILES.pages) {
    const devBuild = process.env.NEXT_PUBLIC_RATSLOTSE_ENV === "dev";
    return xmlResponse(urlsetXml(fixedPages(devBuild, themaKeys(), vergleichsSlugs())));
  }
  const year = yearOfFile(file);
  if (file !== SITEMAP_FILES.topics && year === null) return new Response("Not found", { status: 404 });
  try {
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
