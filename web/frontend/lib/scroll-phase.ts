"use client";

import { useSyncExternalStore } from "react";

/** What the reader is doing with the page right now. The floating buttons
 *  (Lotti, "back to top") get out of the way with it:
 *
 *  - `top`: at the start of the page, or a page that does not scroll
 *  - `down`: reading on, or anywhere on the last rows — nothing may lie on
 *    the content
 *  - `up`: coming back — whoever scrolls up is looking for something
 *  - `end`: at the end; the page keeps free space there (lib/page-end.ts)
 *
 *  One listener for all of them: with one each, Lotti and the arrow would
 *  measure on their own and could disagree for a frame. */
export type ScrollPhase = "top" | "down" | "up" | "end";

/** Still the start of the page: a small nudge is no reading. */
const TOP_PX = 48;
/** The end reaches as far as both buttons still stand in the free space of the
 *  page: 76 px of it, the arrow takes 49, small Lotti 48. */
const END_PX = 24;
/** Above that, the last rows pass right under the buttons — the pager of the
 *  search, for one. Whoever nudges the page back there is rereading the last
 *  hit, not leaving: Lotti stays small and the arrow away until those rows are
 *  below the tab bar. */
const LAST_ROWS_PX = 120;
/** A change of direction counts after this much — a resting finger trembles. */
const TRAVEL_PX = 8;

let phase: ScrollPhase = "top";
let lastY = 0;
let frame = 0;
const listeners = new Set<() => void>();

function measure() {
  frame = 0;
  const max = Math.max(document.documentElement.scrollHeight - window.innerHeight, 0);
  // Clamped: iOS bounces past both ends, and the way back would count as
  // scrolling up.
  const y = Math.min(Math.max(window.scrollY, 0), max);
  let next = phase;
  if (y < TOP_PX) next = "top";
  else if (y >= max - END_PX) next = "end";
  else if (y > max - LAST_ROWS_PX) next = "down";
  else if (Math.abs(y - lastY) >= TRAVEL_PX) next = y > lastY ? "down" : "up";
  else return;
  lastY = y;
  if (next === phase) return;
  phase = next;
  listeners.forEach((tell) => tell());
}

function onScroll() {
  if (!frame) frame = window.requestAnimationFrame(measure);
}

function subscribe(tell: () => void) {
  if (listeners.size === 0) {
    window.addEventListener("scroll", onScroll, { passive: true });
    onScroll();
  }
  listeners.add(tell);
  return () => {
    listeners.delete(tell);
    if (listeners.size > 0) return;
    window.removeEventListener("scroll", onScroll);
    if (frame) window.cancelAnimationFrame(frame);
    frame = 0;
  };
}

export function useScrollPhase(): ScrollPhase {
  return useSyncExternalStore(subscribe, () => phase, () => "top");
}
