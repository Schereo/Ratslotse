import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { PageFrame } from "@/components/page-frame";
import { JsonLd, WithAppConfig } from "@/components/server-page";
import type { Punkt } from "@/components/session/item-sections";
import { isAnonymous, loadAppConfig, loadItem } from "@/lib/page-data";
import { vorschauMetadata } from "@/lib/share-metadata";
import { punktHref } from "@/lib/routes";
import { itemJsonLd } from "@/lib/structured-data";
import View from "./view";

type Props = { searchParams: Promise<{ ksinr?: string | string[]; top?: string | string[] }> };

/** Sitzung und Nummer aus der Adresse — so, wie die Ansicht sie liest
 *  (`Number(ksinr)`, `top` getrimmt), damit beide denselben Abruf meinen. */
async function itemKey(searchParams: Props["searchParams"]): Promise<{ ksinr: number; nr: string } | undefined> {
  const sp = await searchParams;
  const k = Array.isArray(sp.ksinr) ? sp.ksinr[0] : sp.ksinr;
  const nr = (Array.isArray(sp.top) ? sp.top[0] : sp.top)?.trim();
  return k && /^\d+$/.test(k) && Number(k) > 0 && nr ? { ksinr: Number(k), nr } : undefined;
}

/** Ein Tagesordnungspunkt auf seiner eigenen Seite (Plan Sitzungsseite,
 *  Schritt 4): Nummer und Titel in die Link-Vorschau. */
export async function generateMetadata({ searchParams }: Props): Promise<Metadata> {
  const key = await itemKey(searchParams);
  return vorschauMetadata("punkt", key ? `${key.ksinr}|${key.nr}` : undefined,
    key ? punktHref(key.ksinr, key.nr) : "");
}

/** Für Gäste kommt der Punkt fertig vom Server (components/page-frame.tsx);
 *  mit Sitzungs-Cookie bleibt alles wie bisher (s. council/decision/page.tsx).
 *  Ob die Seite den Punkt zeigt oder auf die Sitzung verweist, entscheidet
 *  weiter der Schalter `punkt-seite` — auf dem Server wie im Browser, weil die
 *  Schalter mitkommen (`WithAppConfig`). */
export default async function Page({ searchParams }: Props) {
  const key = await itemKey(searchParams);
  if (!key) notFound();
  if (!(await isAnonymous())) return <PageFrame anonymous={false}><View /></PageFrame>;
  const [item, config] = await Promise.all([loadItem(key.ksinr, key.nr), loadAppConfig()]);
  if (item === null) notFound();
  const on = Boolean(config?.features?.includes("punkt-seite"));
  return (
    <PageFrame anonymous>
      {item && on && <JsonLd data={itemJsonLd(item, item.course_item?.short_title || item.item.title)} />}
      <WithAppConfig config={config}>
        <View initial={item
          ? { path: `/council/session/${key.ksinr}/item?nr=${encodeURIComponent(key.nr)}`, data: item as unknown as Punkt }
          : null} />
      </WithAppConfig>
    </PageFrame>
  );
}
