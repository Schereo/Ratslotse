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
 * earlier answer (the latest year: `staff-plan?budget_year=…`) is in the
 * same position on purpose.
 *
 * Its own module without React: the server component and the robots rules
 * read it.
 */

/** Every page of the section asks for the document list (`Quellenkontext`,
 *  preloaded by haushalt/layout.tsx). */
const DOKUMENTE = "/council/budget/documents";

export const HAUSHALT_SEEDS: Record<string, readonly string[]> = {
  "/haushalt": [
    "/council/budget?felder=years,expense_series,income_statement,population,income_budget,reserves&sub_budget_item=20",
    "/council/budget/data-status",
    "/council/budget/source-stats",
    "/council/budget/execution",
    "/council/budget/draft",
    DOKUMENTE,
  ],
  "/haushalt/bereich": [
    "/council/budget?felder=years,income_statement,product_years,variance_reasons",
    DOKUMENTE,
  ],
  "/haushalt/einnahmen": [
    "/council/budget?felder=years,taxes,tax_capacity,fiscal_equalization,donations,income_statement,income_budget&sub_budget_item=keine",
    "/council/budget/grants-received",
    DOKUMENTE,
  ],
  "/haushalt/investitionen": [
    "/council/budget/investments",
    "/council/budget/investment-programme",
    "/council/budget/assets",
    DOKUMENTE,
  ],
  "/haushalt/konzern": [
    "/council/budget/group",
    "/council/budget/shareholdings",
    "/council/budget?felder=business_plans,enterprise_accounts,fees,fee_rates,provenance",
    DOKUMENTE,
  ],
  "/haushalt/labor": [
    "/council/budget?felder=years,product_years,taxes,tax_capacity,population,income_statement,tax_rates,income_budget,fees,budget_bylaw,reserves&sub_budget_item=keine",
    "/council/budget/products",
    "/council/budget/comparison",
    "/council/budget/investment-programme?year=latest",
    "/council/budget/debt",
    "/council/budget/amendment-lists?fields=totals",
    DOKUMENTE,
  ],
  "/haushalt/mitreden": [
    "/council/budget/journey",
    "/council/budget/debate?texts=latest",
    "/council/budget/amendment-lists",
    DOKUMENTE,
  ],
  "/haushalt/personal": [
    "/council/budget/staff-plan",
    "/council/budget/preface-figures?series=personnel_active&series=personnel_pension&series=personnel_total&series=personnel_provisions&series=personnel_net",
    "/council/budget?felder=income_statement,income_budget&sub_budget_item=keine",
    DOKUMENTE,
  ],
  "/haushalt/pflicht": [
    "/council/budget?felder=years,product_years",
    "/council/budget/products",
    DOKUMENTE,
  ],
  "/haushalt/plan-ist": [
    "/council/budget?felder=years,income_statement,variance_reasons,supplementary_approvals,plan_actual_years,cash_flow_statement,audit_report_sources",
    "/council/budget/audit-reports?mark=WB",
    "/council/budget/preface-figures?series=result",
    "/council/budget/execution",
    DOKUMENTE,
  ],
  "/haushalt/produkte": [
    "/council/budget?felder=years,product_years,taxes,tax_capacity",
    "/council/budget?felder=product_years",
    "/council/budget/products",
    DOKUMENTE,
  ],
  "/haushalt/pruefung": [
    "/council/budget/audit-reports",
    "/council/budget?felder=indicators",
    DOKUMENTE,
  ],
  "/haushalt/schulden": [
    "/council/budget/debt",
    "/council/budget/balance-sheet",
    "/council/budget/loans",
    "/council/budget/liquidity",
    "/council/budget?felder=budget_bylaw,budget_bylaw_published,provenance",
    DOKUMENTE,
  ],
  "/haushalt/steuer": [
    "/council/budget?felder=taxes,tax_capacity,tax_plan,tax_rates,population,budgeted_years,income_statement,trade_tax_statistics&sub_budget_item=2,5,7",
    "/council/budget?felder=budget_bylaw",
    "/council/budget/preface-figures?series=tax_trade",
    DOKUMENTE,
  ],
  "/haushalt/vergleich": [
    "/council/budget/comparison",
    "/council/budget/debt-comparison",
    "/council/budget/federal-comparison",
    DOKUMENTE,
  ],
};

/** The pages of the section, in the order of the section's navigation. */
export const HAUSHALT_SEITEN = Object.keys(HAUSHALT_SEEDS);
