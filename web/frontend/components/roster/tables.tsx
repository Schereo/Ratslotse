import { Fragment } from "react";
import { committeeImage, shortCommittee } from "@/lib/committees";
import type { Roster, RosterMember } from "@/lib/roster";
import { cn } from "@/lib/utils";
import { MemberDot, type Pointing } from "./dots";

type Committee = Roster["committees"][number];

/** Everybody round the table at the same distance: the votes from the left
 *  over the top to the right, whoever only advises at the bottom. */
function places(votes: number, advice: number) {
  const n = votes + advice;
  const step = (2 * Math.PI) / Math.max(n, 1);
  return Array.from({ length: n }, (_, i) => {
    const angle = -Math.PI / 2 + (i - (votes - 1) / 2) * step;
    return { x: Math.cos(angle), y: Math.sin(angle) };
  });
}

/** All committees at once, each as its table: Lotti in the middle, the members
 *  around it. A tap opens one, and `children` says who sits there: beside the
 *  tables where there is room, otherwise right below the row that was tapped. */
export function CommitteeTables({ committees, members, chosen, onChoose, rank, lit, onPeek, children }: Pointing & {
  committees: Committee[];
  members: Map<string, RosterMember>;
  chosen: string | null;
  onChoose: (name: string, table: HTMLElement) => void;
  /** Place of a person's party, so that the colours stand in the same order
   *  at every table. */
  rank: (slug: string) => number;
  children: React.ReactNode;
}) {
  return (
    <div className="grid grid-flow-dense grid-cols-3 gap-x-1 gap-y-1 @xl:grid-cols-5 @4xl:grid-cols-[repeat(5,minmax(0,1fr))_minmax(0,21rem)]">
      {committees.map((c) => (
        <Fragment key={c.name}>
          <Table c={c} members={members} chosen={c.name === chosen} onChoose={onChoose} rank={rank} lit={lit} onPeek={onPeek} />
          {c.name === chosen && (
            <div className="@container col-span-full px-1 pb-4 pt-1 @4xl:col-span-1 @4xl:col-start-6 @4xl:row-span-6 @4xl:row-start-1 @4xl:pb-0 @4xl:pl-7 @4xl:pr-0">
              {children}
            </div>
          )}
        </Fragment>
      ))}
    </div>
  );
}

function Table({ c, members, chosen, onChoose, rank, lit, onPeek }: Pointing & {
  c: Committee;
  members: Map<string, RosterMember>;
  chosen: boolean;
  onChoose: (name: string, table: HTMLElement) => void;
  rank: (slug: string) => number;
}) {
  const byParty = (slugs: string[]) => [...slugs].sort((a, b) => rank(a) - rank(b));
  const seated = [...byParty(c.voting), ...byParty(c.advisory)];
  const spots = places(c.voting.length, c.advisory.length);
  const reach = Math.min(0.24, Math.PI / Math.max(seated.length, 1));
  const away = lit !== null && !seated.some((s) => lit.has(s));
  const picture = committeeImage(c.name);
  return (
    <button type="button" aria-pressed={chosen} onClick={(e) => onChoose(c.name, e.currentTarget)}
      className={cn("flex min-w-0 flex-col items-center rounded-2xl px-1 pb-2 pt-1.5 text-center transition-colors duration-tipp",
        chosen ? "bg-primary/[0.09]" : "hover:bg-muted/60")}>
      <span className="relative block aspect-square w-full max-w-[7.25rem]">
        {picture && (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={picture} alt="" width={80} height={80} decoding="async"
            className={cn("absolute left-1/4 top-1/4 h-1/2 w-1/2 rounded-full object-cover transition-opacity duration-tipp", away && "opacity-40")} />
        )}
        <svg aria-hidden viewBox="-1.27 -1.27 2.54 2.54" className="absolute inset-0 h-full w-full">
          {seated.map((slug, i) => {
            const m = members.get(slug);
            return m && <MemberDot key={slug} m={m} {...spots[i]} r={0.155} reach={reach} line={0.03}
              hollow={i >= c.voting.length} chair={slug === c.chair} lit={lit} onPeek={onPeek} />;
          })}
        </svg>
      </span>
      <span lang="de" className={cn("mt-0.5 w-full hyphens-auto text-[13px] font-medium leading-tight transition-opacity duration-tipp",
        chosen ? "text-primary" : "text-foreground", away && "opacity-50")}>
        {shortCommittee(c.name)}
      </span>
    </button>
  );
}
