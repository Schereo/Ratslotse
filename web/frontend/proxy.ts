import { NextResponse, type NextRequest } from "next/server";
import { fullPageRewrite } from "@/lib/full-page";
import { backendGoneCheck, goneAnswer } from "@/lib/gone-page";
import { backendSessionCheck, redirectSignedIn } from "@/lib/landing-redirect";
import { countBotRequest } from "@/lib/bot-counter";
import { wartungsAntwort } from "@/lib/wartung";
import { markGuest } from "@/lib/gast-merker";

// Dieselbe Variable wie für die /api-Weiterleitung in next.config.mjs. Zur
// Laufzeit gelesen, nicht beim Bauen eingesetzt (kein NEXT_PUBLIC_).
const BACKEND = process.env.BACKEND_URL || "http://localhost:8000";
const sessionValid = backendSessionCheck(BACKEND);
const personGone = backendGoneCheck(BACKEND);

/** Angemeldete auf „/" gleich aufs Dashboard — Begründung und Grenzen in
 *  `lib/landing-redirect.ts`. Gäste auf einer öffentlichen Ratsseite bekommen
 *  das Dokument in einem Stück — `lib/full-page.ts`. */
export async function proxy(req: NextRequest) {
  // Release-Wartung (lib/wartung.ts): vor allem anderen, für jede Seite.
  const wartung = wartungsAntwort(req);
  if (wartung) return wartung;
  // Crawlers run no JavaScript — this is the only place that sees them
  // (lib/bot-counter.ts). Robots, sitemaps and llms.txt only pass through here
  // for this count. Only on the paths listed for it below: since the
  // maintenance page every page passes through here, and the count should not
  // change because of that.
  if (zaehltCrawler(req.nextUrl.pathname)) {
    countBotRequest(req.headers.get("user-agent"), req.nextUrl.pathname, BACKEND);
  }
  // A person page that was taken down for good (lib/gone-page.ts).
  const gone = await goneAnswer(req, personGone);
  if (gone) return gone;
  if (req.nextUrl.pathname === "/") return redirectSignedIn(req, sessionValid).then((res) => markGuest(req, res));
  // With a word (`/insta`) the page answers itself, signed in or not.
  if (req.nextUrl.pathname === "/analyse" && !req.nextUrl.searchParams.get("wort")) {
    return redirectSignedIn(req, sessionValid, "/council?tab=analysis").then((res) => markGuest(req, res));
  }
  return markGuest(req, fullPageRewrite(req) ?? NextResponse.next());
}

/** Die Pfade, die bis 12/2026 allein durch den Proxy liefen: die Ratsseiten
 *  (`FULL_PAGE_PATHS` aus lib/full-page.ts) und was Crawler außerdem lesen.
 *  Nur hier wird gezählt. Muss zu den Einträgen hinter dem ersten im
 *  `matcher` passen, das hält `lib/wartung.test.ts`. */
export const CRAWLER_PFADE = [
  "/", "/council/decision", "/council/sitzung", "/council/punkt", "/council/thema",
  "/council/archiv", "/suche", "/council/person",
  "/haushalt", "/haushalt/:path*",
  "/robots.txt", "/sitemap.xml", "/sitemaps/:path*", "/llms.txt", "/feed.xml",
];

export function zaehltCrawler(pfad: string): boolean {
  return CRAWLER_PFADE.some((m) => m.endsWith("/:path*")
    ? pfad.startsWith(m.slice(0, -":path*".length))
    : pfad === m);
}

// Bis Next 15 hieß die Datei `middleware.ts`; seit Next 16 läuft sie immer in
// der Node-Laufzeit. Die Liste muss ein Literal sein — Next liest sie beim
// Bauen. Der erste Eintrag nimmt jede Seite mit (für die Wartungsseite), aber
// nicht /api (dort puffert Next sonst jeden Anfragekörper, s. lib/wartung.ts),
// nicht /_next und keine Datei mit Endung. Der Rest sind die CRAWLER_PFADE.
export const config = {
  matcher: [
    "/((?!api/|_next/|.*\\.[^/]+$).*)",
    "/", "/council/decision", "/council/sitzung", "/council/punkt", "/council/thema",
    "/council/archiv", "/suche", "/council/person",
    // Only for the crawler count — the budget pages frame themselves without
    // a twin (components/haushalt/server-seite.tsx).
    "/haushalt", "/haushalt/:path*",
    "/robots.txt", "/sitemap.xml", "/sitemaps/:path*", "/llms.txt", "/feed.xml",
  ],
};
