import { describe, expect, it } from "vitest";
import { saatPfadErlaubt } from "./haushalt-saat";

// `/haushalt-daten` fetches these addresses on the server, past the per-IP
// limits of the API. The gate decides what the server may be asked to fetch.
describe("saatPfadErlaubt", () => {
  it("lets through the budget endpoints the pages seed", () => {
    expect(saatPfadErlaubt("/council/budget?felder=years,income_statement&sub_budget_item=20")).toBe(true);
    expect(saatPfadErlaubt("/council/budget/products?sub_budget=11")).toBe(true);
  });

  it("refuses everything that leaves the budget once the URL is parsed", () => {
    for (const p of [
      "/auth/me",
      "/council/budgetx",
      "/council/budget/../../auth/me",
      "/council/budget/%2e%2e/%2E%2E/auth/me",
      "/council/budget\\..\\..\\auth\\me",
      "//evil.example.org/council/budget",
      "council/budget",
    ]) expect(saatPfadErlaubt(p), p).toBe(false);
  });
});
