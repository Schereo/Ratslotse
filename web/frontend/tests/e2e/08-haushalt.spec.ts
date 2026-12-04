/**
 * Der Haushalts-Bereich: fünfzehn Seiten, seit 12/2026 öffentlich.
 *
 * Bis dahin hing er am Recht `budget` (zuletzt über die Standardrolle jedes
 * Kontos). Seit Tims Entscheidung vom 04.12.2026 ist er wie Beschlüsse und
 * Sitzungen auch ohne Konto lesbar — die App verlinkt ihn, und im Browser ist
 * man dort meist nicht angemeldet.
 *
 * Geprüft wird deshalb der härtere Fall: jede Seite OHNE Konto. Dafür müssen
 * drei Stellen zusammenpassen — die offenen Endpunkte
 * (`tests/test_endpunkt_schutz.py`), die Liste `lib/public-routes.ts` (sonst
 * leitet die Hülle zur Anmeldung um) und das Layout ohne Gate.
 */
import { expect, test } from "@playwright/test";
import { zustandsDatei } from "./konten";


/** Was `app/(app)/not-found.tsx` zeigt. */
const NICHT_GEFUNDEN = /Diesen Inhalt finde ich nicht/i;

/** Alle zwanzig Seiten des Bereichs. Kommt eine dazu, gehört sie hierher —
 *  sonst ist sie die erste, die niemand je aufgerufen hat. */
const SEITEN = [
  "/haushalt",
  "/haushalt/bereich",
  "/haushalt/einnahmen",
  "/haushalt/investitionen",
  "/haushalt/konzern",
  "/haushalt/labor",
  "/haushalt/mitreden",
  "/haushalt/personal",
  "/haushalt/pflicht",
  "/haushalt/plan-ist",
  "/haushalt/produkte",
  "/haushalt/pruefung",
  "/haushalt/schulden",
  "/haushalt/steuer",
  "/haushalt/vergleich",
];

test.describe("Mit Konto", () => {
  test.use({ storageState: zustandsDatei("nutzerin") });

  test("die Navigation führt hin, und die Übersicht geht auf", async ({ page }) => {
    await page.goto("/dashboard");
    await expect(page.getByRole("link", { name: /Haushalt/ }).first()).toBeVisible();
    await page.goto("/haushalt");
    await expect(page.getByText(NICHT_GEFUNDEN)).toHaveCount(0);
  });
});

test.describe("Ohne Konto", () => {
  test.use({ storageState: { cookies: [], origins: [] } });

  // Jede der zwanzig Seiten muss aufgehen. Ohne Daten (in der CI ist die
  // Ratsdatenbank leer) zeigen sie ihren Leerzustand — das ist richtig so.
  // Was NICHT vorkommen darf: ein 404, die Anmeldung, ein weißer Bildschirm
  // oder ein Absturz.
  for (const pfad of SEITEN) {
    test(`${pfad} geht auf`, async ({ page }) => {
      const fehler: string[] = [];
      page.on("pageerror", (e) => fehler.push(e.message));
      await page.goto(pfad);
      await expect(page.getByText(NICHT_GEFUNDEN)).toHaveCount(0);
      // Und wirklich etwas gerendert. Bewusst KEINE Überschrift verlangt:
      // Nicht jede der zwanzig Seiten trägt eine, wenn die Ratsdaten leer sind
      // (in der CI der Normalfall) — dann steht dort ein Leerzustand, und das
      // ist richtig so. Was hier zählt: Der Rahmen steht und nichts ist
      // abgestürzt.
      await expect(page.locator("main")).not.toBeEmpty({ timeout: 15_000 });
      await expect(page).toHaveURL(new RegExp(`${pfad}$`));
      expect(fehler, `JavaScript-Fehler auf ${pfad}`).toEqual([]);
    });
  }
});
