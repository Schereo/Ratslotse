// The data of a page, asked for while its JS is still loading.
//
// The same idea as lib/early-auth.ts, one step further. A page used to ask for
// its data only once the JS had run and `/auth/me` had answered: measured on
// the analysis pages (23.12.2026, 45 ms network, half CPU speed) the account
// was known after 195 ms, and the page asked at 500 to 600 ms. Now a script in
// the <head> asks at once, and the first `api.get` of the same address takes
// that answer.
//
// Only for a visit that starts on the page. Whoever comes by a click has the JS
// already, and the page asks right away.
//
// **An answer belongs to whoever was there when the page loaded.**
// `lib/auth.tsx` therefore drops what has not been fetched yet with every
// sign-in and sign-out. A 401 of an expired session goes with it: otherwise it
// would throw out whoever has just signed in again.

import { apiUrl } from "./api-url";
import { GUEST_COOKIE } from "./early-auth";
import {
  APP_CONFIG_URL, ELECTIONS_URL, FACTIONS_URL, IDEA_BOARD_URL, IDEA_FIELDS_URL, PLANS_URL, ROSTER_URL, TOPICS_URL,
  TRENDS_URL, movementsUrl,
} from "./analysis-urls";

const KEY = "__ratslotseEarlyData";

/** After this the page asks again. Long enough for a slow phone network. */
export const EARLY_DATA_MS = 60_000;

/** Path, for the analysis with its tab → what the page asks for first. With
 *  filters in the address a page is not in here and asks by itself. */
const PAGES: Record<string, readonly string[]> = {
  "/council?trends": [TRENDS_URL],
  "/council?parties": [FACTIONS_URL],
  "/council?personen": [ROSTER_URL, TOPICS_URL],
  "/council?ziele": [APP_CONFIG_URL, PLANS_URL],
  "/council/ideen": [APP_CONFIG_URL, IDEA_FIELDS_URL, IDEA_BOARD_URL, movementsUrl()],
  "/wahlen": [APP_CONFIG_URL, ELECTIONS_URL],
};
/** Pages a guest can read, too. For all others there is only a 401 to get. */
const FOR_GUESTS = ["/wahlen"];

/** The script for the <head>. The empty `catch` as in lib/early-auth.ts. */
export const EARLY_DATA_SCRIPT =
  `try{(function(){var s=new URLSearchParams(location.search),k=location.pathname.replace(/\\/+$/,"");` +
  `if(k==="/council"){if(s.get("tab")!=="analysis")return;k+="?"+(s.get("sub")||"trends")}else if(location.search)return;` +
  `var u=${JSON.stringify(PAGES)}[k];if(!u)return;` +
  `if(/(?:^|;\\s*)${GUEST_COOKIE}=1(?:;|$)/.test(document.cookie)&&${JSON.stringify(FOR_GUESTS)}.indexOf(k)<0)return;` +
  `var d=window.${KEY}={};u.forEach(function(a){var p=fetch(${JSON.stringify(apiUrl(""))}+a,{credentials:"include"});` +
  `p.catch(function(){});d[a]=p})})()}catch(e){}`;

type Early = { [KEY]?: Record<string, Promise<Response>> };

/** The answer that is already on its way to `path`, once. */
export function takeEarlyData(path: string): Promise<Response> | null {
  if (typeof window === "undefined") return null;
  const early = (window as unknown as Early)[KEY];
  const answer = early?.[path];
  if (!early || !answer) return null;
  delete early[path];
  return performance.now() < EARLY_DATA_MS ? answer : null;
}

/** Someone else is here now, or nobody. */
export function dropEarlyData(): void {
  if (typeof window !== "undefined") delete (window as unknown as Early)[KEY];
}
