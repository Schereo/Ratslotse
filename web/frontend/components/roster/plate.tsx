"use client";

import { useLayoutEffect, useRef, useState, type FocusEvent, type MouseEvent, type PointerEvent, type RefObject } from "react";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { PartyDot } from "@/components/parties/seat-arc";
import { shortCommittee } from "@/lib/committees";
import { personHref } from "@/lib/routes";
import type { RosterMember, RosterSaying } from "@/lib/roster";
import { reportUiEvent } from "@/lib/ui-events";
import { cn, formatDate } from "@/lib/utils";

/** The card a plate opens: `touch` stays until the next tap and carries the
 *  way to the page, the others follow the pointer or the focus. */
export type Peek = {
  slug: string;
  by: "mouse" | "touch" | "key";
  /** Another plate's card was open a moment ago. */
  follows?: boolean;
};

/** A name plate as it stands on the desks of the council chamber: a folded
 *  card with a foot. The mouse sees who it is by pointing at it and goes to the
 *  page with a click; a finger opens the card first. */
export function Plate({ m, chair, quiet, peek, onPeek, onPick, className }: {
  m: RosterMember;
  chair?: boolean;
  /** Not in the group in question: flat, without a foot. */
  quiet?: boolean;
  peek: Peek | null;
  onPeek: (p: Peek | null) => void;
  /** Instead of going to the page. */
  onPick?: () => void;
  className?: string;
}) {
  const pointer = useRef("");
  const open = peek?.slug === m.slug;
  const handlers = {
    onPointerEnter: (e: PointerEvent) => { if (e.pointerType === "mouse") onPeek({ slug: m.slug, by: "mouse" }); },
    onPointerLeave: (e: PointerEvent) => { if (e.pointerType === "mouse") onPeek(null); },
    onPointerDown: (e: PointerEvent) => { pointer.current = e.pointerType; },
    onFocus: (e: FocusEvent) => { if (e.target.matches(":focus-visible")) onPeek({ slug: m.slug, by: "key" }); },
    onBlur: () => { if (peek?.by === "key") onPeek(null); },
  };
  const look = cn(
    "inline-flex h-9 items-center gap-1.5 whitespace-nowrap rounded-b-[4px] rounded-t-md border px-2.5 text-sm font-medium",
    "transition-[transform,border-color,background-color] duration-tipp ease-out-strong active:scale-[0.97]",
    quiet
      ? "border-dashed border-border bg-transparent text-muted-foreground"
      : "border-border border-b-[3px] border-b-[color:color-mix(in_srgb,hsl(var(--border))_84%,hsl(var(--muted-foreground)))] bg-card text-foreground",
    open && "-translate-y-1 border-primary",
    className,
  );
  const inside = (
    <>
      <PartyDot color={m.color} colorDark={m.color_dark} />
      {m.plate}
      {chair && <span className="rounded-sm bg-primary px-1 py-0.5 text-[11px] font-semibold leading-none text-primary-foreground">Vorsitz</span>}
    </>
  );
  const name = `${m.name}, ${m.faction}${chair ? ", Vorsitz" : ""}`;
  if (onPick) {
    return (
      <button type="button" data-flip={m.slug} aria-label={`${name}: Beitrag zeigen`} className={look} {...handlers}
        onClick={() => { onPeek(null); onPick(); }}>{inside}</button>
    );
  }
  const go = (e: MouseEvent) => {
    if (pointer.current !== "" && pointer.current !== "mouse" && !open) {
      e.preventDefault();
      onPeek({ slug: m.slug, by: "touch" });
      return;
    }
    reportUiEvent("roster_person_opened");
  };
  return (
    <Link href={personHref(m.slug)} prefetch={false} data-flip={m.slug} aria-label={name} className={look} {...handlers} onClick={go}>
      {inside}
    </Link>
  );
}

const WIDTH = 272;
/** Between plate and card, above and below. */
const GAP = 10;
const GAP_BELOW = 8;

/** Where the plate stands in `box` — without the transforms it wears while it
 *  is lifted or still gliding to its place. */
function placeIn(box: HTMLElement, plate: HTMLElement) {
  let left = 0;
  let top = 0;
  for (let el: HTMLElement | null = plate; el && el !== box; el = el.offsetParent as HTMLElement | null) {
    left += el.offsetLeft;
    top += el.offsetTop;
  }
  return { left, top, width: plate.offsetWidth, height: plate.offsetHeight };
}

function Facts({ m }: { m: RosterMember }) {
  const voting = m.seats.filter((s) => s.votes);
  const seats = (voting.length ? voting : m.seats).map((s) => `${shortCommittee(s.committee)}${s.office === "chair" ? " (Vorsitz)" : ""}`);
  const rows: [string, string | number | null][] = [
    ["Beruf", m.occupation],
    ["Jahrgang", m.born],
    ["Im Rat", m.years],
    ["Gewählt in", m.area_name],
    [voting.length || !seats.length ? "Stimmt ab in" : "Berät in", seats.join(", ") || null],
  ];
  return (
    <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 text-[13px] leading-snug">
      {rows.filter(([, v]) => v !== null).map(([k, v]) => (
        <div key={k} className="contents">
          <dt className="text-muted-foreground">{k}</dt>
          <dd className="text-popover-foreground">{v}</dd>
        </div>
      ))}
    </dl>
  );
}

/** Who stands behind the plate — or, with a topic, what they last said. It
 *  hangs over the plate and never leaves the page. Every plate has its own card
 *  (`key`) that grows out of it: one card for all would fly across the page. */
export function PeekCard({ root, peek, m, saying }: {
  root: RefObject<HTMLDivElement | null>;
  peek: Peek;
  m: RosterMember;
  saying?: RosterSaying;
}) {
  const card = useRef<HTMLDivElement>(null);
  const touch = peek.by === "touch";
  const [at, setAt] = useState<{ left: number; top: number; origin: string } | null>(null);
  useLayoutEffect(() => {
    const box = root.current;
    const plate = box?.querySelector<HTMLElement>(`[data-flip="${CSS.escape(m.slug)}"]`);
    const own = card.current;
    if (!box || !plate || !own) return;
    const spot = placeIn(box, plate);
    const width = own.offsetWidth;
    const height = own.offsetHeight;
    const middle = spot.left + spot.width / 2;
    // Under the sticky header a card above the plate would be cut off. A finger
    // gets it below, so that it does not cover the switch it came from; only
    // where the tab bar is in the way it moves up.
    const seen = box.getBoundingClientRect().top + spot.top;
    const fits = seen - height - GAP > 72;
    const above = touch ? fits && seen + spot.height + height + 96 > window.innerHeight : fits;
    const left = Math.max(0, Math.min(middle - width / 2, box.clientWidth - width));
    setAt({
      left,
      top: above ? spot.top - height - GAP : spot.top + spot.height + GAP_BELOW,
      // The edge of the plate, also where the card has moved in from the side.
      origin: `${middle - left}px ${above ? height + GAP : -GAP_BELOW}px`,
    });
  }, [root, m.slug, saying, touch]);
  return (
    <div ref={card} data-peek aria-hidden={!touch}
      style={{ width: `min(${WIDTH}px, 100%)`, left: at?.left ?? 0, top: at?.top ?? 0, visibility: at ? "visible" : "hidden", transformOrigin: at?.origin }}
      className={cn("absolute z-30 rounded-xl border border-border bg-popover px-3.5 py-3 shadow-lg",
        at && (peek.follows ? "gb-heraus-weiter" : "gb-heraus"), !touch && "pointer-events-none")}>
      <p className="font-display text-base font-semibold leading-tight text-popover-foreground">{m.name}</p>
      <p className="mt-0.5 flex items-center gap-1.5 text-[13px] text-muted-foreground">
        <PartyDot color={m.color} colorDark={m.color_dark} />{m.faction}
      </p>
      {saying ? (
        <>
          <p className="mt-2 line-clamp-5 text-sm italic leading-snug text-popover-foreground">{saying.text}</p>
          <p className="mt-1 text-meta text-muted-foreground">{shortCommittee(saying.committee)}, {formatDate(saying.date)}</p>
        </>
      ) : <Facts m={m} />}
      {touch && (
        <Link href={personHref(m.slug)} prefetch={false} onClick={() => reportUiEvent("roster_person_opened")}
          className="mt-2 inline-flex min-h-11 items-center gap-1 text-sm font-medium text-primary">
          Zur Seite<ArrowRight aria-hidden className="h-4 w-4" />
        </Link>
      )}
    </div>
  );
}
