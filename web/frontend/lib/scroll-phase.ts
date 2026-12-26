"use client";

import { useSyncExternalStore } from "react";

/** What the reader is doing with the page right now. The floating buttons
 *  (Lotti, "back to top") get out of the way with it:
 *
 *  - `top`: at the start of the page, or a page that does not scroll
 *  - `down`: reading on — nothing may lie on the content
 *  - `up`: coming back — whoever scrolls up is looking for something
 *  - `end`: at the last pixel; the page keeps free space there (lib/page-end.ts)
 *
 *  One listener for all of them: with one each, Lotti and the arrow would
 *  measure on their own and could disagree for a frame. */
export type ScrollPhase = "top" | "down" | "up" | "end";

/** Still the start of the page: a small nudge is no reading. */
const TOP_PX = 48;
/** Rounding and the last pixel of a bounce. */
const END_PX = 4;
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
