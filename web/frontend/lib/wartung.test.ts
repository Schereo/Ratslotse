import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { NextRequest } from "next/server";
import { describe, expect, it } from "vitest";
import { CRAWLER_PFADE, config, zaehltCrawler } from "../proxy";
import { istSeite, wartungAktiv, wartungsAntwort } from "./wartung";

const anfrage = (pfad: string, method = "GET") =>
  new NextRequest(new URL(pfad, "https://ratslotse.de"), { method });

describe("Wartungsseite", () => {
  it("folgt der Marke, die auch die Datenbank sperrt", () => {
    const ordner = mkdtempSync(path.join(tmpdir(), "wartung-"));
    const marke = path.join(ordner, ".release-maintenance");
    expect(wartungAktiv(marke)).toBe(false);
    writeFileSync(marke, "abc123\n");
    expect(wartungAktiv(marke)).toBe(true);
  });

  it("antwortet nur für Seiten, mit 503 und Retry-After", async () => {
    const seite = wartungsAntwort(anfrage("/council/decision"), true);
    expect(seite?.status).toBe(503);
    expect(seite?.headers.get("retry-after")).toBe("30");
    expect(await seite?.text()).toContain("Ratslotse wird gerade gewartet");
    // Die API sagt die Wartung selbst an; Dateien liefert Next ohne Backend.
    for (const pfad of ["/api/health", "/_next/static/chunks/a.js", "/lotti/lotti-figur.js", "/robots.txt"]) {
      expect(istSeite(pfad)).toBe(false);
    }
    expect(wartungsAntwort(anfrage("/council/decision"), false)).toBeNull();
  });

  it("schickt einem POST keine Seite", async () => {
    const antwort = wartungsAntwort(anfrage("/suche", "POST"), true);
    expect(antwort?.status).toBe(503);
    expect(antwort?.headers.get("content-type")).toContain("text/plain");
  });
});

describe("Proxy-Matcher", () => {
  it("führt hinter dem Wartungs-Eintrag genau die Crawler-Pfade", () => {
    // Next liest den Matcher beim Bauen als Literal; die Liste für den Zähler
    // steht deshalb zweimal. Weichen beide voneinander ab, zählt der Zähler
    // Pfade, die gar nicht mehr gemeint sind, oder verpasst welche.
    expect(config.matcher.slice(1)).toEqual(CRAWLER_PFADE);
  });

  it("zählt Crawler nur dort, wo vorher gezählt wurde", () => {
    expect(zaehltCrawler("/haushalt/plan")).toBe(true);
    expect(zaehltCrawler("/sitemaps/2026.xml")).toBe(true);
    expect(zaehltCrawler("/")).toBe(true);
    expect(zaehltCrawler("/konto")).toBe(false);
    expect(zaehltCrawler("/haushaltsrede")).toBe(false);
  });
});
