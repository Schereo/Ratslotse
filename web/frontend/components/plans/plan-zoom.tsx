"use client";

// Zoom der gemeinsamen Zeitachse in „Pläne der Stadt“.
//
// Seit 12/2026 beginnt die Achse 2006 und reicht zehn Jahre nach vorn — über
// 30 Jahre auf der Breite einer halben Karte. Ein Programm, das zwei Jahre
// läuft, wäre dort ein Strich von ein paar Pixeln (Tim, 04.12.2026). Deshalb
// zoomt die Achse: Jede Zeile trägt ihr Band in einem Ausschnitt, der breiter
// ist als die Spalte, und alle Ausschnitte der Seite scrollen gemeinsam —
// wer eine Zeile seitwärts wischt, verschiebt Kopfzeile und alle Bänder mit.
//
// Die Lagen bleiben, was das Backend rechnet (Anteile der ganzen Achse); hier
// wird nur der sichtbare Ausschnitt größer. Beim Öffnen und bei jedem Zoom
// steht „heute“ im rechten Drittel: Die Vergangenheit ist der lange Teil.

import { createContext, useCallback, useContext, useLayoutEffect, useMemo, useRef, useState,
  type ReactNode } from "react";
import { Segmented } from "@/components/ui";
import { cn } from "@/lib/utils";

/** Wie viele Jahre ein Ausschnitt zeigt — `null` ist die ganze Achse. */
const LEVELS = [null, 15, 6] as const;
type Level = (typeof LEVELS)[number];
const DEFAULT: Level = 15;
/** Wo „heute“ nach einem Zoom steht, als Anteil der sichtbaren Breite. */
const TODAY_AT = 0.7;

type Zoom = {
  factor: number;
  level: Level;
  setLevel: (l: Level) => void;
  register: (el: HTMLDivElement) => () => void;
  sync: (from: HTMLDivElement) => void;
  /** Wie viele Jahre zwischen zwei beschrifteten Marken liegen. */
  labelEvery: number;
};

const ZoomContext = createContext<Zoom | null>(null);

function placeAtToday(v: HTMLDivElement, today: number) {
  const target = today * v.scrollWidth - TODAY_AT * v.clientWidth;
  v.scrollLeft = Math.max(0, Math.min(target, v.scrollWidth - v.clientWidth));
}

export function PlanZoomProvider({ years, today, children }: {
  /** Jahre der ganzen Achse. */ years: number;
  /** Lage von „heute“ auf der Achse (0–1). */ today: number;
  children: ReactNode;
}) {
  const [level, setLevel] = useState<Level>(DEFAULT);
  const factor = level ? Math.max(1, years / level) : 1;
  const viewports = useRef(new Set<HTMLDivElement>());
  const syncing = useRef(false);

  const todayRef = useRef(today);
  todayRef.current = today;

  const register = useCallback((el: HTMLDivElement) => {
    // Ein später erscheinender Ausschnitt (Aufklappen, Filter) übernimmt die Lage der anderen;
    // der erste steht bei „heute“.
    const other = [...viewports.current][0];
    viewports.current.add(el);
    if (other) {
      el.scrollLeft = (other.scrollLeft / Math.max(1, other.scrollWidth - other.clientWidth))
        * (el.scrollWidth - el.clientWidth);
    } else {
      placeAtToday(el, todayRef.current);
    }
    return () => { viewports.current.delete(el); };
  }, []);

  const sync = useCallback((from: HTMLDivElement) => {
    if (syncing.current) return;
    syncing.current = true;
    const ratio = from.scrollLeft / Math.max(1, from.scrollWidth - from.clientWidth);
    for (const v of viewports.current) {
      if (v === from) continue;
      v.scrollLeft = ratio * (v.scrollWidth - v.clientWidth);
    }
    requestAnimationFrame(() => { syncing.current = false; });
  }, []);

  // Nach jedem Zoom: „heute“ ins rechte Drittel, in allen Ausschnitten gleich.
  useLayoutEffect(() => {
    syncing.current = true;
    for (const v of viewports.current) placeAtToday(v, today);
    requestAnimationFrame(() => { syncing.current = false; });
  }, [factor, today]);

  const visibleYears = years / factor;
  const labelEvery = visibleYears <= 8 ? 1 : visibleYears <= 16 ? 2 : 5;
  const value = useMemo(() => ({ factor, level, setLevel, register, sync, labelEvery }),
    [factor, level, register, sync, labelEvery]);
  return <ZoomContext.Provider value={value}>{children}</ZoomContext.Provider>;
}

function useZoom(): Zoom {
  const z = useContext(ZoomContext);
  if (!z) throw new Error("ZoomLane braucht einen PlanZoomProvider");
  return z;
}

/** Ein Ausschnitt der Achse: so breit wie die Spalte, innen `factor`-mal breiter. */
export function ZoomLane({ children, className }: { children: ReactNode; className?: string }) {
  const { factor, register, sync } = useZoom();
  const ref = useRef<HTMLDivElement>(null);
  // Layout-Effekt: Die Lage steht, bevor der Ausschnitt zum ersten Mal gezeichnet wird.
  useLayoutEffect(() => (ref.current ? register(ref.current) : undefined), [register]);
  return (
    <div ref={ref} onScroll={(e) => sync(e.currentTarget)}
      className={cn("h-full overflow-x-auto overscroll-x-contain [scrollbar-width:none] [&::-webkit-scrollbar]:hidden",
        className)}>
      <div className="relative h-full" style={{ width: `${factor * 100}%` }}>{children}</div>
    </div>
  );
}

/** Die Jahresmarken, die beim aktuellen Zoom eine Zahl tragen. */
export function useZoomTicks<T extends { label: string }>(ticks: readonly T[]): T[] {
  const { labelEvery } = useZoom();
  return ticks.filter((t) => Number(t.label) % labelEvery === 0);
}

/** Der Umschalter: ganze Achse, 15 Jahre, 6 Jahre. */
export function ZoomControl({ years, className }: { years: number; className?: string }) {
  const { level, setLevel } = useZoom();
  const options = LEVELS.map((l) => ({
    value: String(l ?? "alle"),
    label: l ? `${l} Jahre` : `${years} Jahre`,
  }));
  return (
    <div className={cn("flex flex-wrap items-center gap-2", className)}>
      <span className="font-mono text-[11px] uppercase tracking-[0.08em] text-muted-foreground">Zeitraum</span>
      <Segmented value={String(level ?? "alle")} options={options}
        onChange={(v) => setLevel(v === "alle" ? null : (Number(v) as Level))} />
    </div>
  );
}
