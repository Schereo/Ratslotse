import type { ReactNode } from "react";
import Link from "next/link";
import type { CouncilSeat } from "@/lib/person-page";
import { ratsmitgliederHref } from "@/lib/routes";
import { KICKER } from "./bausteine";
import { SeatInCouncil } from "./seat";

/** The stage of a person page: who this is in one breath, and beside it the
 *  seat in the council. Everyone gets the same stage — council members,
 *  earlier ones, advisory members, the administration; without a seat the
 *  text stands alone. */
export function PersonHero({ kicker, name, badge, line, seat, figures, children }: {
  /** What somebody is who is not simply a council member. */
  kicker?: string | null; name: string; badge?: ReactNode; line?: string | null; seat?: CouncilSeat | null; children?: ReactNode;
  /** Without a seat: what the archive holds of this person, in numbers. */
  figures?: { n: number; label: string }[];
}) {
  return (
    <header className="hh-tafel rounded-[18px] p-5 sm:p-8">
      <div className="grid items-center gap-x-10 gap-y-7 md:grid-cols-[1fr_auto]">
        <div className="min-w-0">
          <nav aria-label="Brotkrumen" className={KICKER}>
            <Link href={ratsmitgliederHref} className="underline decoration-muted-foreground/40 underline-offset-2 hover:text-foreground">Ratsmitglieder</Link>
            {kicker && <><span aria-hidden> › </span>{kicker}</>}
          </nav>
          <h1 className="mt-1.5 font-display text-3xl font-bold leading-tight tracking-tight text-foreground [overflow-wrap:anywhere] sm:text-4xl">{name}</h1>
          {(badge || line) && (
            <div className="mt-2.5 flex flex-wrap items-center gap-x-3 gap-y-1.5 text-quelle text-muted-foreground">
              {badge}{line && <span>{line}</span>}
            </div>
          )}
          <div className="mt-4 max-w-[52ch] space-y-2 text-lese text-foreground">{children}</div>
        </div>
        {seat && <div className="flex justify-center md:w-[280px] md:justify-end"><SeatInCouncil seat={seat} name={name} /></div>}
        {!seat && !!figures?.length && (
          <dl className="flex flex-wrap gap-x-10 gap-y-4 md:justify-end">
            {figures.map((f) => (
              <div key={f.label} className="flex flex-col-reverse">
                <dt className="text-meta text-muted-foreground">{f.label}</dt>
                <dd className="font-display text-3xl font-bold tabular-nums leading-tight text-foreground sm:text-4xl">{f.n.toLocaleString("de-DE")}</dd>
              </div>
            ))}
          </dl>
        )}
      </div>
    </header>
  );
}
