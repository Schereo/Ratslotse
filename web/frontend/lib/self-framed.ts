import { HAUSHALT_SEITEN } from "./haushalt-ssr";

/** Public pages that render their content on the server and draw their own
 *  frame while the sign-in is checked (components/page-frame.tsx). Each of
 *  them wraps its view in `PageFrame`, its loading.tsx in `PageFrameLoading`,
 *  and has a complete twin under `/full-page/…` (lib/full-page.ts).
 *
 *  Its own module without React: proxy.ts reads the list too, and the proxy
 *  bundle refuses modules that import hooks (lib/public-routes.ts does). */
export const SELF_FRAMED_PATHS = [
  "/council/decision",
  "/council/sitzung",
  "/council/punkt",
  "/council/thema",
  // People in a public function (12/2026): council mandates and offices.
  "/council/person",
  // The ways into the four above (12/2026): the archive of committees and
  // years, and the search without an account.
  "/council/archiv",
  "/suche",
] as const;

/** The budget pages frame themselves too (components/haushalt/server-seite.tsx),
 *  and so does the word search for guests, but they need no twin: no
 *  loading.tsx sits above them. */
const SELF_FRAMED_WITHOUT_TWIN: readonly string[] = [...HAUSHALT_SEITEN, "/analyse"];

/** Does this page frame itself? With and without a trailing slash. */
export function framesItself(path: string | null | undefined): boolean {
  if (!path) return false;
  const p = path.length > 1 && path.endsWith("/") ? path.slice(0, -1) : path;
  return (SELF_FRAMED_PATHS as readonly string[]).includes(p) || SELF_FRAMED_WITHOUT_TWIN.includes(p);
}
