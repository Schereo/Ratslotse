import type { Metadata } from "next";
import { vorschauMetadata } from "@/lib/share-metadata";
import { sitzungHref } from "@/lib/routes";
import View from "./view";

type Props = { searchParams: Promise<{ ksinr?: string }> };

/** Die geteilte Sitzung: Gremium und Datum in die Link-Vorschau (die Vorschau
 *  gab es für Sitzungen schon, sie hing nur an der Listen-Adresse). */
export async function generateMetadata({ searchParams }: Props): Promise<Metadata> {
  const { ksinr } = await searchParams;
  const nr = ksinr && /^\d+$/.test(ksinr) ? ksinr : undefined;
  // Kanonisch ohne `&top=`: Der Sprung zu einem Punkt ist dieselbe Seite.
  return vorschauMetadata("sitzung", nr, nr ? sitzungHref(Number(nr)) : "");
}

export default function Page() {
  return <View />;
}
