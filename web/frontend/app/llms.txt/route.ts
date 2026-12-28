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
  // The format of https://llmstxt.org: an H1, a summary as a quote, then
  // sections whose list items are Markdown links — `- [Name](url): note`.
  // Until 12/2026 the items carried bare addresses and templates; Lighthouse
  // ("Agentic browsing") then found "no links" in the file. Templates
  // (`?id=<Nummer>`) stay in the note, the link goes to a page that exists.
  const lines = [
    "# Ratslotse",
    "",
    "> Ratslotse erschließt die öffentlichen Ratsinformationen der Stadt Oldenburg (Niedersachsen):",
    "> Beschlüsse des Rats und seiner Ausschüsse, Sitzungen, Tagesordnungen, Vorlagen und Protokolle —",
    "> verständlich aufbereitet und jeweils mit Verweis auf das amtliche Ratsinformationssystem",
    "> (ratsinfo.oldenburg.de) — dazu der Haushalt der Stadt.",
    "",
    "Datenbestand: Rat und Ausschüsse der Stadt Oldenburg, Sitzungen seit 2006, laufend",
    "ergänzt. Kurzfassungen in einfacher Sprache entstehen automatisch; verbindlich ist der amtliche",
    "Wortlaut, den jede Beschluss-Seite mitzeigt. Alle Seiten unten sind ohne Konto lesbar.",
    "",
    "## Suchen und Stöbern",
    "",
    `- [Stichwortsuche](${SITE}/suche?q=Radweg): alle Beschlüsse zu einem Stichwort, neueste zuerst — Adresse ${SITE}/suche?q=<Stichwort>, deutsche Stichwörter, 20 Treffer je Seite, weiter mit &seite=2`,
    `- [Wortsuche](${SITE}/analyse): in wie vielen Sitzungen je Jahr ein Wort seit 2007 auf der Tagesordnung stand`,
    `- [Ratsarchiv](${SITE}/council/archiv): alle Gremien und Jahre mit ihren Sitzungen — ein Gremium unter ?gremium=<Name> (Mitglieder, Vorsitz, Beschlüsse, Sitzungen), ein Jahr unter ?jahr=<Jahr>`,
    `- [Rat der Stadt Oldenburg](${SITE}/council/archiv?gremium=Rat): wer im Rat sitzt, nach Fraktion, und seine Sitzungen seit 2006`,
    `- [Neue Beschlüsse als Atom-Feed](${SITE}/feed.xml): die 50 neuesten Beschlüsse mit Ergebnis und Kurzfassung; je Gremium ${SITE}/feed.xml?gremium=<Name, wie im Ratsarchiv>`,
    `- [Sitemap](${SITE}/sitemap.xml): alle Adressen, eine Datei je Jahr`,
    "",
    "## Einzelne Seiten",
    "",
    `- [Beschlüsse](${SITE}/sitemap.xml): je Beschluss ${SITE}/council/decision?id=<Nummer> — Wortlaut, Ergebnis, Abstimmung, Vorlage, Beratungsfolge`,
    `- [Sitzungen dieses Jahres](${SITE}/council/archiv?jahr=${new Date().getFullYear()}): je Sitzung ${SITE}/council/sitzung?ksinr=<Sitzungsnummer des Ratsinfos> — Tagesordnung und Beschlüsse`,
    ...(on("punkt-seite")
      ? [`- [Tagesordnungspunkte](${SITE}/council/archiv): je Punkt ${SITE}/council/punkt?ksinr=<Sitzungsnummer>&top=<Punkt, z. B. Ö 6>`]
      : []),
    `- [Themen](${SITE}/sitemaps/topics.xml): je Thema ${SITE}/council/thema?slug=<Kennung> — alle Beschlüsse zu einem Ort, Projekt oder einer Organisation`,
    `- [Ratsmitglieder](${SITE}/council/person): der Rat nach Liste und Wahlbereich, die Stadtverwaltung mit Amt und alle früheren Ratsmitglieder seit 2006; je Person ${SITE}/council/person?slug=<Kennung> — Zeit im Rat, Ämter und Vorsitze mit Jahren, Sitzungen, Wortbeiträge mit Link zum Beschluss`,
    "",
    "## Haushalt der Stadt",
    "",
    `- [Übersicht](${SITE}/haushalt): Erträge und Aufwendungen je Jahr, Plan und Ist, Entwurf des nächsten Jahres`,
    `- [Einnahmen](${SITE}/haushalt/einnahmen): Steuern, Finanzausgleich, Zuweisungen und Spenden`,
    `- [Steuern](${SITE}/haushalt/steuer): Steckbriefe einzelner Steuern, z. B. der Gewerbesteuer`,
    `- [Personal](${SITE}/haushalt/personal): Stellenplan und Personalaufwand`,
    `- [Investitionen](${SITE}/haushalt/investitionen): geplant und gebaut`,
    `- [Schulden](${SITE}/haushalt/schulden): Kredite, Tilgung, Schuldenstand`,
    `- [Städtische Unternehmen](${SITE}/haushalt/konzern): Gesellschaften und Eigenbetriebe`,
    `- [Plan und Ist](${SITE}/haushalt/plan-ist): was geplant war und was herauskam`,
    `- [Städtevergleich](${SITE}/haushalt/vergleich): Oldenburg neben anderen Städten`,
    "- Jede Zahl verweist auf ihr Dokument (Haushaltsplan, Jahresabschluss, Bericht); Plan und Ist sind verschiedene Zahlen.",
    "",
    "## Optional",
    "",
    `- [Technik-Doku](${SITE}/docs): wie Ratslotse arbeitet`,
    `- [Hilfe und Kontakt](${SITE}/hilfe)`,
    "",
    "Die Suche mit Filtern, Fragen an das Archiv und persönliche Bereiche verlangen ein Konto und sind",
    "für Crawler gesperrt (robots.txt).",
    "",
  ];
  return new Response(lines.join("\n"), {
    headers: {
      "Content-Type": "text/plain; charset=utf-8",
      "Cache-Control": "public, max-age=3600",
    },
  });
}
