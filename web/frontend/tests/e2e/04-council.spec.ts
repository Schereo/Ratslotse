/**
 * Der Rats-Bereich: Sitzungen, Tagesordnungen, Ortsbezug der Beschlüsse.
 *
 * ÜBERARBEITET am 03.09.2026. Die Datei prüfte eine Oberfläche von vorher:
 * eine Überschrift „Ratsinformationssystem" (die Reiter heißen heute
 * „Suche", „Sitzungen", „Analyse"; die Stadtkarte wohnt seit 09/2026 unter
 * „Mein Viertel"), einen Zeitraum „Kommend"
 * (heute „Anstehend") — und vor allem einen DIALOG für die Tagesordnung. Die
 * klappt seit dem Umbau in der Karte selbst auf, und `/council` beginnt nicht
 * mehr bei den Sitzungen, sondern bei der Suche.
 */
import { test, expect } from "@playwright/test";
import { zustandsDatei } from "./konten";
import { fetchInBrowser } from "./helpers";

const MOCK_SESSION = {
  ksinr: 42,
  committee: "Bauausschuss",
  session_date: "2026-07-15",
  session_time: "18:00",
  location: "Rathaus, Saal A",
  n_items: 3,
};

const MOCK_DETAIL = {
  ...MOCK_SESSION,
  agenda_items: [
    { item_number: "Ö 1", title: "Bebauungsplan Hafen", vorlage_nr: "2026/123", kvonr: null, is_public: 1 },
    { item_number: "Ö 2", title: "Radwegekonzept", vorlage_nr: null, kvonr: null, is_public: 1 },
    { item_number: "N 1", title: "Personalangelegenheit", vorlage_nr: null, kvonr: null, is_public: 0 },
  ],
  url: "https://ratsinfo.oldenburg.de/ksinr=42",
};

test.describe("Ratsinformationssystem", () => {
  test.use({ storageState: zustandsDatei("admin") });

  test.beforeEach(async ({ page }) => {
    await page.route("**/api/council/committees", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ committees: ["Bauausschuss", "Stadtentwicklungsausschuss"] }),
      }),
    );
    await page.route("**/api/council/sessions**", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        // `total` gehört dazu: Ohne es steht „undefined Sitzungen gefunden"
        // über der Liste und „NaN" in der Blätterleiste.
        body: JSON.stringify({ sessions: [MOCK_SESSION], count: 1, total: 1 }),
      }),
    );
  });

  test("der Sitzungs-Reiter zeigt Überschrift und Zeitraum", async ({ page }) => {
    await page.goto("/council?tab=sessions");
    await expect(page.getByRole("heading", { name: "Sitzungen" }).first()).toBeVisible();
    await expect(page.getByRole("button", { name: "Anstehend" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Vergangen", exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "Alle", exact: true })).toBeVisible();
    await page.screenshot({ path: "test-results/screenshots/04-council-page.png", fullPage: true });
  });

  test("ohne Reiter beginnt die Seite bei der Suche", async ({ page }) => {
    await page.goto("/council");
    await expect(page.getByRole("heading", { name: "Suche" }).first()).toBeVisible();
  });

  test("die Sitzungskarten kommen aus dem Backend", async ({ page }) => {
    await page.goto("/council?tab=sessions");
    const karte = page.locator("main button").filter({ hasText: "Bauausschuss" }).first();
    await expect(karte).toBeVisible();
    // Das Datum steht als Kalenderblatt (Monat + Tag), nicht mehr als
    // „15.07.2026"; die Uhrzeit daneben im Klartext.
    // „Jul" im DOM — die Großschreibung macht CSS, und `toContainText` liest
    // den Text, nicht das Aussehen.
    await expect(karte).toContainText("Jul");
    await expect(karte).toContainText("15");
    await expect(karte).toContainText("18:00 Uhr");
    await expect(karte).toContainText("3 TOPs");
    await page.screenshot({ path: "test-results/screenshots/04-council-sessions.png", fullPage: true });
  });

  test("ein Klick klappt die Tagesordnung in der Karte auf", async ({ page }) => {
    await page.route("**/api/council/session/42", (route) =>
      route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(MOCK_DETAIL) }),
    );

    await page.goto("/council?tab=sessions");
    await page.locator("main button", { hasText: "Bauausschuss" }).first().click();
    // Kein Dialog mehr: Die Tagesordnung erscheint IN der Karte, und der
    // Knopf wird zum Zuklappen.
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await expect(page.getByText("Bebauungsplan Hafen")).toBeVisible();
    await expect(page.getByText("nichtöffentlich")).toBeVisible();
    await expect(page.getByRole("button", { name: "Weniger anzeigen" })).toBeVisible();
    // animations: "disabled" fast-forwards the dialog fade/zoom so the capture
    // isn't taken mid-animation (which renders the content semi-transparent).
    await page.screenshot({ path: "test-results/screenshots/04-council-detail.png", fullPage: true, animations: "disabled" });
  });

  test("nur konkrete Unterpunkte bieten „Merken“ an", async ({ page }) => {
    await page.route("**/api/council/session/42", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          ...MOCK_DETAIL,
          agenda_items: [
            { item_number: "Ö 4", title: "Anträge der Fraktionen, Gruppen, Rats- und Ausschussmitglieder", vorlage_nr: null, kvonr: null, is_public: 1 },
            { item_number: "Ö 4.1", title: "Antrag: Mehr sichere Schulwege", vorlage_nr: "2026/401", kvonr: 401, is_public: 1 },
          ],
        }),
      }),
    );

    await page.goto("/council?tab=sessions");
    await page.locator("main button", { hasText: "Bauausschuss" }).first().click();
    const parent = page.locator("li", { hasText: "Anträge der Fraktionen" });
    const child = page.locator("li", { hasText: "Mehr sichere Schulwege" });
    await expect(parent.getByRole("button", { name: "Zur Merkliste hinzufügen" })).toHaveCount(0);
    await expect(child.getByRole("button", { name: "Zur Merkliste hinzufügen" })).toBeVisible();
  });

  /** Ein Link in die Sitzungsliste muss bei seinem Ziel ankommen.
   *
   *  MIT Bewegung, und das ist der ganze Punkt: Die Suite läuft sonst mit
   *  `reducedMotion: "reduce"`, die Tagesordnung steht dann sofort offen, und
   *  der Sprung trifft. Mit Bewegung fährt sie 300 ms lang auf — der Sprung
   *  zielte in dieser Zeit auf einen Kasten ohne Höhe und blieb am Kopf der
   *  Tagesordnung stehen (Tims Befund 06.12.2026, aus „Mein Viertel“). */
  test.describe("Links in die Sitzungsliste (mit Bewegung)", () => {
    test.use({ reducedMotion: "no-preference" });

    const SITZUNGEN = Array.from({ length: 8 }, (_, i) => ({
      ...MOCK_SESSION, ksinr: 40 + i, committee: i === 2 ? "Bauausschuss" : `Ausschuss ${i + 1}`, n_items: 30,
    }));
    const LANG = {
      ...MOCK_DETAIL, n_items: 30,
      agenda_items: Array.from({ length: 30 }, (_, i) => ({
        item_number: `Ö ${i + 1}`, title: `Tagesordnungspunkt ${i + 1}`, vorlage_nr: null, kvonr: null, is_public: 1,
      })),
    };

    test.beforeEach(async ({ page }) => {
      await page.route("**/api/council/sessions**", (route) =>
        route.fulfill({ json: { sessions: SITZUNGEN, count: SITZUNGEN.length, total: SITZUNGEN.length } }));
      await page.route(/\/api\/council\/session\/\d+$/, (route) => {
        const ksinr = Number(route.request().url().split("/").pop());
        return route.fulfill({ json: { ...LANG, ksinr } });
      });
    });

    test("mit Punkt: die Zeile steht im Bild und ist markiert", async ({ page }) => {
      await page.goto("/council?tab=sessions&ksinr=42&top=%C3%96%2025");
      const zeile = page.locator('[id="top-42-Ö_25"]');
      await expect(zeile).toHaveClass(/ring-primary/);
      await expect(zeile).toBeInViewport({ ratio: 1 });
      // … und bleibt dort: Die Seite darf nach der Ankunft nicht weiterrollen.
      await page.waitForTimeout(800);
      await expect(zeile).toBeInViewport({ ratio: 1 });
    });

    test("ohne Punkt: der Kopf der Sitzung steht im Bild, der Ring geht wieder aus", async ({ page }) => {
      await page.goto("/council?tab=sessions&ksinr=47");
      const karte = page.locator("#session-47");
      await expect(karte.getByText("Tagesordnungspunkt 1", { exact: true })).toBeInViewport();
      await expect(karte.getByRole("button", { name: /Ausschuss 8/ }).first()).toBeInViewport();
      await expect(karte).not.toHaveClass(/ring-primary/);
    });

    test("der Punkt fehlt in der Tagesordnung: es geht an den Kopf der Sitzung", async ({ page }) => {
      await page.goto("/council?tab=sessions&ksinr=47&top=%C3%96%2099");
      await expect(page.locator("#session-47").getByText("Tagesordnungspunkt 1", { exact: true })).toBeInViewport();
    });
  });

  test("ein Wechsel des Zeitraums lädt neu", async ({ page }) => {
    let callCount = 0;
    await page.route("**/api/council/sessions**", (route) => {
      callCount++;
      route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ sessions: [], count: 0, total: 0 }) });
    });

    await page.goto("/council?tab=sessions");
    // `exact`: Bei leerer Liste zeigt die Seite zusätzlich „Vergangene
    // Sitzungen ansehen“. Ohne `exact` trifft „Vergangen“ als Teilwort beide
    // Knöpfe, sobald der Leerzustand vor dem Klick steht — der Test war
    // deshalb je nach Timing rot (29.11.2026: #1990 und #2013).
    await page.getByRole("button", { name: "Vergangen", exact: true }).click();
    await page.waitForTimeout(500);
    expect(callCount).toBeGreaterThanOrEqual(2);
    await page.screenshot({ path: "test-results/screenshots/04-council-scope-switch.png", fullPage: true });
  });

  test("Beschlüsse lassen sich nach Ortsbezug filtern", async ({ page }) => {
    await page.route("**/api/council/fields", (route) =>
      route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ fields: [] }) }),
    );
    await page.route("**/api/council/districts", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        // `place_id` ist der Wert, mit dem gefiltert wird — der Name ist nur
        // die Beschriftung. Ohne ihn wählt der Klick nichts aus, und die
        // Abfrage geht unverändert wieder heraus.
        body: JSON.stringify({
          districts: [{
            place_id: "kreyenbrueck", name: "Kreyenbrück", kind: "district",
            kind_label: "Stadtteil", parent_ids: [],
            count: 2, vote_count: 1, report_count: 1,
          }],
        }),
      }),
    );
    let requestedDistrict = "";
    await page.route("**/api/council/decisions**", (route) => {
      requestedDistrict = new URL(route.request().url()).searchParams.get("district") ?? "";
      const decision = {
        id: 11, ksinr: 42, kind: "decision", parent_item: null, item_number: "5",
        title: "Widmung Klingenbergplatz", beschluss: "Die Erweiterungsfläche wird gewidmet.",
        outcome: "accepted", vote: null, gegenstimmen: null, enthaltungen: null,
        factions: [], parties: [], vorlage_nr: null, raw_result: null,
        committee: "Bauausschuss", session_date: "2026-07-15", protocol_url: null,
        policy_field: null, policy_tags: [], summary: null, amount_eur: null,
        location_matches: requestedDistrict ? [{
          name: "Klingenbergplatz", stadtteil: "Kreyenbrück", source: "title",
          evidence: "Widmung Klingenbergplatz", method: "regex", confidence: 0.98,
        }] : [],
      };
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ total: 1, decisions: [decision] }),
      });
    });

    await page.goto("/council?tab=decisions");
    await page.getByRole("button", { name: "Ortsbezug" }).click();
    await page.getByRole("button", { name: "Kreyenbrück (2)" }).click();

    await expect.poll(() => requestedDistrict).toBe("kreyenbrueck");
    await expect(page).toHaveURL(/district=kreyenbrueck/);
    await expect(page.getByText("Ortsbezug:", { exact: true })).toBeVisible();
    await expect(page.getByText("Fundstelle: „Widmung Klingenbergplatz“")).toBeVisible();
  });
});

/** Die geteilte Sitzung — sie muss OHNE Konto aufgehen.
 *
 *  Bewusst ein eigener Block OHNE `test.use({ storageState })`: Genau das ist
 *  der Fall, den ein weitergereichter Link auslöst, und genau der ging vorher
 *  in der Anmeldewand unter. Steht hier eines Tages wieder ein Login-Formular,
 *  ist der Teilen-Knopf wertlos geworden, ohne dass es sonst jemand merkt.
 */
test.describe("Geteilte Sitzung ohne Konto", () => {
  test.beforeEach(async ({ page }) => {
    // Die Sitzung 42 gibt es nur gestubbt — im Browser (s. `fetchInBrowser`).
    await fetchInBrowser(page);
    await page.route("**/api/council/session/42", (route) =>
      route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(MOCK_DETAIL) }),
    );
  });

  test("zeigt Gremium und Tagesordnung statt der Anmeldung", async ({ page }) => {
    await page.goto("/council/sitzung?ksinr=42");
    await expect(page.getByRole("heading", { name: "Bau", exact: true })).toBeVisible();
    await expect(page.getByText("Bauausschuss", { exact: true })).toBeVisible();
    await expect(page.getByText("Bebauungsplan Hafen")).toBeVisible();
    await expect(page.getByRole("button", { name: "Sitzung teilen" })).toBeVisible();
    // Der Weg ins Konto steht am Fuß der Seite, nicht davor.
    await expect(page.getByRole("link", { name: "Kostenlos registrieren" })).toBeVisible();
    await expect(page.locator("#password")).toHaveCount(0);
  });


  test("Sitzungskopf bleibt mit langen Angaben und großer Schrift mobil lesbar", async ({ page }) => {
    const committee = "Ausschuss für Wirtschaftsförderung, Digitalisierung und internationale Zusammenarbeit";
    const location = "Alte Fleiwa, Industriestraße 1d, Sitzungssaal 1/2";
    await page.route("**/api/council/session/42", route => route.fulfill({ json: { ...MOCK_DETAIL, committee, location } }));
    await page.setViewportSize({ width: 320, height: 844 });
    await page.goto("/council/sitzung?ksinr=42");
    await expect(page.getByRole("heading", { name: "Wirtschaft & Digitales", exact: true })).toBeVisible();
    await page.addStyleTag({ content: "html { font-size: 200% !important; }" });
    const header = page.locator('header[aria-labelledby="sitzung-titel"]');
    await expect(header.getByText(committee, { exact: true })).toBeVisible();
    await expect(header.getByText(location, { exact: true })).toBeVisible();
    await expect.poll(() => header.evaluate(el => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(1);
    const actions = header.getByRole("group", { name: "Aktionen zur Sitzung" });
    for (const action of await actions.locator("button, a").all()) {
      const box = await action.boundingBox();
      expect(box?.height).toBeGreaterThanOrEqual(44);
      expect(box!.x + box!.width).toBeLessThanOrEqual(320);
    }
    await expect(actions.getByRole("link", { name: "Ratsinfo" })).toHaveAttribute("href", /__ksinr=42/);
    await expect(actions.getByRole("button", { name: "Zur Merkliste hinzufügen" })).toHaveCount(0);
  });

  test("hebt den geteilten Tagesordnungspunkt hervor", async ({ page }) => {
    await page.goto("/council/sitzung?ksinr=42&top=%C3%96%202");
    const zeile = page.locator("li", { hasText: "Radwegekonzept" }).first();
    // Die Markierung bleibt hier stehen (anders als der kurze Blitz in der
    // Liste) — sie ist der Grund, warum die Seite offen ist.
    await expect(zeile).toHaveClass(/ring-primary/, { timeout: 10_000 });
  });
});
