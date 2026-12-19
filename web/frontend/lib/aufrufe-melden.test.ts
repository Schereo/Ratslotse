import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

/**
 * Wächter für die Seitenzählung im Browser.
 *
 * Wie beim Fehler-Melder ist der wichtigere Teil, was NICHT rausgeht. Dieser
 * Melder feuert bei JEDEM Seitenwechsel — wenn er die Query mitschickte, wäre
 * er ein Protokoll darüber, wer welchen Beschluss gelesen und wonach gesucht
 * hat, und niemand sähe es ihm an.
 */

type Aufruf = { url: string; init: RequestInit };

let aufrufe: Aufruf[];

/** Frisches Modul je Test: die Dublettensperre steht im Modul. */
async function frisch(tabMarke: string | null = null) {
  vi.resetModules();
  aufrufe = [];
  const speicher: Record<string, string> = {};
  if (tabMarke) speicher["ratslotse.aufruf-gesehen"] = tabMarke;
  vi.stubGlobal("window", {
    location: { pathname: "/council", search: "?q=geheim&id=8525" },
    sessionStorage: {
      getItem: (k: string) => speicher[k] ?? null,
      setItem: (k: string, v: string) => {
        speicher[k] = v;
      },
      removeItem: (k: string) => {
        delete speicher[k];
      },
    },
  });
  vi.stubGlobal("fetch", (url: string, init: RequestInit) => {
    aufrufe.push({ url, init });
    return Promise.resolve({ ok: true } as Response);
  });
  return await import("./aufrufe-melden");
}

function körper(a: Aufruf) {
  return JSON.parse(String(a.init.body));
}

beforeEach(() => {
  aufrufe = [];
});
afterEach(() => {
  vi.unstubAllGlobals();
});

describe("was gemeldet wird", () => {
  it("schickt Route, Client und den Anmeldestatus als Ja/Nein", async () => {
    const { meldeAufruf } = await frisch();
    meldeAufruf("/haushalt/schulden", true, "ios");
    // Angemeldet zwei Meldungen: der anonyme Aufruf und der Bereich fürs Konto.
    expect(aufrufe).toHaveLength(2);
    expect(aufrufe[0].url).toContain("/page-views");
    const b = körper(aufrufe[0]);
    expect(b).toEqual({
      route: "/haushalt/schulden",
      client: "ios",
      first: true,
      logged_in: true,
      // No referrer, no campaign tag, no mail link: the tab started directly.
      entry: "direct",
    });
  });

  it("meldet angemeldet zusätzlich den Bereich — nur den Pfad, mit Cookie", async () => {
    // Seit 11/2026 (Tims Entscheidung): Der Server macht daraus „Haushalt",
    // nie mehr. Abgemeldet geht diese Meldung gar nicht erst raus.
    const { meldeAufruf } = await frisch();
    meldeAufruf("/haushalt/schulden", true);
    const bereich = aufrufe.find((a) => a.url.includes("/activity/page"));
    expect(bereich).toBeDefined();
    expect(körper(bereich!)).toEqual({ route: "/haushalt/schulden" });
    expect(bereich!.init.credentials).toBe("include");

    const abgemeldet = await frisch();
    abgemeldet.meldeAufruf("/haushalt/schulden", false);
    expect(aufrufe.some((a) => a.url.includes("/activity/page"))).toBe(false);
  });

  it("meldet den ersten Aufruf im Tab als Besuch, den zweiten nicht", async () => {
    const { meldeAufruf } = await frisch();
    meldeAufruf("/", false);
    meldeAufruf("/fragen", false);
    expect(körper(aufrufe[0]).first).toBe(true);
    expect(körper(aufrufe[1]).first).toBe(false);
  });

  it("zählt in einem Tab mit vorhandener Marke keinen neuen Besuch", async () => {
    const { meldeAufruf } = await frisch("1");
    meldeAufruf("/", false);
    expect(körper(aufrufe[0]).first).toBe(false);
  });

  it("meldet denselben Pfad nicht zweimal hintereinander", async () => {
    const { meldeAufruf } = await frisch();
    meldeAufruf("/fragen", false);
    meldeAufruf("/fragen", false);
    expect(aufrufe).toHaveLength(1);
  });
});

describe("was NICHT rausgeht", () => {
  it("schickt kein Cookie mit", async () => {
    const { meldeAufruf } = await frisch();
    meldeAufruf("/", false);
    // Ohne Cookie kann der Server die Zählung keinem Konto zuordnen, selbst
    // wenn er wollte. `logged_in` ist ein Ja/Nein, keine Kennung.
    expect(aufrufe[0].init.credentials).toBeUndefined();
  });

  it("nimmt die Query nicht aus der Adresszeile", async () => {
    const { meldeAufruf } = await frisch();
    meldeAufruf("/council", false);
    const roh = String(aufrufe[0].init.body);
    expect(roh).not.toContain("geheim");
    expect(roh).not.toContain("8525");
  });

  it("schickt weder Referrer noch User-Agent noch eine Kennung", async () => {
    const { meldeAufruf } = await frisch();
    meldeAufruf("/", true);
    expect(Object.keys(körper(aufrufe[0])).sort()).toEqual([
      "client", "entry", "first", "logged_in", "route",
    ]);
  });

  it("kürzt einen übermäßig langen Pfad", async () => {
    const { meldeAufruf } = await frisch();
    meldeAufruf("/" + "a".repeat(500), false);
    expect(körper(aufrufe[0]).route.length).toBe(200);
  });
});

describe("er darf nie stören", () => {
  it("verschluckt einen Fehler beim Senden", async () => {
    const { meldeAufruf } = await frisch();
    vi.stubGlobal("fetch", () => {
      throw new Error("offline");
    });
    expect(() => meldeAufruf("/", false)).not.toThrow();
  });

  it("kommt ohne sessionStorage aus (privates Fenster)", async () => {
    vi.resetModules();
    aufrufe = [];
    vi.stubGlobal("window", {
      location: { pathname: "/", search: "" },
      sessionStorage: {
        getItem: () => {
          throw new Error("blockiert");
        },
        setItem: () => {
          throw new Error("blockiert");
        },
      },
    });
    vi.stubGlobal("fetch", (url: string, init: RequestInit) => {
      aufrufe.push({ url, init });
      return Promise.resolve({ ok: true } as Response);
    });
    const { meldeAufruf } = await import("./aufrufe-melden");
    meldeAufruf("/", false);
    expect(aufrufe).toHaveLength(1);
    expect(körper(aufrufe[0]).first).toBe(false);
  });
});


/**
 * Die Mail-Herkunft (`?von=`) ist die zweite und letzte Ausnahme von „keine
 * Query". Sie beantwortet, ob die Mails jemanden zurückholen — und sie darf
 * nur mit, wenn sie wirklich da ist: Ein leerer Wert im Körper sähe aus wie
 * „kam nicht aus einer Mail" und wäre trotzdem eine Zeile mehr im Versand.
 */
describe("Herkunft aus einer E-Mail", () => {
  it("schickt den Anlass mit, wenn er gesetzt ist", async () => {
    const { meldeAufruf } = await frisch();
    meldeAufruf("/dashboard", true, "web", "n2_thema");
    expect(körper(aufrufe[0]).von).toBe("n2_thema");
  });

  it("lässt das Feld weg, wenn niemand aus einer Mail kam", async () => {
    const { meldeAufruf } = await frisch();
    meldeAufruf("/dashboard", true, "web");
    expect(körper(aufrufe[0])).not.toHaveProperty("von");
  });

  it("zählt denselben Mail-Besuch nur einmal", async () => {
    const { meldeAufruf } = await frisch();
    meldeAufruf("/dashboard", true, "web", "n2_thema");
    meldeAufruf("/council", true, "web", "n2_thema");
    // Signed in, every page sends two calls; this test is about the anonymous one.
    const seiten = aufrufe.filter((x) => x.url.includes("/page-views")).map(körper);
    expect(seiten[0].von).toBe("n2_thema");
    expect(seiten[1]).not.toHaveProperty("von");
  });

  it("kürzt einen überlangen Wert, statt ihn zu schlucken", async () => {
    const { meldeAufruf } = await frisch();
    meldeAufruf("/dashboard", false, "web", "x".repeat(200));
    expect(körper(aufrufe[0]).von).toHaveLength(40);
  });
});

/**
 * Since 12/2026 the kind of mail is also counted for the ACCOUNT — the privacy
 * policy says: only signed in. The guard is the other direction: signed out,
 * nothing with a cookie leaves the browser.
 */
describe("mail arrival per account", () => {
  const konto = () => aufrufe.filter((a) => a.url.includes("/activity/page")).map(körper);

  it("goes with the signed-in call", async () => {
    const { meldeAufruf } = await frisch();
    meldeAufruf("/council/sitzung", true, "web", "n1_tagesordnung");
    expect(konto()).toEqual([{ route: "/council/sitzung", von: "n1_tagesordnung" }]);
  });

  it("waits for the sign-in when the link was opened signed out, and is reported once", async () => {
    const { meldeAufruf } = await frisch();
    meldeAufruf("/council/sitzung", false, "web", "n1_tagesordnung");
    meldeAufruf("/login", false);
    expect(konto()).toEqual([]);
    meldeAufruf("/dashboard", true);
    meldeAufruf("/fragen", true);
    expect(konto()).toEqual([
      { route: "/dashboard", von: "n1_tagesordnung" },
      { route: "/fragen" },
    ]);
  });
});

describe("how far a visit went", () => {
  it("reports the second, different page of a tab once — with how the tab started", async () => {
    const { meldeAufruf } = await frisch();
    meldeAufruf("/council/sitzung", false);
    meldeAufruf("/council/decision", true);
    meldeAufruf("/fragen", true);
    const seiten = aufrufe.filter((a) => a.url.includes("/page-views")).map(körper);
    expect(seiten[0]).toMatchObject({ first: true, entry: "direct" });
    expect(seiten[0]).not.toHaveProperty("second");
    // Signed out when the tab started: the second page counts in that row,
    // although someone has signed in since.
    expect(seiten[1]).toMatchObject({ first: false, second: true, entry: "direct", entry_logged_in: false });
    expect(seiten[2]).not.toHaveProperty("second");
    expect(seiten[2]).not.toHaveProperty("entry");
  });

  it("does not take a reload of the first page for a second page", async () => {
    // A full reload loses the module state, the tab marker stays.
    const { meldeAufruf } = await frisch("d0|/council/sitzung");
    meldeAufruf("/council/sitzung", false);
    expect(körper(aufrufe[0])).not.toHaveProperty("second");
  });

  it("calls a visit from a mail link not direct", async () => {
    const { meldeAufruf } = await frisch();
    meldeAufruf("/dashboard", false, "web", "n2_thema");
    expect(körper(aufrufe[0]).entry).toBe("other");
  });

  it("reports nothing from a browser that a program drives", async () => {
    const { meldeAufruf } = await frisch();
    vi.stubGlobal("navigator", { webdriver: true });
    meldeAufruf("/council/sitzung", true);
    expect(aufrufe).toHaveLength(0);
  });
});
