import { GREY, Line, Shape, times } from "@/components/skeleton-form";
import { Card } from "@/components/ui";
import { cn } from "@/lib/utils";
import { halbkreis } from "@/lib/wahlabend";
import {
  AloneTitle, AMENDMENT_ROW, AmendmentsHead, DisputesHead, FIRST_DISPUTES, LIST, ListHead, NEWEST, PAGE, PageHead, PAIR, ROW, STAGE, StageTitle, STANCES,
} from "./frame";

/** `alone`: the name of a person and below it whom they sit for. */
function Row({ name, motion, alone }: { name: number; motion: number; alone?: boolean }) {
  return (
    <li>
      <div className={ROW}>
        <span className="flex min-w-0 items-baseline gap-2">
          <Shape className="relative -top-px h-2 w-2 rounded-full" />
          <span className="min-w-0">
            <span className="block font-semibold"><Line n={name} /></span>
            {alone && <span className="block text-meta"><Line n={14} /></span>}
          </span>
        </span>
        <span className="text-right"><Line n={2} /></span>
        <span className="text-right"><Line n={1} /></span>
        {/* Without the ellipsis: it would stand there black on grey. */}
        <span className={cn(NEWEST, "overflow-hidden whitespace-nowrap text-clip")}><Line n={motion} /></span>
        <span />
      </div>
    </li>
  );
}

/** Analyse → Parteien before the numbers are there. */
export function PartiesSkeleton() {
  return (
    <div className={PAGE} aria-busy="true" data-skelett="parteien">
      <PageHead line={<Line n={56} className="animate-pulse" />}>
        <Shape className="h-10 w-[12.6rem] animate-pulse" />
      </PageHead>
      <Card className={STAGE}>
        <svg aria-hidden viewBox="-0.08 -0.1 2.16 1.16" className="mx-auto block w-full max-w-[270px] animate-pulse fill-foreground/[0.08]">
          {halbkreis(53, 4, 0.46).map((p, i) => <circle key={i} cx={p.x} cy={p.y} r={p.r} />)}
        </svg>
        <div className="max-w-prose">
          <StageTitle />
          <p className="mt-1 animate-pulse text-sm leading-relaxed"><Line n={134} /></p>
        </div>
      </Card>
      <Card className={LIST}>
        <ListHead />
        <ul className="animate-pulse divide-y divide-border/60">
          {[[5, 44], [3, 54], [5, 11], [3, 28], [3, 60], [16, 52], [3, 58], [4, 60]].map(([n, m], i) => <Row key={i} name={n} motion={m} />)}
        </ul>
        <AloneTitle />
        <ul className="animate-pulse divide-y divide-border/60">
          {[[16, 11], [14, 58], [11, 18]].map(([n, m]) => <Row key={n} name={n} motion={m} alone />)}
        </ul>
      </Card>
      <div className={PAIR}>
        <Card className="p-4 sm:p-5">
          <DisputesHead />
          <ul className="mt-2 divide-y divide-border/60">
            {[30, 48, 32].slice(0, FIRST_DISPUTES).map((n, row) => (
              <li key={n} className="py-3">
                <span className="block animate-pulse text-sm font-semibold"><Line n={n} /></span>
                <span className="mt-2 grid grid-cols-3 gap-3">
                  {STANCES.map(([stance, word], i) => (
                    <span key={stance}>
                      <span className="block text-xs text-muted-foreground">{word}</span>
                      <span className="mt-1 block animate-pulse text-sm"><Line n={i === 1 ? 3 : 10} /></span>
                      {i === 2 && row !== 1 && <span className="mt-1 block animate-pulse text-sm"><Line n={4} /></span>}
                    </span>
                  ))}
                </span>
              </li>
            ))}
          </ul>
          <p className="mt-2 animate-pulse text-sm"><Line n={20} /></p>
        </Card>
        <Card className="self-start p-4 sm:p-5">
          <AmendmentsHead years={<Line n={9} />} />
          <ul className="mt-4 animate-pulse space-y-2.5">
            {times(9).map((i) => (
              <li key={i} className={AMENDMENT_ROW}>
                <span className="flex items-center gap-2"><Shape className="h-2 w-2 rounded-full" /><Line n={i % 3 ? 5 : 8} /></span>
                <span className={cn("h-2 rounded-full", GREY)} />
                <span className="text-right"><Line n={7} /></span>
              </li>
            ))}
          </ul>
        </Card>
      </div>
    </div>
  );
}
