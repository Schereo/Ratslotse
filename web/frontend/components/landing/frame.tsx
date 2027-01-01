import { Suspense } from "react";
import Link from "next/link";
import { Brand } from "@/components/brand";
import { PeekingChick } from "@/components/peeking-chick";
import { HeaderCTA } from "@/components/landing-cta";
import { LandingRedirect } from "@/components/landing-redirect";
import { HeuteLeiste } from "@/components/heute-leiste";
import { WahlenFussLink } from "@/components/wahlabend-hinweis";
import { LottiThemeSwitch } from "@/components/theme-switch";
import { JsonLd } from "@/components/server-page";
import { archivHref, sucheHref } from "@/lib/routes";
import { websiteJsonLd } from "@/lib/structured-data";
import { cn } from "@/lib/utils";

/** Kopfzeile, Leiste „Heute im Rat" und Fußzeile der Startseite — gleich in
 *  der bisherigen und der neuen Fassung (Schalter `startseite-suche`).
 *
 *  `weit`: Kopf und Fuß so breit wie Leiste und Inhalt. Die bisherige Fassung
 *  hält sie schmaler; ihre Marke sitzt am Rechner 64 px weiter innen als alles
 *  darunter. */
export function LandingFrame({ weit = false, children }: { weit?: boolean; children: React.ReactNode }) {
  const breite = weit ? "max-w-6xl" : "max-w-5xl";
  return (
    <div className="min-h-screen bg-background">
      {/* useSearchParams (Fluchttür ?start=1) braucht eine Suspense-Grenze. */}
      <Suspense fallback={null}>
        <LandingRedirect />
      </Suspense>
      <PeekingChick />
      {/* Tastatur-Nutzer*innen springen direkt zum Inhalt (visuell versteckt bis fokussiert). */}
      <a
        href="#inhalt"
        className="sr-only focus:not-sr-only focus:absolute focus:left-3 focus:top-3 focus:z-50 focus:rounded-lg focus:bg-primary focus:px-4 focus:py-2 focus:text-sm focus:font-semibold focus:text-primary-foreground"
      >
        Zum Inhalt springen
      </a>
      <header className="sticky top-0 z-30 border-b border-border bg-background/90 backdrop-blur">
        {/* Bei 320 px passten Marke, Schalter und „Anmelden →" mit den
            Abständen des Schreibtischs nicht nebeneinander: 14 px Überbreite,
            die ganze Seite ließ sich seitwärts schieben (bis 10/2026 als
            `test.fail` in 14-layout festgehalten). Schmal rücken sie enger. */}
        <div className={cn("mx-auto flex items-center justify-between px-4 py-3.5 sm:px-5", breite)}>
          <Link href="/">
            <Brand className={weit ? "winzig:[&>span]:sr-only" : undefined} />
          </Link>
          <div className="flex items-center gap-2 sm:gap-4">
            {/* Gäste haben kein Konto → „Erscheinungsbild" — der Schalter ist
                hier der einzige Weg, das Farbschema zu wählen. */}
            <LottiThemeSwitch />
            <HeaderCTA />
          </div>
        </div>
      </header>

      <HeuteLeiste />

      {children}

      {/* Die Seite und ihre Suche als WebSite mit SearchAction (lib/structured-data.ts). */}
      <JsonLd data={websiteJsonLd()} />
      <footer className="border-t border-border">
        <div className={cn("mx-auto flex flex-wrap items-center justify-between gap-3 px-5 py-6 text-sm text-muted-foreground", breite)}>
          <span className="max-w-md text-balance">
            © Ratslotse — Ratsinformationen für Oldenburg. Ein privates Bürgerprojekt, kein Angebot der Stadt.
          </span>
          {/* Fußzeile ohne Vorladen: selten geklickt, und allein /changelog
              brachte beim Herunterscrollen 78 KB mit. */}
          <div className="flex flex-wrap gap-4">
            {/* Ratsarchiv und Suche ohne Konto (12/2026): der Weg, auf dem
                Suchmaschinen und Agenten von hier aus alle Ratsseiten finden. */}
            <Link href={archivHref()} prefetch={false} className="hover:text-foreground">Ratsarchiv</Link>
            <Link href={sucheHref()} prefetch={false} className="hover:text-foreground">Suche</Link>
            <WahlenFussLink className="hover:text-foreground" />
            <Link href="/hilfe" prefetch={false} className="hover:text-foreground">Hilfe &amp; Kontakt</Link>
            <a href="/docs" className="hover:text-foreground">Technik-Doku</a>
            <Link href="/changelog" prefetch={false} className="hover:text-foreground">Changelog</Link>
            <Link href="/impressum" prefetch={false} className="hover:text-foreground">Impressum</Link>
            <Link href="/datenschutz" prefetch={false} className="hover:text-foreground">Datenschutz</Link>
            <Link href="/barrierefreiheit" prefetch={false} className="hover:text-foreground">Barrierefreiheit</Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
