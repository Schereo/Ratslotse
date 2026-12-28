import type { Metadata } from "next";
import Link from "next/link";
import { PageFrame } from "@/components/page-frame";
import { WithAppConfig } from "@/components/server-page";
import { WordSearch } from "@/components/trends/word-search";
import { TITEL } from "@/components/archiv";
import { isAnonymous, loadAppConfig, loadTrendWords } from "@/lib/page-data";
import { archivHref } from "@/lib/routes";

/**
 * `/analyse` — the word search of the analysis, readable without an account
 * (Tim, 28.12.2026). It is where our films and posts lead that ask "how often
 * did your word come up in the council?": a page that wants an account first
 * would not answer.
 *
 * Signed-in readers see it only with a word (`?wort=`, from `/insta`) — without
 * one the proxy takes them to the analysis, where the same card stands among
 * the others. The numbers come with the page, so
 * the first word is there without JavaScript.
 */
export const metadata: Metadata = {
  title: "Wie oft kam ein Wort im Oldenburger Rat vor? | Ratslotse",
  description: "Ein Wort eingeben und sehen, in wie vielen Sitzungen von Rat und Ausschüssen es seit 2007 auf der Tagesordnung stand, Jahr für Jahr. Ohne Konto.",
  alternates: { canonical: "/analyse" },
};

export default async function Page({ searchParams }: { searchParams: Promise<{ wort?: string | string[] }> }) {
  const [{ wort }, anonymous, config, words] = await Promise.all([searchParams, isAnonymous(), loadAppConfig(), loadTrendWords()]);
  const word = [wort].flat()[0]?.trim().slice(0, 40);
  return (
    <PageFrame anonymous={anonymous}>
      <WithAppConfig config={config} onlyUntilLoaded>
        <div className="mx-auto max-w-5xl">
          <h1 className={TITEL}>Wie oft kam dein Wort im Rat vor?</h1>
          <p className="mt-2 text-meta text-muted-foreground">
            Gezählt aus den Tagesordnungen und Protokollen von Rat und Ausschüssen.
          </p>
          <div className="mt-5 @container">
            <WordSearch data={words ?? null} start={word || undefined} />
          </div>
          <p className="mt-4 text-sm text-muted-foreground">
            <Link href={archivHref({ gremium: "Rat" })} className="textlink">Wer im neuen Rat sitzt</Link>
            {" · "}
            <Link href={`/login?weiter=${encodeURIComponent("/council?tab=analysis")}`} className="textlink">Mehr Auswertungen mit Konto</Link>
          </p>
        </div>
      </WithAppConfig>
    </PageFrame>
  );
}
