import { NextResponse, type NextRequest } from "next/server";
import { SESSION_COOKIE } from "./landing-redirect";
import { SELF_FRAMED_PATHS } from "./self-framed";

/**
 * A complete document for whoever loads a public council page without an
 * account — crawlers above all (proxy.ts).
 *
 * **Why a second route.** The pages render their content on the server
 * (components/page-frame.tsx), but a `loading.tsx` above a page is a Suspense
 * boundary, and React streams a boundary larger than 12.8 KB as a placeholder
 * plus `<div hidden>` that a script moves into place — even when the content
 * is ready ("progressive chunk size" in react-dom/server). A browser does not
 * notice. A crawler that reads HTML without running JavaScript sees the
 * skeleton, and extractors like Readability drop `hidden` content.
 * `loading.tsx` stays all the same: it is the instant feedback when someone
 * clicks through the app (Design 29a, P3).
 *
 * So a full page load WITHOUT a session cookie is served by the same page
 * module under `/full-page/…` — no loading boundary above it, the document
 * comes in one piece. Same content, same view, for every guest alike (not
 * only for crawlers: the decision is made on the cookie, not the user agent).
 * Signed-in readers and every navigation inside the app (`Sec-Fetch-Dest:
 * empty`) keep the route with its skeleton.
 */
export const FULL_PAGE_PREFIX = "/full-page";

/** Public page → its complete twin: `/council/decision` →
 *  `/full-page/decision` (app/(app)/full-page/decision/page.tsx). Every page
 *  that frames itself has one; lib/full-page.test.ts holds proxy.ts to it. */
const TWINS: Record<string, string> = Object.fromEntries(
  SELF_FRAMED_PATHS.map((p) => [p, `${FULL_PAGE_PREFIX}/${p.split("/").pop()}`]),
);

export const FULL_PAGE_PATHS = Object.keys(TWINS);

/** A full page load? Browsers say `Sec-Fetch-Dest: document`, their own
 *  fetches (Next's navigations, prefetches) `empty`. Crawlers send no
 *  Sec-Fetch header at all — that counts as a page load. */
function isPageLoad(req: NextRequest): boolean {
  const dest = req.headers.get("sec-fetch-dest");
  return !dest || dest === "document";
}

export function fullPageRewrite(req: NextRequest): NextResponse | null {
  const twin = TWINS[req.nextUrl.pathname];
  if (!twin || req.method !== "GET" || req.cookies.has(SESSION_COOKIE) || !isPageLoad(req)) return null;
  // From `req.url`, not `req.nextUrl.clone()`. Next writes `localhost` for
  // `127.0.0.1` in `nextUrl`, but compares the rewrite with its own address
  // (`next start --hostname 127.0.0.1`, deploy/blaugruen). Different origin →
  // Next takes the rewrite for an external one and fetches
  // `https://localhost:3002/…` itself, over TLS because the edge sends
  // `X-Forwarded-Proto: https`. That gave every guest a 500 on every council
  // page from 08.12. to 10.12.2026, Googlebot included. `req.url` keeps the
  // raw address only with `skipProxyUrlNormalize` (next.config.mjs).
  const url = new URL(req.url);
  url.pathname = twin;
  return NextResponse.rewrite(url);
}
