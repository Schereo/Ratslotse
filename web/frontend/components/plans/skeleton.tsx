import { GREY, Line, Shape } from "@/components/skeleton-form";
import { cn } from "@/lib/utils";
import {
  CHIPS, COLUMNS, COUNT, COUNT_LABEL, COUNTER_LABELS, COUNTERS, FIELD, GROUP, HEAD_ROW, HeadBox, LANE, LANE_CELL, LANE_ROWS, Legend, LISTS,
  ONLY_WIDE, PAGE, REPORT_CELL, STAGE, StageHead, TITLE_CELL, ViewLabel, WHEN,
} from "./frame";

/** [letters of the title, start and end of the band in per cent, lines of the report] */
type Plan = readonly [number, number, number, number];
const FIELDS: { label: number; plans: Plan[] }[] = [
  { label: 8, plans: [[42, 0, 97, 1], [44, 24, 90, 1], [48, 34, 90, 1]] },
  { label: 13, plans: [[26, 43, 100, 4], [34, 60, 90, 1], [18, 58, 90, 4], [36, 55, 90, 1], [22, 39, 90, 1], [20, 41, 90, 1], [30, 48, 90, 1]] },
];
const LISTS_OF: [string, number[]][] = [["Zuletzt im Rat berichtet", [66, 74, 54, 28]], ["Als Nächstes laut Plan", [16, 44, 16, 44]]];

function Row({ plan: [title, from, to, report] }: { plan: Plan }) {
  return (
    <li className={cn(COLUMNS, "border-t border-border/70")}>
      <div className={TITLE_CELL}>
        <span className="block text-quelle font-semibold leading-snug"><Line n={title} /></span>
        <span className="mt-1 block font-mono text-[10.5px] uppercase leading-snug tracking-[0.08em]"><Line n={20} /></span>
      </div>
      <div className={cn(LANE_CELL, LANE_ROWS)}>
        <div className={cn(LANE, "flex items-center")}>
          <span style={{ marginLeft: `${from}%`, width: `${to - from}%` }} className={cn("h-2.5 rounded-full", GREY)} />
        </div>
      </div>
      <div className={REPORT_CELL}>
        <div className="space-y-1 text-meta">
          <p><Line n={27} /></p>
          {report > 1 && <p><Line n={38} /></p>}
          {report > 1 && <p className="font-mono text-[10px] uppercase tracking-[0.08em]"><Line n={42} /></p>}
        </div>
      </div>
    </li>
  );
}

/** Analyse → Pläne before the plans are there: the head and the first group. */
export function PlansSkeleton() {
  return (
    <div className={PAGE} aria-busy="true" data-skelett="plaene">
      <section className={STAGE}>
        <StageHead date={<Line n={10} className="animate-pulse" />} howCounted={<Line n={19} className="animate-pulse" />}>
          <ul className={COUNTERS}>
            {Object.values(COUNTER_LABELS).map((label, i) => (
              <li key={label}>
                <span className={cn(COUNT, "animate-pulse")}><Line n={i === 1 ? 1 : 2} /></span>
                <span className={COUNT_LABEL}>{label}</span>
              </li>
            ))}
          </ul>
        </StageHead>
        <div className={LISTS}>
          {LISTS_OF.map(([kicker, rows]) => (
            <HeadBox key={kicker} kicker={kicker}>
              {rows.map((n, i) => (
                <li key={i} className={cn("animate-pulse", i >= 2 && ONLY_WIDE)}>
                  <span className={HEAD_ROW}>
                    <span className={WHEN}><Line n={9} /></span>
                    <span className="min-w-0 flex-1">
                      <span className="block text-[14px] font-medium leading-snug"><Line n={n === 28 ? 58 : n > 60 ? 40 : 26} /></span>
                      <span className="block text-meta"><Line n={n} /></span>
                    </span>
                  </span>
                </li>
              ))}
            </HeadBox>
          ))}
        </div>
      </section>
      <div className="space-y-1.5">
        <div className={cn(CHIPS, "animate-pulse overflow-hidden")}>
          {[64, 82, 90, 134, 118, 96, 86, 192, 82, 168, 98].map((w, i) => <Shape key={i} w={w} h={32} className="rounded-full" />)}
        </div>
        <div className={cn(CHIPS, "items-center overflow-hidden")}>
          <ViewLabel />
          {[94, 121, 86, 134].map((w, i) => <Shape key={i} w={w} h={32} className="animate-pulse rounded-full" />)}
        </div>
        <div className="pt-1"><Legend /></div>
      </div>
      <section className={GROUP}>
        <div className={COLUMNS}>
          <p className="px-4 pb-1 pt-3.5 font-display text-[17px] font-bold leading-tight text-foreground @2xl:pb-3">Laufend</p>
          <div className={cn(LANE_CELL, "h-8 @2xl:h-12")} />
        </div>
        {FIELDS.map(({ label, plans }) => (
          <div key={label}>
            <p className={cn(FIELD, "border-t border-border/70 bg-muted/40")}><Line n={label} className="animate-pulse" /></p>
            <ul className="animate-pulse">{plans.map((plan) => <Row key={plan.join()} plan={plan} />)}</ul>
          </div>
        ))}
      </section>
    </div>
  );
}
