import { describe, expect, it } from "vitest";
import { ergebnisseJeTop, topKey, videoKey } from "./ergebnisse";
import type { SessionDetail } from "./types";

// Ausschnitt aus dem Rat am 26.10.2026 (ksinr 4708) — der Fall, an dem es
// auffiel: Video-Ergebnisse für die Formalien, ein Protokoll mit Beschlüssen
// für die Sachpunkte.
const beschluss = (id: number, item_number: string, outcome: "accepted" | "rejected") =>
  ({ id, kind: "decision", item_number, outcome }) as unknown as NonNullable<SessionDetail["decisions"]>[number];
const video = (item_number: string, outcome: "accepted" | "removed") =>
  ({ item_number, outcome, video_id: "J3CvhiD0PeA" }) as unknown as NonNullable<SessionDetail["video_results"]>[number];

const sitzung = (extra: Partial<SessionDetail>) => ({
  ksinr: 4708, committee: "Rat", session_date: "2026-10-26",
  decisions: [beschluss(1, "6.1", "accepted"), beschluss(2, "9.1", "rejected")],
  video_results: [video("2", "accepted"), video("3", "accepted"), video("6.1", "accepted"),
    video("DZT 1", "accepted"), video("8.1", "removed")],
  ...extra,
}) as unknown as SessionDetail;

describe("ergebnisseJeTop", () => {
  it("ohne Protokoll: Video-Ergebnisse für jeden Punkt ohne Beschluss", () => {
    const { outcomeByItem, decisionByItem, videoByItem } = ergebnisseJeTop(sitzung({ has_protocol: false }));
    expect(outcomeByItem).toEqual({ "6.1": "accepted", "9.1": "rejected" });
    expect(decisionByItem).toEqual({ "6.1": 1, "9.1": 2 });
    // 6.1 hat einen Beschluss — das Video tritt dort zurück.
    expect(Object.keys(videoByItem).sort()).toEqual(["2", "3", "8.1", "DZT 1"]);
  });

  it("mit Protokoll: nichts Vorläufiges mehr, auch nicht an Formalien und Abgesetztem", () => {
    const { outcomeByItem, videoByItem } = ergebnisseJeTop(sitzung({ has_protocol: true }));
    expect(outcomeByItem).toEqual({ "6.1": "accepted", "9.1": "rejected" });
    expect(videoByItem).toEqual({});
  });

  it("ohne Sitzung: alles leer", () => {
    expect(ergebnisseJeTop(undefined)).toEqual({ outcomeByItem: {}, decisionByItem: {}, videoByItem: {} });
  });
});

describe("Schlüssel", () => {
  it("topKey wirft jedes Präfix weg, videoKey nur Ö/N", () => {
    expect(topKey("Ö 6.1")).toBe("6.1");
    expect(topKey("DZT 1")).toBe("1");
    expect(videoKey("Ö 6.1")).toBe("6.1");
    expect(videoKey("DZT 1")).toBe("DZT 1");
  });
});
