import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { GrosseThemenKacheln, type GrossesThema } from "@/components/grosse-themen";
import { KommunalwahlBanner } from "@/components/kommunalwahl-banner";
import { ClosingCTA, HeroCTA } from "@/components/landing-cta";
import { ExampleAnswer } from "@/components/landing/example-answer";
import { FeatureCards } from "@/components/landing/feature-cards";
import { LandingFrame } from "@/components/landing/frame";
import { LatestPoints } from "@/components/landing/latest-points";
import { LandingSearch } from "@/components/landing/search-field";
import { LiveStats } from "@/components/live-stats";
import { LottiHero } from "@/components/lotti-hero";
import { Mascot } from "@/components/mascot";
import { WahlabendBanner } from "@/components/wahlabend-hinweis";
import type { LandingContent } from "@/lib/page-data";
import { archivHref } from "@/lib/routes";

/** Die Startseite mit Suchfeld (Schalter `startseite-suche`): erst suchen, dann
 *  Echtes aus dem Rat, die großen Themen und eine belegte Antwort; was Ratslotse
 *  sonst kann, steht darunter. Alles außer der Vorschau am Feld steht im
 *  ausgelieferten HTML. Fehlt eine Antwort des Backends, fehlt ihr Abschnitt. */
export function Landing({ content, themen }: {
  content: LandingContent | null | undefined;
  themen: readonly GrossesThema[];
}) {
  return (
    <LandingFrame weit>
      <main id="inhalt">
        <section className="relative">
          {/* Nur die Fläche schneidet ab, nicht der Kopf: Die Vorschau am
              Suchfeld darf über ihn hinausragen. */}
          <div className="pointer-events-none absolute inset-0 overflow-hidden" aria-hidden>
            <div className="absolute inset-0 bg-gradient-to-b from-sky-50 to-transparent dark:from-slate-900/40" />
            <div className="absolute inset-0 bg-waves opacity-60 [mask-image:linear-gradient(to_bottom,black_65%,transparent)]" />
          </div>
          <div className="relative z-10 mx-auto grid max-w-6xl items-center gap-x-10 px-5 pb-6 pt-9 sm:pb-10 sm:pt-14 lg:grid-cols-[minmax(0,1.08fr)_minmax(0,1fr)] lg:pb-10 lg:pt-16 [@media(min-width:1024px)_and_(max-height:859px)]:pt-9">
            <div className="group/kopf min-w-0">
              <div className="flex items-start gap-2 lg:block">
                <div className="min-w-0 flex-1">
                  <p className="inline-flex items-center gap-1.5 rounded-full border border-primary/20 bg-primary/10 px-3 py-1 text-xs font-semibold text-primary">
                    Stadtrat Oldenburg
                  </p>
                  <h1 className="mt-3 hyphens-none text-balance font-display text-[34px] font-extrabold leading-[1.06] tracking-tight text-foreground winzig:text-[30px] sm:text-[52px] lg:mt-4 lg:leading-[1.05] xl:text-[62px]">
                    Was beschließt eigentlich der Rat?
                  </h1>
                </div>
                {/* Unterhalb der Bühne steht Lotti neben der Überschrift: Das
                    Feld gehört in den ersten Bildschirm. Sie nickt, statt zu
                    winken: Das steht im kleinen Blatt (0,2 statt 1,2 MB). */}
                <Mascot regung="nickt" decorative className="-mr-2 mt-5 h-24 w-24 flex-none winzig:h-20 winzig:w-20 sm:mt-0 sm:h-40 sm:w-40 lg:hidden" />
              </div>
              <p className="mt-3 max-w-xl text-pretty text-lg leading-snug text-muted-foreground lg:mt-5 lg:text-xl lg:leading-relaxed">
                Beschlüsse und Sitzungen des Oldenburger Stadtrats, verständlich erklärt.
              </p>
              <div className="mt-5 lg:mt-7">
                <LandingSearch keywords={content?.keywords ?? []} themen={themen} />
              </div>
              {/* Steht eine Frage im Feld, hat sie ihren eigenen Knopf — zwei
                  orange untereinander wären einer zu viel. Am Rechner liegt der
                  Kasten über dieser Zeile: Sie bleibt als Platz stehen, damit
                  nichts springt und kein halber Knopf darunter hervorschaut. */}
              <div className="mt-6 flex flex-wrap items-center gap-3 group-has-[[data-frage]]/kopf:hidden sm:group-has-[[data-frage]]/kopf:invisible sm:group-has-[[data-frage]]/kopf:flex">
                <HeroCTA />
                <Link href={archivHref()} prefetch={false} className="inline-flex min-h-11 items-center rounded-xl border border-border bg-background/70 px-5 text-sm font-medium text-foreground backdrop-blur transition-colors hover:bg-muted">
                  Ratsarchiv
                </Link>
              </div>
              <LiveStats inline links />
            </div>
            {/* Die Bühne der Lotsen-Familie (s. lotti-hero.tsx) — nur am
                Rechner, dort so groß wie zuvor. */}
            <div className="hidden min-w-0 lg:block">
              <LottiHero className="w-full lg:h-[420px]" />
              <p className="text-balance text-center text-sm text-muted-foreground">
                Lotti und ihre Familie lotsen dich durch den Rat
              </p>
            </div>
          </div>
        </section>

        {/* Um den Wahltag (`election.prominent`): der Weg zu den Zahlen. */}
        <div className="[&>section]:max-w-6xl">
          <WahlabendBanner />
        </div>
        <KommunalwahlBanner />

        <div className="mx-auto max-w-6xl space-y-10 px-5 pb-12 pt-6 empty:hidden sm:pt-8 lg:space-y-14 lg:pb-16 lg:pt-10">
          <LatestPoints points={content?.points ?? []} />
          <GrosseThemenKacheln themen={themen} titelClassName="sm:text-2xl" />
        </div>

        <ExampleAnswer />

        <section aria-labelledby="was-noch-geht" className="mx-auto max-w-6xl px-5 py-12 lg:py-16">
          <div className="mb-5 flex flex-wrap items-center justify-between gap-x-4">
            <h2 id="was-noch-geht" className="font-display text-xl font-bold tracking-tight text-foreground sm:text-2xl">
              Das kannst du mit Ratslotse machen
            </h2>
            {/* /docs ist die statische Technik-Doku außerhalb des App-Routers — plain <a>. */}
            <a href="/docs" className="inline-flex min-h-11 items-center gap-1 text-sm font-semibold text-primary hover:underline">
              Wie es funktioniert <ArrowRight className="h-4 w-4" aria-hidden />
            </a>
          </div>
          <FeatureCards neu />
        </section>

        <section className="mx-auto max-w-6xl px-5 pb-16">
          <div className="flex flex-col items-center gap-5 rounded-3xl border border-border bg-card p-8 text-center shadow-lifted sm:flex-row sm:gap-7 sm:p-8 sm:text-left lg:px-10">
            <Mascot pose="celebrate" className="h-24 w-24 flex-none lg:h-28 lg:w-28" />
            <div className="min-w-0 sm:flex-1">
              <h2 className="font-display text-2xl font-bold tracking-tight text-foreground">Bereit, reinzuschauen?</h2>
              <p className="mt-1.5 text-muted-foreground">Konto erstellen und den Rat durchsuchen — kostenlos.</p>
            </div>
            <ClosingCTA />
          </div>
        </section>
      </main>
    </LandingFrame>
  );
}
