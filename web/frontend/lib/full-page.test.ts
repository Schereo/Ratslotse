import { existsSync } from "node:fs";
import { join } from "node:path";
import { NextRequest } from "next/server";
import { describe, expect, it } from "vitest";
import { config } from "../proxy";
import { FULL_PAGE_PATHS, fullPageRewrite } from "./full-page";

// Guard: a page that renders for crawlers needs THREE things in step — its
// entry in SELF_FRAMED_PATHS, a twin route under app/(app)/full-page/ and the
// path in proxy.ts's matcher (a literal, Next reads it at build time). Miss
// one and nothing fails: the page still works for people, only crawlers get
// the content as a hidden block again (lib/full-page.ts).

const url = "https://ratslotse.de/council/decision?id=15001";

describe("full-page twins", () => {
  it.each(FULL_PAGE_PATHS)("%s goes through the proxy and has a twin route", (path) => {
    expect(config.matcher).toContain(path);
    expect(existsSync(join(__dirname, "..", "app", "(app)", "full-page", path.split("/").pop()!, "page.tsx"))).toBe(true);
  });

  it("serves the twin to a guest's page load, never to a session or an in-app fetch", () => {
    const rewrite = (headers: Record<string, string>) =>
      fullPageRewrite(new NextRequest(url, { headers }))?.headers.get("x-middleware-rewrite") ?? null;
    expect(rewrite({})).toBe("https://ratslotse.de/full-page/decision?id=15001");
    expect(rewrite({ "sec-fetch-dest": "document" })).not.toBeNull();
    expect(rewrite({ "sec-fetch-dest": "empty" })).toBeNull();
    expect(rewrite({ cookie: "access_token=x" })).toBeNull();
  });
});
