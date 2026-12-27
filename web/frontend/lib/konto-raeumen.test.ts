import { beforeEach, describe, expect, it, vi } from "vitest";
import { speicherStub } from "./__testhilfen/speicher";

let sitzung: ReturnType<typeof speicherStub>;
let dauerhaft: ReturnType<typeof speicherStub>;
let k: typeof import("./konto-raeumen");
const NOTIZ = "ratslotse:notiz-offen:1:mitschrieb:7";
const VERLAUF_TAB = ["ratslotse:suche:adresse", "ratslotse:suche:positionen",
  "ratslotse:merker:heute:a", "ratslotse:merker:themen:b"];
const VERLAUF_GERAET = ["ratslotse:recent-searches", "ratslotse:recent-decisions",
  "ratslotse:qa-hat-gespraeche"];

beforeEach(async () => {
  sitzung = speicherStub();
  vi.stubGlobal("sessionStorage", sitzung);
  dauerhaft = speicherStub();
  vi.stubGlobal("localStorage", dauerhaft);
  dauerhaft.setItem(NOTIZ, "{…}");
  vi.resetModules();
  k = await import("./konto-raeumen");
  sitzung.setItem("ratslotse:lotti-verlauf", "[…]");
  sitzung.setItem("ratslotse:qa-gespraech", "12");
  sitzung.setItem("ratslotse:entwurf", "{…}");
  sitzung.setItem("ratslotse:theme", "dunkel");
  for (const s of VERLAUF_TAB) sitzung.setItem(s, "x");
  for (const s of VERLAUF_GERAET) dauerhaft.setItem(s, "x");
});

describe("kontoDatenRaeumen", () => {
  it("räumt beim Abmelden Gespräche und Entwurf", () => {
    k.kontoDatenRaeumen({ mitEntwurf: true });
    expect(sitzung.getItem("ratslotse:lotti-verlauf")).toBeNull();
    expect(sitzung.getItem("ratslotse:qa-gespraech")).toBeNull();
    expect(sitzung.getItem("ratslotse:entwurf")).toBeNull();
    expect(dauerhaft.getItem(NOTIZ)).toBeNull();
    // Was nicht am Konto hängt, bleibt.
    expect(sitzung.getItem("ratslotse:theme")).toBe("dunkel");
  });
  it("behält beim Ablauf der Sitzung den geretteten Entwurf", () => {
    k.kontoDatenRaeumen({ mitEntwurf: false });
    expect(sitzung.getItem("ratslotse:entwurf")).toBe("{…}");
    // Die noch nicht gespeicherte Notiz erst recht: dieselbe Person kommt gleich wieder.
    expect(dauerhaft.getItem(NOTIZ)).toBe("{…}");
    expect(sitzung.getItem("ratslotse:lotti-verlauf")).toBeNull();
  });
  it("nimmt Suchen und geöffnete Beschlüsse nur beim Abmelden mit", () => {
    k.kontoDatenRaeumen({ mitEntwurf: false });
    expect(VERLAUF_TAB.map((s) => sitzung.getItem(s))).toEqual(VERLAUF_TAB.map(() => "x"));
    expect(VERLAUF_GERAET.map((s) => dauerhaft.getItem(s))).toEqual(VERLAUF_GERAET.map(() => "x"));
    k.kontoDatenRaeumen({ mitEntwurf: true });
    expect(VERLAUF_TAB.map((s) => sitzung.getItem(s))).toEqual(VERLAUF_TAB.map(() => null));
    expect(VERLAUF_GERAET.map((s) => dauerhaft.getItem(s))).toEqual(VERLAUF_GERAET.map(() => null));
  });
  it("ein gesperrter Speicher ist kein Absturz", () => {
    sitzung.kaputt(true);
    expect(() => k.kontoDatenRaeumen({ mitEntwurf: true })).not.toThrow();
  });
});
