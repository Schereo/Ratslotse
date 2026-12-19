import type { Metadata } from "next";
import { vorschauMetadata, VORSCHAUBILD } from "@/lib/share-metadata";
import { sitzungHref } from "@/lib/routes";
import View from "./view";

type Props = { searchParams: Promise<{ ksinr?: string; q?: string; tab?: string }> };

/** Design 29a, P1 — die Sitzungs-Ansicht lebt als `?ksinr=` auf dieser Seite
 *  (lib/routes.ts sessionHref). Mit Sitzung im Link zeigt die Vorschau Gremium
 *  und Datum, sonst bleibt es beim sprechenden Seitentitel. */
export async function generateMetadata({ searchParams }: Props): Promise<Metadata> {
  const { ksinr, tab, q: rawQuery } = await searchParams;
  if (ksinr && /^\d+$/.test(ksinr)) {
    // Kanonisch ist die offene Seite der Sitzung — die Liste hier verlangt
    // ein Konto und ist für Suchmaschinen gesperrt (lib/robots.ts).
    return vorschauMetadata("sitzung", ksinr, sitzungHref(Number(ksinr)));
  }
  // Seit dem Split heißt die Seite „Suche" — außer der Link zeigt auf einen
  // der Geschwister-Tabs, die weiter hier wohnen.
  const TAB_TITEL: Record<string, string> = {
    sessions: "Sitzungen", topics: "Stadtkarte", analysis: "Analyse" };
  const tabTitel = TAB_TITEL[tab ?? ""];
  if (tabTitel) return { title: tabTitel };
  const q = rawQuery?.trim();
  const title = q ? `„${q}“ — Suche` : "Suche";
  const text =
    "Beschlüsse des Oldenburger Stadtrats durchsuchen — "
    + "mit Ergebnis, Gremium, Datum und Quellenangabe.";
  // openGraph mitgeben, nicht nur title/description: Messenger lesen die
  // og:-Felder zuerst — ohne sie zeigte eine geteilte Suche wieder die
  // allgemeine Kachel, genau das, was 29a abstellen sollte.
  return { title: title, description: text, openGraph: { title: title, description: text, images: [VORSCHAUBILD] } };
}

export default function Page() {
  return <View />;
}
