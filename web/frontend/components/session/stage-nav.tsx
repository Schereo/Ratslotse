"use client";

/* Die Etappen einer Sitzung zum Springen: Die Tagesordnung des Rats ist auf
   dem Telefon über zwanzig Bildschirme lang, und nach dem ersten Rollen wusste
   man weder, wo man ist, noch was noch kommt.

   Zwei Formen derselben Liste — breit in der Seitenspalte, sonst als Leiste
   über den Karten. Die Ziele sind gewöhnliche Anker (`stageDomId`); hier wird
   nur gemessen, welche Etappe gerade oben steht. */

import { Star } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { SessionCourse } from "@/lib/course";
import { useAuth } from "@/lib/auth";
import { cn } from "@/lib/utils";

export const stageDomId = (index: number) => `etappe-${index + 1}`;

/** Ab so vielen Etappen lohnt der Weg — darunter ist die Seite kurz genug. */
export const STAGE_NAV_FROM = 4;

/** Welche Etappe oben steht: die letzte, deren Kopf unter der Oberkante
 *  durchgelaufen ist. `null`, solange man noch über der Tagesordnung ist. */
function useActiveStage(count: number): [number | null, (i: number) => void] {
  const [active, setActive] = useState<number | null>(null);
  // Nach einem Klick gilt das Ziel, bis der Sprung zu Ende ist: Die letzten
  // Etappen erreichen die Oberkante nie. Danach misst erst das nächste Rollen
  // wieder — auch das am Rollbalken oder über „Zurück“.
  const pinned = useRef(false);
  const settled = useRef<ReturnType<typeof setTimeout> | null>(null);
  const releaseIn = (ms: number) => {
    if (settled.current) clearTimeout(settled.current);
    settled.current = setTimeout(() => { pinned.current = false; }, ms);
  };
  useEffect(() => {
    let frame = 0;
    const measure = () => {
      frame = 0;
      if (pinned.current) return;
      let best: number | null = null;
      for (let i = 0; i < count; i++) {
        const top = document.getElementById(stageDomId(i))?.getBoundingClientRect().top;
        if (top != null && top <= 180) best = i;
      }
      setActive(best);
    };
    const onScroll = () => {
      if (pinned.current) releaseIn(200);
      if (!frame) frame = requestAnimationFrame(measure);
    };
    const release = () => { pinned.current = false; };
    // `capture`: Am Schreibtisch rollt nicht das Fenster, sondern der Inhaltsbereich.
    document.addEventListener("scroll", onScroll, { capture: true, passive: true });
    window.addEventListener("wheel", release, { passive: true });
    window.addEventListener("touchmove", release, { passive: true });
    window.addEventListener("keydown", release);
    measure();
    return () => {
      if (frame) cancelAnimationFrame(frame);
      if (settled.current) clearTimeout(settled.current);
      document.removeEventListener("scroll", onScroll, { capture: true });
      window.removeEventListener("wheel", release);
      window.removeEventListener("touchmove", release);
      window.removeEventListener("keydown", release);
    };
  }, [count]);
  return [active, (i) => { pinned.current = true; releaseIn(600); setActive(i); }];
}

const hasImportant = (course: SessionCourse, i: number) =>
  course.stages[i].cells.some((c) => c.items.some((nr) => course.items[nr]?.important));

const Wichtig = () => (
  <>
    <Star className="h-3 w-3 flex-none fill-current text-primary" aria-hidden />
    <span className="sr-only">(mit wichtigem Punkt)</span>
  </>
);

/** Seitenspalte: die ganze Liste, bleibt beim Rollen stehen. */
export function StageList({ course, className }: { course: SessionCourse; className?: string }) {
  const { user } = useAuth();
  const [active, choose] = useActiveStage(course.stages.length);
  return (
    <nav aria-labelledby="etappen-titel"
      className={cn("sticky max-h-[calc(100svh-7rem)] overflow-y-auto rounded-xl border border-border bg-card p-4 shadow-sm",
        // Ohne Konto bleibt die Kopfleiste auch am Schreibtisch oben stehen.
        user ? "top-[calc(env(safe-area-inset-top)+4.75rem)] desk:top-6" : "top-20", className)}>
      <h2 id="etappen-titel" className="font-mono text-meta uppercase tracking-[0.06em] text-muted-foreground">Etappen</h2>
      <ol className="mt-2 border-l-2 border-border">
        {course.stages.map((s, i) => {
          const on = i === active;
          return (
            <li key={i}>
              <a href={`#${stageDomId(i)}`} onClick={() => choose(i)} aria-current={on ? "true" : undefined}
                className={cn("-ml-0.5 flex min-h-8 items-center gap-2 rounded-r-md border-l-2 py-1 pl-3 pr-1 text-sm leading-snug transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                  on ? "border-primary font-medium text-primary" : "border-transparent text-foreground hover:bg-accent")}>
                <span className="min-w-0 flex-1">{s.name}</span>
                {hasImportant(course, i) && <Wichtig />}
                <span className="flex-none font-mono text-[11px] tabular-nums text-muted-foreground">
                  {s.count}<span className="sr-only"> {s.count === 1 ? "Punkt" : "Punkte"}</span>
                </span>
              </a>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}

/** Schmal (und neben der Beschluss-Vorschau): eine Leiste zum Wischen. */
export function StageBar({ course, className }: { course: SessionCourse; className?: string }) {
  const { user } = useAuth();
  const [active, choose] = useActiveStage(course.stages.length);
  const row = useRef<HTMLDivElement>(null);
  // Die aktive Etappe bleibt in der Leiste im Bild.
  useEffect(() => {
    const el = row.current;
    const chip = el?.querySelector<HTMLElement>('[aria-current="true"]');
    if (!el || !chip) return;
    const g = el.getBoundingClientRect();
    const c = chip.getBoundingClientRect();
    if (c.left < g.left + 8) el.scrollBy({ left: c.left - g.left - 16 });
    else if (c.right > g.right - 8) el.scrollBy({ left: c.right - g.right + 16 });
  }, [active]);
  // `relative` an der Leiste: Die unsichtbaren Zusätze für Vorleseprogramme
  // sind absolut gesetzt und verbreiterten sonst die Seite statt der Leiste.
  return (
    <nav aria-label="Etappen der Tagesordnung"
      className={cn("print-hidden sticky z-10 -mx-1 bg-background/95 px-1 py-1.5 backdrop-blur",
        user ? "top-[calc(env(safe-area-inset-top)+3.8125rem)] desk:top-0" : "top-[calc(env(safe-area-inset-top)+3.5rem)]", className)}>
      <div ref={row} className="scrollbar-none relative flex gap-1 overflow-x-auto">
        {course.stages.map((s, i) => {
          const on = i === active;
          return (
            <a key={i} href={`#${stageDomId(i)}`} onClick={() => choose(i)} aria-current={on ? "true" : undefined}
              className={cn("inline-flex h-9 flex-none items-center gap-1.5 whitespace-nowrap rounded-full px-3 text-[13px] font-medium focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring",
                on ? "bg-primary/10 text-primary" : "text-muted-foreground hover:text-foreground")}>
              {s.name}
              {hasImportant(course, i) && <Wichtig />}
            </a>
          );
        })}
      </div>
    </nav>
  );
}
