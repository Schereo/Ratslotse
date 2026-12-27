import type { CSSProperties } from "react";
import { GREY, Line, times } from "@/components/skeleton-form";
import { Card } from "@/components/ui";
import { cn } from "@/lib/utils";
import {
  CHANGE_CHART, CHANGES, CONTESTED, DIVIDED_ROW, EVENINGS, FLOW, FLOW_BAND, Head, LATEST, NEW_WORDS, PAGE, PageHead, PAIR, PILE, pileHeight, PILES, SHEET, STAGE, STAGE_SPLIT, STRIP,
  SPAN_ROW, SUBJECT_ROW, TILE, TILES, TURN_ROW, WORD_CHART,
} from "./frame";

/** Heights of the columns, one per year. */
const WORD = [14, 0, 4, 14, 8, 28, 32, 34, 82, 58, 20, 8, 3, 0, 6, 12, 20, 0, 4, 0];
const HOURS = [54, 66, 74, 50, 64, 76, 66, 54, 58, 42, 30, 38, 44, 56, 46, 74, 70, 68, 54, 58];

/** A subject and below it when and where. */
function Entry({ n, strong }: { n: number; strong?: boolean }) {
  return (
    <>
      <span className={cn("block leading-snug", strong ? "text-[15px] font-semibold" : "text-sm")}><Line n={n} /></span>
      <span className="mt-0.5 block text-meta"><Line n={28} /></span>
    </>
  );
}

function Columns({ heights }: { heights: number[] }) {
  return (
    <>
      <div className="flex h-52 items-end gap-0.5 border-b border-border sm:gap-1">
        {heights.map((h, i) => <span key={i} style={{ height: `${h}%` }} className={cn("flex-1 rounded-t-[4px]", GREY)} />)}
      </div>
      <div className="mt-1.5 h-4" />
    </>
  );
}

/** Analyse → Trends before the numbers are there: the same blocks with their
 *  headings, everything counted as a grey shape of its size. Shown from the
 *  first moment (`components/council-placeholder.tsx`) until the data arrive. */
export function TrendsSkeleton() {
  return (
    <div className={PAGE} aria-busy="true" data-skelett="trends">
      <PageHead />
      <section style={{ "--field": "var(--primary)" } as CSSProperties} className={STAGE}>
        <Head of="movements"> <Line n={10} /></Head>
        <div className={cn(TILES, "overflow-hidden")}>
          {[9, 8, 12, 14, 12, 10, 7, 15].map((n, i) => (
            <div key={i} className={cn(TILE, "border-transparent")}>
              <div className="animate-pulse">
                <span className="block text-sm"><Line n={n} /></span>
                <span className="mt-1 flex items-end gap-3">
                  <span className={cn("h-6 w-8 rounded-[4px]", GREY)} /><span className={cn("h-8 flex-1 rounded-[4px]", GREY)} />
                </span>
              </div>
            </div>
          ))}
        </div>
        <div className={STAGE_SPLIT}>
          <div className="flex animate-pulse flex-col">
            <p className="flex items-center gap-3 font-display text-3xl font-bold leading-tight">
              <span className={cn("h-10 w-10 rounded-xl", GREY)} /><Line n={9} />
            </p>
            <p className="mt-1 text-quelle"><Line n={58} /></p>
            <div className="relative mt-4 min-h-44 flex-1 border-b border-border">
              <svg aria-hidden viewBox="0 0 100 100" preserveAspectRatio="none" className="absolute inset-0 h-full w-full fill-foreground/[0.08]">
                <path d="M0 96 C12 96 14 86 21 86 S30 96 38 96 S52 96 58 90 S70 84 76 78 S90 60 100 18 V100 H0Z" />
              </svg>
            </div>
            <div className="mt-1.5 h-4" />
          </div>
          <div className={LATEST}>
            <p className="text-sm font-semibold text-foreground">Zuletzt auf der Tagesordnung</p>
            <ul className="mt-1 animate-pulse divide-y divide-border/60">
              {[62, 58, 66, 70].map((n) => <li key={n} className="py-2"><Entry n={n} /></li>)}
            </ul>
            <p className="pt-3 text-sm"><Line n={30} className="animate-pulse" /></p>
          </div>
        </div>
      </section>

      <Card className="p-4 sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div><Head of="word" /></div>
          <span className={cn("h-10 w-52 animate-pulse rounded-md", GREY)} />
        </div>
        <div className="mt-4 flex animate-pulse flex-wrap items-center gap-2">
          <span className={cn("h-10 w-full rounded-md sm:w-56", GREY)} />
          {[96, 104, 74, 72, 66].map((w) => <span key={w} style={{ width: w }} className={cn("h-[34px] rounded-full", GREY)} />)}
        </div>
        <div className={cn(WORD_CHART, "animate-pulse pt-6")}>
          <p className="font-display text-3xl font-bold leading-tight"><Line n={10} /></p>
          <p className="mt-1 text-quelle"><Line n={24} /></p>
          <p className="overflow-hidden whitespace-nowrap text-sm"><Line n={70} /></p>
          <p className="mt-0.5 min-h-6 text-sm"><Line n={18} /></p>
          <div className="mt-1"><Columns heights={WORD} /></div>
          <p className="mt-2 text-meta"><Line n={76} /></p>
        </div>
        <Head of="newWords" className="mt-4 border-t border-border/60 pt-5" />
        <ol className={cn(NEW_WORDS, "animate-pulse @4xl:items-center")}>
          {times(13).map((i) => (
            <li key={i} className="border-l-[3px] border-border py-0.5 pl-2.5 @4xl:flex-1 @4xl:border-l-0 @4xl:pl-0">
              <span className="block text-xs"><Line n={4} /></span>
              <span className="block text-sm leading-tight @4xl:text-[13px]"><Line n={i % 2 ? 9 : 7} /></span>
            </li>
          ))}
        </ol>
      </Card>

      <div className={PAIR}>
        <Card className="p-4 sm:p-6">
          <Head of="divided" />
          <p className="mt-3 flex animate-pulse items-center gap-4">
            <span className="shrink-0 font-display text-4xl font-bold"><Line n={4} /></span>
            <span className="text-sm"><Line n={70} /></span>
          </p>
          <ul className="mt-4 animate-pulse text-sm">
            {[64, 60, 58, 56, 44, 16, 24, 28, 50].map((w, i) => (
              <li key={i} className={cn(DIVIDED_ROW, "h-11 items-center")}>
                <span className="flex items-center gap-2.5"><span className={cn("h-7 w-7 shrink-0 rounded-lg", GREY)} /><Line n={9} /></span>
                <span className="flex h-4"><span style={{ width: `${w}%` }} className={cn("rounded-r-full", GREY)} /></span>
                <span className="text-right"><Line n={4} /></span>
              </li>
            ))}
          </ul>
          <h4 className="mt-10 border-t border-border/60 pt-4 text-sm font-semibold text-foreground">{CONTESTED}</h4>
          <ul className="mt-1 animate-pulse divide-y divide-border/60">
            {[72, 40, 64].map((n) => (
              <li key={n} className="grid grid-cols-[2.25rem_minmax(0,1fr)] items-baseline gap-3 py-2.5">
                <span className={cn("h-6 self-start rounded-[4px]", GREY)} /><span><Entry n={n} /></span>
              </li>
            ))}
          </ul>
        </Card>
        <Card className="p-4 sm:p-6">
          <Head of="debates" />
          <ol className="-mb-3 mt-1 animate-pulse divide-y divide-border/60">
            {[[88, 100], [50, 84], [49, 79], [94, 72], [96, 70], [58, 67]].map(([n, w]) => (
              <li key={n} className="grid grid-cols-[1.75rem_minmax(0,1fr)] gap-x-3 py-3">
                <span className={cn("mt-0.5 h-7 rounded-lg", GREY)} />
                <span>
                  <Entry strong n={n} />
                  <span style={{ width: `${w}%` }} className={cn("mt-2 block h-9 rounded-2xl rounded-tl", GREY)} />
                </span>
              </li>
            ))}
          </ol>
        </Card>
      </div>

      <Card className={EVENINGS}>
        <div>
          <Head of="evenings" />
          <div className="mt-3 flex animate-pulse items-center gap-4">
            <span className={cn("h-24 w-24 rounded-full", GREY)} />
            <span className="font-display text-4xl font-bold"><Line n={4} /></span>
          </div>
          <p className="mt-3 animate-pulse text-sm"><Line n={74} /></p>
          <div className="h-8" />
        </div>
        <div className="animate-pulse pl-7"><Columns heights={HOURS} /></div>
      </Card>

      <div className={PAIR}>
        <Card className="p-4 sm:p-6">
          <Head of="follows" />
          <p className="mt-3 flex animate-pulse items-center gap-4">
            <span className="shrink-0 font-display text-4xl font-bold"><Line n={1} /></span><span className="text-sm"><Line n={64} /></span>
          </p>
          <p className="mt-4 flex justify-between text-meta font-semibold text-foreground"><span>Ausschuss</span><span>Rat</span></p>
          <div className={cn(FLOW, "mt-1.5 animate-pulse")}><div style={{ height: `${FLOW_BAND}%` }} className={GREY} /></div>
          <p className="mt-1 animate-pulse pl-3 text-xl"><Line n={18} /></p>
          <ul className="-mb-3 mt-3 animate-pulse divide-y divide-border/60 border-t border-border/60">
            {[30, 78, 42, 28].map((n) => (
              <li key={n} className="py-3">
                <span className="block text-[15px] leading-snug"><Line n={n} /></span>
                <span className={TURN_ROW}>
                  {[0, 1].flatMap((i) => [
                    <span key={i} className={cn("mt-1.5 h-3 w-3 rounded-full", GREY)} />,
                    <span key={`${i}t`} className="py-0.5"><span className="block text-sm leading-snug"><Line n={9} /></span><span className="block text-meta leading-snug"><Line n={18} /></span></span>,
                  ])}
                </span>
              </li>
            ))}
          </ul>
        </Card>
        <Card className="p-4 sm:p-6">
          <Head of="secondTries" />
          <ul className="-mb-3 mt-1 animate-pulse divide-y divide-border/60">
            {[24, 100, 31, 47, 6].map((w) => (
              <li key={w} className="py-3.5">
                <span className="block text-[15px] leading-snug"><Line n={30} /></span>
                <span className="mt-0.5 block text-meta"><Line n={62} /></span>
                <span className={SPAN_ROW}>
                  <span className="py-0.5"><span className="block text-sm leading-snug"><Line n={8} /></span><span className="block text-meta leading-snug"><Line n={8} /></span></span>
                  <span style={{ width: `${w}%` }} className={cn("h-[3px] min-w-6", GREY)} />
                  <span className="py-0.5"><span className="block text-sm leading-snug"><Line n={9} /></span><span className="block text-meta leading-snug"><Line n={8} /></span></span>
                </span>
              </li>
            ))}
          </ul>
        </Card>
      </div>

      <Card className="p-4 sm:p-6">
        <Head of="wordChanges" />
        <div className={cn(CHANGES, "animate-pulse")}>
          {times(6).map((i) => (
            <div key={i}>
              <p className="font-display text-[15px] leading-snug"><Line n={22} /></p>
              <p className="mt-0.5 text-meta"><Line n={16} /></p>
              <div className={cn(CHANGE_CHART, "mt-2 rounded-t-[4px] border-b border-border", GREY)} />
              <div className="mt-1 h-4" />
            </div>
          ))}
        </div>
      </Card>

      <Card className="p-4 sm:p-6">
        <Head of="subjects" />
        <p className="mt-2 min-h-7 animate-pulse pt-1.5 text-xs"><Line n={70} /></p>
        <ul className="mt-2 animate-pulse space-y-3 @2xl:space-y-1">
          {[60, 46, 30, 22, 38, 34, 24, 48].map((h, i) => (
            <li key={i} className={cn(SUBJECT_ROW, "text-sm")}>
              <span className="py-1"><Line n={i % 2 ? 15 : 11} /></span>
              <span className="text-right @2xl:order-last"><Line n={6} /></span>
              <span className="col-span-2 flex h-11 items-center @2xl:col-span-1 @2xl:h-12"><span style={{ height: `${h}%` }} className={cn("w-full rounded-full", GREY)} /></span>
            </li>
          ))}
        </ul>
        <div className="mt-1 h-4" />
      </Card>

      <section className="hh-tafel overflow-x-clip rounded-[18px] p-4 sm:p-6">
        <Head of="piles" />
        <ul className={cn(PILES, "!overflow-hidden")}>
          {times(6).map((i) => (
            <li key={i} className={PILE}>
              <p className="flex animate-pulse items-center gap-2.5 text-sm"><span className={cn("h-7 w-7 rounded-lg", GREY)} /><Line n={12} /></p>
              <div style={{ height: pileHeight(4) }} className="mt-2.5">
                <div style={{ height: SHEET + STRIP }} className="rounded-xl border border-border bg-card p-4">
                  <div className="animate-pulse">
                    <p className="font-display text-[15px] font-semibold leading-snug"><Line n={96} /></p>
                    <p className="mt-1.5 text-meta"><Line n={64} /></p>
                  </div>
                </div>
              </div>
            </li>
          ))}
        </ul>
        <div className="mt-2 hidden h-5 @2xl:block" />
      </section>
    </div>
  );
}
