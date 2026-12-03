import { NextResponse, type NextRequest } from "next/server";
import { fullPageRewrite } from "@/lib/full-page";
import { backendSessionCheck, redirectSignedIn } from "@/lib/landing-redirect";

// Dieselbe Variable wie für die /api-Weiterleitung in next.config.mjs. Zur
// Laufzeit gelesen, nicht beim Bauen eingesetzt (kein NEXT_PUBLIC_).
const sessionValid = backendSessionCheck(process.env.BACKEND_URL || "http://localhost:8000");

/** Angemeldete auf „/" gleich aufs Dashboard — Begründung und Grenzen in
 *  `lib/landing-redirect.ts`. Gäste auf einer öffentlichen Ratsseite bekommen
 *  das Dokument in einem Stück — `lib/full-page.ts`. */
export function proxy(req: NextRequest) {
  if (req.nextUrl.pathname === "/") return redirectSignedIn(req, sessionValid);
  return fullPageRewrite(req) ?? NextResponse.next();
}

// Nur diese Pfade. Alles andere läuft am Proxy vorbei. (Bis Next 15 hieß die
// Datei `middleware.ts`; seit Next 16 läuft sie immer in der Node-Laufzeit.)
// Die Liste muss ein Literal sein — Next liest sie beim Bauen; sie ist
// `FULL_PAGE_PATHS` aus lib/full-page.ts.
export const config = {
  matcher: ["/", "/council/decision", "/council/sitzung", "/council/punkt", "/council/thema"],
};
