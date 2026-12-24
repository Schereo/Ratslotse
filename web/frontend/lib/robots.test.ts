import { describe, expect, it } from "vitest";
import { robotsRules } from "./robots";
import { punktHref } from "./routes";
import { urlsetXml } from "./sitemap";

// Privacy guard: which council pages a search engine may read is decided by
// the interplay of Allow and Disallow, not by a single line. One `Allow:
// /council` too many and the live view and the app's search are open. So the rules are
// evaluated the way Google and Bing do it (RFC 9309: the longest matching
// path wins, Allow wins a tie), not compared as text.

type Rule = { allow?: string | string[]; disallow?: string | string[]; userAgent?: string | string[] };
const list = (x: string | string[] | undefined) => (x === undefined ? [] : Array.isArray(x) ? x : [x]);

function pattern(p: string): RegExp {
  const body = p.replace(/[.+?^${}()|[\]\\]/g, "\\$&").replace(/\*/g, ".*");
  return new RegExp(`^${body.endsWith("\\$") ? body.slice(0, -2) + "$" : body}`);
}

function allowed(rule: Rule, url: string): boolean {
  let best: { len: number; allow: boolean } = { len: -1, allow: true };
  for (const [paths, allow] of [[list(rule.allow), true], [list(rule.disallow), false]] as const) {
    for (const p of paths) {
      if (!pattern(p).test(url)) continue;
      if (p.length > best.len || (p.length === best.len && allow)) best = { len: p.length, allow };
    }
  }
  return best.allow;
}

function ruleFor(agent: string, devBuild = false): Rule {
  const raw = robotsRules(devBuild).rules as Rule | Rule[];
  const rules = Array.isArray(raw) ? raw : [raw];
  return rules.find((r) => list(r.userAgent).includes(agent)) ?? rules.find((r) => list(r.userAgent).includes("*"))!;
}

describe("robots — search engines", () => {
  const r = ruleFor("Googlebot");
  it.each([
    "/", "/hilfe", "/wahlen",
    "/council/decision?id=15001",
    "/council/sitzung?ksinr=4481",
    punktHref(4481, "Ö 6"),
    "/council/thema?slug=fliegerhorst",
    "/council/archiv", "/council/archiv?gremium=Verkehrsausschuss", "/council/archiv?jahr=2019",
    "/suche", "/suche?q=Radweg",
    // Open since 12/2026 — advisory members carry `noindex` on the page itself.
    "/council/person?slug=jane-doe",
    // Open since 12/2026 — the budget pages render on the server for guests.
    // The pictures of the topic pages; everything else under /api stays shut.
    "/api/council/themenakte/klinikum/bild/1?w=1280&v=10bba8ca",
    "/haushalt", "/haushalt/schulden", "/haushalt/bereich?name=kultur",
  ])("reads %s", (url) => expect(allowed(r, url)).toBe(true));

  it.each([
    "/council/sitzung/mitlesen?ksinr=4481",
    "/council?tab=sessions&ksinr=4481",
    "/council/ort?id=bloherfelde",
    "/council/decision?id=15001&suche=%2Fcouncil%3Fq%3DRadweg",
    "/council/sitzung?ksinr=4481&top=%C3%96%206",
    "/api/council/decision/15001", "/api/council/themenakte/klinikum",
    "/dashboard", "/fragen?q=Radweg", "/login?weiter=%2Fdashboard", "/tipp/live",
    "/full-page/decision?id=15001",
  ])("not %s", (url) => expect(allowed(r, url)).toBe(false));
});

describe("robots — training crawlers and dev", () => {
  it.each(["GPTBot", "ClaudeBot", "CCBot", "Google-Extended", "Applebot-Extended", "meta-externalagent",
    "Bytespider", "Amazonbot"])(
    "%s reads nothing", (agent) => expect(allowed(ruleFor(agent), "/council/decision?id=1")).toBe(false));

  it("the dev build closes everything", () => {
    expect(allowed(ruleFor("Googlebot", true), "/")).toBe(false);
  });
});

describe("sitemap XML", () => {
  it("escapes the & of an agenda item address", () => {
    const xml = urlsetXml([{ loc: `https://ratslotse.de${punktHref(4481, "Ö 6")}` }]);
    expect(xml).toContain("<loc>https://ratslotse.de/council/punkt?ksinr=4481&amp;top=%C3%96%206</loc>");
    expect(xml).not.toMatch(/&(?!amp;)/);
  });
});
