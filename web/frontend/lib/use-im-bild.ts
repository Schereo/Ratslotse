"use client";

import { useEffect, useLayoutEffect, useRef, useState, type RefObject } from "react";

// The measuring must happen before the first paint; on the server there is no layout.
const useLayout = typeof window === "undefined" ? useEffect : useLayoutEffect;

/**
 * `[ref, da, gewartet]`: `da` is `true` once the element has been in view —
 * for motion that should play where someone is looking, not at mount below
 * the fold. `gewartet` says whether it ever had to wait.
 *
 * Starts `true`: what is in view at mount plays at once, and without layout
 * (server, no observer, reduced motion) nothing ever waits. Only an element
 * measured OUTSIDE the window is set to wait, before the first paint, so
 * nothing flashes. It never goes back to `false`: what has appeared stays.
 *
 * Observer plus scroll listener, as in the jump marks (`deep-recherche.tsx`):
 * throttled web views drop observer callbacks, and content that waits for a
 * callback that never comes would stay invisible.
 */
export function useImBild<T extends HTMLElement>(): [RefObject<T | null>, boolean, boolean] {
  const ref = useRef<T | null>(null);
  const [da, setDa] = useState(true);
  // Did it have to wait? Then it arrives on a scroll, not with its siblings —
  // and a stagger by position would only be a delay.
  const [gewartet, setGewartet] = useState(false);
  useLayout(() => {
    const el = ref.current;
    if (!el || typeof IntersectionObserver === "undefined") return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const imFenster = () => {
      const r = el.getBoundingClientRect();
      return r.bottom > 0 && r.top < window.innerHeight * 0.94;
    };
    if (imFenster()) return;
    setDa(false);
    setGewartet(true);
    let fertig = false;
    const zeige = () => {
      if (fertig) return;
      fertig = true;
      setDa(true);
      io.disconnect();
      window.removeEventListener("scroll", pruefe, true);
    };
    const pruefe = () => { if (imFenster()) zeige(); };
    const io = new IntersectionObserver((es) => { if (es.some((e) => e.isIntersecting)) zeige(); },
      { rootMargin: "0px 0px -6% 0px" });
    io.observe(el);
    // Capture: the chat stage scrolls inside the page, its scroll events do not bubble.
    window.addEventListener("scroll", pruefe, { passive: true, capture: true });
    return () => {
      fertig = true;
      io.disconnect();
      window.removeEventListener("scroll", pruefe, true);
    };
  }, []);
  return [ref, da, gewartet];
}
