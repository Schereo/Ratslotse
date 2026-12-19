/**
 * Der Wahlabend (`/wahlabend`) — ohne Konto und ohne Feature-Schalter im Server.
 *
 * Die Seite hängt an zwei Antworten: `/api/app-config` sagt, ob der Schalter
 * `wahlabend` an ist, und `/api/wahlabend` liefert alles Gerechnete. Beide
 * werden hier gemockt. Das ist kein Bequemlichkeits-Mock, sondern der einzige
 * Weg, der in der CI trägt: Dort ist `FEATURE_FLAGS` leer (der Schalter also
 * aus) UND die Ratsdatenbank leer — ein Test gegen den echten Endpunkt wäre
 * blind, und ein Test, der den Votemanager der Stadt abfragt, wäre es
 * abwechselnd.
 *
 * Die Zahlen in `fixtures/wahlabend-probe.json` sind die Generalprobe des
 * Backends (`app.election.service.probe(60)`): Stimmen von 2021, Listen und
 * Namen von 2026, 60 von 133 Wahlbezirken ausgezählt, Phase „counting".
 * Erzeugt mit:
 *
 *     cd web/backend && ../../.venv/bin/python -c "import json; \
 *       from app.election import service; print(json.dumps(service.probe(60), ensure_ascii=False))" \
 *       > ../frontend/tests/e2e/fixtures/wahlabend-probe.json
 */
import { readFileSync } from "node:fs";
import path from "node:path";
import { expect, test, type Page } from "@playwright/test";

const PROBE = JSON.parse(
  readFileSync(path.join(__dirname, "fixtures", "wahlabend-probe.json"), "utf8"),
);
/** Dieselbe Probe als Kandidaten-Rangliste (`candidates.ranking(service.probe(60))`). */
const KANDIDATEN = JSON.parse(
  readFileSync(path.join(__dirname, "fixtures", "wahlabend-kandidaten-probe.json"), "utf8"),
);
/** Und als EINE aufgefaltete Kandidatur (`/api/wahlabend/kandidat`). */
const KANDIDAT = JSON.parse(
  readFileSync(path.join(__dirname, "fixtures", "wahlabend-kandidat-probe.json"), "utf8"),
);
/** Und als Wahlbezirke (`service.districts(reg, probe_snapshot(…, 60), "probe")`). */
const BEZIRKE = JSON.parse(
  readFileSync(path.join(__dirname, "fixtures", "wahlbezirke-probe.json"), "utf8"),
);
/** Die Bezirks-Rangliste für Volt (`wahlabend_wahlbezirke_rangliste(party="volt", …, counted=60)`). */
const RANGLISTE = JSON.parse(
  readFileSync(path.join(__dirname, "fixtures", "wahlbezirke-rangliste-probe.json"), "utf8"),
);

/** `/api/app-config` mit genau den Schaltern, die dieser Test sehen will.
 *  `min_build` und `note` gehören dazu — es ist derselbe Endpunkt, den die
 *  native App vor allem anderen abfragt. */
async function appConfig(page: Page, features: string[]) {
  await page.route("**/api/app-config", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ min_build: 0, note: null, features }),
    }),
  );
}

/** `/api/wahlabend` samt Query (`?probe=`, `?counted=`, `?liste=` bleibt im
 *  Browser). Gibt einen Zähler zurück — für den Fall, in dem die Seite gar
 *  nicht fragen DARF. */
function wahlabendMock(page: Page) {
  const zaehler = { rufe: 0 };
  page.route("**/api/wahlabend*", (route) => {
    zaehler.rufe += 1;
    return route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(PROBE),
    });
  });
  // Später registriert = zuerst gefragt: Die Unterpfade bekommen ihre eigene
  // Antwort, alles andere unter /api/wahlabend die Tafel.
  page.route("**/api/wahlabend/wahlbezirke*", (route) => {
    zaehler.rufe += 1;
    return route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(BEZIRKE),
    });
  });
  page.route("**/api/wahlabend/kandidat?*", (route) => {
    zaehler.rufe += 1;
    return route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(KANDIDAT),
    });
  });
  page.route("**/api/wahlabend/kandidaten*", (route) => {
    zaehler.rufe += 1;
    return route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(KANDIDATEN),
    });
  });
  // Nach den Wahlbezirken registriert, damit der Unterpfad gewinnt.
  page.route("**/api/wahlabend/wahlbezirke/rangliste*", (route) => {
    zaehler.rufe += 1;
    return route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(RANGLISTE),
    });
  });
  return zaehler;
}

test.describe("Schalter aus", () => {
  test("die Seite sagt Bescheid, und der 404 bleibt eine einzige Frage", async ({ page }) => {
    await appConfig(page, []);
    // So antwortet das Backend bei ausgeschaltetem Schalter
    // (`routers/wahlabend._frei`) — und zwar, BEVOR es den Votemanager der
    // Stadt fragt. Eine versehentlich geöffnete Seite erreicht ihn also nicht.
    const zaehler = { rufe: 0 };
    await page.route("**/api/wahlabend*", (route) => {
      zaehler.rufe += 1;
      return route.fulfill({
        status: 404,
        contentType: "application/json",
        body: JSON.stringify({ detail: "Der Wahlabend ist noch nicht freigeschaltet." }),
      });
    });
    await page.clock.install();

    await page.goto("/wahlabend");
    await expect(
      page.getByRole("heading", { name: /noch nicht freigeschaltet/ }),
    ).toBeVisible();

    // Bis 11/2026 hing der Abruf an `enabled: schalterAn` und wartete damit
    // eine Netzrunde auf `/api/app-config`. Jetzt startet er gleichzeitig; bei
    // ausgeschaltetem Schalter ist das genau EIN 404 — keine Wiederholung,
    // kein Minutentakt und keine Fehlerfläche.
    await page.clock.fastForward(65_000);
    await page.clock.fastForward(65_000);
    await page.waitForTimeout(500);
    expect(zaehler.rufe, "/api/wahlabend fragt nach dem 404 weiter").toBeLessThanOrEqual(1);
    await expect(page.getByText(/Gerade keine Zahlen/)).toHaveCount(0);

    // Und nichts von der Tafel steht da.
    await expect(page.getByText(/Wahlbezirken ausgez/)).toHaveCount(0);
  });
});

test.describe("Schalter an: die Generalprobe", () => {
  test.beforeEach(async ({ page }) => {
    await appConfig(page, ["wahlabend"]);
    wahlabendMock(page);
  });

  test("die Anzeigetafel nennt den Auszählungsstand", async ({ page }) => {
    await page.goto("/wahlabend");
    await expect(page.getByText("60 von 133 Wahlbezirken ausgezählt")).toBeVisible();
    // Die Generalprobe sagt selbst, dass sie eine ist — sonst liest jemand die
    // Zahlen von 2021 als Ergebnis.
    await expect(page.getByText(/Generalprobe/).first()).toBeVisible();
  });

  test("die Listen-Tafel steht nach Stimmen sortiert", async ({ page }) => {
    await page.goto("/wahlabend");
    const tafel = page
      .locator("section")
      .filter({ has: page.getByRole("heading", { name: "Alle Listen stadtweit" }) });
    const zeilen = tafel.locator("ol > li");
    await expect(zeilen.nth(0)).toContainText("Grüne");
    await expect(zeilen.nth(1)).toContainText("SPD");
    await expect(zeilen.nth(2)).toContainText("CDU");
  });

  test("eine Liste antippen zeigt sechs Wahlbereiche mit Kandidat*innen", async ({ page }) => {
    await page.goto("/wahlabend");

    // Die Wahlbereiche liegen hinter dem zweiten Reiter; ohne Auswahl steht
    // dort nichts — die Karten kommen erst mit der Liste.
    await page.getByRole("tab", { name: "Wahlbereiche" }).click();
    await expect(page.getByRole("article")).toHaveCount(0);

    const wahl = page
      .locator("section")
      .filter({ has: page.getByRole("heading", { name: "Eine Liste, sechs Wahlbereiche" }) });
    await wahl.getByRole("button", { name: "Volt", exact: true }).click();

    // Sechs Wahlbereiche, egal ob die Liste überall antritt.
    await expect(page.getByRole("article")).toHaveCount(6);
    const wahlbereichI = page
      .getByRole("article")
      .filter({ has: page.getByRole("heading", { name: "Stadtmitte Nord" }) });
    await expect(wahlbereichI).toBeVisible();
    // Der Name steht in der Karte, nicht bloß irgendwo auf der Seite: Die
    // ausklappbare Sitzliste ganz unten führt ihn auch.
    await expect(wahlbereichI.getByText("Schilling, Daniel")).toBeVisible();

    // Die Auswahl gehört in die Adresse: Nur so lässt sich ein Wahlbereich
    // weiterreichen, und nur so überlebt sie ein Neuladen.
    await expect(page).toHaveURL(/[?&]liste=volt/);
    await expect(page).toHaveURL(/[?&]ansicht=bereiche/);
  });

  test("die Karte zeigt die sechs Wahlbereiche — und ein Wahlbereich öffnet seine Wahlbezirke", async ({ page }) => {
    await page.goto("/wahlabend?ansicht=bereiche&liste=volt");
    const karte = page.getByRole("img", { name: "Karte von Oldenburg" });
    await expect(karte).toBeVisible();
    // Sechs Flächen, sechs römische Ziffern (jede zweimal im SVG: Halo + Schrift).
    await expect(karte.locator("path")).toHaveCount(6);
    await expect(karte.getByText("IV", { exact: true }).first()).toBeVisible();

    // Einen Wahlbereich antippen: nur SEINE Wahlbezirke, groß — die
    // Geometrie und die zweite Antwort kommen erst jetzt. `force`, weil sich
    // die Rechtecke um zwei Polygone überschneiden, auch wenn die Flächen es
    // nicht tun.
    await karte.locator("path").first().click({ force: true });
    await expect(page.getByRole("heading", { name: /^Wahlbereich [IVX]+ · / })).toBeVisible();
    // Die Geometrie kommt nach dem Antippen — `count()` wartet nicht von
    // selbst, `expect.poll` tut es.
    await expect.poll(() => karte.locator("path").count()).toBeGreaterThan(6);
    expect(await karte.locator("path").count()).toBeLessThan(91);

    // „Ganze Stadt": alle 91 Urnenbezirke.
    await page.getByRole("button", { name: "Ganze Stadt" }).click();
    await expect(karte.locator("path")).toHaveCount(91);

    // Ein Wahlbezirk antippen zeigt sein Ergebnis.
    await karte.locator("path").first().click({ force: true });
    // Die Tafel des Wahllokals steht da — mit seinen gültigen Stimmen.
    await expect(page.getByText(/gültige Stimmen/)).toBeVisible();

    // Und zurück zu den sechs.
    await page.getByRole("button", { name: "Wahlbereiche" }).first().click();
    await expect(karte.locator("path")).toHaveCount(6);
  });

  test("die Rangliste unter der Karte nennt jeden Wahlbezirk der Liste mit Rang — die Briefwahl mit ihrem Wahlbereich", async ({ page }) => {
    await page.goto("/wahlabend?ansicht=bereiche&liste=volt");
    const liste = page.getByTestId("bezirks-rangliste");
    await expect(liste).toContainText("Volt in allen Wahlbezirken der Stadt");
    await expect(liste).toContainText("60 von 133 Bezirken gezählt");
    // 133 Zeilen, die erste trägt Rang 1 und den stärksten Anteil der Abschrift.
    await expect(liste.locator("ol > li")).toHaveCount(133);
    await expect(liste.locator("ol > li").first()).toContainText(RANGLISTE.rows[0].name);
    await expect(liste.locator("ol > li").first()).toContainText("1");
    // Die Briefwahl steht dazwischen und nennt ihren Wahlbereich ausdrücklich.
    await expect(liste.locator("ol > li").filter({ hasText: "Briefwahl" }).first().locator("[data-postal]")).toHaveText(/WB [IVX]+/);
    // Eine Zeile antippen holt die Karte in die Bezirke und wählt den Bezirk.
    await liste.locator("ol > li").first().getByRole("button").click();
    const karte = page.getByRole("img", { name: "Karte von Oldenburg" });
    await expect.poll(() => karte.locator("path").count()).toBe(91);
    await expect(page.getByText(/gültige Stimmen/)).toBeVisible();
  });

  test("der Wahlbezirk filtert die Rangliste auf ein Wahllokal", async ({ page }) => {
    await page.goto("/wahlabend?ansicht=kandidaten");
    const wahl = page.getByLabel("Wahlbezirk", { exact: true });
    await expect(wahl).toBeVisible();
    // Ohne Auswahl steht die ganze Stadt da, und jede Zeile nennt ihre
    // Hochburg — den Wahlbezirk, in dem diese Kandidatur am stärksten war.
    await expect(page.getByText(`${KANDIDATEN.total} Kandidaturen`)).toBeVisible();
    const hochburg = KANDIDATEN.rows.find((z: { top_district: number | null }) => z.top_district !== null);
    // In der TABELLE, nicht im Auswahlfeld: Dort steht derselbe Name als
    // `<option>` und ist unsichtbar.
    if (hochburg) await expect(page.locator("table").getByText(hochburg.top_district_name).first()).toBeVisible();

    // Ein Wahllokal wählen: weniger Kandidaturen, und die Adresse merkt es sich.
    const erster = KANDIDATEN.districts.find((b: { postal: boolean }) => !b.postal);
    await wahl.selectOption(String(erster.number));
    await expect(page).toHaveURL(new RegExp(`[?&]bezirk=${erster.number}`));
  });

  test("ein Name faltet alle Wahlbezirke dieser einen Kandidatur auf", async ({ page }) => {
    await page.goto("/wahlabend?ansicht=kandidaten");
    const name = KANDIDAT.name;
    const griff = page.locator("table").getByRole("button", { name: new RegExp(name) }).first();
    await expect(griff).toHaveAttribute("aria-expanded", "false");

    // Erst beim Aufklappen wird geholt — 383 Zeilen auf Vorrat wären 383 Abrufe.
    await expect(page.getByText(/Wo die Stimmen herkamen/i)).toHaveCount(0);
    await griff.click();
    await expect(griff).toHaveAttribute("aria-expanded", "true");
    await expect(page.getByText(/Wo die Stimmen herkamen/i).first()).toBeVisible();

    // Jeder Wahlbezirk des Wahlbereichs steht da, stärkster zuerst.
    const tafel = page.locator("table li");
    await expect.poll(() => tafel.count()).toBe(KANDIDAT.districts.length);
    await expect(tafel.first()).toContainText(KANDIDAT.districts[0].name);

    // Und ein zweiter Klick klappt wieder zu.
    await griff.click();
    await expect(page.getByText(/Wo die Stimmen herkamen/i)).toHaveCount(0);
  });

  test("die Kandidaten-Rangliste kommt vom Server, mit stadtweitem Rang", async ({ page }) => {
    await page.goto("/wahlabend?ansicht=kandidaten");
    const reiter = page.getByRole("tab", { name: "Kandidat*innen" });
    await expect(reiter).toHaveAttribute("aria-selected", "true");
    await expect(page.getByRole("heading", { name: "Alle Kandidat*innen nach Personenstimmen" })).toBeVisible();
    // Die Seite zeigt, was der Server schickt — Platz 1 der Probe steht oben,
    // mit seinem Rang. (Auf 1280 px ist es die Tabelle, darunter die Liste;
    // der Name steht in beiden genau einmal sichtbar.)
    const erster = KANDIDATEN.rows[0];
    await expect(page.getByText(erster.name).first()).toBeVisible();
    await expect(page.getByText(`${KANDIDATEN.total} Kandidaturen`)).toBeVisible();
    // Ein Filter wandert in die Adresse — die Rangliste selbst holt der Server.
    await page.getByRole("button", { name: "Volt", exact: true }).first().click();
    await expect(page).toHaveURL(/[?&]kliste=volt/);
  });
});

/**
 * Mobil (390 px): Die Seite scrollt nicht seitwärts.
 *
 * Dieselbe Zusage und dieselbe Messung wie in `14-layout.spec.ts` — dort für
 * die Seiten ohne Mock, hier für den Wahlabend MIT Zahlen: Erst mit den
 * Wahlbereich-Karten und dem Sitzband steht überhaupt etwas auf der Seite,
 * das zu breit werden könnte.
 */
test.describe("Handy (390px): der Wahlabend bleibt in der Breite", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  /** Um wie viel ist die Seite breiter als das Fenster? 0 = gar nicht. */
  async function ueberbreite(page: Page): Promise<number> {
    return page.evaluate(() => {
      const d = document.documentElement;
      return Math.max(0, d.scrollWidth - d.clientWidth);
    });
  }

  /** Die Elemente, die über den rechten Rand hinausragen — für die Meldung.
   *  Ein Element DARF überstehen, wenn es oder ein Vorfahr selbst scrollt. */
  async function ueberstehende(page: Page): Promise<string[]> {
    return page.evaluate(() => {
      const breite = document.documentElement.clientWidth;
      const aus: string[] = [];
      for (const el of Array.from(document.querySelectorAll("body *"))) {
        const r = el.getBoundingClientRect();
        if (r.width === 0 || r.height === 0) continue;
        let scrollt = false;
        for (let p: Element | null = el; p; p = p.parentElement) {
          const s = getComputedStyle(p);
          if (s.overflowX === "auto" || s.overflowX === "scroll" || s.overflowX === "hidden") {
            scrollt = true;
            break;
          }
        }
        if (scrollt) continue;
        if (r.right > breite + 1) {
          const kurz =
            el.tagName.toLowerCase() +
            (el.className && typeof el.className === "string"
              ? "." + el.className.split(/\s+/).slice(0, 3).join(".")
              : "");
          aus.push(`${kurz} (bis ${Math.round(r.right)}px, Fenster ${breite}px)`);
        }
      }
      return aus.slice(0, 5);
    });
  }

  test.beforeEach(async ({ page }) => {
    await appConfig(page, ["wahlabend"]);
    wahlabendMock(page);
  });

  for (const pfad of ["/wahlabend", "/wahlabend?liste=volt"]) {
    test(`${pfad} bleibt in der Breite`, async ({ page }) => {
      await page.goto(pfad, { waitUntil: "networkidle" });
      await expect(page.getByText("60 von 133 Wahlbezirken ausgezählt")).toBeVisible();
      const zuviel = await ueberbreite(page);
      expect(
        zuviel,
        `${pfad} ist ${zuviel}px zu breit. Schuldige:\n  ` +
          (await ueberstehende(page)).join("\n  "),
      ).toBeLessThanOrEqual(1);
    });
  }
});
