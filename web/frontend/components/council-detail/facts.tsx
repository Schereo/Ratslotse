"use client";

/* „Auf einen Blick“ beside the content of a decision and of an agenda item:
   what the head does not say. A fact stands once — in the head or here. */

import type { ReactNode } from "react";
import Link from "next/link";
import { ChevronDown, ExternalLink } from "lucide-react";
import { shortCommittee } from "@/lib/committees";
import { cn, formatDate } from "@/lib/utils";

export function FactsCard({ children }: { children: ReactNode }) {
  return (
    <section aria-labelledby="auf-einen-blick" className="rounded-2xl border border-border bg-card px-4 pb-1.5 pt-4 shadow-sm">
      <h2 id="auf-einen-blick" className="font-display text-base font-semibold text-foreground">Auf einen Blick</h2>
      <div className="mt-1.5 divide-y divide-border/70">{children}</div>
    </section>
  );
}

/** A name and its value on one line; `stacked`: the value below, over the
 *  whole width. */
export function Fact({ label, stacked = false, children }: { label: string; stacked?: boolean; children: ReactNode }) {
  return (
    <div className={cn("py-2.5 text-sm", !stacked && "flex gap-3")}>
      <h3 className={cn("text-meta font-normal text-muted-foreground", !stacked && "w-[4.75rem] flex-none pt-px")}>{label}</h3>
      <div className={cn("min-w-0 flex-1 text-foreground", stacked && "mt-1.5")}>{children}</div>
    </div>
  );
}

/** Further down a tap away, but in the document all along: the official wording. */
export function FactMore({ summary, children }: { summary: string; children: ReactNode }) {
  return (
    <details className="group">
      <summary className="-my-2.5 flex min-h-10 cursor-pointer list-none items-center gap-1 font-medium text-primary hover:underline [&::-webkit-details-marker]:hidden">
        {summary} <ChevronDown className="h-4 w-4 flex-none transition-transform group-open:rotate-180" aria-hidden />
      </summary>
      <div className="mt-2 pb-1">{children}</div>
    </details>
  );
}

/** The wording of an official paper, unchanged and marked as a quotation. */
export function Wording({ children }: { children: string }) {
  return <blockquote className="whitespace-pre-line border-l-2 border-border pl-2.5 text-hinweis text-foreground/90">„{children.trim()}“</blockquote>;
}

export function SourceLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a href={href} target="_blank" rel="noreferrer" className="relative inline-flex items-center gap-1.5 text-primary after:absolute after:inset-x-0 after:-inset-y-3 after:content-[''] hover:underline">
      {children} <ExternalLink className="h-3.5 w-3.5 flex-none" aria-hidden />
    </a>
  );
}

export type Stop = {
  key: string;
  committee: string;
  date: string | null;
  /** „angenommen“, „geplant“, „nichtöffentlich“ … */
  notes?: (string | null | undefined | false)[];
  href?: string | null;
  here?: boolean;
  ahead?: boolean;
};

/** So many stations stand there at once; a template went through thirteen. */
const STOPS = 6;

/** The way through the committees, oldest first: where it has been, where it
 *  is, what is planned. The results are words. A long way shows the stretch
 *  around this session, the rest is a tap away. */
export function Way({ stops }: { stops: Stop[] }) {
  if (stops.length <= STOPS + 1) return <Stops stops={stops} />;
  const here = stops.findIndex((s) => s.here);
  const from = Math.min(Math.max((here < 0 ? stops.length : here) - 2, 0), stops.length - STOPS);
  const before = stops.slice(0, from);
  const after = stops.slice(from + STOPS);
  return (
    <div className="space-y-2.5">
      {before.length > 0 && <FactMore summary={before.length === 1 ? "1 Station davor" : `${before.length} Stationen davor`}><Stops stops={before} /></FactMore>}
      <Stops stops={stops.slice(from, from + STOPS)} />
      {after.length > 0 && <FactMore summary={after.length === 1 ? "1 Station danach" : `${after.length} Stationen danach`}><Stops stops={after} /></FactMore>}
    </div>
  );
}

function Stops({ stops }: { stops: Stop[] }) {
  return (
    <ol className="relative ml-[5px] space-y-2.5 border-l-2 border-border pl-4">
      {stops.map((s) => {
        const name = shortCommittee(s.committee);
        return (
          <li key={s.key} className="relative">
            <span aria-hidden className={cn("absolute -left-[22px] top-[5px] h-2.5 w-2.5 rounded-full border-2",
              s.here ? "border-primary bg-primary" : s.ahead ? "border-primary/50 bg-card" : "border-card bg-muted-foreground/45")} />
            {s.href
              ? <Link href={s.href} prefetch={false} title={s.committee}
                  className="relative text-foreground underline decoration-muted-foreground/40 underline-offset-2 after:absolute after:inset-x-0 after:-inset-y-2 after:content-[''] hover:decoration-foreground">{name}</Link>
              : <span title={s.committee} className={cn(s.here && "font-semibold")}>{name}</span>}
            <span className="block text-meta tabular-nums text-muted-foreground">
              {[s.date ? formatDate(s.date) : "Termin offen", ...(s.notes ?? [])].filter(Boolean).join(" · ")}
            </span>
          </li>
        );
      })}
    </ol>
  );
}
