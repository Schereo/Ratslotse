"use client";

import { useEffect, useLayoutEffect, useRef, useState, type FocusEvent, type KeyboardEvent, type PointerEvent, type ReactNode } from "react";
import { cn } from "@/lib/utils";

/** The row under the pointer (or the keyboard focus): it stands out, the others
 *  step back (`.gb-zeile`). Touch has no hover and goes straight to the tap. */
export function useSpot<T>() {
  const [on, setOn] = useState<T | null>(null);
  const spot = (key: T) => ({
    onPointerEnter: (e: PointerEvent) => { if (e.pointerType === "mouse") setOn(key); },
    onPointerLeave: () => setOn(null),
    onFocus: (e: FocusEvent) => { if (e.target.matches(":focus-visible")) setOn(key); },
    onBlur: () => setOn(null),
    "data-schwebt": on === key,
    "data-gedimmt": on !== null && on !== key,
  });
  return { on, spot };
}

/** Reads a chart that runs along a time axis, point by point: hovering with the
 *  mouse, tapping or dragging with a finger, arrow keys. One stop for the
 *  keyboard, and every value is read out (`name`).
 *
 *  `at` is `null` while nobody reads. `place(i)` is where a point stands, in
 *  percent of the width; without it the points share the width in columns. */
export function useReading<T extends HTMLElement>({ count, at, onRead, label, name, place }: {
  count: number;
  at: number | null;
  onRead: (index: number | null) => void;
  label: string;
  name: (index: number) => string;
  place?: (index: number) => number;
}) {
  const ref = useRef<T | null>(null);
  const reading = at !== null;
  const close = useRef(onRead);
  useEffect(() => { close.current = onRead; });
  // A finger never "leaves": the card goes with a tap anywhere else.
  useEffect(() => {
    if (!reading) return;
    const outside = (e: Event) => { if (!ref.current?.contains(e.target as Node)) close.current(null); };
    document.addEventListener("pointerdown", outside);
    return () => document.removeEventListener("pointerdown", outside);
  }, [reading]);
  const last = count - 1;
  const read = (e: PointerEvent) => {
    const box = e.currentTarget.getBoundingClientRect();
    const x = ((e.clientX - box.left) / box.width) * 100;
    const i = place
      ? Math.round(((x - place(0)) / (place(last) - place(0))) * last)
      : Math.floor((x / 100) * count);
    onRead(Math.min(last, Math.max(0, i)));
  };
  return {
    ref,
    role: "slider",
    tabIndex: 0,
    "aria-label": label,
    "aria-valuemin": 0,
    "aria-valuemax": last,
    "aria-valuenow": at ?? last,
    "aria-valuetext": name(at ?? last),
    onPointerDown: read,
    onPointerMove: read,
    onPointerLeave: (e: PointerEvent) => { if (e.pointerType === "mouse") onRead(null); },
    onFocus: (e: FocusEvent) => { if (e.target.matches(":focus-visible")) onRead(at ?? last); },
    onBlur: () => onRead(null),
    onKeyDown: (e: KeyboardEvent) => {
      if (e.key === "Escape") { onRead(null); return; }
      const from = at ?? last;
      const to = { ArrowLeft: from - 1, ArrowDown: from - 1, ArrowRight: from + 1, ArrowUp: from + 1, Home: 0, End: last }[e.key];
      if (to === undefined) return;
      e.preventDefault();
      onRead(Math.min(last, Math.max(0, to)));
    },
  };
}

/** The small card next to what is being read. It glides from point to point and
 *  never leaves its box: at `x` percent of the width it hangs at `x` percent of
 *  its own, and it changes sides where the window ends. An extra for the eye —
 *  what it says also has to be in the name of the thing it belongs to. */
export function ReadCard({ x, top, below, tall = 0, head, note, example, className }: {
  /** In percent of the box. */
  x: number;
  /** In percent of the box; the card stands above it or `below`. */
  top: number;
  below?: boolean;
  /** How tall the thing is that ends at `top`: a card that has to turn stands
   *  above all of it instead of covering it. */
  tall?: number;
  head: ReactNode;
  note?: ReactNode;
  /** Titles of what is behind the number. */
  example?: readonly string[];
  className?: string;
}) {
  const card = useRef<HTMLSpanElement>(null);
  const [turned, setTurned] = useState(false);
  useLayoutEffect(() => {
    const box = card.current?.getBoundingClientRect();
    if (box) setTurned(below ? box.bottom > window.innerHeight : box.top < 0);
  }, [below]);
  const under = turned ? !below : below;
  return (
    <span ref={card} aria-hidden className={cn("pointer-events-none absolute z-30 block w-max max-w-[min(18rem,100%)] transition-[left,top,transform] duration-tipp ease-out-strong", className)}
      style={{ left: `${x}%`, top: `${turned && below ? top - tall : top}%`, transform: `translate(-${x}%, ${under ? "0.875rem" : "calc(-100% - 0.875rem)"})` }}>
      <span className="gb-einblenden block rounded-xl border [animation-duration:160ms] border-border bg-popover px-3 py-2 text-left shadow-lg">
        <span className="block text-sm font-semibold tabular-nums text-popover-foreground">{head}</span>
        {note && <span className="block text-xs text-muted-foreground">{note}</span>}
        {example?.map((title) => (
          <span key={title} className="mt-1.5 line-clamp-2 border-l-2 border-primary/40 pl-2 text-[13px] leading-snug text-popover-foreground">{title}</span>
        ))}
      </span>
    </span>
  );
}
