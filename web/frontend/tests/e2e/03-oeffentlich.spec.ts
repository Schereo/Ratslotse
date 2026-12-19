/**
 * Was ohne Konto erreichbar sein muss — und was nicht.
 *
 * Teilen ist die Kernhandlung der App. Wer einen weitergereichten Link öffnet
 * und zuerst das Registrierungsformular sieht, ist weg, bevor er weiß, worum
 * es geht. Die andere Richtung ist genauso wichtig: Alles Persönliche
 * (Dashboard, eigene Themen, Merkliste) darf ohne Anmeldung NICHT aufgehen.
 *
 * Diese Datei prüft beide Richtungen — ohne jede Anmeldung.
 */
import { expect, test } from "@playwright/test";

/** Rechtliches und Hilfe. Ohne diese Seiten kommt die App nicht in den
 *  App Store (Richtlinie 1.5 verlangt eine erreichbare Support-Adresse). */
const RECHTLICHES = [
  { pfad: "/impressum", ueberschrift: /Impressum/ },
  { pfad: "/datenschutz", ueberschrift: /Datenschutzerkl/ },
  { pfad: "/barrierefreiheit", ueberschrift: /Barrierefreiheit/ },
  { pfad: "/hilfe", ueberschrift: /Hilfe/ },
  { pfad: "/changelog", ueberschrift: /Changelog/ },
];

test.describe("Ohne Konto lesbar", () => {
  test("die Startseite wirbt und führt zur Registrierung", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 1 })).toContainText(/Rat/);
    await page.getByRole("link", { name: /Kostenlos registrieren/ }).first().click();
    await expect(page).toHaveURL(/\/register/);
  });

  for (const { pfad, ueberschrift } of RECHTLICHES) {
    test(`${pfad} steht ohne Anmeldung`, async ({ page }) => {
      const antwort = await page.goto(pfad);
      expect(antwort?.status(), `${pfad} antwortet nicht mit 200`).toBeLessThan(400);
      await expect(page.getByRole("heading", { name: ueberschrift }).first()).toBeVisible();
      // Kein Anmeldeformular davor — genau das war der Fehler, gegen den
      // `lib/public-routes.ts` gebaut wurde.
      await expect(page).not.toHaveURL(/\/login/);
    });
  }

  // Die Pfade aus `lib/OEFFENTLICHE_PFADE`. Ohne Daten zeigen sie einen
  // Leer- oder Nicht-gefunden-Zustand — das ist in Ordnung. NICHT in Ordnung
  // wäre die Anmeldewand: Dann ist jeder Teilen-Knopf wertlos.
  //
  // (Die Sitzungsseite MIT Inhalt prüft `04-council.spec.ts`; hier geht es um
  // die Grenze selbst, für alle vier auf einmal.)
  for (const pfad of [
    "/council/decision?id=1",
    "/council/sitzung?ksinr=1",
    "/council/thema?slug=radverkehr",
    "/council/person?slug=jemand",
    "/council/archiv",
    "/suche?q=Radweg",
  ]) {
    test(`${pfad} zeigt keine Anmeldewand`, async ({ page }) => {
      const unerlaubte401: string[] = [];
      page.on("response", (res) => {
        if (res.status() === 401 && !res.url().includes("/api/auth/")) {
          unerlaubte401.push(`${res.request().method()} ${res.url()}`);
        }
      });
      await page.goto(pfad);
      // Wait briefly: a redirect or session toast would appear after mount.
      await page.waitForTimeout(1500);
      await expect(page).not.toHaveURL(/\/login/);
      await expect(page.locator("#password")).toHaveCount(0);
      await expect(page.getByText(/Sitzung abgelaufen/)).toHaveCount(0);
      expect(unerlaubte401, `${pfad} löst als Gast 401 außerhalb /auth/ aus`).toEqual([]);
    });
  }

  test("eine öffentliche Themenseite zeigt als Gast keine Sitzungsmeldung", async ({ page, context, baseURL }) => {
    // Against an empty CI database, /council/thema?slug=… returns 404 on the
    // server for anonymous loads before the client view mounts. Either load a
    // real topic when data is present, or mount the client view via a stale
    // cookie + stubbed entity response so CI also exercises EntityInner's
    // mount effect (which previously called POST /api/badges/event → 401).
    const sitemap = await page.request.get("/api/council/sitemap/topics");
    const realSlug = sitemap.ok()
      ? ((await sitemap.json()) as { topics?: { slug: string }[] }).topics?.[0]?.slug ?? null
      : null;

    const target = realSlug ?? "radverkehr";
    if (!realSlug) {
      await context.addCookies([{
        name: "access_token",
        value: "abgelaufen",
        url: baseURL!,
      }]);
      await page.route(`**/api/council/entity/${target}`, (route) =>
        route.fulfill({
          json: {
            entity: { slug: target, name: "Radverkehr", kind: "topic" },
            decisions: [],
            money: 0,
            description: null,
            geo: null,
            school: null,
            fields: [],
            parties: [],
            related: [],
          },
        }),
      );
    }

    const unerlaubte401: string[] = [];
    page.on("response", (res) => {
      if (res.status() === 401 && !res.url().includes("/api/auth/")) {
        unerlaubte401.push(`${res.request().method()} ${res.url()}`);
      }
    });

    await page.goto(`/council/thema?slug=${encodeURIComponent(target)}`);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await page.waitForTimeout(1500);
    await expect(page.getByText(/Sitzung abgelaufen/)).toHaveCount(0);
    expect(unerlaubte401).toEqual([]);
  });

  test("die Anmeldeseiten stehen und tragen ihre Formulare", async ({ page }) => {
    for (const [pfad, feld] of [
      ["/login", "#password"],
      ["/register", "#password"],
      ["/forgot-password", "#email"],
    ] as const) {
      await page.goto(pfad);
      await expect(page.locator(feld)).toBeVisible();
    }
  });
});

test.describe("Ohne Konto NICHT lesbar", () => {
  // Die Frontend-Hälfte einer Grenze, die das Backend eigenständig durchsetzt
  // (`optional_user` in deps.py). Fiele sie, sähe man kurz eine leere Seite
  // statt der Anmeldung — und niemand merkt, dass etwas offen steht.
  // „Mein Viertel" (/karte, und /viertel als alter Einstieg) war bis 09/2026
  // öffentlich; seit dem Umzug auf die vereinte Stadtkarte liegt es hinter
  // der Anmeldung (STADTKARTE-PLAN.md, Schritt 5).
  for (const pfad of ["/dashboard", "/topics", "/bookmarks", "/account", "/abos", "/karte", "/viertel?id=kreyenbrueck"]) {
    test(`${pfad} schickt zur Anmeldung`, async ({ page }) => {
      await page.goto(pfad);
      await page.waitForURL(/\/login/, { timeout: 15_000 });
      await expect(page.locator("#password")).toBeVisible();
    });
  }
});

test.describe("Rücksprungziel nach der Anmeldung", () => {
  test("ein fremdes Ziel wird verworfen, nicht befolgt", async ({ page }) => {
    // `?weiter=` kommt aus der Adresszeile und ist damit fremde Eingabe.
    // `//fremde.example` ist für den Browser eine Weiterleitung nach außen.
    await page.goto("/login?weiter=//example.org/");
    await expect(page.locator("#password")).toBeVisible();
    await expect(page).toHaveURL(/localhost/);
  });
});

test.describe("Unbekannte Adressen", () => {
  test("eine Seite, die es nicht gibt, zeigt 404 statt eines leeren Rahmens", async ({ page }) => {
    const antwort = await page.goto("/gibt-es-nicht");
    expect(antwort?.status()).toBe(404);
  });
});

test.describe("Unbestätigtes Konto", () => {
  // Bis 10/2026 prüfte die App-Hülle „unbestätigt" VOR der Ausnahme für
  // öffentliche Seiten: Wer sich registriert, aber den Link noch nicht
  // geklickt hatte, sah auf einem geteilten Beschluss nur die Wand —
  // weniger als ein anonymer Besuch. Und die Wand hatte keinen Ausgang.
  test.beforeEach(async ({ page }) => {
    // Frisches Konto je Test — das Abmelden unten soll keiner geteilten
    // Sitzung schaden. `register` setzt das Sitzungs-Cookie selbst.
    const email = `unbestaetigt-${Date.now()}-${Math.random().toString(36).slice(2, 8)}@example.org`;
    const antwort = await page.request.post("/api/auth/register", {
      data: { email, password: "password123", display_name: "Noch Unbestätigt" },
    });
    expect(antwort.ok(), await antwort.text()).toBeTruthy();
    // Ohne Mailversand ist eine Registrierung in der Testumgebung sofort
    // bestätigt (`auth.py::register`). Den unbestätigten Zustand stellt
    // deshalb `/auth/me` her — genau das Feld, an dem die Hülle entscheidet.
    await page.route("**/api/auth/me", async (route) => {
      try {
        const echt = await route.fetch();
        if (!echt.ok()) return route.fulfill({ response: echt });
        const ich = await echt.json();
        await route.fulfill({ json: { ...ich, email_verified: false, status: "pending" } });
      } catch {
        await route.fallback().catch(() => { /* Test ist schon zu Ende */ });
      }
    });
  });

  test("liest eine öffentliche Seite wie ohne Konto — mit Hinweis und Abmelden", async ({ page }) => {
    await page.goto("/council/decision?id=1");
    await expect(page.getByText(/Bestätige noch deine E-Mail-Adresse/)).toBeVisible();
    await expect(page.getByRole("heading", { name: "Bitte bestätige deine E-Mail" })).toHaveCount(0);
    // Keine Einladung zum Registrieren — das Konto gibt es ja schon.
    await expect(page.getByRole("link", { name: "Registrieren" })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Abmelden" })).toBeVisible();
  });

  test("die Wand vor den Konto-Seiten hat einen Ausgang", async ({ page }) => {
    await page.goto("/dashboard");
    await expect(page.getByRole("heading", { name: "Bitte bestätige deine E-Mail" })).toBeVisible();
    await page.getByRole("button", { name: "Abmelden" }).click();
    await page.waitForURL(/\/login/);
    await expect(page.locator("#password")).toBeVisible();
  });
});

test.describe("Kein Bildoptimierer", () => {
  test("/_next/image antwortet 404, die Icons kommen direkt", async ({ page }) => {
    // Der Optimierer lief über ein veraltetes `sharp` mit zwei RCE-Advisories
    // (s. `next.config.mjs`). Kommt `images.unoptimized` beim nächsten
    // Next-Sprung abhanden, steht der Endpunkt wieder offen — ohne dass sich
    // auf einer Seite etwas ändert.
    const optimierer = await page.request.get("/_next/image?url=%2Ficon-192.png&w=64&q=75");
    expect(optimierer.status()).toBe(404);
    const icon = await page.request.get("/icon-192.png");
    expect(icon.status()).toBe(200);
  });
});

test.describe("Für Suchmaschinen", () => {
  test("die Sitemap steht, und ein Beschluss daraus kommt fertig im HTML", async ({ request }) => {
    // Gegen die LEERE Ratsdatenbank (CI) bleibt der Index gültig, nur ohne
    // Jahrgänge. Mit Daten: der erste Beschluss des ersten Jahres, so wie ein
    // Crawler ohne Konto und ohne JavaScript ihn liest. Ein `<template
    // id="B:…">` hieße, React hat den Inhalt als versteckten Block gestreamt
    // — für Readability & Co. ist die Seite dann leer (lib/full-page.ts).
    const index = await request.get("/sitemap.xml");
    expect(index.status()).toBe(200);
    const xml = await index.text();
    expect(xml).toContain("<sitemapindex");
    expect(xml).toContain("/sitemaps/pages.xml");
    const jahr = /\/sitemaps\/(council-\d{4}\.xml)/.exec(xml)?.[1];
    if (!jahr) return;
    const datei = await (await request.get(`/sitemaps/${jahr}`)).text();
    const id = /\/council\/decision\?id=(\d+)/.exec(datei)?.[1];
    if (!id) return;
    const seite = await request.get(`/council/decision?id=${id}`);
    expect(seite.status()).toBe(200);
    const html = await seite.text();
    expect(html).not.toContain('<template id="B:');
    expect(html).toMatch(/<h1[^>]*>[^<]{3,}/);
    expect(html).toContain('"@type":"WebPage"');
  });
});
