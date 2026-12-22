"use client";

import { halbkreis } from "@/lib/wahlabend";
import { cn } from "@/lib/utils";
import type { Overview } from "./view";

/** Party colours appear as dots only (DESIGNSPRACHE § 2). `hollow`: nobody's colour. */
export function PartyDot({ color, colorDark, hollow, className }: {
  color: string; colorDark: string; hollow?: boolean; className?: string;
}) {
  return (
    <span
      aria-hidden
      className={cn(
        "inline-block h-2 w-2 shrink-0 rounded-full ring-1 ring-inset",
        hollow ? "ring-muted-foreground" : "bg-[var(--dot)] ring-black/10 dark:bg-[var(--dot-dark)]",
        className,
      )}
      style={{ "--dot": color, "--dot-dark": colorDark } as React.CSSProperties}
    />
  );
}

/** The council as a half-circle, one dot per vote. Which colour is whom says the
 *  list below; pointing at one of its rows lifts that faction's dots. */
export function SeatArc({ seats, votes, active }: { seats: Overview["seats"]; votes: number; active: string[] | null }) {
  const holders = seats.flatMap((s) => Array.from({ length: s.seats }, () => s));
  return (
    <svg viewBox="-0.08 -0.1 2.16 1.16" className="mx-auto block w-full max-w-[270px]" role="img"
      aria-label={`Sitze: ${seats.map((s) => `${s.short} ${s.seats}`).join(", ")}`}>
      {halbkreis(votes, 4, 0.46).map((p, i) => {
        const s = holders[i];
        return (
          <circle key={i} cx={p.x} cy={p.y} r={p.r}
            className={cn("fill-[var(--dot)] transition-opacity duration-fluss dark:fill-[var(--dot-dark)]",
              active && s && !active.includes(s.key) && "opacity-20")}
            style={{ "--dot": s?.color, "--dot-dark": s?.color_dark } as React.CSSProperties} />
        );
      })}
      <text x="1" y="0.93" textAnchor="middle" className="fill-foreground font-display text-[0.24px] font-bold">{votes}</text>
      <text x="1" y="1.04" textAnchor="middle" className="fill-muted-foreground text-[0.085px]">Stimmen</text>
    </svg>
  );
}
