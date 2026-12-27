"use client";

/* The compact head of a decision and of an agenda item (flag `beschluss-kopf`;
   DESIGNSPRACHE.md, „Beschluss und Punkt: ein Kopf, dann Reiter“): one row with
   the way back, where and when it was, and what one can do with the page; the
   title; whose motion it is; the result on one line. On a phone the tabs begin
   about 200 px below the bar at the top — everything else is a tab. */

import { useEffect, useRef, useState, type MouseEvent, type ReactNode } from "react";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { BookmarkButton, type BookmarkTarget } from "@/components/bookmark-button";
import { NotifyButton, NotifyPanel } from "@/components/bescheid";
import { ShareButton } from "@/components/share-button";
import { normalizeParty, OUTCOME_DOT_CLS, OUTCOME_WORD, partyBrand } from "@/components/decision-ui";
import { shortCommittee } from "@/lib/committees";
import type { DecisionOutcome } from "@/lib/types";
import { cn } from "@/lib/utils";

const ACTION = "h-11 w-11 rounded-lg text-muted-foreground hover:bg-accent hover:text-foreground";
const FOCUS = "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";

/** From this length on a title is cut to three lines on a phone; a tap shows
 *  the rest. The longest official title has 367 characters, 14 lines there. */
const CUT_FROM = 120;

/** Phone · tablet (one column, but wide) · beside the column. */
function titleSize(length: number): string {
  if (length <= 60) return "text-2xl leading-[1.2] @2xl/detail:text-[28px] @4xl/detail:text-[32px] @4xl/detail:leading-10";
  if (length <= CUT_FROM) return "text-xl leading-[1.25] @2xl/detail:text-2xl @2xl/detail:leading-[1.25] @4xl/detail:text-[32px] @4xl/detail:leading-10";
  if (length <= 170) return "text-lg leading-[1.3] @2xl/detail:text-xl @2xl/detail:leading-[1.3] @4xl/detail:text-2xl @4xl/detail:leading-8";
  return "text-lg leading-[1.3] @4xl/detail:text-[22px] @4xl/detail:leading-[1.35]";
}

function Title({ children }: { children: string }) {
  const [whole, setWhole] = useState(false);
  // By length on the server; the browser then looks whether lines are missing.
  const [missing, setMissing] = useState(children.length > CUT_FROM);
  const heading = useRef<HTMLHeadingElement>(null);
  const cut = children.length > CUT_FROM && !whole;
  useEffect(() => {
    const el = heading.current;
    if (!el || !cut) return;
    const observer = new ResizeObserver(() => setMissing(el.scrollHeight > el.clientHeight + 2));
    observer.observe(el);
    return () => observer.disconnect();
  }, [cut]);
  return (
    <div className="relative mt-1.5 @4xl/detail:mt-2">
      <h1 ref={heading} tabIndex={-1} lang="de" className={cn("hyphens-auto font-display font-bold tracking-tight text-foreground focus:outline-none", titleSize(children.length),
        cut && "line-clamp-3 @4xl/detail:line-clamp-none print:line-clamp-none")}>
        {children}
      </h1>
      {cut && missing && (
        // The whole title is the target; the word at its end says what a tap does.
        <button type="button" aria-label="Ganzen Titel zeigen" onClick={() => { setWhole(true); heading.current?.focus(); }}
          className={cn("absolute inset-0 flex items-end justify-end rounded-md text-base font-medium leading-[1.4] text-primary @4xl/detail:hidden print:hidden", FOCUS)}>
          <span className="bg-gradient-to-r from-transparent to-background to-35% pl-14">mehr</span>
        </button>
      )}
    </div>
  );
}

export type Applicant = string;

/** „Antrag: SPD, Volt“, each with the 8-px dot of its colour. */
function Applicants({ names }: { names: Applicant[] }) {
  return (
    <p className="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-sm text-muted-foreground">
      Antrag:
      {names.map((name) => {
        const brand = partyBrand(normalizeParty(name));
        return (
          <span key={name} className="inline-flex items-center gap-1.5 font-semibold text-foreground">
            {brand && <span className="h-2 w-2 flex-none rounded-full" style={{ backgroundColor: brand.bg }} aria-hidden />}
            {name}
          </span>
        );
      })}
    </p>
  );
}

/** The result as words: dot, word, then what the minutes counted. */
export function ResultLine({ outcome, parts = [], children }: {
  outcome?: DecisionOutcome | null;
  parts?: ReactNode[];
  children?: ReactNode;
}) {
  const shown = parts.filter(Boolean);
  if (!outcome && !shown.length && !children) return null;
  const dot = <span aria-hidden>·</span>;
  return (
    <p id="ergebnis" className="mt-1.5 flex min-h-6 flex-wrap items-center gap-x-1 text-[13px] leading-6 text-muted-foreground sm:text-sm @4xl/detail:text-[15px]">
      {outcome && (
        <span className="inline-flex items-center gap-1.5 whitespace-nowrap text-sm font-semibold text-foreground @4xl/detail:text-[15px]">
          <span className={cn("h-2 w-2 flex-none rounded-full", OUTCOME_DOT_CLS[outcome] ?? OUTCOME_DOT_CLS.no_decision)} aria-hidden />
          {OUTCOME_WORD[outcome] ?? OUTCOME_WORD.no_decision}
        </span>
      )}
      {children}
      {(outcome || children) && shown.length > 0 && dot}
      {shown.map((part, i) => (
        // The dot belongs to the part before it: where the line breaks, the
        // next one begins with a word.
        <span key={i} className="whitespace-nowrap">{part}{i < shown.length - 1 && <>{" "}{dot}</>}</span>
      ))}
    </p>
  );
}

export function DetailHead({ committee, day, itemNumber, sessionHref, back, group, bookmark, share, title, applicants = [], children }: {
  committee: string;
  /** „01.06.2026“, near the session „Heute“ or „Morgen“. */
  day: string;
  /** „Ö 6.1“ */
  itemNumber?: string | null;
  /** The session: the two lines beside the arrow always lead there — a real
   *  link, for guests and crawlers it is the only way to the session. */
  sessionHref: string | null;
  /** Where the arrow leads when that is not the session (back to the search,
   *  to where one came from). Without it arrow and lines are one link. */
  back?: { label: string; onClick: () => void } | null;
  /** Name of the group of actions, for screen readers. */
  group: string;
  bookmark: BookmarkTarget;
  share: { path: string; title: string };
  title: string;
  applicants?: Applicant[];
  /** The result (`ResultLine`). */
  children?: ReactNode;
}) {
  const arrow = <span className="flex h-11 w-9 flex-none items-center justify-center"><ArrowLeft className="h-[18px] w-[18px]" aria-hidden /></span>;
  const where = (
    <span className="flex min-w-0 flex-col justify-center leading-tight" title={committee}>
      <span className="truncate text-[13px] font-semibold text-foreground">{shortCommittee(committee)}</span>
      <span className="truncate text-xs tabular-nums text-muted-foreground">{[day, itemNumber].filter(Boolean).join(" · ")}</span>
    </span>
  );
  const row = cn("flex min-h-11 min-w-0 items-center rounded-lg transition-colors", FOCUS);
  return (
    <header className="print-keep [overflow-wrap:anywhere]">
      <div className="-ml-2.5 -mr-2 flex flex-wrap items-center gap-y-1">
        <div className="flex min-w-[6.5rem] flex-1 items-center print:pl-2.5">
          {back && (
            <button type="button" onClick={(e: MouseEvent) => { e.preventDefault(); back.onClick(); }} aria-label={back.label} title={back.label}
              className={cn("flex-none rounded-lg text-muted-foreground transition-colors hover:text-foreground print:hidden", FOCUS)}>
              {arrow}
            </button>
          )}
          {sessionHref ? (
            <Link href={sessionHref} aria-label={`Zur Sitzung: ${committee}, ${[day, itemNumber].filter(Boolean).join(", ")}`}
              className={cn(row, "text-muted-foreground hover:text-foreground [&_span:first-child]:decoration-muted-foreground/40 [&_span:first-child]:underline-offset-2 hover:[&_span:first-child]:underline")}>
              {!back && <span className="print:hidden">{arrow}</span>}
              {where}
            </Link>
          ) : <span className={row}>{where}</span>}
        </div>
        <div role="group" aria-label={group} className="ml-auto flex flex-none items-center print:hidden">
          <NotifyButton compact="winzig"
            // Lower than the pill elsewhere, the target stays 44 px. Between
            // 360 and 390 px there is no room for „Bescheid an“ — the ringing
            // bell on its tint says it, the name for screen readers stays.
            className="mr-0.5 h-8 gap-1 px-2.5 text-[13px] after:-inset-y-1.5 @4xl/detail:mr-1 @4xl/detail:h-9 @4xl/detail:px-3 @4xl/detail:text-sm winzig:h-9 [@media(max-width:389px)]:aria-pressed:w-9 [@media(max-width:389px)]:aria-pressed:px-0 [@media(max-width:389px)]:[&[aria-pressed=true]>span]:hidden" />
          <BookmarkButton target={bookmark} compact className={cn(ACTION, "border-transparent bg-transparent shadow-none aria-pressed:text-primary [&[aria-pressed=true]>svg]:fill-primary/15")} />
          <ShareButton kompakt path={share.path} title={share.title} className={ACTION} />
        </div>
      </div>
      <NotifyPanel className="mb-1 mt-1" />
      <Title>{title}</Title>
      {applicants.length > 0 && <Applicants names={applicants} />}
      {children}
    </header>
  );
}
