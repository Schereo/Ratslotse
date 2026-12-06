/**
 * Pläne der Stadt (Schalter `plaene`, docs/plan-ziele-plaene.md).
 *
 * Das Register steht als Code im Backend — Übersicht und Detailseite stehen
 * deshalb auch gegen die LEERE Ratsdatenbank der CI: dann ohne Berichte,
 * mit dem Satz „Kein Umsetzungsbericht …“. Geprüft wird, was in beiden
 * Fällen gilt: der Reiter heißt „Pläne“, eine Zeile führt zur Detailseite,
 * der Themenfeld-Filter und die Maßnahmen-Suche greifen (beide leben vom
 * Register, nicht vom Bestand), und keine der beiden Seiten scrollt auf dem
 * Handy seitwärts. Ohne Schalter bleibt es bei der alten Ziel-Seite und die
 * Detailseite gibt es nicht.
 */
import { expect, test, type Page } from "@playwright/test";
import { zustandsDatei } from "./konten";

test.use({ storageState: zustandsDatei("nutzerin") });

async function schalter(page: Page, an: boolean) {
  await page.route("**/api/app-config", async (route) => {
    // Lädt die Seite schon neu, während dieser Abruf noch läuft, ist seine Antwort weg („Response has
    // been disposed“) — dann gehört er zu einer Seite, die niemand mehr ansieht, und bleibt liegen.
    let echt: { features?: string[] };
    try {
      echt = await (await route.fetch()).json();
    } catch {
      return;
    }
    const ohne = (echt.features ?? []).filter((f: string) => f !== "plaene");
    await route.fulfill({ json: { ...echt, features: an ? [...ohne, "plaene"] : ohne } }).catch(() => {});
  });
}

async function ueberbreite(page: Page): Promise<number> {
  return page.evaluate(() => Math.max(0, document.documentElement.scrollWidth - document.documentElement.clientWidth));
}

const CLIMATE_PLAN = 'a[href="/council/plan?key=klimaschutzplan_2035"]';

test("der Reiter heißt „Pläne“ und führt zum Plan", async ({ page }) => {
  await schalter(page, true);
  await page.goto("/council?tab=analysis&sub=ziele");
  // Am Schreibtisch steht der Reiter als Unterzeile der Seitenleiste (seit
  // 11/2026), nicht mehr als Leiste auf der Seite.
  await expect(page.locator("aside").getByRole("link", { name: "Pläne", exact: true }))
    .toHaveAttribute("aria-current", "page");
  await expect(page.getByRole("heading", { name: "Laufend" })).toBeVisible();
  // Über die Adresse und in der Gruppe: Der Plan steht auch im Kopf unter
  // „Als Nächstes laut Plan“, und sein Name auf der Zeile des Vorgängers.
  await page.locator(`#plans-running ${CLIMATE_PLAN}`).click();
  await expect(page).toHaveURL(/\/council\/plan\?key=klimaschutzplan_2035/);
  await expect(page.getByRole("heading", { level: 1, name: "Klimaschutzplan Oldenburg 2035" })).toBeVisible();
  await expect(page.getByText("Laufzeit", { exact: true })).toBeVisible();
  await expect(page.getByText("Seit dem Beschluss", { exact: true })).toBeVisible();
});

test("der Filter zeigt nur die Pläne eines Themenfelds", async ({ page }) => {
  await schalter(page, true);
  await page.goto("/council?tab=analysis&sub=ziele");
  const filter = page.getByRole("group", { name: "Nach Themenfeld filtern" });
  await expect(page.locator(`#plans-running ${CLIMATE_PLAN}`)).toBeVisible();
  await filter.getByRole("button", { name: /^Verkehr/ }).click();
  await expect(page.locator('#plans-running a[href="/council/plan?key=mobilitaetsplan_2030"]')).toBeVisible();
  await expect(page.locator(`#plans-running ${CLIMATE_PLAN}`)).toHaveCount(0);
  await filter.getByRole("button", { name: /^Alle/ }).click();
  await expect(page.locator(`#plans-running ${CLIMATE_PLAN}`)).toBeVisible();
});

test("der Stand steht in den Worten der Stadt, mit Herkunft und ohne Quote", async ({ page }) => {
  await schalter(page, true);
  await page.goto("/council/plan?key=klimaschutzplan_2035");
  // Die Statusdatei ist eingecheckt — der Stand steht auch gegen die leere Ratsdatenbank der CI.
  const status = page.locator('section[aria-labelledby="plan-city-status"]');
  await expect(status.getByText("Klimaportal der Stadt · Stand 2026")).toBeVisible();
  await expect(status.getByText("Zählbasis: 90 → 97 Maßnahmen")).toBeVisible();
  // Die Reihe aller Stände liegt unter einem Aufklapper — das Bild darüber zeigt den gewählten Stand.
  await status.getByRole("button", { name: "Alle Stände als Tabelle" }).click();
  await expect(status.getByRole("row", { name: /Realisiert 11 15 20 22 20/ })).toBeVisible();
  await expect(status).not.toContainText("%");
  // Die Kennzahl steht neben dem Plan: Soll, Ist, Quelle — und der Vorbehalt des Berichts.
  const indicator = page.locator('section[aria-labelledby="plan-indicators"]');
  await expect(indicator.getByRole("row", { name: /2023 969\.000 .* 935\.792 −17,9 % 25\/0866/ })).toBeVisible();
  await expect(indicator.getByText(/Strommix/)).toBeVisible();
});

test("der Stand je Empfehlung kommt aus den Zellfarben der Evaluation", async ({ page }) => {
  await schalter(page, true);
  await page.goto("/council/plan?key=aktionsplan_gewalt_2020");
  const status = page.locator('section[aria-labelledby="plan-city-status"]');
  await expect(status.getByText("Nach Angaben der Verwaltung · Stand 08/2026")).toBeVisible();
  await expect(status.getByText(/Der Text zählt 90 Empfehlungen, die Tabelle im Anhang hat 91 Zeilen/)).toBeVisible();
  const measures = page.locator('section[aria-labelledby="plan-measures"]');
  await measures.getByRole("button", { name: /Übergreifende Handlungsempfehlungen/ }).click();
  await expect(measures.getByText("nicht umgesetzt, wird weiterhin gebraucht").first()).toBeVisible();
});

test("der Rückblick zeigt, was die Verwaltung meldet — und sagt, wenn er nichts findet", async ({ page }) => {
  await schalter(page, true);
  await page.goto("/council/plan?key=aktionsplan_gewalt_2020");
  const review = page.locator('section[aria-labelledby="plan-review"]');
  await expect(review.getByText("Grenzen, die der Bericht selbst nennt")).toBeVisible();
  await expect(review.getByText(/scheiterte an fehlenden finanziellen Mitteln/)).toBeVisible();
  await expect(review.getByRole("link", { name: /Aktionsplan/ })).toBeVisible();
  await page.goto("/council/plan?key=kai_2015");
  await expect(page.locator('section[aria-labelledby="plan-review"]')
    .getByText("Eine Auswertung hat Ratslotse im Ratsinformationssystem nicht gefunden.")).toBeVisible();
  // Ein Stand je Maßnahme ohne eigene Vorlage ist ein Stand, keine Auswertung — die Seite sagt beides.
  await page.goto("/council/plan?key=smv2025");
  await expect(page.locator('section[aria-labelledby="plan-review"]')
    .getByText(/Eine eigene Vorlage zur Auswertung .* nicht gefunden/)).toBeVisible();
  await expect(page.locator("#plan-city-status")).toBeVisible();
  // Ein laufender Plan hat keinen Rückblick.
  await page.goto("/council/plan?key=klimaschutzplan_2035");
  await expect(page.locator("#plan-city-status")).toBeVisible();
  await expect(page.locator('section[aria-labelledby="plan-review"]')).toHaveCount(0);
});

test("die Übersicht sagt, wo man nachfragen kann — als Tatsache, nicht als Vorwurf", async ({ page }) => {
  await schalter(page, true);
  await page.goto("/council?tab=analysis&sub=ziele");
  const list = page.locator('section[aria-labelledby="plans-follow-ups"]');
  await expect(list.getByText(/sieht Ratslotse nicht/)).toBeVisible();
  // Gegen die leere Ratsdatenbank der CI hat kein Plan einen Bericht — die Liste ist dort lang, hier kürzer.
  const ask = list.getByRole("link", { name: "Den Rat fragen" }).first();
  await expect(ask).toHaveAttribute("href", /^\/fragen\?q=Was(\+|%20)ist/);
});

test("wo ein Modell den Stand herausgesucht hat, steht das wörtliche Zitat dabei", async ({ page }) => {
  await schalter(page, true);
  await page.goto("/council/plan?key=mobilitaetsplan_2030");
  const measures = page.locator('section[aria-labelledby="plan-measures"]');
  await expect(measures.getByText(/Den Stand hat ein Sprachmodell aus dem Bericht herausgesucht/)).toBeVisible();
  await measures.getByRole("button", { name: "Alle aufklappen" }).click();
  await expect(measures.getByText("„Die Bewohnerparkzone Haarenesch wurde zum 1. Januar 2026 umgesetzt.“")).toBeVisible();
  // Die Stadt zählt hier nichts aus — also auch keine Verteilung.
  await expect(page.locator('section[aria-labelledby="plan-city-status"]')).toHaveCount(0);
});

test("die Maßnahmen lassen sich durchsuchen", async ({ page }) => {
  await schalter(page, true);
  await page.goto("/council/plan?key=klimaschutzplan_2035");
  const search = page.getByLabel("In den Maßnahmen suchen");
  await search.fill("radverkehr");
  await expect(page.getByText(/^\d+ von 90$/)).toBeVisible();
  // Über die Kennung: Den Titel „Raumerweiterung Fuß- und Radverkehr“ tragen zwei Maßnahmen.
  await expect(page.getByText("FußRad_01", { exact: true })).toBeVisible();
  await search.fill("gibtesnichtxyz");
  await expect(page.getByText(/Keine Maßnahme passt/)).toBeVisible();
});

test("was der Plan festlegt, steht unter dem Kopf — jeder Satz mit Zitat und Dokument", async ({ page }) => {
  // Die Kernpunkte stehen als Dateien im Repo (council/plan_key_points/), also auch gegen die leere Datenbank.
  await schalter(page, true);
  await page.goto("/council/plan?key=schulverpflegung");
  const block = page.locator('section[aria-labelledby="plan-content"]');
  await expect(block.getByText("Was der Plan festlegt", { exact: true })).toBeVisible();
  const points = block.locator("li");
  expect(await points.count()).toBeGreaterThanOrEqual(3);
  // Der Bio-Anteil wurde nach 2019 mehrfach geändert: Der Punkt trägt das Datum des jüngsten Beschlusses.
  await expect(block.getByText("Stand 01.12.2025", { exact: true })).toBeVisible();
  // Ein Tipp klappt das wörtliche Zitat auf; der Link führt ins Dokument, bei einer Anlage auf die Seite.
  // Ein Punkt aus der Anlage („…, S. 5“): Sein Link hängt nicht am Bestand — gegen die leere Datenbank
  // der CI kennt das Backend weder die Vorlage noch den Beschluss, die Dokument-Nummer steht in der Datei.
  const fromPlan = points.filter({ hasText: /, S\. \d+/ }).first();
  await expect(fromPlan.locator("blockquote")).toBeHidden();
  await fromPlan.getByRole("button").click();
  await expect(fromPlan.locator("blockquote")).toBeVisible();
  await expect(fromPlan.locator('a[href^="https://ratsinfo.oldenburg.de/bi/getfile.asp"][href*="#page="]')).toBeVisible();
  // Der Block steht VOR den Berichten.
  const order = await page.evaluate(() => {
    const content = document.getElementById("plan-content"), log = document.getElementById("plan-reports");
    return content && log ? Boolean(content.compareDocumentPosition(log) & Node.DOCUMENT_POSITION_FOLLOWING) : null;
  });
  expect(order).not.toBe(false);
  // Ohne Plantext kein Block und kein Platzhalter (2015 beschlossen, vor dem Bestand).
  await page.goto("/council/plan?key=kai_2015");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(page.locator('section[aria-labelledby="plan-content"]')).toHaveCount(0);
});

test("die Kernpunkte stehen nach Art, die Zahl als Kachel mit Zitat", async ({ page }) => {
  await schalter(page, true);
  await page.goto("/council/plan?key=thg_neutrale_verwaltung");
  const block = page.locator('section[aria-labelledby="plan-content"]');
  // Ziele oben, dann Zahlen, dann Regeln — die Überschriften kommen aus dem Backend.
  await expect(block.locator("h3")).toHaveText(["Ziel", "Zahlen", "Regeln", "Termin"]);
  // Die Kachel trägt die Zahl groß; ein Tipp zeigt darunter den ganzen Satz mit dem wörtlichen Zitat.
  const tile = block.getByRole("button", { name: /62,5 %/ });
  await expect(tile).toHaveAttribute("aria-expanded", "false");
  await tile.click();
  await expect(tile).toHaveAttribute("aria-expanded", "true");
  await expect(block.locator("blockquote")).toContainText("62,5 Prozent bis 2030");
  await expect(block.getByText("Bis 2030 sollen die Emissionen gegenüber 2023 um 62,5 Prozent sinken.")).toBeVisible();
});

test("ein Termin aus dem Plan steht im Zeitband und führt zu seinem Kernpunkt", async ({ page }) => {
  await schalter(page, true);
  await page.goto("/council/plan?key=thg_neutrale_verwaltung");
  await expect(page.getByText("Termin laut Plan", { exact: true })).toBeVisible();
  const due = page.getByRole("button", { name: /^Termin laut Plan, bis 2030/ });
  await expect(due).toBeVisible();
  // Der Tipp führt zur Kachel, die den Termin nennt. Der Wimpel ist klein — geklickt wird die Tippfläche.
  await due.click({ force: true });
  await expect(page.locator("#plan-point-1")).toBeInViewport();
});

test("die Sprungleiste nennt die Abschnitte des Plans und springt dorthin", async ({ page }) => {
  await schalter(page, true);
  await page.goto("/council/plan?key=klimaschutzplan_2035");
  const bar = page.getByRole("navigation", { name: "Abschnitte dieser Seite" });
  // Aus Dateien im Repo, also auch gegen die leere Datenbank; „Beschlüsse“ hängt am Bestand.
  for (const name of [/^Inhalt/, /^Berichte/, /^Stand/, /^Kennzahl/, /^Maßnahmen/]) {
    await expect(bar.getByRole("button", { name })).toBeVisible();
  }
  await expect(page.locator('section[aria-labelledby="plan-measures"]')).not.toBeInViewport();
  await bar.getByRole("button", { name: /^Maßnahmen/ }).click();
  await expect(page.locator("#plan-measures")).toBeInViewport();
  await expect(bar.getByRole("button", { name: /^Maßnahmen/ })).toHaveAttribute("aria-current", "true");
  // Die Leiste bleibt beim Rollen oben stehen.
  await expect(bar).toBeInViewport();
});

test("der Stand lässt sich je Jahr wählen, die Tabelle liegt unter einem Aufklapper", async ({ page }) => {
  await schalter(page, true);
  await page.goto("/council/plan?key=klimaschutzplan_2035");
  const block = page.locator('section[aria-labelledby="plan-city-status"]');
  await expect(block.getByText(/Stand 2026$/)).toBeVisible();
  await expect(block.getByRole("table")).toBeHidden();
  await block.getByRole("button", { name: "2022", exact: true }).click();
  await expect(block.getByText(/Stand 2022$/)).toBeVisible();
  await expect(block.getByText("Der erste Stand, den die Stadt meldet.")).toBeVisible();
  // Was die Bewegung zeigt — und was nicht (die Stadt meldet nur Summen).
  await expect(block.getByText("Die Stadt meldet je Stand nur Summen.")).toBeVisible();
  await block.getByRole("button", { name: "Alle Stände als Tabelle" }).click();
  await expect(block.getByRole("table")).toBeVisible();
});

test("die Übersicht klappt eine Zeile auf und kennt drei Reihenfolgen", async ({ page }) => {
  await schalter(page, true);
  await page.goto("/council?tab=analysis&sub=ziele");
  const row = page.locator("#plans-running li", { has: page.locator(CLIMATE_PLAN) }).first();
  // Ein Tipp auf die Zeile zeigt, worum es geht; der Titel bleibt der Weg zum Plan.
  await row.getByRole("button", { name: /Kurzfassung zeigen$/ }).click({ position: { x: 8, y: 8 } });
  await expect(row.getByText("Was der Plan festlegt", { exact: true })).toBeVisible();
  await expect(row.getByRole("link", { name: /^Zum Plan/ })).toBeVisible();
  await expect(page).toHaveURL(/tab=analysis/);
  // „Endet bald“: eine Liste statt der Gruppen, das nächste Ende zuerst — aus dem Register, ohne Bestand.
  const views = page.getByRole("group", { name: "Reihenfolge der Pläne" });
  await views.getByRole("button", { name: "Endet bald" }).click();
  await expect(page.getByRole("heading", { name: "Endet bald" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Laufend" })).toHaveCount(0);
  const first = page.locator("#plans-ending li").first();
  // Auch „weniger als ein Monat" (plan_pages.duration): Im Dezember steht
  // vorn ein Plan, der mit dem Jahr endet — so war der Test am 03.12.2026 rot.
  await expect(first).toContainText(/noch (\d+|weniger als ein) (Monat|Jahr)/i);
  // Mit dem Themenfeld zusammen: nur dessen Pläne, in derselben Reihenfolge.
  await page.getByRole("group", { name: "Nach Themenfeld filtern" }).getByRole("button", { name: /^Verkehr/ }).click();
  await expect(page.locator('#plans-ending a[href="/council/plan?key=mobilitaetsplan_2030"]')).toBeVisible();
  await expect(page.locator(`#plans-ending ${CLIMATE_PLAN}`)).toHaveCount(0);
  await views.getByRole("button", { name: "Nach Status" }).click();
  await expect(page.getByRole("heading", { name: "Laufend" })).toBeVisible();
});

test("Lotti erklärt den Plan einfach, drei Fragen führen ins Ratsarchiv, verwandte Pläne stehen daneben", async ({ page }) => {
  // Alles drei kommt aus Dateien im Repo — auch gegen die leere Ratsdatenbank.
  await schalter(page, true);
  await page.goto("/council/plan?key=schulverpflegung");
  const block = page.locator('section[aria-labelledby="plan-content"]');
  const lotti = block.getByRole("button", { name: /Lotti erklärt/ });
  await expect(lotti).toHaveAttribute("aria-expanded", "false");
  await lotti.click();
  await expect(block.getByText(/Automatisch aus den belegten Kernpunkten/)).toBeVisible();
  await expect(block.getByText(/zu 100 Prozent bio/)).toBeVisible();
  // Die Fragen sind Links auf die KI-Frage, mit der Frage vorbelegt.
  const chips = block.getByRole("group", { name: "Fragen an Lotti" }).getByRole("link");
  await expect(chips).toHaveCount(3);
  expect(await chips.first().getAttribute("href")).toMatch(/^\/fragen\?q=.+&chip=1$/);
  // Verwandt: was das Register selbst nennt. Vorgänger und Nachfolger stehen im Kopf, nicht hier.
  const related = page.locator('section[aria-labelledby="plan-related"]');
  await related.getByRole("link", { name: /Ernährungsstrategie/ }).click();
  await expect(page).toHaveURL(/\/council\/plan\?key=ernaehrungsstrategie/);
  await expect(page.locator('section[aria-labelledby="plan-related"]').getByRole("link", { name: /Schulverpflegung/ })).toBeVisible();
  // Ohne Kernpunkte gibt es weder die einfache Fassung noch Fragen.
  await page.goto("/council/plan?key=kai_2015");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(page.getByRole("button", { name: /Lotti erklärt/ })).toHaveCount(0);
});

test("ein Bericht sagt in einem Satz, was drinsteht — mit Zitat; Neues steht darüber", async ({ page }) => {
  await schalter(page, true);
  await page.goto("/council/plan?key=klimaschutzplan_2035");
  const log = page.locator('section[aria-labelledby="plan-reports"]');
  await expect(log.getByText("Berichte im Rat", { exact: true })).toBeVisible();
  // Die Berichte selbst liegen im Bestand: Gegen die leere Datenbank der CI gibt es keinen Zeitstrahl —
  // und dann weder Satz noch „Neu“. Mit Bestand trägt der jüngste Bericht seinen Satz.
  if (await log.getByText("Aktueller Stand", { exact: true }).count() === 0) {
    await expect(log.getByText("Laut Bericht")).toHaveCount(0);
    await expect(log.getByText(/^Neu im jüngsten Bericht/)).toHaveCount(0);
    return;
  }
  const sentence = log.getByRole("button", { name: /^Laut Bericht/ }).first();
  await expect(sentence).toBeVisible();
  await expect(log.locator("blockquote")).toHaveCount(0);
  await sentence.click();
  await expect(log.locator("blockquote").first()).toBeVisible();
  // „Neu“ steht nur da, solange der verglichene Bericht der jüngste ist — dann als Selbstauskunft benannt.
  const news = log.getByText(/^Neu im jüngsten Bericht/);
  if (await news.count()) await expect(log.getByText(/Nach Angaben der Verwaltung/)).toBeVisible();
});

test("die Karte zeigt die Straßen der Maßnahmen und führt von der Liste zum Ort", async ({ page }) => {
  await schalter(page, true);
  await page.goto("/council/plan?key=mobilitaetsplan_2030");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  const map = page.locator('section[aria-labelledby="plan-places"]');
  // Die Orte stehen im Ortskatalog des Bestands: Gegen die leere Datenbank der CI gibt es keine Karte —
  // und dann auch keinen Punkt dafür in der Sprungleiste.
  if (await map.count() === 0) {
    await expect(page.getByRole("navigation", { name: "Abschnitte dieser Seite" }).getByRole("button", { name: /^Karte/ })).toHaveCount(0);
    return;
  }
  await expect(map.getByText("Straße einer Maßnahme")).toBeVisible();
  await expect(map.locator(".leaflet-container")).toBeVisible();
  const row = map.getByRole("button", { name: /Lindenallee/ });
  await row.click();
  await expect(row).toHaveAttribute("aria-pressed", "true");
  await expect(map.getByText(/Orte aus den Titeln der Maßnahmen/)).toBeVisible();
});

test("der Lärmaktionsplan zeigt seine Abschnitte mit Vorschlag und seine Tabelle", async ({ page }) => {
  await schalter(page, true);
  await page.goto("/council/plan?key=laermaktionsplan");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  // Abschnitte und Tabelle stehen als Dateien im Repo (council/plan_lists/) — auch gegen die leere Datenbank.
  const map = page.locator('section[aria-labelledby="plan-places"]');
  await expect(map.getByText("Abschnitt aus dem Plan")).toBeVisible();
  await expect(map.locator(".leaflet-container")).toBeVisible();
  const row = map.getByRole("button", { name: /Ofener Straße/ });
  await row.click();
  await expect(row).toHaveAttribute("aria-expanded", "true");
  await expect(map.locator("blockquote")).toContainText("zwischen Zeughausstraße und dem Knotenpunkt Prinzessinweg");
  await expect(map.getByRole("link", { name: /Seite 90 im Plan/ })).toHaveAttribute("href", /id=280381&type=do#page=90$/);
  const lists = page.locator('section[aria-labelledby="plan-lists"]');
  await expect(lists.getByRole("heading", { name: "Lärm-Schwerpunkte" })).toBeVisible();
  await expect(lists.getByRole("cell", { name: "Cloppenburger Straße" })).toBeVisible();
  await expect(lists.getByRole("cell", { name: "Heiligengeiststraße" })).toHaveCount(0);
  await lists.getByRole("button", { name: "Alle 30 zeigen" }).click();
  await expect(lists.getByRole("cell", { name: "Heiligengeiststraße" })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Abschnitte dieser Seite" }).getByRole("button", { name: /^Aus dem Plan/ })).toBeVisible();
});

test("der Wärmeplan zeigt seine Wärmenetzeignungsgebiete, jedes mit Seite", async ({ page }) => {
  await schalter(page, true);
  await page.goto("/council/plan?key=waermeplan");
  const lists = page.locator('section[aria-labelledby="plan-lists"]');
  await expect(lists.getByRole("heading", { name: "Wärmenetzeignungsgebiete" })).toBeVisible();
  // Elf Zeilen stehen offen: Eine einzelne verborgene Zeile wäre ein Klick für nichts.
  await expect(lists.getByRole("button", { name: /^Alle \d+ zeigen/ })).toHaveCount(0);
  // Breit eine Tabelle, schmal eine Liste — je nach Breite der Spalte; geprüft wird, was sichtbar ist.
  await expect(lists.locator(":is(td, p):visible", { hasText: "Kennedyviertel" }).first()).toBeVisible();
  await expect(lists.locator("a:visible", { hasText: /S\. 94/ }).first()).toHaveAttribute("href", /id=306748&type=do#page=94$/);
  // Die Gebiete, nachgezeichnet aus den Karten des Plans, stehen als Fläche auf der Karte — und zum Herunterladen.
  const map = page.locator('section[aria-labelledby="plan-places"]');
  // Die Legende nennt die Art mit dem Wort des Plans — „Gebiet aus dem Plan“ sagte nicht, was es ist.
  await expect(map.getByRole("list", { name: "Legende" }).getByText("Eignungsgebiet")).toBeVisible();
  await expect(map.locator(".leaflet-container path.leaflet-interactive")).toHaveCount(11);
  const link = map.getByRole("link", { name: "Als GeoJSON herunterladen" });
  await expect(link).toHaveAttribute("href", "/api/council/plan/waermeplan/geojson");
  const geo = await (await page.request.get("/api/council/plan/waermeplan/geojson")).json();
  expect(geo.type).toBe("FeatureCollection");
  expect(geo.features).toHaveLength(11);
});

test("weitere Pläne zeigen Gebiete und Standorte aus ihren Karten, nach Art und mit Fundstelle", async ({ page }) => {
  await schalter(page, true);
  // Alles aus council/plan_shapes/ und council/plan_lists/ — auch gegen die leere Datenbank.
  await page.goto("/council/plan?key=eek");
  const map = page.locator('section[aria-labelledby="plan-places"]');
  const legend = map.getByRole("list", { name: "Legende" });
  await expect(legend.getByText("Nahversorgungszentrum", { exact: true })).toBeVisible();
  await expect(legend.getByText("Nahversorgungsstandort", { exact: true })).toBeVisible();
  await expect(map.getByText("Nahversorgungszentrum · 11")).toBeVisible();
  await expect(map.getByRole("link", { name: /Karte 34, S\. 200/ })).toHaveAttribute("href", /id=285989&type=do#page=200$/);
  // Je Art sechs offen, der Rest hinter einem Knopf — die kleinen Arten bleiben ganz sichtbar.
  await expect(map.getByRole("button", { name: /KaufPark Kreyenbrück/ })).toBeVisible();
  await expect(map.getByRole("button", { name: /^Cloppenburger Straße/ })).toHaveCount(0);
  await map.getByRole("button", { name: "Alle 22 zeigen" }).click();
  // Aufgeklappt: die Kenndaten und die Stärken und Schwächen aus der Bestandsanalyse, je mit Seite.
  const row = map.getByRole("button", { name: /^Hauptstraße Eversten/ });
  await row.click();
  await expect(row).toHaveAttribute("aria-expanded", "true");
  const details = row.locator("xpath=ancestor::li[1]");
  await expect(details.getByText("Leerstände 2021")).toBeVisible();
  await expect(details.getByText("Stärken")).toBeVisible();

  await page.goto("/council/plan?key=laermaktionsplan");
  await expect(map.getByText("Ruhiges Gebiet · 6")).toBeVisible();
  await expect(map.getByText("Abschnitt aus dem Plan")).toBeVisible();
  const lists = page.locator('section[aria-labelledby="plan-lists"]');
  await expect(lists.getByRole("heading", { name: "Ruhige Gebiete", exact: true })).toBeVisible();
  await expect(lists.getByRole("heading", { name: "Friedhöfe als Ruhige Gebiete" })).toBeVisible();

  await page.goto("/council/plan?key=spielleitplanung");
  await expect(map.getByRole("list", { name: "Legende" }).getByText("Spielplatz in Planung")).toBeVisible();
  await expect(map.locator(".leaflet-container path.leaflet-interactive").first()).toBeVisible();
  await expect(map.getByRole("button", { name: /^Schramperweg/ })).toBeVisible();
  const eversten = map.getByRole("button", { name: /^Eversten/ });
  await eversten.click();
  await expect(eversten.locator("xpath=ancestor::li[1]").getByText(/Spielplätze im Stadtteil/)).toBeVisible();
});

test.describe("Haushalt zum Plan", () => {
  test.use({ storageState: zustandsDatei("ratsfrau") });

  test("mit dem Recht budget stehen die Posten, die den Plan nennen — mit € und Zitat", async ({ page }) => {
    await schalter(page, true);
    const response = page.waitForResponse((r) => r.url().includes("/api/council/budget/plan/mobilitaetsplan_2030"));
    await page.goto("/council/plan?key=mobilitaetsplan_2030");
    expect((await response).status()).toBe(200);
    const card = page.locator('section[aria-labelledby="plan-budget"]');
    // Die Haushaltszeilen liegen im Bestand; ohne sie bleibt der Block weg (kein Platzhalter).
    if (await card.count() === 0) return;
    await expect(card.getByText("Haushaltsposten, deren eigener Text den Plan beim Namen nennt.")).toBeVisible();
    await expect(card.getByText(/\d €$/).first()).toBeVisible();
    await expect(card.getByText(/Mobilitätsplan|RMV 2030/).first()).toBeVisible();
  });
});

test("die Viertel-Tafel nennt Pläne mit einem Ort im Viertel", async ({ page }) => {
  await page.route("**/api/app-config", async (route) => {
    const echt = await (await route.fetch()).json();
    const ohne = (echt.features ?? []).filter((f: string) => f !== "plaene" && f !== "mein-viertel");
    await route.fulfill({ json: { ...echt, features: [...ohne, "plaene", "mein-viertel"] } });
  });
  const board = page.waitForResponse((r) => r.url().includes("/api/districts/bloherfelde/projects"));
  await page.goto("/karte?ort=bloherfelde");
  const data = await (await board).json();
  const block = page.getByRole("heading", { name: "Pläne, die dein Viertel betreffen" });
  if (!data.plans?.length) {
    await expect(block).toHaveCount(0);
    return;
  }
  await expect(block).toBeVisible();
  await expect(page.locator(`a[href="/council/plan?key=${data.plans[0].key}"]`).first()).toBeVisible();
});

test("die Viertel-Tafel nennt das Stadterneuerungsgebiet und den Wärmeplan", async ({ page }) => {
  await page.route("**/api/app-config", async (route) => {
    const echt = await (await route.fetch()).json();
    const ohne = (echt.features ?? []).filter((f: string) => f !== "plaene" && f !== "mein-viertel");
    await route.fulfill({ json: { ...echt, features: [...ohne, "plaene", "mein-viertel"] } });
  });
  // Beides kommt aus Dateien im Repo (council/stadterneuerung.json, council/plan_lists/) — auch gegen leer.
  await page.goto("/karte?ort=kreyenbrueck");
  const card = page.locator('div:has(> h2:has-text("Pläne, die dein Viertel betreffen"))');
  await expect(card.getByText("Kreyenbrück-Nord")).toBeVisible();
  await expect(card.getByText(/2009–2033 · 89 ha · Fördermittel 22,5 Mio\. € · Eigenmittel der Stadt 7,1 Mio\. €/)).toBeVisible();
  await expect(card.getByText(/Eignungsgebiet „WNG 9 Kreyenbrück“/)).toBeVisible();
});

test("die Spielleitplanung zeigt die Bewertungen der Stadt, filterbar, mit Details in der Zeile", async ({ page }) => {
  await schalter(page, true);
  // Die Tabelle kommt aus council/spielplaetze.json — auch gegen eine leere Ratsdatenbank.
  await page.goto("/council/plan?key=spielleitplanung");
  const block = page.locator('section[aria-labelledby="plan-playgrounds"]');
  await expect(block.getByText("166", { exact: true })).toBeVisible();
  await block.getByRole("searchbox", { name: "Spielplatz suchen" }).fill("Kampstraße");
  const row = block.getByRole("button", { name: /Kampstraße/ });
  await expect(row).toContainText("12.510 m²");
  await expect(row).toContainText("Stadtteilspielplatz");
  await expect(row).toContainText("17 Pkt.");
  await row.click();
  await expect(block.getByText("Inklusion")).toBeVisible();
  await expect(block.getByRole("link", { name: /S\. 3/ })).toHaveAttribute("href", /id=306889&type=do#page=3/);
  // Filter nach Typ: sechs Stadtteilspielplätze.
  await block.getByRole("searchbox", { name: "Spielplatz suchen" }).fill("");
  await block.getByRole("button", { name: "Typ", exact: true }).click();
  await page.locator("[role=dialog]").getByText("Stadtteilspielplatz", { exact: true }).click();
  await expect(block.getByText("6 von 166")).toBeVisible();
  // Mobil läuft nichts seitwärts über.
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await ueberbreite(page)).toBeLessThanOrEqual(1);
});

test("ohne Schalter bleibt es bei den Zielen", async ({ page }) => {
  await schalter(page, false);
  await page.goto("/council?tab=analysis&sub=ziele");
  await expect(page.locator("aside").getByRole("link", { name: "Ziele", exact: true }))
    .toHaveAttribute("aria-current", "page");
  await page.goto("/council/plan?key=klimaschutzplan_2035");
  await expect(page.getByRole("heading", { level: 1, name: "Klimaschutzplan Oldenburg 2035" })).toHaveCount(0);
});

// Zwei Gruppen statt einer: Jede Seite mit Karte wartet auf ihre Kacheln, und zwölf Seiten in einem Test
// rissen in der CI die 30 Sekunden je Test (#1849) — ohne dass eine Seite zu breit war.
const BREITE_SEITEN = {
  "Pläne": ["/council?tab=analysis&sub=ziele", "/council/plan?key=aktionsplan_gewalt_2020",
    "/council/plan?key=klimaanpassungskonzept", "/council/plan?key=klimaschutzplan_2035",
    "/council/plan?key=schulverpflegung", "/council/plan?key=kita_ausbau", "/council/plan?key=mobilitaetsplan_2030"],
  "Karten aus dem Plan": ["/council/plan?key=laermaktionsplan", "/council/plan?key=waermeplan", "/council/plan?key=eek",
    "/council/plan?key=masterplan_stadtgruen", "/council/plan?key=spielleitplanung"],
};
for (const breite of [390, 320]) {
  for (const [gruppe, pfade] of Object.entries(BREITE_SEITEN)) {
    test(`keine Seite scrollt seitwärts (${gruppe}, ${breite} px)`, async ({ page }) => {
      await page.setViewportSize({ width: breite, height: 800 });
      await schalter(page, true);
      for (const pfad of pfade) {
        await page.goto(pfad, { waitUntil: "networkidle" });
        expect(await ueberbreite(page), `${pfad} bei ${breite} px`).toBeLessThanOrEqual(1);
      }
    });
  }
}
