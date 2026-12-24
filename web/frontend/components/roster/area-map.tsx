"use client";

import { useEffect, useMemo, useState } from "react";
import { projiziere } from "@/lib/gebiete";
import type { Roster, RosterMember } from "@/lib/roster";
import { ladeWahlbereiche, type Wahlbereichflaeche } from "@/lib/wahlgebiete";
import { cn } from "@/lib/utils";
import { MemberDot, type Pointing } from "./dots";

type Area = Roster["views"][number]["groups"][number];

const WIDTH = 360;
const HEIGHT = 380;
const GRID = 15;

/** The six constituencies with the people elected there. The dots stand in
 *  rows, not where somebody lives. The rows of plates beside the map say the
 *  same for whoever does not use a mouse. */
export function AreaMap({ areas, members, chosen, own, pointed, onPoint, onChoose, rank, lit, onPeek }: Pointing & {
  areas: Area[];
  members: Map<string, RosterMember>;
  chosen: string | null;
  /** Constituencies of the saved districts. */
  own: ReadonlySet<string>;
  /** The one the mouse is on, here or in the rows. */
  pointed: string | null;
  onPoint: (key: string | null) => void;
  onChoose: (key: string) => void;
  rank: (slug: string) => number;
}) {
  const [shapes, setShapes] = useState<Wahlbereichflaeche[] | null>(null);
  useEffect(() => {
    let gone = false;
    ladeWahlbereiche().then((s) => { if (!gone) setShapes(s); });
    return () => { gone = true; };
  }, []);
  const { pfade: paths, hoehe: height } = useMemo(() => projiziere(shapes ?? [], WIDTH, HEIGHT), [shapes]);
  // The outlines did not come: the rows beside it say the same.
  if (shapes?.length === 0) return null;
  const byKey = new Map(areas.map((a) => [a.key, a]));
  const active = (key: string) => key === pointed || key === chosen;
  // The outline of a neighbour drawn later would lie over the active one.
  const drawn = [...paths].sort((a, b) => Number(active(String(a.eigenschaften.nr))) - Number(active(String(b.eigenschaften.nr))));
  return (
    <svg role="img" aria-label="Karte der sechs Wahlbereiche von Oldenburg" viewBox={`0 0 ${WIDTH} ${height}`}
      className="mx-auto block w-full max-w-[26rem]">
      {drawn.map((p) => {
        const key = String(p.eigenschaften.nr);
        return (
          <path key={key} d={p.d} strokeWidth={active(key) ? 2 : 1} strokeLinejoin="round"
            className={cn("cursor-pointer transition-[fill,stroke] duration-tipp",
              active(key) ? "fill-primary/[0.14] stroke-primary" : own.has(key) ? "fill-primary/[0.07] stroke-muted-foreground/40" : "fill-card stroke-muted-foreground/40")}
            onPointerEnter={(e) => { if (e.pointerType === "mouse") onPoint(key); }}
            onPointerLeave={(e) => { if (e.pointerType === "mouse") onPoint(null); }}
            onClick={() => onChoose(key)} />
        );
      })}
      {paths.map((p) => {
        const key = String(p.eigenschaften.nr);
        const area = byKey.get(key);
        if (!area) return null;
        const people = [...area.slugs].sort((a, b) => rank(a) - rank(b));
        const perRow = Math.ceil(people.length / 2);
        const top = p.centroid.y;
        return (
          <g key={key} className="cursor-pointer" onPointerEnter={(e) => { if (e.pointerType === "mouse") onPoint(key); }}
            onPointerLeave={(e) => { if (e.pointerType === "mouse") onPoint(null); }} onClick={() => onChoose(key)}>
            <text x={p.centroid.x} y={top - 12} textAnchor="middle" strokeWidth={3} strokeLinejoin="round"
              className={cn("fill-foreground text-[12px] font-semibold [paint-order:stroke]", !active(key) && !own.has(key) && "stroke-card")}>{area.label}</text>
            {people.map((slug, i) => {
              const m = members.get(slug);
              const row = Math.floor(i / perRow);
              const inRow = Math.min(perRow, people.length - row * perRow);
              return m && <MemberDot key={slug} m={m} x={p.centroid.x + ((i % perRow) - (inRow - 1) / 2) * GRID} y={top + row * GRID}
                r={5} reach={GRID / 2} line={1} lit={lit} onPeek={onPeek} />;
            })}
          </g>
        );
      })}
    </svg>
  );
}
