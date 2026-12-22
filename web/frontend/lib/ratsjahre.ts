import type { ApiAntwort } from "./vertrag";

type CouncilYears = ApiAntwort<"/council/elected/{slug}">["council_years"][number];

/** „seit 2001" — or „2001–2006", „2011–2013", „seit 2025" for whoever was in
 *  the council with breaks. Which years these are says the backend
 *  (`CouncilStore._council_years`). */
export function ratsjahre(years: readonly CouncilYears[]): string[] {
  return years.map(({ first, last }) => (last === null ? `seit ${first}` : first === last ? `${first}` : `${first}–${last}`));
}
