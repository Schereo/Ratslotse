import type { Metadata } from "next";
import { vorschauMetadata } from "@/lib/share-metadata";
import { punktHref } from "@/lib/routes";
import View from "./view";

type Props = { searchParams: Promise<{ ksinr?: string; top?: string }> };

/** Ein Tagesordnungspunkt auf seiner eigenen Seite (Plan Sitzungsseite,
 *  Schritt 4): Nummer und Titel in die Link-Vorschau. */
export async function generateMetadata({ searchParams }: Props): Promise<Metadata> {
  const { ksinr, top } = await searchParams;
  const nr = top?.trim();
  const key = ksinr && /^\d+$/.test(ksinr) && nr ? `${ksinr}|${nr}` : undefined;
  return vorschauMetadata("punkt", key, key ? punktHref(Number(ksinr), nr!) : "");
}

export default function Page() {
  return <View />;
}
