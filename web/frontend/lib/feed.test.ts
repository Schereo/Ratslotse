import { describe, expect, it } from "vitest";
import { atomXml, type DecisionFeed } from "./feed";

const entry = (over: Partial<DecisionFeed["entries"][number]>): DecisionFeed["entries"][number] => ({
  id: 1, title: "Titel", outcome: "accepted", outcome_label: "angenommen", summary: null, ksinr: 7,
  committee: "Rat", session_date: "2026-11-02", changed_at: "2026-11-03T09:01:08", ...over,
});

describe("atomXml", () => {
  it("escapes, drops forbidden control characters and dates in UTC", () => {
    const xml = atomXml({ committee: null, entries: [entry({ title: "Straße A & B <neu>", summary: "Text\u0007 mit \u0000Zeichen" })] });
    expect(xml).toContain("<title>Straße A &amp; B &lt;neu&gt;</title>");
    expect(xml).toContain("Angenommen · Rat, 2. November 2026. Text mit Zeichen</summary>");
    expect(xml).not.toMatch(/[\u0000-\u0008]/);
    expect(xml).toContain("<published>2026-11-02T00:00:00Z</published><updated>2026-11-03T09:01:08Z</updated>");
  });

  it("never dates an entry's update before its session", () => {
    // The agenda snapshot of a session is taken days before it meets.
    const xml = atomXml({ committee: "Rat", entries: [entry({ changed_at: "2026-10-20T07:00:12" })] });
    expect(xml).toContain("<published>2026-11-02T00:00:00Z</published><updated>2026-11-02T00:00:00Z</updated>");
    expect(xml).toContain('href="https://ratslotse.de/feed.xml?gremium=Rat"');
    expect(xml).toContain("</id>\n<updated>2026-11-02T00:00:00Z</updated>");
  });
});
