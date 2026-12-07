import { connection } from "next/server";
import { fetchPublic } from "@/lib/server-fetch";
import { SITE } from "@/lib/sitemap";
import type { ApiAntwort } from "@/lib/vertrag";

type AppConfig = ApiAntwort<"/app-config">;

/**
 * `/llms.txt` — a short note for language models and the agents behind AI
 * search (https://llmstxt.org): what Ratslotse is and which pages there are.
 *
 * **The MCP server is not mentioned here** (Tim, 03.12.2026): it is not a
 * public offer — access is granted per account — and this file is read by
 * every crawler.
 *
 * Served in the dev build too; robots.txt keeps dev out of every index
 * anyway. The item page is only mentioned while its flag is on — a line
 * about a page that answers 404 helps nobody.
 */
export async function GET(): Promise<Response> {
  await connection(); // the flags at request time, not those of the build
  let config: AppConfig | null = null;
  try {
    config = await fetchPublic<AppConfig>("/app-config", { revalidate: 3600 });
  } catch {
    // Without the backend the note stays, just without the flagged lines.
  }
  // Not `featureAktiv` from lib/features.ts — that is a client module.
  const on = (flag: string) => Boolean(config?.features?.includes(flag));
  const lines = [
    "# Ratslotse",
    "",
    "> Ratslotse erschließt die öffentlichen Ratsinformationen der Stadt Oldenburg (Niedersachsen):",
    "> Beschlüsse des Rats und seiner Ausschüsse, Sitzungen, Tagesordnungen, Vorlagen und Protokolle —",
    "> verständlich aufbereitet und jeweils mit Verweis auf das amtliche Ratsinformationssystem",
    "> (ratsinfo.oldenburg.de).",
    "",
    "Datenbestand: Rat und Ausschüsse der Stadt Oldenburg, Sitzungen seit 2006, laufend",
    "ergänzt. Kurzfassungen in einfacher Sprache entstehen automatisch; verbindlich ist der amtliche",
    "Wortlaut, den jede Beschluss-Seite mitzeigt.",
    "",
    "## Suchen und Stöbern (ohne Konto)",
    "",
    `- Stichwortsuche über alle Beschlüsse, neueste zuerst: ${SITE}/suche?q=<Stichwort> (deutsche`,
    "  Stichwörter, z. B. Radweg, Fliegerhorst, Bebauungsplan; 20 Treffer je Seite, weiter mit &seite=2)",
    `- Ratsarchiv mit allen Gremien und Jahren: ${SITE}/council/archiv`,
    `  - ein Gremium: ${SITE}/council/archiv?gremium=<Name, z. B. Verkehrsausschuss>`,
    `  - ein Jahr: ${SITE}/council/archiv?jahr=<Jahr>`,
    "",
    "## Haushalt der Stadt (ohne Konto)",
    "",
    `- Übersicht: ${SITE}/haushalt (Erträge und Aufwendungen je Jahr, Plan und Ist, Entwurf des nächsten Jahres)`,
    `- Einzelne Bereiche: ${SITE}/haushalt/einnahmen, /haushalt/steuer, /haushalt/personal, /haushalt/investitionen,`,
    "  /haushalt/schulden, /haushalt/konzern (Gesellschaften und Eigenbetriebe), /haushalt/plan-ist,",
    "  /haushalt/pflicht, /haushalt/produkte, /haushalt/vergleich (andere Städte), /haushalt/pruefung, /haushalt/mitreden",
    "- Jede Zahl verweist auf ihr Dokument (Haushaltsplan, Jahresabschluss, Bericht); Plan und Ist sind verschiedene Zahlen.",
    "",
    "## Öffentliche Seiten (ohne Konto lesbar)",
    "",
    `- Beschluss: ${SITE}/council/decision?id=<Nummer>`,
    `- Sitzung mit Tagesordnung: ${SITE}/council/sitzung?ksinr=<Sitzungsnummer des Ratsinfos>`,
    ...(on("punkt-seite")
      ? [`- Tagesordnungspunkt: ${SITE}/council/punkt?ksinr=<Sitzungsnummer>&top=<Punkt, z. B. Ö 6>`]
      : []),
    `- Thema (Ort, Projekt, Organisation): ${SITE}/council/thema?slug=<Kennung>`,
    `- Ratsmitglied oder Amt der Verwaltung: ${SITE}/council/person?slug=<Kennung> (Fraktion, Gremien,`,
    "  Sitzungen, Wortbeiträge aus den Protokollen)",
    `- Alle Adressen: ${SITE}/sitemap.xml (eine Datei je Jahr)`,
    "",
    "Die Suche mit Filtern, Fragen an das Archiv und persönliche Bereiche verlangen ein Konto und sind",
    "für Crawler gesperrt (robots.txt).",
    "",
    "## Mehr",
    "",
    `- Technik-Doku: ${SITE}/docs`,
    `- Hilfe und Kontakt: ${SITE}/hilfe`,
    "",
  ];
  return new Response(lines.join("\n"), {
    headers: {
      "Content-Type": "text/plain; charset=utf-8",
      "Cache-Control": "public, max-age=3600",
    },
  });
}
