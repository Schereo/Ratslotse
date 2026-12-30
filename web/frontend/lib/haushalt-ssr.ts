/**
 * Which answers each page of the budget section fetches on its first load —
 * the server loads them in advance (components/haushalt/server-seite.tsx), so
 * the page reaches guests, search engines and agents complete instead of as
 * "Ratslotse wird geladen …".
 *
 * **Where the lists come from.** Measured 07.12.2026: every page opened once
 * as a guest, every GET to /api recorded (the first wave, before any answer
 * came back). The addresses must match what the components ask for character
 * by character — `useFetch` finds the seeded answer by its path.
 *
 * **If a list goes stale** (a component asks for something else), nothing
 * breaks: that component fetches in the browser as before and is missing
 * from the server render only. A component whose address depends on an
 * earlier answer (the latest year: `staff-plan?budget_year=…`) goes into
 * `HAUSHALT_FOLGEN`.
 *
 * Its own module without React: the server component and the robots rules
 * read it.
 */

import type { QuellenSchluessel } from "./haushalt-quellen";
import { ADOPTED_PRODUCTS_URL } from "./haushalt-bereich-urls";
import { aenderungslistenUrl } from "./haushalt-aenderungslisten";
import { startJahr } from "./haushalt-investitionen";
import { programmUrl } from "./haushalt-investitionsprogramm";
import { jahrgaenge, type StreitDaten } from "./haushalt-streit";

/** The documents behind the sources a page can cite — every source whose
 *  chip the page can render (`<Beleg q="…">`, reached through its imports),
 *  in alphabetical order. The whole list is 470 KB and sat in the HTML of
 *  every budget page for guests; a page cites two to fourteen of about
 *  thirty sources (12/2026, measured with Lighthouse: the HTML of the
 *  overview went from 1.6 MB down by a quarter).
 *
 *  `tests/test_quellen_dokumente.py` holds this list against the pages in
 *  both directions. If a page cites a source missing here, `Quellenkontext`
 *  fetches it in the browser and warns in development — nothing goes missing
 *  silently, only the server render lacks that one document. */
export const SEITEN_BELEGE: Record<string, readonly QuellenSchluessel[]> = {
  "/haushalt": ["budget_execution", "ergebnisrechnung_thh", "expense_series", "fees",
    "finance_budget", "income_budget", "jahresabschluss", "plan", "population", "reserves",
    "stellenplan", "teilhaushalt"],
  "/haushalt/bereich": ["budget_measures", "budget_notes", "ergebnisrechnung_thh", "grants",
    "jahresabschluss", "plan", "teilhaushalt"],
  "/haushalt/einnahmen": ["donations", "grants_received", "income_budget", "jahresabschluss",
    "lsn_finanzausgleich", "tax_capacity", "tax_rates", "taxes"],
  "/haushalt/investitionen": ["finance_budget", "gebaut",
    "investitionen", "investitionsprogramm", "jahresabschluss", "plan"],
  "/haushalt/konzern": ["beteiligungsbericht", "company_accounts", "enterprise_accounts", "fees",
    "gesamtabschluss", "wirtschaftsplan"],
  "/haushalt/labor": ["aenderungsliste", "budget_bylaw", "fees", "income_budget",
    "investitionsprogramm", "jahresabschluss", "lsn_realsteuern", "plan", "population",
    "reserves", "schulden", "tax_capacity", "tax_rates", "taxes", "teilhaushalt"],
  "/haushalt/mitreden": ["aenderungsliste", "budget_bylaw_published", "ratsbeschluss"],
  "/haushalt/personal": ["budget_preface", "income_budget", "jahresabschluss", "stellenplan"],
  "/haushalt/pflicht": ["plan", "teilhaushalt"],
  "/haushalt/plan-ist": ["budget_execution", "budget_preface", "cash_flow_statement",
    "jahresabschluss", "plan", "ratsbeschluss"],
  "/haushalt/produkte": ["plan", "tax_capacity", "taxes", "teilhaushalt"],
  "/haushalt/pruefung": ["bilanz", "indicators", "pruefbericht"],
  "/haushalt/schulden": ["bilanz", "budget_bylaw", "budget_bylaw_published", "debt_plan",
    "jahresabschluss", "liquidity", "loans", "schulden"],
  "/haushalt/steuer": ["budget_bylaw", "budget_preface", "ergebnisrechnung_thh",
    "jahresabschluss", "lsn_gewerbesteuer", "plan", "population", "tax_capacity", "tax_plan",
    "tax_rates", "taxes"],
  "/haushalt/vergleich": ["bundesvergleich", "lsn_finanzausgleich", "lsn_realsteuern",
    "regionalstatistik", "tax_capacity", "vergleich_2018"],
};

/** The document list cut to these sources (`?keys=`). */
export function dokumenteUrl(keys: readonly string[]): string {
  return `/council/budget/documents?keys=${keys.join(",")}`;
}

/** The document address of a page — the cut list where the page is known,
 *  otherwise the whole one. */
export function seitenDokumenteUrl(route: string): string {
  const keys = SEITEN_BELEGE[route];
  return keys ? dokumenteUrl(keys) : "/council/budget/documents";
}

/** The deliberation timeline reads the annual accounts directly, not through
 *  a chip (components/haushalt/section-termine.tsx). */
export const ABSCHLUSS_DOKUMENTE = dokumenteUrl(["jahresabschluss"]);

const DOKUMENTE = (route: string) => seitenDokumenteUrl(route);

export const HAUSHALT_SEEDS: Record<string, readonly string[]> = {
  "/haushalt": [
    "/council/budget?felder=years,expense_series,income_statement,population,income_budget,reserves&sub_budget_item=20",
    "/council/budget/data-status",
    "/council/budget/source-stats",
    "/council/budget/execution",
    "/council/budget/draft",
    DOKUMENTE("/haushalt"),
  ],
  "/haushalt/bereich": [
    "/council/budget?felder=years,income_statement,variance_reasons&sub_budget_item=1,2,3,4,5,6,7,8,9,10,11,12,20",
    DOKUMENTE("/haushalt/bereich"),
  ],
  "/haushalt/einnahmen": [
    "/council/budget?felder=years,taxes,tax_capacity,fiscal_equalization,donations,income_statement,income_budget&sub_budget_item=keine",
    "/council/budget/grants-received",
    DOKUMENTE("/haushalt/einnahmen"),
  ],
  "/haushalt/investitionen": [
    "/council/budget/investments",
    "/council/budget/assets",
    DOKUMENTE("/haushalt/investitionen"),
  ],
  "/haushalt/konzern": [
    "/council/budget/group",
    "/council/budget/shareholdings",
    "/council/budget?felder=business_plans,enterprise_accounts,fees,fee_rates,provenance",
    DOKUMENTE("/haushalt/konzern"),
  ],
  "/haushalt/labor": [
    "/council/budget?felder=years,product_years,taxes,tax_capacity,population,income_statement,tax_rates,income_budget,fees,budget_bylaw,reserves&sub_budget_item=keine",
    "/council/budget/products",
    "/council/budget/comparison",
    "/council/budget/investment-programme?year=latest",
    "/council/budget/debt",
    "/council/budget/amendment-lists?fields=totals",
    DOKUMENTE("/haushalt/labor"),
  ],
  "/haushalt/mitreden": [
    "/council/budget/journey",
    "/council/budget/draft",
    "/council/budget/debate?texts=latest",
    DOKUMENTE("/haushalt/mitreden"),
    ABSCHLUSS_DOKUMENTE,
  ],
  "/haushalt/personal": [
    "/council/budget/staff-plan",
    "/council/budget/preface-figures?series=personnel_active&series=personnel_pension&series=personnel_total&series=personnel_provisions&series=personnel_net",
    "/council/budget?felder=income_statement,income_budget&sub_budget_item=keine",
    DOKUMENTE("/haushalt/personal"),
  ],
  "/haushalt/pflicht": [
    "/council/budget?felder=years,product_years",
    ADOPTED_PRODUCTS_URL,
    DOKUMENTE("/haushalt/pflicht"),
  ],
  "/haushalt/plan-ist": [
    "/council/budget?felder=years,income_statement,variance_reasons,supplementary_approvals,plan_actual_years,cash_flow_statement,audit_report_sources&sub_budget_item=12,20",
    "/council/budget/audit-reports?mark=WB",
    "/council/budget/preface-figures?series=result",
    "/council/budget/execution",
    DOKUMENTE("/haushalt/plan-ist"),
  ],
  "/haushalt/produkte": [
    "/council/budget?felder=years,product_years,taxes,tax_capacity",
    "/council/budget?felder=product_years",
    "/council/budget/products",
    DOKUMENTE("/haushalt/produkte"),
  ],
  "/haushalt/pruefung": [
    "/council/budget/audit-reports",
    "/council/budget?felder=indicators",
    DOKUMENTE("/haushalt/pruefung"),
  ],
  "/haushalt/schulden": [
    "/council/budget/debt",
    "/council/budget/balance-sheet",
    "/council/budget/loans",
    "/council/budget/liquidity",
    "/council/budget?felder=budget_bylaw,budget_bylaw_published,provenance",
    DOKUMENTE("/haushalt/schulden"),
  ],
  "/haushalt/steuer": [
    "/council/budget?felder=taxes,tax_capacity,tax_plan,tax_rates,population,budgeted_years,income_statement,trade_tax_statistics&sub_budget_item=2,5,7",
    "/council/budget?felder=budget_bylaw",
    "/council/budget/preface-figures?series=tax_trade",
    DOKUMENTE("/haushalt/steuer"),
  ],
  "/haushalt/vergleich": [
    "/council/budget/comparison",
    "/council/budget/debt-comparison",
    "/council/budget/federal-comparison",
    DOKUMENTE("/haushalt/vergleich"),
  ],
};

/** Addresses that depend on an answer of the first wave — the year a page
 *  opens with. The server fetches them once that answer is in: one more
 *  round trip on the server instead of a gap in the server HTML. `adresse`
 *  must ask for what the page asks for, character by character. */
export const HAUSHALT_FOLGEN: Record<string, readonly {
  nach: string;
  adresse: (antwort: unknown) => string | null;
}[]> = {
  "/haushalt/investitionen": [{
    nach: "/council/budget/investments",
    // lib/use-programm.ts asks for one year of the programme, starting here.
    adresse: (a) => {
      const year = startJahr(a as { years: number[] } | null);
      return year != null ? programmUrl(year) : null;
    },
  }],
  "/haushalt/mitreden": [{
    nach: "/council/budget/debate?texts=latest",
    // components/haushalt/section-streit.tsx: the lists of the year on show,
    // without `?year=` the latest round.
    adresse: (a) => {
      const year = jahrgaenge(a as StreitDaten | null)[0];
      return year != null ? aenderungslistenUrl(year) : null;
    },
  }],
  "/haushalt/personal": [{
    nach: "/council/budget/staff-plan",
    // app/(app)/haushalt/personal/view.tsx: the details of the latest edition.
    adresse: (a) => {
      const year = (a as { editions?: number[] } | null)?.editions?.at(-1);
      return year != null ? `/council/budget/staff-plan?budget_year=${year}` : null;
    },
  }],
  "/haushalt/plan-ist": [{
    nach: "/council/budget/execution",
    // app/(app)/haushalt/plan-ist/view.tsx: the running year opens on the
    // latest edition, and the page waits for it.
    adresse: (a) => {
      const year = (a as { editions?: number[] } | null)?.editions?.at(-1);
      return year != null ? `/council/budget/execution?budget_year=${year}` : null;
    },
  }],
};

/** The pages of the section, in the order of the section's navigation. */
export const HAUSHALT_SEITEN = Object.keys(HAUSHALT_SEEDS);
