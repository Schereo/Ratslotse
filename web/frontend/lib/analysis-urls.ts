// The addresses of the data behind the analysis pages. In one place because two
// sides use them: the page that shows the data, and the script in the <head>
// that asks for them before the page's code is there (lib/early-data.ts). Two
// spellings of one address would mean two requests, and nobody would notice.
//
// No React here: app/layout.tsx, a server component, reads it as well.

export const APP_CONFIG_URL = "/app-config";
export const TOPICS_URL = "/topics";

export const TRENDS_URL = "/council/trends/overview";
export const FACTIONS_URL = "/council/factions";
export const ROSTER_URL = "/council/roster";
export const PLANS_URL = "/council/plans";
export const GOALS_URL = "/council/goals";
export const ELECTIONS_URL = "/wahlen";

export const IDEA_FIELDS_URL = "/council/cities/ideas/fields";
/** „Gerade in Bewegung“: ideas from five councils and more that Oldenburg does
 *  not have, or only by half, the latest first. */
export const IDEA_BOARD_URL = "/council/cities/movements?min_cities=5&oldenburg=missing,partial&sort=zuletzt&per_page=3";

/** `?stand=` of the ideas page → what the backend calls it. */
export const STANDINGS: Record<string, string> = {
  offen: "missing,partial",
  vorhanden: "present",
  alle: "",
};

export const MOVEMENTS_PER_PAGE = 12;

/** The list of ideas several councils had. Without filters: how the page starts. */
export function movementsUrl(
  { stand = "offen", sort = "staedte", seite = 1, feld = "", q = "" }:
  { stand?: string; sort?: string; seite?: number; feld?: string; q?: string } = {},
): string {
  const p = new URLSearchParams({ oldenburg: STANDINGS[stand], sort, page: String(seite), per_page: String(MOVEMENTS_PER_PAGE) });
  if (feld) p.set("field", feld);
  if (q) p.set("q", q);
  return `/council/cities/movements?${p}`;
}
