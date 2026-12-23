"use client";

// Zoom der gemeinsamen Zeitachse in „Pläne der Stadt“.
//
// Seit 12/2026 beginnt die Achse 2006 und reicht zehn Jahre nach vorn — über
// 30 Jahre auf der Breite einer halben Karte. Ein Programm, das zwei Jahre
// läuft, wäre dort ein Strich von ein paar Pixeln (Tim, 04.12.2026). Deshalb
// zoomt die Achse stufenlos: auf dem Telefon mit zwei Fingern, am Schreibtisch
// mit den Lupen auf der Achse (und der Trackpad-Geste). Feste Zeiträume zum Auswählen
// gibt es nicht — „31, 15, 6 Jahre“ wirkte beliebig (Tim, 04.12.2026).
//
// Jede Zeile trägt ihr Band in einem Ausschnitt, der so viel breiter ist wie
// gezoomt; alle Ausschnitte der Seite scrollen gemeinsam. Beim Zoomen bleibt
// stehen, was unter den Fingern (oder dem Zeiger) liegt; beim Öffnen steht
// „heute“ im rechten Drittel. Die Lagen bleiben, was das Backend rechnet.

import { createContext, useCallback, useContext, useLayoutEffect, useMemo, useRef, useState,
  type ReactNode } from "react";
import { ZoomIn, ZoomOut } from "lucide-react";
import { cn } from "@/lib/utils";

/** Beim Öffnen sichtbare Jahre, und der engste Ausschnitt. */
const START_YEARS = 15;
const MIN_YEARS = 4;
/** Wo „heute“ beim Öffnen steht, als Anteil der sichtbaren Breite. */
const TODAY_AT = 0.7;
/** Ein Druck auf Plus oder Minus. */
const STEP = 1.6;

type Anchor = { frac: number; x: number };

type Zoom = {
  factor: number;
  maxFactor: number;
  /** Neuer Zoom; `anchor`: Diese Stelle der Achse bleibt bei `x` Pixeln im Ausschnitt stehen. */
  zoomTo: (factor: number, anchor?: Anchor) => void;
  register: (el: HTMLDivElement) => () => void;
  sync: (from: HTMLDivElement) => void;
  /** Wie viele Jahre zwischen zwei beschrifteten Marken liegen. */
  labelEvery: number;
};

const ZoomContext = createContext<Zoom | null>(null);

function placeAt(v: HTMLDivElement, a: Anchor) {
  const target = a.frac * v.scrollWidth - a.x;
  v.scrollLeft = Math.max(0, Math.min(target, v.scrollWidth - v.clientWidth));
}

export function PlanZoomProvider({ years, today, children }: {
  /** Jahre der ganzen Achse. */ years: number;
  /** Lage von „heute“ auf der Achse (0–1). */ today: number;
  children: ReactNode;
}) {
  const maxFactor = Math.max(1, years / MIN_YEARS);
  const [factor, setFactor] = useState(() => Math.min(maxFactor, Math.max(1, years / START_YEARS)));
  const viewports = useRef(new Set<HTMLDivElement>());
  const syncing = useRef(false);
  const pending = useRef<Anchor | null>(null);
  const todayRef = useRef(today);
  todayRef.current = today;

  const each = (fn: (v: HTMLDivElement) => void) => {
    syncing.current = true;
    viewports.current.forEach(fn);
    requestAnimationFrame(() => { syncing.current = false; });
  };

  const register = useCallback((el: HTMLDivElement) => {
    // Ein später erscheinender Ausschnitt (Aufklappen, Filter) übernimmt die Lage der anderen;
    // der erste steht bei „heute“.
    const other = [...viewports.current][0];
    viewports.current.add(el);
    if (other) {
      el.scrollLeft = (other.scrollLeft / Math.max(1, other.scrollWidth - other.clientWidth))
        * (el.scrollWidth - el.clientWidth);
    } else {
      placeAt(el, { frac: todayRef.current, x: TODAY_AT * el.clientWidth });
    }
    return () => { viewports.current.delete(el); };
  }, []);

  const sync = useCallback((from: HTMLDivElement) => {
    if (syncing.current) return;
    const ratio = from.scrollLeft / Math.max(1, from.scrollWidth - from.clientWidth);
    each((v) => { if (v !== from) v.scrollLeft = ratio * (v.scrollWidth - v.clientWidth); });
  }, []);

  const zoomTo = useCallback((next: number, anchor?: Anchor) => {
    const clamped = Math.min(maxFactor, Math.max(1, next));
    const first = [...viewports.current][0];
    // Ohne Angabe bleibt die Mitte des Ausschnitts stehen.
    pending.current = anchor ?? (first
      ? { frac: (first.scrollLeft + first.clientWidth / 2) / first.scrollWidth, x: first.clientWidth / 2 }
      : null);
    setFactor(clamped);
  }, [maxFactor]);

  // Nach dem Zeichnen mit der neuen Breite: den festgehaltenen Punkt wieder unter Finger/Zeiger.
  useLayoutEffect(() => {
    const a = pending.current;
    pending.current = null;
    if (a) each((v) => placeAt(v, a));
  }, [factor]);

  const visibleYears = years / factor;
  const labelEvery = visibleYears <= 8 ? 1 : visibleYears <= 16 ? 2 : 5;
  const value = useMemo(() => ({ factor, maxFactor, zoomTo, register, sync, labelEvery }),
    [factor, maxFactor, zoomTo, register, sync, labelEvery]);
  return <ZoomContext.Provider value={value}>{children}</ZoomContext.Provider>;
}

function useZoom(): Zoom {
  const z = useContext(ZoomContext);
  if (!z) throw new Error("ZoomLane braucht einen PlanZoomProvider");
  return z;
}

/** Ein Ausschnitt der Achse: so breit wie die Spalte, innen `factor`-mal breiter.
 *  Zwei Finger zoomen, die Trackpad-Geste (Strg + Rad) auch; ein Finger schiebt. */
export function ZoomLane({ children, className, label }: {
  children: ReactNode; className?: string;
  /** Only the axis takes focus (arrow keys scroll it, every row follows) — a tab stop per row would be fifty. */
  label?: string;
}) {
  const { factor, register, sync, zoomTo } = useZoom();
  const ref = useRef<HTMLDivElement>(null);
  const live = useRef({ factor, zoomTo });
  live.current = { factor, zoomTo };

  // Layout-Effekt: Die Lage steht, bevor der Ausschnitt zum ersten Mal gezeichnet wird.
  useLayoutEffect(() => (ref.current ? register(ref.current) : undefined), [register]);

  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const anchorAt = (clientX: number): Anchor => {
      const x = clientX - el.getBoundingClientRect().left;
      return { frac: (el.scrollLeft + x) / el.scrollWidth, x };
    };
    // Nicht passiv: Nur so lässt sich das Zoomen der ganzen Seite verhindern.
    const onWheel = (e: WheelEvent) => {
      if (!e.ctrlKey) return;
      e.preventDefault();
      live.current.zoomTo(live.current.factor * Math.exp(-e.deltaY * 0.01), anchorAt(e.clientX));
    };
    let pinch: { dist: number; factor: number } | null = null;
    const dist = (t: TouchList) => Math.hypot(t[0].clientX - t[1].clientX, t[0].clientY - t[1].clientY);
    const onTouchStart = (e: TouchEvent) => {
      if (e.touches.length === 2) pinch = { dist: dist(e.touches), factor: live.current.factor };
    };
    const onTouchMove = (e: TouchEvent) => {
      if (!pinch || e.touches.length !== 2) return;
      e.preventDefault();
      const mid = (e.touches[0].clientX + e.touches[1].clientX) / 2;
      live.current.zoomTo(pinch.factor * dist(e.touches) / pinch.dist, anchorAt(mid));
    };
    const onTouchEnd = (e: TouchEvent) => { if (e.touches.length < 2) pinch = null; };
    el.addEventListener("wheel", onWheel, { passive: false });
    el.addEventListener("touchstart", onTouchStart, { passive: true });
    el.addEventListener("touchmove", onTouchMove, { passive: false });
    el.addEventListener("touchend", onTouchEnd);
    return () => {
      el.removeEventListener("wheel", onWheel);
      el.removeEventListener("touchstart", onTouchStart);
      el.removeEventListener("touchmove", onTouchMove);
      el.removeEventListener("touchend", onTouchEnd);
    };
  }, []);

  return (
    <div ref={ref} onScroll={(e) => sync(e.currentTarget)}
      {...(label && factor > 1 ? { tabIndex: 0, role: "group", "aria-label": label } : {})}
      className={cn("h-full outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring touch-pan-x touch-pan-y overflow-x-auto overscroll-x-contain [scrollbar-width:none]",
        "[&::-webkit-scrollbar]:hidden", className)}>
      <div className="relative h-full" style={{ width: `${factor * 100}%` }}>{children}</div>
    </div>
  );
}

/** Die Jahresmarken, die beim aktuellen Zoom eine Zahl tragen. */
export function useZoomTicks<T extends { label: string }>(ticks: readonly T[]): T[] {
  const { labelEvery } = useZoom();
  return ticks.filter((t) => Number(t.label) % labelEvery === 0);
}

/** Die Lupen für die Zeitachse — am Schreibtisch; auf dem Telefon zoomen zwei Finger.
 *  Sie sitzen auf der Achse selbst, wie die Zoomknöpfe einer Karte: Neben dem Titel
 *  standen Plus und Minus im luftleeren Raum, und man sah nicht, was sie tun (Tim, 04.12.2026).
 *  Die Jahreszahlen gleiten unter einem Verlauf darunter durch. */
export function ZoomButtons({ className }: { className?: string }) {
  const { factor, maxFactor, zoomTo } = useZoom();
  const btn = "flex h-7 w-8 items-center justify-center text-muted-foreground transition-colors "
    + "hover:bg-muted hover:text-foreground disabled:opacity-35 disabled:hover:bg-transparent";
  return (
    <div className={cn("pointer-events-none items-center bg-gradient-to-l from-card from-60% to-transparent pl-8 pr-3",
      className)}>
      <div className="pointer-events-auto flex items-center overflow-hidden rounded-lg border border-border bg-card shadow-sm">
        <button type="button" className={btn} aria-label="Zeitachse herauszoomen" title="Herauszoomen"
          disabled={factor <= 1.001} onClick={() => zoomTo(factor / STEP)}>
          <ZoomOut className="h-4 w-4" aria-hidden />
        </button>
        <span className="h-4 w-px bg-border" aria-hidden />
        <button type="button" className={btn} aria-label="Zeitachse heranzoomen" title="Heranzoomen"
          disabled={factor >= maxFactor - 0.001} onClick={() => zoomTo(factor * STEP)}>
          <ZoomIn className="h-4 w-4" aria-hidden />
        </button>
      </div>
    </div>
  );
}
