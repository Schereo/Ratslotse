import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { Mascot } from "@/components/mascot";
import { LandingQaDemo } from "@/components/landing-qa-demo";
import { HeaderCTA } from "@/components/landing-cta";
import { LiveStats } from "@/components/live-stats";
import { LottiHero } from "@/components/lotti-hero";
import { KommunalwahlBanner } from "@/components/kommunalwahl-banner";
import { WahlabendBanner } from "@/components/wahlabend-hinweis";
import { FeatureCards } from "@/components/landing/feature-cards";
import { LandingFrame } from "@/components/landing/frame";

/** Die Startseite, wie sie bis 12/2026 war — sie gilt, solange der Schalter
 *  `startseite-suche` aus ist, und fliegt mit ihm raus. */
export function ClassicLanding() {
  return (
    <LandingFrame>
      <main id="inhalt">
        {/* Hero — text (server-rendered for SEO) + Lotti-Familien-Hafenszene */}
        <section className="relative overflow-hidden">
          <div className="pointer-events-none absolute inset-0 bg-gradient-to-b from-sky-50 to-transparent dark:from-slate-900/40" aria-hidden />
          <div className="pointer-events-none absolute inset-0 bg-waves opacity-60" aria-hidden />
          <div className="relative z-10 mx-auto grid max-w-6xl items-center gap-12 px-5 py-16 sm:py-20 lg:grid-cols-2 lg:gap-10">
            <div className="text-center lg:text-left">
              <p className="inline-flex items-center gap-1.5 rounded-full border border-primary/20 bg-primary/10 px-3 py-1 text-xs font-semibold text-primary">
                Stadtrat Oldenburg
              </p>
              <h1 className="mt-4 hyphens-none text-balance font-display text-[40px] font-extrabold leading-[1.05] tracking-tight text-foreground sm:text-[52px] lg:text-[62px]">
                Was beschließt eigentlich der Rat?
              </h1>
              <p className="mx-auto mt-5 max-w-xl text-lg leading-relaxed text-muted-foreground lg:mx-0">
                Mit Ratslotse kannst du Beschlüsse des Oldenburger Stadtrats durchsuchen, vergleichen und besser
                verstehen. Stell Fragen in eigenen Worten, entdecke Themen auf der Karte und sieh dir Analysen an —
                direkt aus der amtlichen Quelle, ohne dich durch PDFs zu arbeiten.
              </p>
              <div className="mt-8 flex flex-wrap items-center justify-center gap-3 lg:justify-start">
                {/* DIE eine Signal-Handlung der Landing (RL-101). */}
                <Link href="/register" className="inline-flex items-center gap-1.5 rounded-xl bg-signal px-5 py-2.5 text-sm font-semibold text-signal-foreground shadow-[0_8px_22px_-10px_hsl(19_92%_45%/0.6)] transition-[opacity,transform] duration-200 ease-out-strong active:scale-[0.97] [@media(hover:hover)_and_(pointer:fine)]:hover:-translate-y-0.5 [@media(hover:hover)_and_(pointer:fine)]:hover:opacity-95">
                  Kostenlos registrieren <ArrowRight className="h-4 w-4" />
                </Link>
                {/* /docs ist die statische Technik-Doku außerhalb des App-Routers — plain <a>. */}
                <a href="/docs" className="inline-flex items-center rounded-xl border border-border bg-background/70 px-5 py-2.5 text-sm font-medium text-foreground backdrop-blur transition-colors hover:bg-muted">
                  Wie es funktioniert
                </a>
              </div>
              <LiveStats inline />
            </div>
            {/* Die Lotsen-Familie als Hero-Bild (Design „Lotti Hero Familie"):
                gerechnet statt gezeichnet — sie folgt dem Mauszeiger, blinzelt,
                atmet und hüpft. Wo die Szene ausbleibt (schmales Fenster,
                reduzierte Bewegung), steht dieselbe Familie als Bild —
                s. lotti-hero.tsx. */}
            <div className="mt-8 min-w-0 lg:mt-0">
              <LottiHero className="h-48 w-full sm:h-60 lg:h-[380px]" />
              <p className="mt-2 text-balance text-center text-sm text-muted-foreground lg:mt-0">
                Lotti und ihre Familie lotsen dich durch den Rat
              </p>
            </div>
          </div>
        </section>

        {/* Um den Wahltag (`election.prominent`): der Weg zu den Zahlen. */}
        <WahlabendBanner />

        {/* Befristet bis zur Ratswahl am 13.09.: der Weg zum Wahl-Check —
            nimmt sich nach dem Wahltag selbst aus der Seite. */}
        <KommunalwahlBanner />

        {/* Live-Demo als Beweis (RL-302): Was der Hero verspricht, steht hier
            zum Anfassen. Lotti zeigt darauf, Badge „LIVE AUSPROBIEREN";
            Autoplay + Sizer aus landing-qa-demo. */}
        <section className="border-y border-border bg-muted/20">
          <div className="mx-auto max-w-3xl px-5 pb-12 pt-14 sm:pt-16">
            <div className="relative">
              {/* Höher gesetzt als im Hero: Die Demo-Karte ist hier breiter, und
                  auf ihrer Höhe lägen sonst „Fragen"-Knopf und DEMO-Marke unter
                  der Möwe. Sie schaut jetzt über die Kante statt auf die Knöpfe. */}
              <Mascot regung="zeigt-runter" className="pointer-events-none absolute -top-[74px] right-2 z-10 h-[104px] w-[104px] sm:-top-[86px] sm:right-6 sm:h-[116px] sm:w-[116px]" />
              <span className="absolute -top-3 left-5 z-10 rounded-full bg-signal px-3 py-1 font-mono text-[10px] font-semibold uppercase tracking-[0.14em] text-signal-foreground shadow-sm">
                Live ausprobieren
              </span>
              <LandingQaDemo />
            </div>
          </div>
        </section>

        {/* Features — asymmetrisches Bento statt drei gleicher Spalten */}
        <section className="border-y border-border bg-muted/30">
          <div className="mx-auto max-w-5xl px-5 py-16">
            <FeatureCards />
          </div>
        </section>

        {/* Closing CTA */}
        <section className="mx-auto max-w-3xl px-5 py-16">
          <div className="flex flex-col items-center gap-5 rounded-3xl border border-border bg-card p-8 text-center shadow-lifted sm:p-10">
            <Mascot pose="celebrate" className="h-24 w-24" />
            <div>
              <h2 className="text-2xl font-bold tracking-tight text-foreground">Bereit, reinzuschauen?</h2>
              <p className="mt-2 text-muted-foreground">Konto erstellen und den Rat durchsuchen — kostenlos.</p>
            </div>
            <HeaderCTA />
          </div>
        </section>
      </main>
    </LandingFrame>
  );
}
