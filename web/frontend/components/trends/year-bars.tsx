"use client";

import { useRef, type KeyboardEvent } from "react";
import { cn } from "@/lib/utils";

/** One bar per year; one of them is chosen and carries its value.
 *
 *  Every bar is a button over the full height, so that a year with one session
 *  can be hit as well. For the keyboard the chart is a single stop: arrow keys
 *  move from year to year. */
export function YearBars({ values, firstYear, selected, onSelect, format = String, unit, floor = 1, className }: {
  values: number[];
  firstYear: number;
  selected: number;
  onSelect: (index: number) => void;
  /** The number above the chosen bar. */
  format?: (value: number) => string;
  /** Read out behind the number: "Sitzungen". */
  unit: string;
  /** The scale reaches at least this far, so that three mentions stay small. */
  floor?: number;
  className?: string;
}) {
  const box = useRef<HTMLDivElement>(null);
  const max = Math.max(floor, ...values);
  const last = values.length - 1;
  const move = (e: KeyboardEvent) => {
    const to = { ArrowLeft: selected - 1, ArrowRight: selected + 1, Home: 0, End: last }[e.key];
    if (to === undefined || to < 0 || to > last) return;
    e.preventDefault();
    onSelect(to);
    box.current?.querySelectorAll("button")[to]?.focus();
  };
  return (
    <div className={className}>
      <div ref={box} role="group" aria-label={`${unit} je Jahr`} onKeyDown={move}
        className="flex h-40 items-stretch gap-0.5 border-b border-border sm:gap-1">
        {values.map((v, i) => (
          <button key={i} type="button" tabIndex={i === selected ? 0 : -1} aria-pressed={i === selected}
            aria-label={`${firstYear + i}: ${format(v)} ${unit}`} onClick={() => onSelect(i)}
            className="group flex min-w-0 flex-1 flex-col items-center justify-end">
            {i === selected && <span aria-hidden className={cn("mb-1 whitespace-nowrap text-xs font-semibold tabular-nums text-foreground", i === 0 && "self-start", i === last && "self-end")}>{format(v)}</span>}
            <span aria-hidden style={{ height: `${(v / max) * 82}%`, minHeight: v > 0 ? 2 : 0 }}
              className={cn("block w-full max-w-7 shrink-0 rounded-t-[3px] transition-colors",
                i === selected ? "bg-primary" : "bg-primary/30 group-hover:bg-primary/50")} />
          </button>
        ))}
      </div>
      <div aria-hidden className="mt-1 flex gap-0.5 text-xs tabular-nums text-muted-foreground sm:gap-1">
        {values.map((_, i) => (
          <span key={i} className={cn("flex min-w-0 flex-1 whitespace-nowrap", i === 0 ? "justify-start" : i === last ? "justify-end" : "justify-center")}>
            {(i % 5 === 0 && last - i > 2) || i === last ? firstYear + i : ""}
          </span>
        ))}
      </div>
    </div>
  );
}
