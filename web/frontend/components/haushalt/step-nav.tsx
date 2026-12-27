"use client";

// "Schritt 3 von 12" as a control (switch `haushalt-kompakt`): one tap shows
// all twelve steps, the arrow goes to the next one.
//
// Until 12/2026 a phone had no way through the section except the link at the
// very end of each page — after up to seventeen screens. On a computer the
// twelve dots led everywhere but told no names until one pointed at them.
//
// Two forms of one thing, chosen by the width of the window (640 px, where the
// path has always begun):
//
//  * `StepBar` — phones: a row of its own above the title. The list opens in
//    place and pushes the page down; nothing covers anything.
//  * `StepMenu` — from 640 px: next to the title, with the dots from 1024 px.
//    The list opens as a non-modal panel under its button; Escape, a click
//    beside it or leaving it with the keyboard closes it.
//
// Both draw `StepList`. The steps come from `wegweiser.tsx`, the only source of
// their order.

import { type ReactNode, useEffect, useId, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowRight, ChevronDown, Route } from "lucide-react";
import { ETAPPEN, SCHRITTE, SchrittMarke } from "@/components/haushalt/wegweiser";
import { useFortschritt } from "@/lib/haushalt-fortschritt";
import { cn } from "@/lib/utils";

/** All steps in their four stages — the current one says so, visited ones
 *  carry the same check as on the overview. */
function StepList({ href, columns, onPick }: {
  href: string; columns?: boolean;
  /** A step was chosen: the list has done its job. */
  onPick: () => void;
}) {
  const visited = useFortschritt();
  const count = SCHRITTE.filter((s) => visited.has(s.href)).length;
  const stage = (e: (typeof ETAPPEN)[number]) => (
    <div key={e.kicker} className="min-w-0">
      <p className="px-2 pb-1 text-[12px] font-semibold leading-snug text-muted-foreground">{e.kicker}</p>
      <ol className="flex flex-col">
        {SCHRITTE.slice(e.von - 1, e.bis).map((s) => {
          const here = s.href === href;
          return (
            <li key={s.nr}>
              <Link
                href={s.href}
                // Twelve targets that open at once: nobody needs more
                // than one of them, so none is loaded ahead.
                prefetch={false}
                aria-current={here ? "page" : undefined}
                // The step one is on: close the list and stay. Following the
                // link would drop the search from the address, not the page.
                onClick={(e) => { if (here) e.preventDefault(); onPick(); }}
                className={cn(
                  "flex min-h-11 items-center gap-2.5 rounded-xl px-2 py-1 text-[13.5px] font-medium leading-snug transition-colors",
                  here ? "bg-primary/[0.08] font-semibold text-foreground" : "text-foreground/85 hover:bg-accent hover:text-foreground",
                )}
              >
                <SchrittMarke nr={s.nr} zustand={here ? "naechster" : visited.has(s.href) ? "gelesen" : "offen"} />
                <span className="min-w-0 flex-1 [overflow-wrap:anywhere]">{s.title}</span>
                {visited.has(s.href) && !here && <span className="sr-only">schon aufgerufen</span>}
              </Link>
            </li>
          );
        })}
      </ol>
    </div>
  );
  return (
    <>
      <div className={cn("grid gap-3", columns && "grid-cols-2 gap-x-3 gap-y-4")}>
        {/* Two and two: the stages have five, two, three and two steps, so
            pairs beside each other would leave a hole under the short one. */}
        {[ETAPPEN.slice(0, 2), ETAPPEN.slice(2)].map((half, i) => (
          <div key={i} className="flex min-w-0 flex-col gap-3">{half.map(stage)}</div>
        ))}
      </div>
      <p className="mt-2 flex flex-wrap items-center justify-between gap-x-4 border-t border-border px-2 pt-1 text-[12px] text-muted-foreground">
        <span>{count} von {SCHRITTE.length} aufgerufen, nur in diesem Browser gemerkt</span>
        <Link href="/haushalt#wegweiser" prefetch={false}
          className="inline-flex min-h-11 items-center font-semibold text-primary">
          Zur Übersicht
        </Link>
      </p>
    </>
  );
}

/** The arrow to the next step. The last step has none. */
function NextStep({ href, className }: { href: string; className?: string }) {
  const router = useRouter();
  const next = SCHRITTE[SCHRITTE.findIndex((s) => s.href === href) + 1];
  if (!next) return null;
  // Loaded ahead only once somebody aims at it: the path stands at the head of
  // every step page, and most visits end there.
  const ahead = () => router.prefetch(next.href);
  return (
    <Link
      href={next.href}
      prefetch={false}
      onPointerEnter={ahead}
      onFocus={ahead}
      aria-label={`Weiter zu Schritt ${next.nr}: ${next.title}`}
      title={`Weiter: ${next.title}`}
      className={cn(
        "inline-flex h-11 w-11 flex-none items-center justify-center rounded-xl bg-primary text-primary-foreground transition-opacity hover:opacity-90",
        className,
      )}
    >
      <ArrowRight aria-hidden className="h-[18px] w-[18px]" strokeWidth={2.2} />
    </Link>
  );
}

/** Phones: the row above the title. */
export function StepBar({ href, pending, className }: { href: string; pending?: boolean; className?: string }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  const button = useRef<HTMLButtonElement>(null);
  const step = SCHRITTE.find((s) => s.href === href);
  if (!step) return null;
  if (pending) return <div aria-hidden className={cn("h-[54px] w-full rounded-2xl border border-border bg-card", className)} />;
  return (
    <nav aria-label="Der Weg durch den Haushalt"
      onKeyDown={(e) => { if (e.key === "Escape" && open) { setOpen(false); button.current?.focus(); } }}
      className={cn("w-full rounded-2xl border border-border bg-card p-1 shadow-sm", className)}>
      <div className="flex items-center gap-1">
        <button ref={button} type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open} aria-controls={id}
          className="flex min-h-11 min-w-0 flex-1 items-center gap-2.5 rounded-xl px-2.5 text-left">
          <Route aria-hidden className="h-4 w-4 flex-none text-primary" />
          <span className="whitespace-nowrap text-[14px] font-semibold tabular-nums">Schritt {step.nr} von {SCHRITTE.length}</span>
          <span className="ml-auto inline-flex items-center gap-1 text-[13px] text-muted-foreground">
            Alle
            <ChevronDown aria-hidden className={cn("h-4 w-4 transition-transform motion-reduce:transition-none", open && "rotate-180")} />
          </span>
        </button>
        <NextStep href={href} />
      </div>
      <div id={id} hidden={!open} className="border-t border-border px-1 pt-3">
        {open && <StepList href={href} onPick={() => setOpen(false)} />}
      </div>
    </nav>
  );
}

/** From 640 px: next to the title. */
export function StepMenu({ href, dots, pending, className }: {
  href: string;
  /** The twelve dots of `schritt-pfad.tsx`, shown from 1024 px. */
  dots?: ReactNode;
  pending?: boolean;
  className?: string;
}) {
  const [open, setOpen] = useState(false);
  const id = useId();
  const root = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const step = SCHRITTE.find((s) => s.href === href);

  useEffect(() => {
    if (!open) return;
    const beside = (e: PointerEvent) => {
      if (!root.current?.contains(e.target as Node | null)) setOpen(false);
    };
    const key = (e: KeyboardEvent) => {
      if (e.key === "Escape") { setOpen(false); button.current?.focus(); }
    };
    document.addEventListener("pointerdown", beside, true);
    document.addEventListener("keydown", key);
    return () => {
      document.removeEventListener("pointerdown", beside, true);
      document.removeEventListener("keydown", key);
    };
  }, [open]);

  if (!step) return null;
  if (pending) return <div aria-hidden className={cn("hidden h-11 w-56 flex-none rounded-2xl border border-border bg-card sm:block", className)} />;
  return (
    <div ref={root}
      onBlur={(e) => { if (open && e.relatedTarget && !e.currentTarget.contains(e.relatedTarget)) setOpen(false); }}
      className={cn("relative hidden flex-none sm:block", className)}>
      <div className="flex items-center rounded-2xl border border-border bg-card pl-1 shadow-sm">
        {dots}
        <button ref={button} type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open} aria-controls={id}
          className="inline-flex min-h-[42px] items-center gap-1.5 rounded-xl px-3 text-[13.5px] font-semibold tabular-nums transition-colors hover:text-primary">
          Schritt {step.nr} von {SCHRITTE.length}
          <ChevronDown aria-hidden className={cn("h-4 w-4 text-muted-foreground transition-transform motion-reduce:transition-none", open && "rotate-180")} />
        </button>
        <NextStep href={href} className="h-[42px] rounded-l-none rounded-r-[15px]" />
      </div>
      <div id={id} hidden={!open}
        className="absolute right-0 top-full z-30 mt-2 w-[min(640px,calc(100vw-3rem))] rounded-2xl border border-border bg-card p-3 pb-1 shadow-[0_18px_48px_-16px_rgba(2,32,71,0.32)]">
        {open && <StepList href={href} columns onPick={() => setOpen(false)} />}
      </div>
    </div>
  );
}
