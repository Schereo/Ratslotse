import { Punkt } from "@/components/wahlabend/bausteine";
import { committeeImage } from "@/lib/committees";
import { EXTERNAL, seats } from "@/lib/committee-page";
import type { CommitteeProfile } from "@/lib/page-data";
import { halbkreis } from "@/lib/wahlabend";
import { reihenFuer } from "@/lib/werkzeuge";

/** The committee at its table: one dot per vote around the picture of the
 *  committee, the chair ringed. Party colours only as dots (DESIGNSPRACHE
 *  § 2). It says how many, not who sits next to whom. */
export function CommitteeSeats({ c }: { c: CommitteeProfile }) {
  const alle = seats(c);
  const reihen = reihenFuer(alle.length);
  const innen = reihen === 1 ? 1 : reihen === 2 ? 0.7 : 0.6;
  // Rounded: `Math.cos` differs in the last digit between Node and the
  // browser, and React reports every such dot as a broken hydration.
  const rund = (v: number) => Math.round(v * 1e4) / 1e4;
  const plaetze = halbkreis(alle.length, reihen, innen).map((q) => ({ x: rund(q.x), y: rund(q.y), r: rund(Math.min(q.r, 0.085)) }));
  const bild = committeeImage(c.name);
  // Clear of the innermost dots, a little below their centre.
  const radius = reihen === 1 ? 0.52 : reihen === 2 ? 0.38 : 0.34;
  const extern = c.others.reduce((n, o) => n + o.seats, 0);
  const legende = [...c.groups, ...(extern ? [{ ...EXTERNAL, seats: extern }] : [])];
  const mitte = 1.04 - radius * 0.72;
  return (
    <figure className="w-full max-w-[340px]">
      <svg viewBox={`-0.15 -0.15 2.3 ${rund(mitte + radius + 0.18)}`} className="block w-full" role="img"
        aria-label={`${c.name}: ${alle.length} Stimmen. ${legende.map((g) => `${g.name} ${g.seats}`).join(", ")}.`}>
        {bild && (
          <>
            <clipPath id="gremium-bild"><circle cx={1} cy={rund(mitte)} r={radius} /></clipPath>
            <image href={bild} x={rund(1 - radius)} y={rund(mitte - radius)} width={radius * 2} height={radius * 2}
              clipPath="url(#gremium-bild)" />
          </>
        )}
        {plaetze.map((q, i) => {
          const s = alle[i];
          return (
            <g key={i} style={{ "--dot": s.color, "--dot-dark": s.colorDark } as React.CSSProperties}>
              <circle cx={q.x} cy={q.y} r={q.r} strokeWidth={0.008}
                className="fill-[var(--dot)] stroke-black/15 dark:fill-[var(--dot-dark)]" />
              {s.chair && <circle cx={q.x} cy={q.y} r={rund(q.r * 1.5)} fill="none" strokeWidth={0.024} className="stroke-foreground" />}
            </g>
          );
        })}
      </svg>
      <figcaption className="mt-3 flex flex-wrap justify-center gap-x-3.5 gap-y-1 text-meta text-muted-foreground">
        {legende.map((g) => (
          <span key={g.key} className="inline-flex items-center gap-1.5 whitespace-nowrap">
            <Punkt color={g.color} dark={g.color_dark} />
            {g.name} <span className="tabular-nums text-foreground">{g.seats}</span>
          </span>
        ))}
        {alle.some((s) => s.chair) && (
          <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
            <span aria-hidden className="h-3 w-3 rounded-full border-2 border-foreground" /> Vorsitz
          </span>
        )}
      </figcaption>
    </figure>
  );
}
