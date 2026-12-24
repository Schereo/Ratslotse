"use client";

import { useEffect, useRef, useState } from "react";

/** Several numbers that glide together to their next state: from zero the first
 *  time (`first` = 0: they stand at once), from where they are after that.
 *  Without motion they are simply there.
 *
 *  For what CSS cannot move — the points of a path, the hands of a clock. A
 *  single number that never enters: `lib/use-tween.ts`. What is read out has to
 *  come from the target, not from here. */
export function useGlide(target: readonly number[], run = true, first = 900, next = 300): readonly number[] {
  const key = target.join();
  const [shown, setShown] = useState<readonly number[]>(() => (first ? target.map(() => 0) : target));
  const at = useRef(shown);
  const played = useRef(first === 0);
  useEffect(() => {
    if (!run) return;
    const to = key.split(",").map(Number);
    const set = (values: number[]) => { at.current = values; setShown(values); };
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      set(to);
      return;
    }
    const from = to.map((_, i) => at.current[i] ?? 0);
    const ms = played.current ? next : first;
    let frame = 0;
    let begin = 0;
    const tick = (now: number) => {
      begin ||= now;
      const p = Math.min(1, (now - begin) / ms);
      const eased = 1 - (1 - p) ** 3;
      set(from.map((v, i) => v + (to[i] - v) * eased));
      if (p < 1) frame = requestAnimationFrame(tick);
      else played.current = true;
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [key, run, first, next]);
  return shown;
}
