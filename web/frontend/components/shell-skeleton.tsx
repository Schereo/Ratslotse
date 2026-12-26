"use client";

import type { ComponentType } from "react";
import dynamic from "next/dynamic";
import Image from "next/image";
import { usePathname } from "next/navigation";
import { TABLEISTE_HOEHE } from "@/components/nav";
import { CardListSkeleton, Skeleton } from "@/components/ui";
import { pageEndClass } from "@/lib/page-end";
import { cn, pfad } from "@/lib/utils";

function Content() {
  return (
    <>
      <Skeleton className="h-7 w-52" />
      <Skeleton className="mt-2 h-3.5 w-72" />
      <div className="mt-6"><CardListSkeleton rows={3} /></div>
    </>
  );
}

/** Pages that show their own shape from the first moment on. Each in a file of
 *  its own: this shell is part of every page. */
const SHAPES: Record<string, ComponentType> = {
  "/council": dynamic(() => import("@/components/council-placeholder").then((m) => m.CouncilPlaceholder), { loading: Content }),
  "/council/ideen": dynamic(() => import("@/components/ideen/skeleton").then((m) => m.IdeasSkeleton), { loading: Content }),
  "/wahlen": dynamic(() => import("@/components/wahlen/frame").then((m) => m.ElectionsSkeleton), { loading: Content }),
};

/** Die App-Hülle, solange die Anmeldung geprüft wird (Design 29a, P3).
 *
 *  Bewusst kein Nachbau der echten Navigation: Die Ziele stehen erst fest, wenn
 *  klar ist, wer da ist (Admin-Punkt, Zähler). Was hier steht, ist die *Form* —
 *  Logo, Seitenspalte, Kopf- und Fußleiste in ihren Maßen — damit nichts
 *  springt, wenn der Inhalt eintrifft, und die Marke im ersten Moment da ist.
 */
export function ShellSkeleton() {
  const pathname = pfad(usePathname());
  const Shape = SHAPES[pathname] ?? Content;
  return (
    <div className="flex min-h-screen flex-col desk:flex-row" aria-busy="true" aria-live="polite">
      <span className="sr-only">Ratslotse wird geladen …</span>

      {/* Seitenspalte (Desktop) */}
      <aside className="hidden w-60 shrink-0 flex-col border-r border-border bg-card desk:flex desk:sticky desk:top-0 desk:h-screen">
        <div className="flex items-center gap-2.5 px-4 py-4">
          <Image src="/icon-192.png" alt="" width={32} height={32} className="h-8 w-8 rounded-lg" priority />
          <span className="font-display text-lg font-bold text-foreground">Ratslotse</span>
        </div>
        <div className="space-y-1.5 px-3">
          {Array.from({ length: 5 }).map((_, i) => (
            <Skeleton key={i} className="h-9 w-full rounded-md" />
          ))}
          <Skeleton className="!mt-6 h-2.5 w-20" />
          {Array.from({ length: 3 }).map((_, i) => (
            <Skeleton key={i} className="h-9 w-full rounded-md" />
          ))}
        </div>
      </aside>

      {/* Kopfleiste (Mobil) — dieselben Maße wie die echte, damit nichts springt. */}
      <header className="sticky top-0 z-40 flex items-center gap-3 border-b border-border bg-card/95 px-4 pb-3 pt-[calc(env(safe-area-inset-top)+0.75rem)] backdrop-blur desk:hidden">
        <Image src="/icon-192.png" alt="" width={28} height={28} className="h-7 w-7 rounded-lg" priority />
        <span className="flex-1 font-display text-base font-bold text-foreground">Ratslotse</span>
        <Skeleton className="h-9 w-9 rounded-md" />
      </header>

      <main style={{ "--rl-unten": TABLEISTE_HOEHE } as React.CSSProperties}
        className={cn("flex min-w-0 flex-1 flex-col", pageEndClass(pathname))}>
        {/* weit (21:9): Der 1280er-Deckel ließ auf Ultrawide-Monitoren den
            halben Schirm brachliegen (Tims Befund 18.08.). Seiten mit
            Lesetext deckeln sich weiterhin selbst — hier wächst nur der
            Rahmen, den z. B. die Fragen-Seite für ihre Spalten nutzt. */}
        <div className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6 sm:py-8 lg:px-8 weit:max-w-[1600px]">
          <Shape />
        </div>
      </main>

      {/* Fußleiste (Mobil) */}
      {/* Gleiche Aufteilung der Safe Area wie in der echten Tab-Leiste —
          sonst springt der Inhalt beim Übergang vom Skelett zur Navigation. */}
      <div className="fixed inset-x-0 bottom-0 z-40 border-t border-border bg-card/90 pb-[calc(env(safe-area-inset-bottom)/2)] pt-[calc(env(safe-area-inset-bottom)/2)] backdrop-blur desk:hidden">
        <div className="flex h-[4.25rem] items-center justify-around px-2">
          {Array.from({ length: 5 }).map((_, i) => (
            <Skeleton key={i} className="h-9 w-12 rounded-lg" />
          ))}
        </div>
      </div>
    </div>
  );
}
