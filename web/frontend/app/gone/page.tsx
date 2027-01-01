import type { Metadata } from "next";
import Link from "next/link";
import { Button } from "@/components/ui";
import { LottiMoment } from "@/components/lotti-moment";

export const metadata: Metadata = {
  title: "Seite nicht mehr vorhanden | Ratslotse",
  robots: { index: false, follow: false },
};

/** What the proxy shows, with status 410, where a page was taken down for good
 *  (lib/gone-page.ts). */
export default function Gone() {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-waves px-4 text-center">
      <LottiMoment name="verlaufen" className="h-44" />
      <h1 className="mt-4 text-xl font-semibold text-foreground">Diese Seite gibt es nicht mehr.</h1>
      <p className="mt-2 max-w-sm text-balance text-sm leading-relaxed text-muted-foreground">
        Themen, Beschlüsse und Sitzungen findest du über die Suche.
      </p>
      <Link href="/suche" className="mt-6 inline-block">
        <Button>Zur Suche</Button>
      </Link>
    </div>
  );
}
