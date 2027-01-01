import { GREY, Line, Shape } from "@/components/skeleton-form";
import { cn } from "@/lib/utils";
import {
  AROUND, AROUND_ITEM, AroundItem, AroundSide, AroundToday, CHIPS, COLUMNS, COUNT, COUNT_LABEL, COUNTER_LABELS, COUNTERS, FIELD, GROUP, LANE, LANE_CELL,
  LANE_ROWS, Legend, PAGE, REPORT_CELL, STAGE, StageHead, TIMING, TITLE_CELL,
} from "./frame";

/** [letters of the title, start and end of the band in per cent] */
type Plan = readonly [number, number, number];
const FIELDS: { label: number; plans: Plan[] }[] = [
  { label: 8, plans: [[42, 0, 97], [44, 24, 90], [48, 34, 90]] },
  { label: 13, plans: [[26, 43, 100], [34, 60, 90], [18, 58, 90], [36, 55, 90], [22, 39, 90], [20, 41, 90], [30, 48, 90]] },
];
/** Letters of the plan and of what it was about, per place on the line. */
const PAST = [[22, 72], [42, 82]], NEXT = [[28, 14], [34, 14]];

function Row({ plan: [title, from, to] }: { plan: Plan }) {
  return (
    <li className={cn(COLUMNS, "border-t border-border/70")}>
      <div className={TITLE_CELL}>
        <span className="block text-quelle font-semibold leading-snug"><Line n={title} /></span>
        <span className={cn(TIMING, "block")}><Line n={26} /></span>
      </div>
      <div className={cn(LANE_CELL, LANE_ROWS)}>
        <div className={cn(LANE, "flex items-center")}>
          <span style={{ marginLeft: `${from}%`, width: `${to - from}%` }} className={cn("h-3.5 rounded-full", GREY)} />
        </div>
      </div>
      <div className={REPORT_CELL}>
        <p className="flex gap-x-1.5 text-meta @5xl:block">
          <span className="@5xl:block"><Line n={11} /></span><span className="@5xl:block"><Line n={18} /></span>
        </p>
      </div>
    </li>
  );
}

function Items({ of, next }: { of: number[][]; next?: boolean }) {
  return of.map(([plan, what], i) => (
    <li key={i} className="min-w-0 animate-pulse">
      <span className={AROUND_ITEM}><AroundItem next={next} when={<Line n={10} />} plan={<Line n={plan} />} what={<Line n={what} />} /></span>
    </li>
  ));
}

/** Analyse → Pläne before the plans are there: the head and the first group. */
export function PlansSkeleton() {
  return (
    <div className={PAGE} aria-busy="true" data-skelett="plaene">
      <section className={STAGE}>
        <StageHead howCounted={<Line n={19} className="animate-pulse" />}>
          <ul className={COUNTERS}>
            {Object.values(COUNTER_LABELS).map((label, i) => (
              <li key={label}>
                <span className={cn(COUNT, "animate-pulse")}><Line n={i === 1 ? 1 : 2} /></span>
                <span className={COUNT_LABEL}>{label}</span>
              </li>
            ))}
          </ul>
        </StageHead>
        <div className={AROUND}>
          <AroundSide title="Zuletzt im Rat berichtet"><Items of={PAST} /></AroundSide>
          <AroundToday />
          <AroundSide next title="Als Nächstes laut Plan"><Items next of={NEXT} /></AroundSide>
        </div>
      </section>
      <div className="space-y-1.5">
        <div className={cn(CHIPS, "animate-pulse overflow-hidden")}>
          {[64, 82, 90, 134, 118, 96, 86, 192, 82, 168, 98].map((w, i) => <Shape key={i} w={w} h={32} className="rounded-full" />)}
        </div>
        <div className={cn(CHIPS, "animate-pulse overflow-hidden")}>
          {[94, 121, 86, 134].map((w, i) => <Shape key={i} w={w} h={32} className="rounded-full" />)}
        </div>
        <div className="pt-1"><Legend /></div>
      </div>
      <section className={GROUP}>
        <div className={COLUMNS}>
          <p className="px-4 pb-1 pt-3.5 font-display text-lg font-bold leading-tight text-foreground @2xl:pb-3">Laufend</p>
          <div className={cn(LANE_CELL, "h-9")} />
        </div>
        {FIELDS.map(({ label, plans }) => (
          <div key={label}>
            <p className={cn(FIELD, "animate-pulse border-t border-border/70")}><span className={cn("h-7 w-7 rounded-lg", GREY)} /><Line n={label} /></p>
            <ul className="animate-pulse">{plans.map((plan) => <Row key={plan.join()} plan={plan} />)}</ul>
          </div>
        ))}
      </section>
    </div>
  );
}
