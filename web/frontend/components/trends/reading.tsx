"use client";

import { useEffect, useLayoutEffect, useRef, useState, type FocusEvent, type KeyboardEvent, type PointerEvent, type ReactNode } from "react";
import Link from "next/link";
import { Pin } from "lucide-react";
import { reportUiEvent } from "@/lib/ui-events";
import { cn } from "@/lib/utils";

/** Did the focus go somewhere else? From a row into its own card it stays. */
const left = (e: FocusEvent) => !e.currentTarget.contains(e.relatedTarget);

/** The row under the pointer (or the keyboard focus): it stands out, the others
 *  step back (`.gb-zeile`). Touch has no hover and goes straight to the tap.
 *  `below`: the pointer came up from a later row, so a card that hangs below
 *  does not cover the rows it is on its way to. */
export function useSpot<T>() {
  const [on, setOn] = useState<T | null>(null);
  const [below, setBelow] = useState(false);
  const spot = (key: T) => ({
    onPointerEnter: (e: PointerEvent) => {
      if (e.pointerType !== "mouse") return;
      const from = e.relatedTarget;
      setBelow(from instanceof Node && (e.currentTarget.compareDocumentPosition(from) & Node.DOCUMENT_POSITION_FOLLOWING) > 0);
      setOn(key);
    },
    onPointerLeave: () => setOn(null),
    onFocus: (e: FocusEvent) => { if (e.target.matches(":focus-visible")) setOn(key); },
    onBlur: (e: FocusEvent) => { if (left(e)) setOn(null); },
    onKeyDown: (e: KeyboardEvent) => {
      if (e.key !== "Escape" || on === null) return;
      if (e.target !== e.currentTarget) e.currentTarget.querySelector("button")?.focus();
      setOn(null);
    },
    "data-schwebt": on === key,
    "data-gedimmt": on !== null && on !== key,
  });
  return { on, below, spot };
}

/** The point being read, and whether it was picked: then it stays, and what its
 *  card names can be opened. */
export type Read = { at: number; held: boolean };

/** Reads a chart that runs along a time axis, point by point: hovering with the
 *  mouse, tapping or dragging with a finger, arrow keys. A click (or Enter)
 *  holds the point, a finger always does; a second one, Escape or a click
 *  elsewhere lets go. One stop for the keyboard, and every value is read out
 *  (`name`).
 *
 *  `box` goes around chart and card, `slider` onto the chart — the links of the
 *  card must not stand inside a slider. `place(i)` is where a point stands, in
 *  percent of the width; without it the points share the width in columns. */
export function useReading({ count, read, onRead, locked, label, name, place }: {
  count: number;
  /** `null` while nobody reads. */
  read: Read | null;
  onRead: (read: Read | null) => void;
  /** Another chart that shares the reading is held: passing over changes nothing. */
  locked?: boolean;
  label: string;
  name: (index: number) => string;
  place?: (index: number) => number;
}) {
  const box = useRef<HTMLDivElement>(null);
  const slider = useRef<HTMLDivElement>(null);
  const reading = read !== null;
  const held = read?.held ?? false;
  const at = read?.at ?? null;
  const close = useRef(onRead);
  useEffect(() => { close.current = onRead; });
  // A finger never "leaves": the card goes with a tap anywhere else. On the way
  // down, so that a chart that is tapped next opens after this one has closed.
  useEffect(() => {
    if (!reading) return;
    const outside = (e: Event) => { if (!box.current?.contains(e.target as Node)) close.current(null); };
    document.addEventListener("pointerdown", outside, true);
    return () => document.removeEventListener("pointerdown", outside, true);
  }, [reading]);
  const last = count - 1;
  const go = (to: number, hold: boolean) => { if (to !== at || hold !== held) onRead({ at: to, held: hold }); };
  const under = (e: PointerEvent) => {
    const area = e.currentTarget.getBoundingClientRect();
    const x = ((e.clientX - area.left) / area.width) * 100;
    const i = place
      ? Math.round(((x - place(0)) / (place(last) - place(0))) * last)
      : Math.floor((x / 100) * count);
    return Math.min(last, Math.max(0, i));
  };
  return {
    box: {
      ref: box,
      onBlur: (e: FocusEvent) => {
        // Safari does not focus a link that is clicked but what lies around it:
        // the held card must not go before the click arrives.
        const around = !e.relatedTarget || e.relatedTarget.contains(e.currentTarget);
        if (reading && left(e) && !(held && around)) onRead(null);
      },
      onKeyDown: (e: KeyboardEvent) => {
        if (e.key !== "Escape" || !reading) return;
        slider.current?.focus();
        onRead(null);
      },
    },
    slider: {
      ref: slider,
      role: "slider",
      tabIndex: 0,
      "aria-label": label,
      "aria-valuemin": 0,
      "aria-valuemax": last,
      "aria-valuenow": at ?? last,
      "aria-valuetext": name(at ?? last),
      onPointerDown: (e: PointerEvent) => {
        if (e.button !== 0) return;
        const i = under(e);
        const again = held && i === at;
        if (again && e.pointerType !== "mouse") onRead(null);
        else go(i, !again);
      },
      onPointerMove: (e: PointerEvent) => {
        const mouse = e.pointerType === "mouse";
        if (mouse ? held || locked : !reading) return;
        go(under(e), !mouse);
      },
      onPointerLeave: (e: PointerEvent) => { if (e.pointerType === "mouse" && !held && reading) onRead(null); },
      onFocus: (e: FocusEvent) => { if (e.target.matches(":focus-visible") && !reading) go(last, false); },
      onKeyDown: (e: KeyboardEvent) => {
        const from = at ?? last;
        if (e.key === "Enter" || e.key === " ") { e.preventDefault(); go(from, !held); return; }
        const to = { ArrowLeft: from - 1, ArrowDown: from - 1, ArrowRight: from + 1, ArrowUp: from + 1, Home: 0, End: last }[e.key];
        if (to === undefined) return;
        e.preventDefault();
        go(Math.min(last, Math.max(0, to)), held);
      },
    },
  };
}

/** So long the pointer has to stay before a card gets in its way: whoever runs
 *  through the rows must not be caught by the card of the last one. */
const ARMED_AFTER = 250;

/** Something behind a number: its title, when it was, and its page. */
export type Example = { title: string; when: string; href: string };

/** The small card next to what is being read. It glides from point to point and
 *  never leaves its box: at `x` percent of the width it hangs at `x` percent of
 *  its own, and it changes sides where the window ends. What it says also has to
 *  be in the name of the thing it belongs to.
 *
 *  `live`: the pointer can move into the card and open what it names. The card
 *  reaches up to the thing without a gap, or it would be gone on the way. */
export function ReadCard({ x, top, below, tall = 0, head, note, examples, live, hold, className }: {
  /** In percent of the box. */
  x: number;
  /** In percent of the box; the card stands above it or `below`. */
  top: number;
  below?: boolean;
  /** How tall the thing is that begins (`below`: ends) at `top`: a card that has
   *  to turn stands on its other side instead of covering it. */
  tall?: number;
  head: ReactNode;
  note?: ReactNode;
  examples?: readonly Example[];
  live?: boolean;
  /** Says that a click makes the card `live`. */
  hold?: boolean;
  className?: string;
}) {
  const card = useRef<HTMLSpanElement>(null);
  const [turned, setTurned] = useState(false);
  const [armed, setArmed] = useState(false);
  useEffect(() => {
    const id = window.setTimeout(() => setArmed(true), ARMED_AFTER);
    return () => window.clearTimeout(id);
  }, []);
  useLayoutEffect(() => {
    const box = card.current?.getBoundingClientRect();
    if (box) setTurned(below ? box.bottom > window.innerHeight : box.top < 0);
  }, [below]);
  const under = turned ? !below : below;
  const from = turned ? (below ? top - tall : top + tall) : top;
  return (
    <span ref={card} aria-hidden={!live}
      className={cn("absolute z-30 block w-max max-w-[min(18rem,100%)] py-3.5 transition-[left,top,transform] duration-tipp ease-out-strong", !(live && armed) && "pointer-events-none", className)}
      style={{ left: `${x}%`, top: `${from}%`, transform: `translate(-${x}%, ${under ? "0" : "-100%"})` }}>
      <span className="gb-einblenden block rounded-xl border [animation-duration:160ms] border-border bg-popover px-3 py-2 text-left shadow-lg">
        <span className="block text-sm font-semibold tabular-nums text-popover-foreground">{head}</span>
        {note && <span className="block text-xs text-muted-foreground">{note}</span>}
        {examples?.map((e) => {
          const text = (
            <>
              <span className={cn("line-clamp-3 text-[13px] leading-snug", live ? "text-primary group-hover/e:underline" : "text-popover-foreground")}>{e.title}</span>
              <span className="block text-xs text-muted-foreground">{e.when}</span>
            </>
          );
          const row = "mt-1.5 block border-l-2 border-primary/40 pl-2";
          return live
            ? <Link key={e.href} href={e.href} prefetch={false} onClick={() => reportUiEvent("trend_example_opened")} className={cn(row, "group/e hover:border-primary")}>{text}</Link>
            : <span key={e.href} className={row}>{text}</span>;
        })}
        {hold && !!examples?.length && (
          <span aria-hidden className="mt-1.5 flex items-center gap-1 text-xs text-muted-foreground">
            <Pin className={cn("h-3 w-3", live && "fill-current")} />{live ? "Festgehalten" : "Klick hält die Karte fest"}
          </span>
        )}
      </span>
    </span>
  );
}
