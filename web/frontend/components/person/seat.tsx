import { halbkreis } from "@/lib/wahlabend";
import type { CouncilSeat } from "@/lib/person-page";
import { cn } from "@/lib/utils";

/** One seat of 52: the person's list in its colour, their own seat ringed,
 *  all others quiet. Party colour only as dots (DESIGNSPRACHE § 2). The seats
 *  follow the ballot like the half circle on election night — it says how
 *  many, not who sits next to whom. */
export function SeatInCouncil({ seat, name }: { seat: CouncilSeat; name: string }) {
  // Rounded: `Math.cos` differs in the last digit between Node and the
  // browser, and React reports every such dot as a broken hydration.
  const rund = (v: number) => Math.round(v * 1e4) / 1e4;
  const plaetze = halbkreis(seat.seats.length).map((q) => ({ x: rund(q.x), y: rund(q.y), r: rund(q.r), ring: rund(q.r * 1.62) }));
  const n = seat.seats.filter((s) => s.own).length;
  const satz = `${n} von ${seat.seats.length} Sitzen`;
  const eigener = n > 1 ? `einer davon gehört ${name}` : `der von ${name}`;
  return (
    <figure className="w-full max-w-[300px]"
      style={{ "--dot": seat.color, "--dot-dark": seat.colorDark } as React.CSSProperties}>
      <div className="relative">
        <svg viewBox="-0.08 -0.1 2.16 1.18" className="block w-full" role="img"
          aria-label={`Rat der Stadt Oldenburg: ${seat.list}, ${satz}, ${eigener}.`}>
          {plaetze.map((q, i) => {
            const s = seat.seats[i];
            return (
              <g key={i}>
                <circle cx={q.x} cy={q.y} r={q.r} strokeWidth={0.008}
                  className={s.own ? "fill-[var(--dot)] stroke-black/15 dark:fill-[var(--dot-dark)]" : "fill-foreground/[0.13]"} />
                {s.me && <circle cx={q.x} cy={q.y} r={q.ring} fill="none" strokeWidth={0.026} className="stroke-foreground" />}
              </g>
            );
          })}
        </svg>
        <div aria-hidden className="absolute inset-x-0 bottom-[2%] text-center">
          {/* "Bürger Bündnis" in the large size ran into the inner row. */}
          <p className={cn("font-display font-bold leading-none text-foreground", seat.list.length > 9 ? "text-base" : "text-xl")}>{seat.list}</p>
          <p className="mt-1 text-xs text-muted-foreground">{satz}</p>
        </div>
      </div>
      <figcaption className="mt-2 flex items-center justify-center gap-2 text-meta text-muted-foreground">
        <span aria-hidden className="grid h-4 w-4 shrink-0 place-items-center rounded-full border-2 border-foreground">
          <span className="h-1.5 w-1.5 rounded-full bg-[var(--dot)] dark:bg-[var(--dot-dark)]" />
        </span>
        Sitz von {name}
      </figcaption>
    </figure>
  );
}
