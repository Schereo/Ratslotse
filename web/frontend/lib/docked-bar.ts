"use client";

import { useEffect, type RefObject } from "react";

/** A bar of the page itself that sticks to the bottom of the screen (the steps
 *  on /mitlesen, "Quiz starten") reports how far it reaches above the tab bar
 *  as `--rl-composer`. Lotti and "back to top" then sit above it instead of on
 *  its buttons. Only while it really is fixed: on wide screens these bars
 *  stand in the page, and the variable would lift Lotti for nothing.
 *
 *  `gap` is the space between the tab bar and the bar, in pixels. */
export function useDockedBar(ref: RefObject<HTMLElement | null>, gap = 0): void {
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const root = document.documentElement;
    const report = () => {
      const height = getComputedStyle(el).position === "fixed" ? el.offsetHeight : 0;
      if (height) root.style.setProperty("--rl-composer", `${height + gap}px`);
      else root.style.removeProperty("--rl-composer");
    };
    const ro = typeof ResizeObserver !== "undefined" ? new ResizeObserver(report) : null;
    ro?.observe(el);
    window.addEventListener("resize", report);
    report();
    return () => {
      ro?.disconnect();
      window.removeEventListener("resize", report);
      root.style.removeProperty("--rl-composer");
    };
  }, [ref, gap]);
}
