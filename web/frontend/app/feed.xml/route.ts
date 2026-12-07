import { FEED_MAX_AGE, atomXml, type DecisionFeed } from "@/lib/feed";
import { BackendUnavailable, fetchPublic } from "@/lib/server-fetch";

/** The Atom feed of new decisions (lib/feed.ts); `?gremium=…` narrows it to
 *  one committee, an unknown one is a 404. */
export async function GET(req: Request): Promise<Response> {
  const gremium = new URL(req.url).searchParams.get("gremium")?.trim().slice(0, 200) || null;
  const path = gremium ? `/council/feed?committee=${encodeURIComponent(gremium)}` : "/council/feed";
  try {
    const feed = await fetchPublic<DecisionFeed>(path, { revalidate: FEED_MAX_AGE });
    if (!feed) return new Response("Kein solches Gremium.", { status: 404, headers: { "Cache-Control": "no-store" } });
    return new Response(atomXml(feed), {
      headers: {
        "Content-Type": "application/atom+xml; charset=utf-8",
        "Cache-Control": `public, max-age=${FEED_MAX_AGE}`,
      },
    });
  } catch (e) {
    if (!(e instanceof BackendUnavailable)) throw e;
    return new Response("Gerade nicht erreichbar.", {
      status: 503, headers: { "Cache-Control": "no-store", "Retry-After": "300" },
    });
  }
}
