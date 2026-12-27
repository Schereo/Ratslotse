"use client";

// The areas of a budget year as a ranking — what the board shows wherever it is
// too narrow for the stacked bars.
//
// Why there is one: at 390 px the bar named a single area on the income side
// and a single one on the expense side; every other area stood in the legend as
// one of 19 coloured dots. Four of the five largest expenses, 447 of 939
// million euros, had no name in the picture. A list has room for the name and
// the amount of each.
//
// The numbers are those of `gegenbalken.tsx`: raw values from the plan, rounded
// once, one scale over all years (so the bars grow and shrink honestly when the
// year changes), the year shown before as the comparison.

import { useMemo, useState } from "react";
import { mitVorzeichen } from "@/components/grafik/format";
import { RankingLinks, type RankingRow } from "@/components/grafik/ranking-links";
import { WarumSoGross } from "@/components/haushalt/gegenbalken";
import { SoZuLesen } from "@/components/haushalt/steuereuro";
import type { TafelJahr } from "@/components/haushalt/tafel";
import { bereichAlltag } from "@/lib/haushalt-bereiche";
import { type HaushaltZeile, bereichSlug, deMio, mio, summe } from "@/lib/haushalt";
import { gegenstueck } from "@/lib/haushalt-jahresvergleich";
import { hundertEuro } from "@/lib/haushalt-hundert-euro";

const EUR = "\u202fMio.\u00a0€";
const areaHref = (area: string) => `/haushalt/bereich?name=${bereichSlug(area)}`;
const parts = (j: TafelJahr) => j.zeilen.filter((z) => z.is_total !== 1);

export function AreaRanking({ jahre, year, vergleich, side }: {
  jahre: TafelJahr[];
  year: number;
  /** The year shown before — each row then says what it was there. */
  vergleich: number | null;
  side: "aus" | "ein";
}) {
  const field = side === "aus" ? "expenses" : "revenues";
  const shown = jahre.find((j) => j.year === year);
  const other = vergleich != null && vergleich !== year
    ? jahre.find((j) => j.year === vergleich) ?? null : null;
  const max = useMemo(() => Math.max(1, ...jahre.flatMap((j) => parts(j).map((z) => z[field] ?? 0))), [jahre, field]);
  if (!shown) return null;

  const sorted = parts(shown)
    .filter((z) => (z[field] ?? 0) > 0)
    .sort((a, b) => (b[field] ?? 0) - (a[field] ?? 0));
  const total = summe(shown.zeilen)?.[field] ?? null;
  const before = other ? summe(other.zeilen)?.[field] ?? null : null;
  const steps = side === "aus" ? 9 : 6;

  const note = (z: HaushaltZeile) => {
    if (!other) return undefined;
    const match = gegenstueck(z.area, shown.thh, parts(other), other.thh);
    const v = match?.[field];
    if (!match || v == null) return `${other.year}: kein eigener Bereich`;
    // Another name usually means another cut (sport moved to the schools in
    // 2027), so a difference is not only more or less money.
    const name = bereichAlltag(match.area);
    const as = name === bereichAlltag(z.area) ? "" : ` als „${name}“`;
    return `${other.year}${as}: ${deMio(mio(v))}${EUR} · ${mitVorzeichen(mio((z[field] ?? 0) - v))}${EUR}`;
  };
  const rows: RankingRow[] = sorted.map((z, i) => ({
    key: z.area,
    label: bereichAlltag(z.area),
    value: z[field] ?? 0,
    amount: `${deMio(mio(z[field]))}${EUR}`,
    color: `var(--hh-${side}-${Math.min(i, steps)})`,
    href: areaHref(z.area),
    note: note(z),
  }));
  // The rows have to add up to the total above them. In the draft of 2027 they
  // do not: 1.1 million euros sit in accounts whose column could not be read,
  // so they belong to no area (`council/budget_draft.py`). Said, not hidden.
  const unassigned = (total ?? 0) - sorted.reduce((s, z) => s + (z[field] ?? 0), 0);
  if (unassigned >= 100_000) {
    rows.push({
      key: "unassigned",
      label: "Ohne Zuordnung zu einem Bereich",
      value: unassigned,
      amount: `${deMio(mio(unassigned))}${EUR}`,
      color: "hsl(var(--muted-foreground))",
    });
  }

  return (
    <div>
      <p className="mb-1.5 text-[13px] font-semibold leading-snug">
        {side === "aus" ? "Wo Ausgaben verbucht werden" : "Wo Einnahmen verbucht werden"}{" "}
        <span className="whitespace-nowrap font-normal text-muted-foreground">
          — {shown.ist ? "geplant " : ""}{deMio(mio(total))}{EUR}
          {side === "ein" && sorted[0] && <WarumSoGross area={sorted[0].area} />}
        </span>
        {before != null && total != null && other && (
          <span className="block text-[12px] font-normal text-muted-foreground tabular-nums">
            {mitVorzeichen(mio(total - before))}{EUR} gegenüber {other.year}
          </span>
        )}
      </p>
      <RankingLinks
        // A new list per side: "all areas" of the expenses says nothing about
        // whether one wants to see all of the income.
        key={side}
        rows={rows} max={max}
        label={side === "aus" ? `Ausgaben ${year} nach Bereich` : `Einnahmen ${year} nach Bereich`}
        allLabel={`Alle ${sorted.length} Bereiche`}
        restLabel={(rest) => `der Rest: ${deMio(mio(rest.reduce((s, r) => s + r.value, 0)))}${EUR}`}
      />
    </div>
  );
}

/** "Out of every 100 euros" for narrow screens: the grid lies flat (five rows
 *  of twenty) and the ranking below is its legend. Tapping a field points at
 *  its row, as in the wide view. */
export function HundredEuroRanking({ zeilen, year }: { zeilen: HaushaltZeile[]; year: number }) {
  const [active, setActive] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const calc = hundertEuro(zeilen);
  if (!calc) return null;
  const { felder, eingenommen, fehltMio } = calc;
  const color = (i: number) => `var(--hh-aus-${Math.min(i, 9)})`;
  const rows: RankingRow[] = felder.map((f, i) => ({
    key: f.name,
    label: f.area ? bereichAlltag(f.area) : f.name,
    value: f.euro,
    amount: `${f.euro}\u00a0€`,
    color: color(i),
    href: f.area ? areaHref(f.area) : undefined,
  }));
  const cells = felder.flatMap((f, i) => Array.from({ length: f.euro }, () => i));
  const [first, second] = felder;

  return (
    <div>
      {first && second && (
        <p className="text-balance font-display text-[17px] font-bold leading-snug tracking-tight">
          Von 100 Euro entfallen {first.euro}&nbsp;Euro auf {first.kurz} und {second.euro}&nbsp;Euro auf {second.kurz}.
        </p>
      )}
      <svg viewBox="0 0 400 100" className="mt-3 w-full" role="img"
        aria-label={`Aufteilung von 100 Euro Ausgaben ${year}: ${felder.map((f) => `${f.name} ${f.euro} Euro`).join(", ")}`}>
        {cells.map((area, i) => (
          // Filled column by column, so an area is one block and not a line
          // that wraps around the edge.
          <rect key={i} x={Math.floor(i / 5) * 20} y={(i % 5) * 20} width={20} height={20}
            fill={color(area)} strokeWidth={1.5} stroke="hsl(var(--hh-raster))"
            opacity={active == null || active === rows[area].key ? 1 : 0.4}
            onClick={() => {
              setActive((a) => (a === rows[area].key ? null : rows[area].key));
              if (area >= 5) setOpen(true);
            }} />
        ))}
      </svg>
      <p className="mb-1.5 mt-2 text-[12px] leading-relaxed text-muted-foreground">
        Jedes Feld steht für 1&nbsp;€ von 100, gerundet auf ganze Euro.
      </p>
      <RankingLinks rows={rows} max={Math.max(1, ...felder.map((f) => f.euro))} active={active}
        open={open} onOpenChange={setOpen}
        label={`Von 100 Euro Ausgaben ${year}, nach Bereich`}
        allLabel="Alle Bereiche"
        restLabel={(rest) => `der Rest: ${rest.reduce((s, r) => s + r.value, 0)}\u00a0€`} />
      <SoZuLesen eingenommen={eingenommen} fehltMio={fehltMio} className="mt-2 border-t border-border/60 pt-3" />
    </div>
  );
}
