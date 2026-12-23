import { Line, Shape, times } from "@/components/skeleton-form";
import { Card } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import { Board, CARD, CARDS, CHIPS, FIELDS, KICKER, ListSection, PAGE, PageHead, SINGLE, SingleHead } from "./frame";
import { ZeitleisteLegende } from "./zeitleiste";

/** Letters of the title and of the sentence about Oldenburg, card by card. */
const TEXTS = [[25, 150], [20, 215], [38, 125], [36, 140], [26, 190], [24, 150], [26, 165], [24, 120], [32, 180], [22, 140], [30, 160], [26, 130]];

function IdeaCard({ i, large }: { i: number; large?: boolean }) {
  const [title, oldenburg] = TEXTS[i];
  return (
    <div className={CARD}>
      <p className={cn(KICKER, "animate-pulse")}><Line n={24} /></p>
      <p className={cn("animate-pulse font-display font-bold leading-tight", large ? "text-lg" : "text-[17px]")}><Line n={title} /></p>
      {large ? (
        <p className="flex animate-pulse items-baseline gap-2 text-sm">
          <span className="font-display text-[30px] font-bold leading-none"><Line n={1} /></span>
          <span><Line n={48} /></span>
        </p>
      ) : <p className="animate-pulse text-sm"><Line n={56} /></p>}
      <div className="grid animate-pulse gap-1">
        <div className="-my-1 flex h-11 items-center"><Shape className="h-px w-full" /></div>
        <div className="mt-0.5 h-3" />
        <p className="mt-1 font-mono text-meta"><Line n={i % 3 ? 42 : 26} /></p>
      </div>
      <div className="border-t border-border/70 pt-2.5">
        <div className="ml-4 animate-pulse space-y-1">
          <Shape className="h-[22px] w-36 rounded-full" />
          <p className="text-sm"><Line n={oldenburg + (large ? 0 : 25)} /></p>
        </div>
      </div>
    </div>
  );
}

export function CitiesLine() {
  return <Line n={84} className="animate-pulse" />;
}

export function StatusSkeleton() {
  return (
    <>
      <p className="mt-2 animate-pulse font-mono text-meta"><Line n={17} /> <Line n={54} className="font-sans" /></p>
      <p className="mt-1 animate-pulse text-hinweis"><Line n={140} /></p>
    </>
  );
}

export function BoardSkeleton() {
  return <Board>{times(3).map((i) => <IdeaCard key={i} i={i} large />)}</Board>;
}

/** The policy fields one can filter by, without the one for all of them. */
export function FieldChips() {
  return [97, 150, 96, 113, 139, 147, 112, 130, 118].map((w, i) => <Shape key={i} w={w} h={34} className="animate-pulse rounded-full" />);
}

export function CountSkeleton() {
  return <Line n={24} className="animate-pulse" />;
}

export function CardsSkeleton() {
  return <div className={CARDS}>{times(12).map((i) => <IdeaCard key={i} i={i} />)}</div>;
}

export function FieldsSkeleton() {
  return (
    <div className={FIELDS}>
      {times(12).map((i) => (
        <Card key={i} className="h-full p-4">
          <div className="animate-pulse">
            <p className="text-sm font-semibold"><Line n={i % 2 ? 10 : 15} /></p>
            <p className="mt-2 text-2xl font-semibold"><Line n={3} /></p>
            <p className="text-xs"><Line n={26} /></p>
            <p className="mt-2 text-xs"><Line n={44} /></p>
          </div>
        </Card>
      ))}
    </div>
  );
}

/** `/council/ideen` before it is clear whether the page is there at all. The
 *  blocks are the ones the page shows while their own data are on the way. */
export function IdeasSkeleton() {
  return (
    <div className={PAGE} aria-busy="true" data-skelett="ideen">
      <PageHead cities={<CitiesLine />}><StatusSkeleton /></PageHead>
      <BoardSkeleton />
      <ListSection count={<CountSkeleton />}>
        <div className="grid animate-pulse gap-3">
          <div className={CHIPS}><Shape w={124} h={34} className="rounded-full" /><FieldChips /></div>
          <div className="flex flex-wrap items-center gap-2.5">
            <Shape className="h-9 w-[21.9rem] max-w-full rounded-full" />
            <Shape className="h-10 min-w-0 flex-[1_1_220px] rounded-full" />
            <Shape className="h-10 w-[8.9rem] rounded-full sm:w-[13.4rem]" />
          </div>
        </div>
        <ZeitleisteLegende />
        <CardsSkeleton />
      </ListSection>
      <section className={SINGLE}>
        <SingleHead />
        <FieldsSkeleton />
      </section>
    </div>
  );
}
