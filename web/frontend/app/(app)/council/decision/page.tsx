import type { Metadata } from "next";
import { vorschauMetadata } from "@/lib/share-metadata";
import { decisionHref } from "@/lib/routes";
import View from "./view";

type Props = { searchParams: Promise<{ id?: string }> };

/** Design 29a, P1 — schlanke Server-Hülle: schreibt Titel, Ergebnis, Gremium
 *  und Datum in die Link-Vorschau. Die Ansicht selbst bleibt unverändert. */
export async function generateMetadata({ searchParams }: Props): Promise<Metadata> {
  const { id } = await searchParams;
  const nr = id && /^\d+$/.test(id) ? id : undefined;
  return vorschauMetadata("decision", nr, nr ? decisionHref(nr) : "");
}

export default function Page() {
  return <View />;
}
