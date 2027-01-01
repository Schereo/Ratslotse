/**
 * The addresses one area page (`/haushalt/bereich?name=…`) asks for besides
 * the main data — the area's notes from the preliminary report, the measures
 * of the budget report and its products. Here and not in the components, so
 * the server can load them in advance (components/haushalt/server-seite.tsx)
 * with exactly the addresses the components ask for.
 *
 * React-free on purpose: server components import it.
 */
import { BEREICHE, type Bereich } from "./haushalt-bereiche";
import { bereichSlug } from "./haushalt";
import { ENTWURF_URL } from "./haushalt-entwurf";

export const notesUrl = (subBudget: number) => `/council/budget/notes?sub_budget=${subBudget}`;
export const grantsUrl = (subBudget: number) => `/council/budget/grants?sub_budget=${subBudget}`;
export const measuresUrl = (subBudget: number) => `/council/budget/measures?sub_budget=${subBudget}`;
/** The products of the newest ADOPTED budget — the same year the pages show.
 *  The endpoint picks it (`adopted`), so nobody has to wait for the list of
 *  years. Without the switch the draft of the coming year answered: its tasks
 *  stood on a page about 2026, next to "for 2026 there are none yet". */
export const ADOPTED_PRODUCTS_URL = "/council/budget/products?adopted=true";
export const productsUrl = (subBudget: number) => `${ADOPTED_PRODUCTS_URL}&sub_budget=${subBudget}`;

/** The sub-budget of the address, from the fixed table alone — to load ahead
 *  before the main data is there. If the name only matches via the rows of the
 *  main data (`bereichAusParam`), there is nothing to load ahead; then the
 *  sections ask themselves as before. A miss costs one superfluous request;
 *  what is shown always belongs to the real area. */
export function subBudgetFromSlug(slug: string): number | null {
  return bereichAusSlug(slug)?.sub_budget ?? null;
}

/** The area of the fixed table that an address means (name or any alias). */
export function bereichAusSlug(slug: string): Bereich | null {
  const wanted = bereichSlug(slug);
  if (!wanted) return null;
  return BEREICHE.find((b) => bereichSlug(b.name) === wanted
    || b.aliase.some((a) => bereichSlug(a) === wanted)) ?? null;
}

/** The one address of an area page — sitemap and canonical alike, so that
 *  an alias or a typed title (`?name=Schulen`) points at the same page. */
export function bereichHref(b: Bereich): string {
  return `/haushalt/bereich?name=${encodeURIComponent(bereichSlug(b.name))}`;
}

/** The address of every area page — for the sitemap. */
export function bereichSeiten(): string[] {
  return BEREICHE.map(bereichHref);
}

/** The area-specific addresses of `/haushalt/bereich?name=<slug>`. */
export function bereichUrls(slug: string): string[] {
  const sb = subBudgetFromSlug(slug);
  return sb == null ? [] : [notesUrl(sb), measuresUrl(sb), productsUrl(sb), ENTWURF_URL];
}
