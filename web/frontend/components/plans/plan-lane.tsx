"use client";

import { useEffect, useRef, useState, type MouseEvent, type PointerEvent } from "react";
import { createPortal } from "react-dom";
import { useRouter } from "next/navigation";
import { decisionHref } from "@/lib/routes";
import { formatDate, stationKind, type PlanAxis, type PlanCard, type PlanLane } from "@/lib/plans";
import { reportUiEvent } from "@/lib/ui-events";
import { cn } from "@/lib/utils";
import { LANE, LANE_CELL, LANE_ROWS } from "./frame";
import { ZoomLane } from "./plan-zoom";
import { TimeBand } from "./time-band";

type Mark = PlanLane["marks"][number];
/** What the pointer is on, and where that stands in the window. */
type Spot = { mark: Mark | "review"; x: number; y: number };

/** A sign counts as hit this many pixels around its middle. */
const REACH = 12;
/** Half the width of the card: it stays that far inside the window. */
const HALF = 144;

function nearest(lane: PlanLane, box: DOMRect, clientX: number): Spot | null {
  const all: [Mark | "review", number][] = lane.marks.map((m) => [m, m.x]);
  if (lane.review != null) all.push(["review", lane.review]);
  let best: Spot | null = null;
  let reach = REACH;
  for (const [mark, at] of all) {
    const x = box.left + at * box.width;
    const off = Math.abs(clientX - x);
    // On equal terms the later one, which is drawn on top.
    if (off <= reach) { best = { mark, x, y: box.top + box.height / 2 }; reach = off; }
  }
  return best;
}

/** The band of a row. Under the mouse a sign says what it was; a click on it
 *  opens the decision, anywhere else on the band it does what the row does. For
 *  a finger and the keyboard the reports stand in the opened row and on the page
 *  of the plan: the band itself is only a picture. */
export function LaneCell({ plan, axis, ticks, onRow }: {
  plan: PlanCard; axis: PlanAxis; ticks: readonly { x: number }[]; onRow: (e: MouseEvent<HTMLElement>) => void;
}) {
  const router = useRouter();
  const cell = useRef<HTMLDivElement>(null);
  const [spot, setSpot] = useState<Spot | null>(null);
  const mark = spot?.mark ?? null;
  const open = mark && mark !== "review" ? mark.decision_id : null;
  useEffect(() => {
    if (!spot) return;
    // The card stands in the window, not in the page: it must not stay behind.
    const away = () => setSpot(null);
    window.addEventListener("scroll", away, true);
    return () => window.removeEventListener("scroll", away, true);
  }, [spot]);
  const read = (e: PointerEvent) => {
    if (e.pointerType !== "mouse") return;
    const box = cell.current?.querySelector("[data-lane]")?.getBoundingClientRect();
    const next = box ? nearest(plan.lane, box, e.clientX) : null;
    if (next?.mark !== mark) setSpot(next);
  };
  return (
    <div ref={cell} className={cn(LANE_CELL, LANE_ROWS, "relative z-[1] cursor-pointer")}
      onPointerMove={read} onPointerLeave={() => setSpot(null)}
      onClick={(e) => {
        if (open == null) return onRow(e);
        reportUiEvent("plan_mark_opened");
        router.push(decisionHref(open));
      }}>
      <ZoomLane className={LANE}>
        <TimeBand lane={plan.lane} ticks={ticks} today={axis.today} fade={axis.fade} lit={mark} className="h-full" />
      </ZoomLane>
      {spot && mark && createPortal(
        <div aria-hidden className="pointer-events-none fixed z-50 -translate-x-1/2 -translate-y-full pb-4"
          style={{ top: spot.y, left: Math.min(window.innerWidth - HALF - 8, Math.max(HALF + 8, spot.x)) }}>
          <div className="gb-einblenden w-max max-w-72 rounded-xl border border-border bg-popover px-3 py-2 shadow-lg [animation-duration:160ms]">
            {mark === "review" ? (
              <p className="text-sm font-semibold text-popover-foreground">Überprüfung oder Fortschreibung laut Plan</p>
            ) : (
              <>
                <p className="text-xs tabular-nums text-muted-foreground">{formatDate(mark.date)} · {stationKind(mark)}</p>
                <p className="mt-0.5 line-clamp-3 text-sm font-semibold leading-snug text-popover-foreground">{mark.title}</p>
                {open != null && <p className="mt-1 text-xs font-medium text-primary">Klick öffnet den Punkt</p>}
              </>
            )}
          </div>
        </div>, document.body)}
    </div>
  );
}

