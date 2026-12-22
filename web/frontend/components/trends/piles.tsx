"use client";

import { useEffect, useState, type PointerEvent } from "react";
import Link from "next/link";
import { ArrowRight, ChevronUp } from "lucide-react";
import { OUTCOME_WORD, POLICY_FIELD_LABELS, voteLabel } from "@/components/decision-ui";
import { KiStern } from "@/components/ki-stern";
import { decisionHref, themaHref } from "@/lib/routes";
import { reportUiEvent } from "@/lib/ui-events";
import { useImBild } from "@/lib/use-im-bild";
import { cn, formatDate } from "@/lib/utils";
import { FieldIcon, fieldColour } from "./field-icon";
import { ReadCard } from "./reading";
import type { Overview } from "./view";

type Pile = Overview["piles"][number];
type Sheet = Pile["sheets"][number];

/** How many piles stand there at once; a phone shows all of them in a row. */
const FIRST = 6;
/** The way of the top sheet to the bottom of the pile, in milliseconds. */
const TURN = 260;
/** The measures of a pile, in pixels: a sheet, what the second one shows of
 *  itself, and the edge of every further one. */
const SHEET = 216, STRIP = 44, EDGE = 8;
const height = (sheets: number) => SHEET + (sheets > 1 ? STRIP : 0) + Math.max(0, sheets - 2) * EDGE + 8;

/** Where a sheet lies, by its place in the pile: the second one sticks out with
 *  its title, the others only with their edge. Under the pointer they fan out. */
function lie(place: number, open: boolean, fanned: boolean, peeked: boolean): string {
  if (place === 0 || !open) return "none";
  if (place === 1) return `translateY(${STRIP + (peeked ? 5 : 0)}px)`;
  const side = place % 2 ? -1 : 1;
  const fan = fanned ? `translateX(${side * 5}px) rotate(${side * 2.2}deg)` : "";
  return `translateY(${STRIP + (place - 1) * EDGE}px) ${fan} scaleX(${1 - (place - 1) * 0.035})`;
}

/** "18 Gegenstimmen" says more than "mehrheitlich" — where they were counted. */
function voteWord({ vote, no_votes: against }: Sheet): string {
  if (vote === "majority" && against) return against === 1 ? "1 Gegenstimme" : `${against} Gegenstimmen`;
  return voteLabel(vote);
}

/** The result as a stamp; it comes down when the sheet lies on top. */
function Stamp({ sheet, down, delay }: { sheet: Sheet; down: boolean; delay: number }) {
  const accepted = sheet.outcome === "accepted";
  return (
    <span style={{ transitionDelay: down ? `${delay}ms` : "0ms" }}
      className={cn("shrink-0 rounded-md border-2 px-2 py-0.5 text-center font-display leading-tight transition-[transform,opacity] duration-fluss ease-out-strong motion-reduce:transition-none",
        accepted ? "border-primary text-primary" : "border-destructive text-destructive",
        down ? "-rotate-[4deg] opacity-100" : "rotate-[8deg] scale-[1.7] opacity-0")}>
      <span className="block text-[13px] font-bold">{OUTCOME_WORD[sheet.outcome]}</span>
      {sheet.vote && <span className="block text-[11px] font-medium">{voteWord(sheet)}</span>}
    </span>
  );
}

/** The decisions of one field as a pile of sheets. The top one is a link, the
 *  one below it comes up with a tap. */
function PileCard({ pile, at }: { pile: Pile; at: number }) {
  const { sheets } = pile;
  const [box, inView] = useImBild<HTMLDivElement>();
  const [top, setTop] = useState(0);
  const [leaving, setLeaving] = useState<number | null>(null);
  const [fanned, setFanned] = useState(false);
  const [peeked, setPeeked] = useState(false);
  useEffect(() => {
    if (leaving === null) return;
    const timer = setTimeout(() => setLeaving(null), TURN);
    return () => clearTimeout(timer);
  }, [leaving]);
  const next = (top + 1) % sheets.length;
  const turn = () => { setLeaving(top); setTop(next); };
  const mouse = (on: (v: boolean) => void) => ({
    onPointerEnter: (e: PointerEvent) => { if (e.pointerType === "mouse") on(true); },
    onPointerLeave: () => on(false),
  });
  const name = POLICY_FIELD_LABELS[pile.field] ?? pile.label;
  return (
    <div style={fieldColour(pile.field)} className="flex h-full flex-col" {...mouse(setFanned)}>
      <h4 className="flex items-center gap-2.5 text-sm font-semibold text-foreground">
        <FieldIcon field={pile.field} className="bg-card" />
        <Link href={`/council?tab=decisions&field=${pile.field}&cat=vote`} prefetch={false} aria-label={`${name}: alle Beschlüsse`}
          className="group/all flex min-h-6 min-w-0 flex-1 items-center justify-between gap-2 hover:text-primary">
          <span className="truncate">{name}</span>
          <span className="inline-flex shrink-0 items-center gap-1 text-meta font-medium text-primary group-hover/all:underline">
            Alle<ArrowRight aria-hidden className="h-3.5 w-3.5 transition-transform duration-fluss ease-out-strong maus:group-hover/all:translate-x-0.5" />
          </span>
        </Link>
      </h4>
      <div ref={box} style={{ height: height(sheets.length) }} className="relative mt-2.5">
        {sheets.map((s, i) => {
          const gone = leaving === i;
          const place = gone ? 0 : (i - top + sheets.length) % sheets.length;
          const onTop = place === 0 && !gone;
          return (
            <article key={s.decision_id} inert={!onTop}
              style={{
                height: SHEET,
                zIndex: gone ? 20 : 10 - place,
                transform: gone ? "translate(34%, -10px) rotate(7deg)" : lie(place, inView, fanned, peeked),
                transitionDelay: inView && leaving === null && !fanned ? `${at * 60}ms` : "0ms",
              }}
              className={cn("group/sheet absolute inset-x-0 top-0 flex origin-bottom flex-col rounded-xl border border-border bg-card dark:border-foreground/15 p-4 shadow-sm transition-[transform,opacity,box-shadow] duration-fluss ease-out-strong motion-reduce:transition-none",
                gone && "opacity-0", onTop && "maus:hover:shadow-md")}>
              <div className={cn("flex min-h-0 flex-1 flex-col transition-opacity duration-fluss", !onTop && !gone && "opacity-0")}>
                <Link href={decisionHref(s.decision_id)} prefetch={false} onClick={() => reportUiEvent("trend_decision_opened")}
                  className={cn("font-display text-[15px] font-semibold leading-snug text-foreground after:absolute after:inset-0 after:rounded-xl group-hover/sheet:text-primary", s.condition ? "line-clamp-3" : "line-clamp-4")}>
                  {s.text}
                </Link>
                {/* What a decision still depends on is worth more than its official name. */}
                {s.condition
                  ? <p className="mt-1.5 line-clamp-3 text-meta text-foreground">{s.condition}</p>
                  : <p className="mt-1.5 line-clamp-2 text-meta text-muted-foreground">{s.title}</p>}
                <div className="mt-auto flex items-end justify-between gap-3 pt-2">
                  <p className="min-w-0 text-meta text-muted-foreground">
                    <span className={s.topic ? "block truncate" : "line-clamp-2"}>{formatDate(s.date)} · {s.committee}</span>
                    {s.topic && (
                      <Link href={themaHref(s.topic.slug)} prefetch={false} className="relative z-10 inline-flex max-w-full items-center gap-1 font-medium text-primary hover:underline">
                        <span className="truncate">{s.topic.name}</span><ArrowRight aria-hidden className="h-3 w-3 shrink-0" />
                      </Link>
                    )}
                  </p>
                  <Stamp sheet={s} down={onTop && inView} delay={leaving === null ? 500 + at * 60 : 180} />
                </div>
              </div>
              <p aria-hidden className={cn("absolute inset-x-4 bottom-0 flex h-11 items-center gap-2 text-sm transition-[opacity,color] duration-fluss",
                place === 1 ? "opacity-100" : "opacity-0", peeked ? "text-primary" : "text-muted-foreground")}>
                <span className="min-w-0 flex-1 truncate">{s.title}</span>
                <span className="shrink-0 text-meta tabular-nums">{i + 1} von {sheets.length}</span>
                <ChevronUp className="h-4 w-4 shrink-0" />
              </p>
            </article>
          );
        })}
        {sheets.length > 1 && (
          <button type="button" onClick={turn} aria-label={`Nächster Beschluss: ${sheets[next].title}`} {...mouse(setPeeked)}
            style={{ top: SHEET, height: STRIP }} className="absolute inset-x-0 z-30 rounded-b-xl" />
        )}
        {peeked && leaving === null && (
          <ReadCard x={50} top={((SHEET + STRIP) / height(sheets.length)) * 100} tall={(STRIP / height(sheets.length)) * 100} below head={sheets[next].text}
            note={[OUTCOME_WORD[sheets[next].outcome], voteWord(sheets[next])].filter(Boolean).join(" · ")} />
        )}
      </div>
    </div>
  );
}

/** What was decided last: per policy field the decisions that weigh most
 *  (`council/trends.py: piles`), each with its result and the way there. */
export function Piles({ data }: { data: Overview }) {
  const [all, setAll] = useState(false);
  const { piles } = data;
  if (piles.length === 0) return null;
  return (
    <section aria-labelledby="entschieden" className="hh-tafel overflow-x-clip rounded-[18px] p-4 sm:p-6">
      <h3 id="entschieden" className="flex items-center gap-1.5 font-display text-base font-semibold text-foreground">
        Zuletzt entschieden <KiStern />
      </h3>
      <p className="mt-0.5 text-sm text-muted-foreground">Die wichtigsten Beschlüsse je Themenfeld, letzte zwölf Monate.</p>
      <ul className="scrollbar-none -mx-4 mt-4 flex snap-x snap-mandatory scroll-px-4 gap-4 overflow-x-auto px-4 sm:-mx-6 sm:scroll-px-6 sm:px-6 @2xl:mx-0 @2xl:grid @2xl:grid-cols-2 @2xl:gap-x-5 @2xl:gap-y-6 @2xl:overflow-visible @2xl:px-0 @5xl:grid-cols-3">
        {piles.map((p, i) => (
          <li key={p.field} className={cn("w-[min(19rem,82vw)] shrink-0 snap-start @2xl:w-auto", i >= FIRST && !all && "@2xl:hidden")}>
            <PileCard pile={p} at={i % FIRST} />
          </li>
        ))}
      </ul>
      {!all && piles.length > FIRST && (
        <button type="button" onClick={() => setAll(true)} className="mt-2 hidden text-sm font-medium text-primary hover:underline @2xl:block">
          Alle {piles.length} Themenfelder
        </button>
      )}
    </section>
  );
}
