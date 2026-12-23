"use client";

import { useEffect, useLayoutEffect, useRef, useState, type FocusEvent, type MouseEvent, type PointerEvent, type RefObject } from "react";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { PartyDot } from "@/components/parties/seat-arc";
import { shortCommittee } from "@/lib/committees";
import { personHref } from "@/lib/routes";
import type { RosterMember } from "@/lib/roster";
import { reportUiEvent } from "@/lib/ui-events";
import { cn } from "@/lib/utils";

/** The card a plate opens: `touch` stays until the next tap and carries the
 *  way to the page, the others follow the pointer or the focus. */
export type Peek = {
  slug: string;
  by: "mouse" | "touch" | "key";
  /** Another plate's card was open a moment ago. */
  follows?: boolean;
  /** The dot in the picture the mouse is on. Its card is only the name: a big
   *  one would cover the other dots of the same person. */
  dot?: Element;
};

/** A plate with a quote below it instead of a card: pointing at it lets this
 *  person speak. */
export type Voice = {
  /** This person's quote is the one to read. */
  speaks: boolean;
  /** Nobody else to choose: then nothing has to stand out. */
  alone: boolean;
  onSpeak: () => void;
  /** Id of the quote, for those who hear the page. */
  quote: string;
};
/** So long the mouse has to stay: on its way to the link in the quote it
 *  crosses other plates. */
const INTENT = 90;

/** A name plate as it stands on the desks of the council chamber: a folded
 *  card with a foot. The mouse sees who it is by pointing at it and goes to the
 *  page with a click; a finger opens the card first. */
export function Plate({ m, chair, quiet, peek, onPeek, voice }: {
  m: RosterMember;
  chair?: boolean;
  /** Not in the group in question: flat, without a foot. */
  quiet?: boolean;
  peek: Peek | null;
  onPeek: (p: Peek | null) => void;
  voice?: Voice;
}) {
  const pointer = useRef("");
  const intent = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  useEffect(() => () => clearTimeout(intent.current), []);
  const open = voice ? voice.speaks : peek?.slug === m.slug;
  const handlers = {
    onPointerEnter: (e: PointerEvent) => {
      if (e.pointerType !== "mouse") return;
      if (voice) intent.current = setTimeout(voice.onSpeak, INTENT);
      else onPeek({ slug: m.slug, by: "mouse" });
    },
    onPointerLeave: (e: PointerEvent) => {
      if (e.pointerType !== "mouse") return;
      if (voice) clearTimeout(intent.current);
      else onPeek(null);
    },
    onPointerDown: (e: PointerEvent) => { pointer.current = e.pointerType; },
    onFocus: (e: FocusEvent) => {
      if (!e.target.matches(":focus-visible")) return;
      if (voice) voice.onSpeak();
      else onPeek({ slug: m.slug, by: "key" });
    },
    onBlur: () => { if (peek?.by === "key") onPeek(null); },
  };
  const look = cn(
    "inline-flex h-9 items-center gap-1.5 whitespace-nowrap rounded-b-[4px] rounded-t-md border px-2.5 text-sm font-medium",
    "transition-[transform,border-color,background-color] duration-tipp ease-out-strong active:scale-[0.97]",
    quiet
      ? "border-dashed border-border bg-transparent text-muted-foreground"
      : "border-border border-b-[3px] border-b-[color:color-mix(in_srgb,hsl(var(--border))_84%,hsl(var(--muted-foreground)))] bg-card text-foreground",
    open && !voice?.alone && "-translate-y-1 border-primary",
  );
  const go = (e: MouseEvent) => {
    if (pointer.current !== "" && pointer.current !== "mouse" && !open) {
      e.preventDefault();
      if (voice) voice.onSpeak();
      else onPeek({ slug: m.slug, by: "touch" });
      return;
    }
    reportUiEvent("roster_person_opened");
  };
  return (
    <Link href={personHref(m.slug)} prefetch={false} data-flip={m.slug} aria-label={`${m.name}, ${m.faction}${chair ? ", Vorsitz" : ""}`}
      aria-describedby={voice?.quote} className={look} {...handlers} onClick={go}>
      <PartyDot color={m.color} colorDark={m.color_dark} />
      {m.plate}
      {chair && <span className="rounded-sm bg-primary px-1 py-0.5 text-[11px] font-semibold leading-none text-primary-foreground">Vorsitz</span>}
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

/** The same for a dot in an SVG, which has no offsets. It never moves. */
function dotIn(box: HTMLElement, dot: Element) {
  const outer = box.getBoundingClientRect();
  const { left, top, width, height } = dot.getBoundingClientRect();
  return { left: left - outer.left, top: top - outer.top, width, height };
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

/** Who stands behind the plate or the dot. It hangs over it and never leaves
 *  the page. Every plate has its own card (`key`) that grows out of it: one
 *  card for all would fly across the page. */
export function PeekCard({ root, peek, m }: {
  root: RefObject<HTMLDivElement | null>;
  peek: Peek;
  m: RosterMember;
}) {
  const card = useRef<HTMLDivElement>(null);
  const touch = peek.by === "touch";
  const { dot } = peek;
  const [at, setAt] = useState<{ left: number; top: number; origin: string } | null>(null);
  useLayoutEffect(() => {
    const box = root.current;
    const plate = box?.querySelector<HTMLElement>(`[data-flip="${CSS.escape(m.slug)}"]`);
    const own = card.current;
    if (!box || !own || (!plate && !dot)) return;
    const spot = dot ? dotIn(box, dot) : placeIn(box, plate!);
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
  }, [root, m.slug, touch, dot]);
  return (
    <div ref={card} data-peek aria-hidden={!touch}
      style={{ width: dot ? "max-content" : `min(${WIDTH}px, 100%)`, left: at?.left ?? 0, top: at?.top ?? 0, visibility: at ? "visible" : "hidden", transformOrigin: at?.origin }}
      className={cn("absolute z-30 rounded-xl border border-border bg-popover shadow-lg", dot ? "px-3 py-2" : "px-3.5 py-3",
        at && (peek.follows ? "gb-heraus-weiter" : "gb-heraus"), !touch && "pointer-events-none")}>
      <p className="font-display text-base font-semibold leading-tight text-popover-foreground">{m.name}</p>
      <p className="mt-0.5 flex items-center gap-1.5 text-[13px] text-muted-foreground">
        <PartyDot color={m.color} colorDark={m.color_dark} />{m.faction}
      </p>
      {!dot && <Facts m={m} />}
      {touch && (
        <Link href={personHref(m.slug)} prefetch={false} onClick={() => reportUiEvent("roster_person_opened")}
          className="mt-2 inline-flex min-h-11 items-center gap-1 text-sm font-medium text-primary">
          Zur Seite<ArrowRight aria-hidden className="h-4 w-4" />
        </Link>
      )}
    </div>
  );
}
