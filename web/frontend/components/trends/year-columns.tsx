"use client";

import { useRef, type KeyboardEvent, type ReactNode } from "react";
import { cn } from "@/lib/utils";

/** One column per year, one of them chosen; what stands in a column is up to
 *  the chart. The mouse reads a year by passing over it (`over`), a click keeps
 *  it.
 *
 *  Every column is a button over the full height, so that a year with one
 *  session can be hit as well. For the keyboard the chart is a single stop:
 *  arrow keys move from year to year. */
export function YearColumns({ years, firstYear, selected, onSelect, over, onOver, label, name, children, className }: {
  years: number;
  firstYear: number;
  selected: number;
  onSelect: (index: number) => void;
  /** The year under the pointer: it stands in the place of the chosen one. */
  over: number | null;
  onOver: (index: number | null) => void;
  /** What the chart shows, for the screen reader. */
  label: string;
  /** One year, read out: "2015: 28 Sitzungen". */
  name: (index: number) => string;
  children: (index: number, chosen: boolean) => ReactNode;
  /** The height of the plot. */
  className?: string;
}) {
  const box = useRef<HTMLDivElement>(null);
  const last = years - 1;
  const shown = over ?? selected;
  const all = Array.from({ length: years }, (_, i) => i);
  const move = (e: KeyboardEvent) => {
    const to = { ArrowLeft: selected - 1, ArrowRight: selected + 1, Home: 0, End: last }[e.key];
    if (to === undefined || to < 0 || to > last) return;
    e.preventDefault();
    onSelect(to);
    box.current?.querySelectorAll("button")[to]?.focus();
  };
  return (
    <>
      <div ref={box} role="group" aria-label={label} onKeyDown={move} onPointerLeave={() => onOver(null)}
        className={cn("relative flex items-stretch gap-0.5 border-b border-border sm:gap-1", className)}>
        {all.map((i) => (
          <button key={i} type="button" tabIndex={i === selected ? 0 : -1} aria-pressed={i === selected}
            aria-label={name(i)} onClick={() => onSelect(i)}
            onPointerEnter={(e) => { if (e.pointerType === "mouse") onOver(i); }}
            className="group relative flex min-w-0 flex-1 flex-col items-center justify-end">
            {children(i, i === shown)}
          </button>
        ))}
      </div>
      <div aria-hidden className="mt-1.5 flex gap-0.5 text-xs tabular-nums text-muted-foreground sm:gap-1">
        {all.map((i) => (
          <span key={i} className={cn("flex min-w-0 flex-1 whitespace-nowrap",
            i === 0 ? "justify-start" : i === last ? "justify-end" : "justify-center", i === shown && "font-semibold text-foreground")}>
            {i === shown || (Math.abs(i - shown) > 2 && ((i % 5 === 0 && last - i > 2) || i === last)) ? firstYear + i : ""}
          </span>
        ))}
      </div>
    </>
  );
}
