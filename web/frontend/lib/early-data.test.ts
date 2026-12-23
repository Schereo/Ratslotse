import { runInNewContext } from "node:vm";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ROSTER_URL, TOPICS_URL } from "./analysis-urls";
import { dropEarlyData, EARLY_DATA_MS, EARLY_DATA_SCRIPT, takeEarlyData } from "./early-data";

/** What the script asks for at `address`. */
function asked(address: string, cookie = ""): string[] {
  const url = new URL(address, "https://example.org");
  const calls: string[] = [];
  const fetch = (u: string) => { calls.push(u); return Promise.resolve(u); };
  runInNewContext(EARLY_DATA_SCRIPT, {
    window: {}, location: { pathname: url.pathname, search: url.search }, document: { cookie }, URLSearchParams, fetch,
  });
  return calls;
}

describe("EARLY_DATA_SCRIPT", () => {
  it("asks for what the page needs, and only on the pages it knows", () => {
    expect(asked("/council?tab=analysis")).toEqual(["/api/council/trends/overview"]);
    expect(asked("/council/?tab=analysis&sub=personen")).toEqual(["/api/council/roster", "/api/topics"]);
    expect(asked("/council/ideen")).toHaveLength(4);
    for (const other of ["/", "/council", "/council?tab=analysis&sub=finanzen", "/council/ideen?feld=verkehr", "/council/person"])
      expect(asked(other), other).toEqual([]);
  });

  it("a guest asks only where guests can read", () => {
    expect(asked("/council?tab=analysis", "a=1; rl_gast=1")).toEqual([]);
    expect(asked("/wahlen", "rl_gast=1")).toEqual(["/api/app-config", "/api/wahlen"]);
  });
});

describe("takeEarlyData", () => {
  const roster = Promise.resolve(new Response("{}"));
  beforeEach(() => vi.stubGlobal("window", { __ratslotseEarlyData: { [ROSTER_URL]: roster, [TOPICS_URL]: roster } }));
  afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); });

  it("hands an answer out once", () => {
    expect(takeEarlyData(ROSTER_URL)).toBe(roster);
    expect(takeEarlyData(ROSTER_URL)).toBeNull();
  });

  it("keeps nothing for the next account", () => {
    dropEarlyData();
    expect(takeEarlyData(TOPICS_URL)).toBeNull();
  });

  it("an old answer no longer counts", () => {
    vi.spyOn(performance, "now").mockReturnValue(EARLY_DATA_MS + 1);
    expect(takeEarlyData(ROSTER_URL)).toBeNull();
  });
});
