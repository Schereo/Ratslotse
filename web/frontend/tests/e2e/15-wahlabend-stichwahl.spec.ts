/**
 * Die Stichwahl am Wahlabend (`/wahlabend/stichwahl`) — ausgelagert aus
 * `15-wahlabend.spec.ts`, damit kein einzelner Browsertest-Teil die übrigen
 * auf 8×2 Läufern ausbremst.
 */
import { readFileSync } from "node:fs";
import path from "node:path";
import { expect, test, type Page } from "@playwright/test";

/** `/api/app-config` mit genau den Schaltern, die dieser Test sehen will. */
async function appConfig(page: Page, features: string[]) {
  await page.route("**/api/app-config", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ min_build: 0, note: null, features }),
    }),
  );
}

/* ── Die Stichwahl (docs/plan-stichwahl-spannung.md S4) ─────────────────────
 * Zwei Stände nacheinander: erst 40 Bezirke (Rohr vorn), dann 60 (Prange
 * vorn, Führungswechsel beim 50.). `page.clock` dreht die Uhr eine Minute
 * vor, damit die Seite nachfragt — in der Probe alle 60 s (live ab 18 Uhr
 * alle 15 s, `abrufTakt`). Der dritte Stand
 * (133) ist entschieden. Die Abschriften kommen aus der Probe des Backends
 * (`tests/test_browsertest_fixtures.py` hält sie am Vertrag). */

const STICHWAHL: Record<number, unknown> = Object.fromEntries(
  [40, 60, 133].map((n) => [n, JSON.parse(readFileSync(path.join(__dirname, "fixtures", `stichwahl-probe-${n}.json`), "utf8"))]),
);

function stichwahlMock(page: Page, staende: number[]) {
  let i = 0;
  page.route("**/api/wahlabend/stichwahl*", (route) => {
    const n = staende[Math.min(i, staende.length - 1)];
    i += 1;
    return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(STICHWAHL[n]) });
  });
}

test.describe("Stichwahl: Momente", () => {
  test.beforeEach(async ({ page }) => {
    await appConfig(page, ["wahlabend"]);
  });

  test("die Meldung nennt die neuen Bezirke, und der Titel trägt den Stand", async ({ page }) => {
    stichwahlMock(page, [60]);
    await page.goto("/wahlabend/stichwahl?probe=1");
    await expect(page.getByTestId("meldung")).toContainText("10 weitere Bezirke");
    await expect(page.getByTestId("meldung")).toContainText(/Prange \+[\d.]+, Rohr \+[\d.]+/);
    // Der 60er-Stand trägt den Wechsel beim 50. — nicht bei 60: keine Zeile.
    await expect(page.getByTestId("fuehrungswechsel-zeile")).toHaveCount(0);
    await expect.poll(() => page.title()).toMatch(/Prange 5\d,\d · Rohr 4\d,\d — 60\/133 · Stichwahl/);
    await expect(page.getByTestId("hochrechnung")).toContainText("Wahrscheinlichkeit für Ulf Prange");
  });

  test("bei einem Führungswechsel tauschen die Karten den Platz", async ({ page }) => {
    await page.clock.install();
    stichwahlMock(page, [40, 60]);
    await page.goto("/wahlabend/stichwahl?probe=1");
    const karten = page.getByTestId("person");
    await expect(karten).toHaveCount(2);
    // 40 Bezirke: Rohr vorn — seine Karte steht zuerst (CSS `order`), trägt „Vorn".
    const erste = async () => {
      const lagen = await karten.evaluateAll((els) => els.map((e) => ({ slug: (e as HTMLElement).dataset.slug, x: e.getBoundingClientRect().left, y: e.getBoundingClientRect().top })));
      return lagen.sort((a, b) => a.y - b.y || a.x - b.x)[0]?.slug;
    };
    await expect.poll(erste).toBe("rohr");
    await expect(page.locator("[data-slug=rohr]")).toContainText("Vorn");

    // Eine Minute später fragt die Seite nach — und bekommt den 60er-Stand.
    await page.clock.runFor(61_000);
    await expect(page.getByText("60 von 133 Wahlbezirken ausgezählt")).toBeVisible();
    await expect.poll(erste).toBe("prange");
    await expect(page.locator("[data-slug=prange]")).toContainText("Vorn");
    await expect(page.locator("[data-slug=rohr]")).not.toContainText("Vorn");
  });

  test("neue Bezirke: Die Leiste nennt sie auch weit unten, der Gewinner zuerst", async ({ page }) => {
    await page.clock.install();
    stichwahlMock(page, [40, 60]);
    await page.goto("/wahlabend/stichwahl?probe=1");
    await expect(page.getByText("40 von 133 Wahlbezirken ausgezählt")).toBeVisible();
    // Beim ersten Laden gibt es keine Leiste — der erste Auftritt bewegt sich nicht.
    await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
    await expect(page.getByTestId("neue-zahlen")).toHaveCount(0);
    await page.clock.runFor(61_000);
    // 40 → 60: Prange +4.350, Rohr +3.440 (aus den beiden Abschriften).
    const leiste = page.getByTestId("neue-zahlen");
    await expect(leiste).toContainText("+20 Bezirke");
    await expect(leiste).toContainText(/Prange \+4\.350 · Rohr \+3\.440/);
    await leiste.click();
    await expect.poll(() => page.evaluate(() => window.scrollY)).toBeLessThan(50);
  });

  test("Mitfiebern: Die Wahl bleibt im Browser und übersteht das Neuladen", async ({ page }) => {
    stichwahlMock(page, [60]);
    await page.goto("/wahlabend/stichwahl?probe=1");
    const gruppe = page.getByTestId("mitfiebern");
    await expect(gruppe.getByRole("radio", { name: "Niemandem" })).toHaveAttribute("aria-checked", "true");
    await gruppe.getByRole("radio", { name: "Ulf Prange" }).click();
    await expect(gruppe.getByRole("radio", { name: "Ulf Prange" })).toHaveAttribute("aria-checked", "true");
    await page.reload();
    await expect(page.getByTestId("mitfiebern").getByRole("radio", { name: "Ulf Prange" })).toHaveAttribute("aria-checked", "true");
  });

  test("ohne Konto: ein leiser Hinweis auf Ratslotse, unter den Zahlen", async ({ page }) => {
    stichwahlMock(page, [60]);
    await page.goto("/wahlabend/stichwahl?probe=1");
    const hinweis = page.getByTestId("ratslotse-einladung");
    await expect(hinweis.getByRole("link", { name: "Kostenlos registrieren" })).toHaveAttribute("href", "/register");
    // Unter der Hochrechnung, nicht darüber: Die Zahlen gehen vor.
    const oben = async (id: string) => (await page.getByTestId(id).boundingBox())?.y ?? 0;
    expect(await oben("ratslotse-einladung")).toBeGreaterThan(await oben("hochrechnung"));
  });

  test("rechnerisch entschieden: Lotti und uneinholbare Führung", async ({ page }) => {
    stichwahlMock(page, [133]);
    await page.goto("/wahlabend/stichwahl?probe=1");
    await expect(page.getByTestId("entschieden")).toContainText("Ulf Prange erhält die meisten Stimmen");
    await expect(page.locator("[data-slug=prange]")).toContainText("Uneinholbar vorn");
    await expect(page.getByTestId("hochrechnung")).toContainText("Endstand");
    await expect(page.getByTestId("verlauf")).toContainText("1 Führungswechsel");
    // Die Legende zeigt jedes Zeichen des Bildes (Tims Wunsch 28.09.2026) —
    // auch den Punkt für den Führungswechsel, weil es einen gab.
    const legende = page.getByTestId("verlauf").getByTestId("grafik-legende");
    await expect(legende.locator("li")).toHaveCount(4);
    await expect(legende).toContainText("Hochrechnung");
    await expect(legende).toContainText("Führungswechsel");
  });
});

/* ── Ticker, Aufholrechnung, Teilen, Countdown (23.09.2026) ─────────────── */

test.describe("Stichwahl: Ticker, Aufholen, Teilen, Countdown", () => {
  test.beforeEach(async ({ page }) => {
    await appConfig(page, ["wahlabend"]);
  });

  test("der Ticker nennt die jüngsten Bezirke, ein Tipp zeigt sie auf der Karte", async ({ page }) => {
    stichwahlMock(page, [60]);
    await page.route("**/api/wahlabend/stichwahl/bezirke*", (route) =>
      route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(STICHWAHL_BEZIRKE) }),
    );
    await page.goto("/wahlabend/stichwahl?probe=1");
    const ticker = page.getByTestId("bezirks-ticker");
    await expect(ticker).toContainText("Zuletzt gemeldet");
    await expect(ticker.getByRole("listitem")).toHaveCount(6);
    // Der jüngste zuerst: 416 kam mit dem letzten Stand (s. Abschrift).
    await expect(ticker.getByRole("listitem").first()).toContainText("Grundschule Ohmstede");
    await expect.poll(() => page.getByTestId("stichwahl-karte").locator("svg path").count()).toBe(91);
    await ticker.getByRole("button").first().click();
    await expect(page.getByTestId("bezirkstafel")).toContainText("416");
  });

  test("die Aufholrechnung nennt, was der Zurückliegende bräuchte", async ({ page }) => {
    stichwahlMock(page, [60]);
    await page.goto("/wahlabend/stichwahl?probe=1");
    await expect(page.getByTestId("aufholrechnung")).toContainText(/^Rohr müsste \d+,\d % der vom Modell noch erwarteten Stimmen/);
  });

  test("entschieden: keine Aufholrechnung mehr", async ({ page }) => {
    stichwahlMock(page, [133]);
    await page.goto("/wahlabend/stichwahl?probe=1");
    await expect(page.getByTestId("entschieden")).toBeVisible();
    await expect(page.getByTestId("aufholrechnung")).toHaveCount(0);
  });

  test("drei Formate zum Teilen", async ({ page }) => {
    // Das Bild selbst prüft tests/test_stichwahl.py (Maße je Format und Stand).
    stichwahlMock(page, [60]);
    await page.goto("/wahlabend/stichwahl?probe=1");
    await expect(page.getByTestId("bild-teilen").getByRole("button")).toHaveText(["Beitrag", "Story", "quer"]);
  });

  test("am Wahltag läuft der Countdown sekundengenau", async ({ page }) => {
    await page.clock.setFixedTime(new Date("2026-09-27T13:45:53Z"));
    const vorher = { ...(STICHWAHL[40] as Record<string, unknown>), phase: "before", reports_received: 0, history: [],
      lead_changes: [], recent_districts: [], candidates: (STICHWAHL[40] as { candidates: Record<string, unknown>[] }).candidates.map((k) => ({ ...k, votes: null, share_pct: null })) };
    delete (vorher as Record<string, unknown>).projection;
    await page.route("**/api/wahlabend/stichwahl*", (route) =>
      route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(vorher) }));
    await page.goto("/wahlabend/stichwahl?probe=1");
    await expect(page.getByTestId("countdown")).toContainText("2:14:07");
    await expect(page.getByTestId("bild-teilen")).toHaveCount(0);
  });
});

/* ── Die Karte der Stichwahl (S5) ──────────────────────────────────────── */

const STICHWAHL_BEZIRKE = JSON.parse(readFileSync(path.join(__dirname, "fixtures", "stichwahl-bezirke-probe-60.json"), "utf8"));

test.describe("Stichwahl: Karte", () => {
  test("91 Flächen, offene gestrichelt, ein Tipp zeigt beide Wahlgänge", async ({ page }) => {
    await appConfig(page, ["wahlabend"]);
    stichwahlMock(page, [60]);
    // Später registriert = zuerst gefragt (s. wahlabendMock).
    await page.route("**/api/wahlabend/stichwahl/bezirke*", (route) =>
      route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(STICHWAHL_BEZIRKE) }),
    );
    await page.goto("/wahlabend/stichwahl?probe=1");
    const karte = page.getByTestId("stichwahl-karte");
    await expect.poll(() => karte.locator("svg path").count()).toBe(91);
    // 60 gezählt, davon alle Urne (die Briefwahl kommt zuletzt): 31 offen.
    await expect.poll(() => karte.locator("svg path[data-offen]").count()).toBe(31);
    await expect(karte).toContainText("60 von 91 Urnenbezirken sind ausgezählt");
    await karte.locator("svg path").first().click({ force: true });
    await expect(page.getByTestId("bezirkstafel")).toContainText("1. Wahlgang");
    await expect(page.getByTestId("bezirkstafel")).toContainText("Stichwahl");
    // Ein Wahlbereich heranholen: weniger Flächen, mit Nummer beschriftet.
    await karte.getByRole("button", { name: "I", exact: true }).click();
    await expect.poll(() => karte.locator("svg path").count()).toBeLessThan(91);
    await expect(karte.getByText("Wahlbereich I", { exact: true })).toBeVisible();
  });
});

/* ── Simulator und Tippspiel-Einladung (19.09.2026) ──────────────────────── */

/** `/api/wahlen` entscheidet, ob und wohin verlinkt wird — die Seite rät das
 *  nicht nach. Drei Fälle, drei Antworten. */
function wahlenMock(page: Page, zeile: { tipp_path: string; tipp_locked: boolean }) {
  return page.route("**/api/wahlen", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        elections: [{
          slug: "ob-stichwahl-2026", short_title: "OB-Stichwahl Oldenburg", title: "Stichwahl",
          date: "2026-09-27", polls_close: "2026-09-27T18:00:00+02:00", kind: "mayor", status: "live",
          path: "/wahlabend/stichwahl", summary: null, focus: true, top: [], ...zeile,
        }],
      }),
    }));
}

test.describe("Simulator und Tippspiel-Einladung", () => {
  test.beforeEach(async ({ page }) => {
    await appConfig(page, ["wahlabend", "tippspiel"]);
    // Die Einladung hängt an der Uhr (bis 18 Uhr am Wahltag) — ohne feste
    // Zeit fielen diese Tests am 27.09.2026 um 18 Uhr von selbst um.
    await page.clock.setFixedTime(new Date("2026-09-26T10:00:00Z"));
  });

  test("der Auszählungs-Simulator taucht im Prod-Build nirgends auf", async ({ page }) => {
    // Die Browsertests laufen OHNE `NEXT_PUBLIC_RATSLOTSE_ENV=dev` — also so,
    // wie Prod gebaut wird. Ein Werkzeug, mit dem jede*r die Zahlen der Seite
    // verstellen kann, darf dort nicht auftauchen.
    stichwahlMock(page, [60]);
    await wahlenMock(page, { tipp_path: "/tipp?runde=stichwahl", tipp_locked: false });
    await page.goto("/wahlabend/stichwahl?probe=1");
    await expect(page.getByTestId("meldung")).toBeVisible();
    await expect(page.getByTestId("auszaehlungs-simulator")).toHaveCount(0);
  });

  test("offene Runde: die Einladung führt ins Tippspiel", async ({ page }) => {
    stichwahlMock(page, [60]);
    await wahlenMock(page, { tipp_path: "/tipp?runde=stichwahl", tipp_locked: false });
    await page.goto("/wahlabend/stichwahl?probe=1");
    const einladung = page.getByTestId("tippspiel-einladung");
    await expect(einladung).toBeVisible();
    await expect(einladung.getByRole("link")).toHaveAttribute("href", "/tipp?runde=stichwahl");
  });

  test("ab 18 Uhr ist die Einladung weg, die Rangliste steht leise im Fuß", async ({ page }) => {
    // Tim 23.09.2026: Das Tippen ist ab dem Wahlschluss nur noch im Weg.
    await page.clock.setFixedTime(new Date("2026-09-27T16:05:00Z"));
    stichwahlMock(page, [60]);
    await wahlenMock(page, { tipp_path: "/tipp?runde=stichwahl", tipp_locked: false });
    await page.goto("/wahlabend/stichwahl?probe=1");
    await expect(page.getByTestId("meldung")).toBeVisible();
    await expect(page.getByTestId("tippspiel-einladung")).toHaveCount(0);
    await expect(page.getByRole("link", { name: /Tippspiel: Wer lag richtig/ })).toHaveAttribute("href", "/tipp?runde=stichwahl");
  });

  test("Konto-Runde: die Einladung führt zur Anmeldung, nicht gegen die Wand", async ({ page }) => {
    stichwahlMock(page, [60]);
    await wahlenMock(page, { tipp_path: "", tipp_locked: true });
    await page.goto("/wahlabend/stichwahl?probe=1");
    await expect(page.getByTestId("tippspiel-einladung").getByRole("link")).toHaveAttribute("href", "/login");
  });

  test("ohne Runde bleibt die Seite still", async ({ page }) => {
    stichwahlMock(page, [60]);
    await wahlenMock(page, { tipp_path: "", tipp_locked: false });
    await page.goto("/wahlabend/stichwahl?probe=1");
    await expect(page.getByTestId("meldung")).toBeVisible();
    await expect(page.getByTestId("tippspiel-einladung")).toHaveCount(0);
  });

  test("und wenn `/api/wahlen` ausfällt, bleibt der Wahlabend stehen", async ({ page }) => {
    // Der Schalter `wahlabend` ist im Test-Backend aus, `/api/wahlen`
    // antwortet dann mit 404. Genau daran ist die Seite am 19.09.2026 in die
    // Fehlerfläche gelaufen, bevor die Einladung ihren Fehler selbst schluckte.
    stichwahlMock(page, [60]);
    await page.route("**/api/wahlen", (route) =>
      route.fulfill({ status: 404, contentType: "application/json", body: JSON.stringify({ detail: "aus" }) }));
    await page.goto("/wahlabend/stichwahl?probe=1");
    await expect(page.getByTestId("meldung")).toBeVisible();
    await expect(page.getByTestId("tippspiel-einladung")).toHaveCount(0);
  });
});
