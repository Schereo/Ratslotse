import { NextRequest } from "next/server";
import { describe, expect, it } from "vitest";
import { config } from "../proxy";
import { goneAnswer } from "./gone-page";

// A page that was taken down for a person's sake must not come back unnoticed:
// not by leaving the proxy's matcher, and not by answering 200 or redirecting.

const gone = async (slug: string) => slug === "erika-beispiel";
const ask = (path: string) => goneAnswer(new NextRequest(`https://ratslotse.de${path}`), gone);

describe("pages that are gone", () => {
  it("goes through the proxy", () => {
    expect(config.matcher).toContain("/council/person");
  });

  it.each(["/council/person", "/full-page/person"])("%s answers 410 in place, without the slug", async (path) => {
    const res = await ask(`${path}?slug=erika-beispiel&tab=reden`);
    expect(res?.status).toBe(410);
    expect(res?.headers.get("location")).toBeNull();
    expect(res?.headers.get("x-middleware-rewrite")).toBe("https://ratslotse.de/gone");
  });

  it("leaves everybody else, and the directory, alone", async () => {
    expect(await ask("/council/person?slug=erika-beispielhaft")).toBeNull();
    expect(await ask("/council/person")).toBeNull();
    expect(await ask("/council/decision?slug=erika-beispiel")).toBeNull();
  });
});
