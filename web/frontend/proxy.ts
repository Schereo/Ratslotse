import { NextResponse, type NextRequest } from "next/server";
import { fullPageRewrite } from "@/lib/full-page";
import { backendSessionCheck, redirectSignedIn } from "@/lib/landing-redirect";
import { countBotRequest } from "@/lib/bot-counter";

// Dieselbe Variable wie für die /api-Weiterleitung in next.config.mjs. Zur
// Laufzeit gelesen, nicht beim Bauen eingesetzt (kein NEXT_PUBLIC_).
const BACKEND = process.env.BACKEND_URL || "http://localhost:8000";
const sessionValid = backendSessionCheck(BACKEND);

/** Angemeldete auf „/" gleich aufs Dashboard — Begründung und Grenzen in
 *  `lib/landing-redirect.ts`. Gäste auf einer öffentlichen Ratsseite bekommen
 *  das Dokument in einem Stück — `lib/full-page.ts`. */
export function proxy(req: NextRequest) {
  // Crawlers run no JavaScript — this is the only place that sees them
  // (lib/bot-counter.ts). Robots, sitemaps and llms.txt only pass through here
  // for this count.
  countBotRequest(req.headers.get("user-agent"), req.nextUrl.pathname, BACKEND);
  if (req.nextUrl.pathname === "/") return redirectSignedIn(req, sessionValid);
  return fullPageRewrite(req) ?? NextResponse.next();
}

// Nur diese Pfade. Alles andere läuft am Proxy vorbei. (Bis Next 15 hieß die
// Datei `middleware.ts`; seit Next 16 läuft sie immer in der Node-Laufzeit.)
// Die Liste muss ein Literal sein — Next liest sie beim Bauen; die vier
// Ratsseiten sind `FULL_PAGE_PATHS` aus lib/full-page.ts, der Rest ist das,
// was Crawler außerdem lesen (für den Zähler in lib/bot-counter.ts).
export const config = {
  matcher: [
    "/", "/council/decision", "/council/sitzung", "/council/punkt", "/council/thema",
    "/council/archiv", "/suche", "/council/person",
    // Only for the crawler count — the budget pages frame themselves without
    // a twin (components/haushalt/server-seite.tsx).
    "/haushalt", "/haushalt/:path*",
    "/robots.txt", "/sitemap.xml", "/sitemaps/:path*", "/llms.txt",
  ],
};
