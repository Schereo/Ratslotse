import { NextResponse, type NextRequest } from "next/server";

/**
 * 410 for the page of a person who no longer wants one (`kern/person_lock.py`).
 *
 * A page component can end in 404 (`notFound()`), but not in 410 — and only
 * 410 tells a search engine that the page is gone for good. So the proxy asks
 * the backend before it lets a person page through, and shows `app/gone`
 * under the same address. The page says neither whom it was about nor why.
 *
 * Without an answer from the backend the page goes through as usual: it gets
 * its data from the same backend, which refuses with 410 there as well.
 */
const PERSON_PATHS = new Set(["/council/person", "/full-page/person"]);

/** Longest time the question may hold up the page. */
export const GONE_TIMEOUT_MS = 1500;

export type GoneCheck = (slug: string) => Promise<boolean>;

export function backendGoneCheck(backend: string): GoneCheck {
  return async (slug) => {
    try {
      const res = await fetch(`${backend}/api/council/person/${encodeURIComponent(slug)}/gone`, {
        cache: "no-store",
        signal: AbortSignal.timeout(GONE_TIMEOUT_MS),
      });
      return res.ok && (await res.json()).gone === true;
    } catch {
      return false;
    }
  };
}

/** `null` → not a page that is gone. */
export async function goneAnswer(req: NextRequest, gone: GoneCheck): Promise<NextResponse | null> {
  if (!PERSON_PATHS.has(req.nextUrl.pathname)) return null;
  const slug = req.nextUrl.searchParams.get("slug")?.trim();
  if (!slug || !(await gone(slug))) return null;
  // From `req.url`, see lib/full-page.ts.
  const url = new URL(req.url);
  url.pathname = "/gone";
  url.search = "";
  return NextResponse.rewrite(url, {
    status: 410,
    headers: { "Cache-Control": "no-store", "X-Robots-Tag": "noindex" },
  });
}
