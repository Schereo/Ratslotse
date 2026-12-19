/**
 * Auth flow: register → login → me endpoint → logout.
 */
import { createHmac } from "node:crypto";
import { test, expect } from "@playwright/test";
import { loginAdmin, ADMIN_EMAIL, ADMIN_PASSWORD } from "./helpers";

function baueMagicToken(userId: number, secret = "e2e-test-secret"): string {
  const b64 = (obj: object) => Buffer.from(JSON.stringify(obj)).toString("base64url");
  const kopf = b64({ alg: "HS256", typ: "JWT" });
  const nutzlast = b64({
    sub: String(userId),
    exp: Math.floor(Date.now() / 1000) + 3600,
    ver: 0,
    zweck: "magic",
  });
  const sig = createHmac("sha256", secret).update(`${kopf}.${nutzlast}`).digest("base64url");
  return `${kopf}.${nutzlast}.${sig}`;
}

test.describe("Auth", () => {
  // EIGENE, JEDES MAL NEUE ADRESSE — nicht ADMIN_EMAIL. Seit 09/2026 legt
  // `auth.setup.ts` die Identitäten der Suite vor dem ersten Test an, und
  // `admin@test.de` gehört dazu. Auf eine vorhandene Adresse antwortet die
  // Registrierung mit 409; die Seite bliebe stehen, und der Test scheiterte
  // als Zeitüberschreitung beim Warten auf die Weiterleitung — mit einer
  // Meldung, die nichts über die Ursache sagt.
  //
  // Der Test wird dadurch nicht schwächer: Geprüft ist, dass das Formular ein
  // NEUES Konto anlegt und danach weiterleitet. Dass diese Adresse kein Admin
  // wird, spielt hier keine Rolle — die Admin-Vergabe hängt an
  // `WEB_ADMIN_EMAIL` und wird an anderer Stelle geprüft.
  test("register creates an account and lands on link/dashboard", async ({ page }) => {
    const neu = `neu-${Date.now()}-${Math.floor(Math.random() * 1e4)}@example.org`;
    await page.goto("/register");
    await expect(page.getByText("Ratslotse")).toBeVisible();

    // Der Anzeigename ist Pflicht — ohne ihn weist der Server die
    // Registrierung ab (422).
    await page.locator("#display-name").fill("Testkonto");
    await page.locator("#email").fill(neu);
    await page.locator("#password").fill(ADMIN_PASSWORD);
    await page.getByRole("button", { name: "Konto erstellen" }).click();
    await page.waitForURL(/\/(link|dashboard)/, { timeout: 15_000 });

    await page.screenshot({ path: "test-results/screenshots/01-after-register.png", fullPage: true });
  });

  test("ohne Anzeigenamen legt das Formular kein Konto an", async ({ page }) => {
    // Der Name ist seit 09/2026 Pflicht. Zwei Sperren, beide geprüft: das
    // leere Feld fängt der Browser selbst ab (`required`, wie bei der
    // E-Mail), ein Feld aus lauter Leerzeichen kommt daran vorbei — das
    // fängt unsere eigene Prüfung. Die dritte Sperre sitzt im Backend und
    // steht in tests/test_backend_api.py.
    await page.goto("/register");
    await page.locator("#email").fill(`ohne-namen-${Date.now()}@example.org`);
    await page.locator("#password").fill(ADMIN_PASSWORD);
    await page.getByRole("button", { name: "Konto erstellen" }).click();
    await expect(page).toHaveURL(/\/register/);
    expect(await page.locator("#display-name")
      .evaluate((el: HTMLInputElement) => el.validity.valueMissing)).toBe(true);

    await page.locator("#display-name").fill("   ");
    await page.getByRole("button", { name: "Konto erstellen" }).click();
    await expect(page.getByText("Bitte trage deinen Namen ein.")).toBeVisible();
    await expect(page).toHaveURL(/\/register/);
  });

  test("login with wrong password shows error", async ({ page }) => {
    await page.goto("/login");
    await page.locator("#email").fill(ADMIN_EMAIL);
    await page.locator("#password").fill("wrongpassword");
    await page.getByRole("button", { name: "Anmelden", exact: true }).click();
    await expect(page.getByText(/E-Mail oder Passwort|fehlgeschlagen/i)).toBeVisible();
    await page.screenshot({ path: "test-results/screenshots/01-login-error.png", fullPage: true });
  });

  test("login with correct credentials lands on dashboard", async ({ page }) => {
    await loginAdmin(page);
    await expect(page).toHaveURL(/\/(link|dashboard)/);
    await page.screenshot({ path: "test-results/screenshots/01-after-login.png", fullPage: true });
  });

  test("password toggle reveals password text", async ({ page }) => {
    await page.goto("/login");
    const pwInput = page.locator("#password");
    await pwInput.fill("mysecret");
    await expect(pwInput).toHaveAttribute("type", "password");
    // Click the show/hide button
    await page.locator('button[aria-label*="anzeigen"]').first().click();
    await expect(page.locator("#password")).toHaveAttribute("type", "text");
    await expect(page.locator("#password")).toHaveValue("mysecret");
    await page.screenshot({ path: "test-results/screenshots/01-password-visible.png", fullPage: true });
  });

  // app/layout.tsx lädt /api/auth/me im HTML-Kopf vor. Das hilft nur, wenn der
  // spätere Abruf aus lib/api.ts die vorgeladene Antwort auch NIMMT — passen
  // Modus und Credentials nicht exakt, lädt der Browser stumm ein zweites Mal,
  // und die Vorladung kostet eine Anfrage, statt eine Netzlaufzeit zu sparen.
  test("/api/auth/me geht je Seitenaufruf genau einmal raus", async ({ page }) => {
    const zaehlen = () => {
      const typen: string[] = [];
      const mit = (r: { url(): string; resourceType(): string }) => {
        if (new URL(r.url()).pathname === "/api/auth/me") typen.push(r.resourceType());
      };
      page.on("request", mit);
      return { typen, fertig: () => page.off("request", mit) };
    };

    // Ohne Konto, auf einer öffentlichen Seite: gar nicht. Ohne Sitzungs-Cookie
    // kann die Antwort nur 401 sein; das Merk-Cookie des Proxys sagt es dem
    // Skript im Kopf (lib/gast-merker.ts), und die Konsole bleibt leer.
    let z = zaehlen();
    await page.goto("/impressum");
    await page.waitForLoadState("networkidle");
    z.fertig();
    expect(z.typen, "anonym").toHaveLength(0);

    // Angemeldet, in der App-Hülle.
    await loginAdmin(page);
    z = zaehlen();
    await page.goto("/bookmarks");
    await expect(page.getByRole("navigation").first()).toBeVisible();
    await page.waitForLoadState("networkidle");
    z.fertig();
    expect(z.typen, "angemeldet").toHaveLength(1);
  });

  test("logout clears session and redirects to login", async ({ page }) => {
    await loginAdmin(page);
    await page.getByRole("button", { name: "Abmelden" }).click();
    await page.waitForURL("/login");
    await page.screenshot({ path: "test-results/screenshots/01-after-logout.png", fullPage: true });
  });

  test("Anmeldelink aus Mail zeigt Bestätigungsdialog mit Countdown, Abbruch und automatischem Login", async ({ page }) => {
    const email = `mareike-${Date.now()}@example.org`;
    const reg = await page.request.post("/api/auth/register", {
      data: { email, password: ADMIN_PASSWORD, display_name: "Mareike Lotsen" },
    });
    expect(reg.status()).toBe(201);
    const created = (await reg.json()) as { id: number };
    await page.request.post("/api/onboarding/setup", { data: { step: 3, done: true } });
    await page.request.post("/api/auth/logout");
    await page.context().clearCookies();

    const token = baueMagicToken(created.id);
    let magicEinloesenAufrufe = 0;
    page.on("request", (req) => {
      if (req.method() === "POST" && new URL(req.url()).pathname === "/api/auth/magic") {
        magicEinloesenAufrufe += 1;
      }
    });

    // 1. Auf geschützter App-Seite: ml sofort weg, minimalistischer Dialog mit
    //    Countdown erscheint, noch kein Einlösen.
    await page.goto(`/topics?ml=${encodeURIComponent(token)}`);
    const dialog = page.getByRole("dialog");
    await expect(dialog).toBeVisible({ timeout: 10_000 });
    await expect(dialog.getByRole("heading", { name: "Als Mareike Lotsen anmelden?" })).toBeVisible();
    await expect(dialog).toContainText(email);
    await expect(dialog.getByRole("button", { name: /^Anmelden \(\d s\)$/ })).toBeVisible();
    expect(page.url()).not.toContain("ml=");
    expect(magicEinloesenAufrufe).toBe(0);

    // Abbrechen stoppt den Countdown: weiter abgemeldet, auf /login ohne Token.
    await dialog.getByRole("button", { name: "Abbrechen" }).click();
    await page.waitForURL(/\/login/, { timeout: 10_000 });
    await expect(dialog).toBeHidden();
    expect(page.url()).not.toContain("ml=");
    expect(magicEinloesenAufrufe).toBe(0);
    expect((await page.request.get("/api/auth/me")).status()).toBe(401);

    // 2. Auf /login?weiter=…ml=…: Sofort-Klick auf „Anmelden (… s)“ meldet direkt an.
    await page.goto(`/login?weiter=${encodeURIComponent(`/topics?ml=${token}`)}`);
    await expect(dialog).toBeVisible({ timeout: 10_000 });
    expect(page.url()).not.toContain("ml=");
    expect(magicEinloesenAufrufe).toBe(0);

    await dialog.getByRole("button", { name: /^Anmelden/ }).click();
    await page.waitForURL(/\/topics/, { timeout: 15_000 });
    expect(magicEinloesenAufrufe).toBe(1);
    expect((await page.request.get("/api/auth/me")).status()).toBe(200);

    // 3. Erneut abgemeldet auf /topics?ml=…: Nach Ablauf des sichtbaren Countdowns
    //    meldet der Dialog automatisch an.
    await page.request.post("/api/auth/logout");
    await page.context().clearCookies();

    await page.goto(`/topics?ml=${encodeURIComponent(token)}`);
    await expect(dialog).toBeVisible({ timeout: 10_000 });
    await expect(dialog.getByRole("button", { name: /^Anmelden \(\d s\)$/ })).toBeVisible();
    await expect.poll(() => magicEinloesenAufrufe, { timeout: 10_000 }).toBe(2);
    await expect(dialog).toBeHidden({ timeout: 10_000 });
    expect(page.url()).toMatch(/\/topics/);
    expect((await page.request.get("/api/auth/me")).status()).toBe(200);
  });
});
