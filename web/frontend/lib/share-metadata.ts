import type { Metadata } from "next";
import type { ApiAntwort } from "@/lib/vertrag";

/** Link-Vorschau für geteilte Detailseiten (Design 29a, P1).
 *
 *  Teilen ist die Kernhandlung der App — der `ShareButton` steckt überall.
 *  Trotzdem zeigte jeder geteilte Link denselben Werbetext: In einer
 *  Elterngruppe landeten fünf Beschlüsse als fünf identische Kacheln, und für
 *  Suchmaschinen war die Seite gar nicht auffindbar. Titel, Ergebnis, Gremium
 *  und Datum liegen im Backend bereit; hier werden sie in die Vorschau
 *  geschrieben.
 *
 *  Die Seiten der App arbeiten mit Query-Parametern (`?id=`) statt Pfad-
 *  Segmenten (siehe lib/routes.ts); die Hüllen lesen sie in `generateMetadata`.
 */

export type VorschauArt = "decision" | "person" | "thema" | "sitzung" | "ort" | "punkt";

/** Backend-Origin für den Server-seitigen Abruf. Im Betrieb läuft das Frontend
 *  neben dem Backend auf demselben Host; `BACKEND_URL` ist dieselbe Variable,
 *  die auch next.config.mjs für die /api-Weiterleitung benutzt. */
const BACKEND = process.env.BACKEND_URL || "http://localhost:8000";

/** Wie lange die Metadaten das erste Byte einer Seite aufhalten dürfen. */
export const VORSCHAU_GRENZE_MS = 1500;

async function holeVorschau(art: VorschauArt, key: string) {
  try {
    const res = await fetch(`${BACKEND}/api/council/preview/${art}/${encodeURIComponent(key)}`, {
      // Geteilte Links werden von Messengern oft im Schwarm abgerufen — eine
      // Viertelstunde Cache reicht völlig und hält die Last vom Backend fern.
      next: { revalidate: 900 },
      // Die Vorschau hält das HTML der Seite auf (generateMetadata läuft vor
      // dem ersten Byte). Ohne Grenze wartete ein hängendes Backend bis zu
      // 300 s — eine weiße Seite für eine Zeile Messenger-Vorschau. Kommt sie
      // nicht rasch, gibt es die allgemeine.
      signal: AbortSignal.timeout(VORSCHAU_GRENZE_MS),
    });
    if (!res.ok) return null;
    return (await res.json()) as ApiAntwort<"/council/preview/{kind}/{key}">;
  } catch {
    // Backend nicht erreichbar: lieber die allgemeine Vorschau als ein
    // kaputter Seitenaufruf — die Metadaten sind nie den Fehler wert.
    return null;
  }
}

/** Fertige `Metadata` für eine geteilte Detailseite. Ohne Treffer bleibt es bei
 *  den Vorgaben aus dem Wurzel-Layout — die kanonische Adresse steht trotzdem:
 *  Sie hängt nicht an der Vorschau, und ohne sie zählte jede Variante
 *  (`&zeig=…`, Tracking-Parameter) für Suchmaschinen als eigene Seite.
 *  `pfad` ist deshalb die bereinigte Adresse, nicht die aufgerufene. */
export async function vorschauMetadata(
  art: VorschauArt,
  key: string | undefined,
  pfad: string,
): Promise<Metadata> {
  if (!key) return {};
  const v = await holeVorschau(art, key);
  if (!v) return { alternates: { canonical: pfad } };
  const images = [v.image ?? VORSCHAUBILD];
  return {
    // Keep the search copy separate from the official messenger card.
    title: v.page_title ?? v.title,
    description: v.page_description ?? v.description,
    alternates: { canonical: pfad },
    openGraph: {
      title: v.title, description: v.description, url: pfad, type: "article",
      siteName: "Ratslotse", locale: "de_DE", images,
    },
    twitter: { card: "summary_large_image", title: v.title, description: v.description, images },
  };
}

/** The site's card picture (app/opengraph-image.png), named again here: a
 *  page that sets its own `openGraph` replaces the root layout's whole object,
 *  and with it the picture the file convention puts there — until 12/2026
 *  every shared decision, session, topic and person went out without one.
 *  Every page with an `openGraph` of its own names it, unless it has a picture
 *  of its own. */
export const VORSCHAUBILD = {
  url: "/opengraph-image.png", width: 1200, height: 630,
  alt: "Ratslotse — Lotti, die Lotsenmöwe, mit Küken: Beschlüsse des Oldenburger Stadtrats, durchsuchbar, verständlich und mit KI-Antworten.",
};

/* ── Wahl-Seiten ────────────────────────────────────────────────────────── */

type WahlKopf = { slug: string; short_title: string; date: string; kind: string };

/** Die Wahl im Fokus, für `generateMetadata`.
 *
 *  Bis 09/2026 standen Titel und Datum der Wahlseiten als Literale in ihren
 *  `layout.tsx` („Wahlabend — Ratswahl Oldenburg 2026"). Bei der nächsten Wahl
 *  wäre das der Text, der in jeder geteilten Vorschau und in jedem Suchtreffer
 *  falsch steht — und niemand sieht ihn beim Bauen.
 *
 *  Scheitert der Abruf, bleibt es bei den Vorgaben der Hülle: Eine Vorschau
 *  ist nie einen kaputten Seitenaufruf wert.
 */
export async function holeWahl(): Promise<WahlKopf | null> {
  try {
    const res = await fetch(`${BACKEND}/api/app-config`, {
      next: { revalidate: 900 }, signal: AbortSignal.timeout(VORSCHAU_GRENZE_MS),
    });
    if (!res.ok) return null;
    const config = (await res.json()) as { election?: WahlKopf | null };
    return config.election ?? null;
  } catch {
    return null;
  }
}

/** Tag, Monat und Jahr ausgeschrieben — „13. September 2026".
 *
 *  Eigene Fassung statt eines Imports aus `lib/wahlabend.ts`: Diese Datei
 *  läuft im Server-Build der Metadaten, und sie soll dafür keine Seiten-Logik
 *  mitziehen. Vier Zeilen Intl sind der billigere Preis. */
export function datumLang(iso: string): string {
  const d = new Date(`${iso}T12:00:00Z`);
  if (!Number.isFinite(d.getTime())) return iso;
  return new Intl.DateTimeFormat("de-DE", { day: "numeric", month: "long", year: "numeric", timeZone: "Europe/Berlin" }).format(d);
}
