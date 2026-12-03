import { connection } from "next/server";
import { fetchPublic } from "@/lib/server-fetch";
import { SITE } from "@/lib/sitemap";
import type { ApiAntwort } from "@/lib/vertrag";

type AppConfig = ApiAntwort<"/app-config">;

/**
 * `/llms.txt` — a short note for language models and the agents behind AI
 * search (https://llmstxt.org): what Ratslotse is, which pages there are and
 * how to reach the data properly (the MCP server) instead of scraping.
 *
 * Served in the dev build too; robots.txt keeps dev out of every index
 * anyway. The item page and the MCP server are only mentioned while their
 * flags are on — a line about a page that answers 404 helps nobody.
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
    "Datenbestand: Rat und Ausschüsse der Stadt Oldenburg, Sitzungen seit Januar 2018, laufend",
    "ergänzt. Kurzfassungen in einfacher Sprache entstehen automatisch; verbindlich ist der amtliche",
    "Wortlaut, den jede Beschluss-Seite mitzeigt.",
    "",
    "## Öffentliche Seiten (ohne Konto lesbar)",
    "",
    `- Beschluss: ${SITE}/council/decision?id=<Nummer>`,
    `- Sitzung mit Tagesordnung: ${SITE}/council/sitzung?ksinr=<Sitzungsnummer des Ratsinfos>`,
    ...(on("punkt-seite")
      ? [`- Tagesordnungspunkt: ${SITE}/council/punkt?ksinr=<Sitzungsnummer>&top=<Punkt, z. B. Ö 6>`]
      : []),
    `- Thema (Ort, Projekt, Organisation): ${SITE}/council/thema?slug=<Kennung>`,
    `- Alle Adressen: ${SITE}/sitemap.xml (eine Datei je Jahr)`,
    "",
    "Suche, Fragen an das Archiv und persönliche Bereiche verlangen ein Konto und sind für Crawler",
    "gesperrt (robots.txt).",
    ...(on("mcp-server") ? [
      "",
      "## Daten für Agenten: MCP-Server",
      "",
      `- Adresse: ${SITE}/api/mcp (Model Context Protocol, Streamable HTTP, nur lesend)`,
      "- Werkzeuge u. a.: search_decisions, get_decision, get_template, get_attachment,",
      "  get_protocol_section, get_template_history, list_committees, list_sessions, get_agenda,",
      "  count_decisions",
      "- Anmeldung per OAuth 2.1 mit PKCE (Freigabe auf ratslotse.de) oder mit einem Schlüssel aus den",
      "  Einstellungen (Kopfzeile Authorization: Bearer rlmcp_…). Nötig ist ein Konto mit dem Recht",
      "  „MCP-Zugang“; es wird auf Anfrage vergeben.",
      `- Anleitung: ${SITE}/docs/mcp/`,
    ] : []),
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
