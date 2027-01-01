"use client";

/* The agenda as a compact list (flag `tagesordnung-liste`, mockup of
   26.12.2026): one row per item with number, title and what sets it apart —
   result, applicant, cost, amendments. On a phone the 46 items of a council
   session fit on about five screens instead of sixteen; from `@2xl` on the
   row has columns and one sentence under the title.

   The rows carry the same ids as the cards (`topDomId`, `stageDomId`), so
   shared links, the buoys of the course and the stage bar work in both. */

import { ArrowRight, ChevronDown, ChevronRight, ExternalLink, FileText, NotebookPen, Search, X } from "lucide-react";
import Link from "next/link";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Aufklapp } from "@/components/aufklapp";
import { OUTCOME_FILL_CLS, OutcomeDot, normalizeParty, partyBrand, voteLabel } from "@/components/decision-ui";
import { LottiErklaert } from "@/components/haushalt/lotti-erklaert";
import { Highlight } from "@/components/highlight";
import { KiStern } from "@/components/ki-stern";
import {
  type Ctx, danachText, formalitiesLabel, itemText, KICKER, satzanfang, SPRUNGZIEL, TEXT, zielVon,
} from "@/components/session/agenda-context";
import { stageDomId } from "@/components/session/stage-nav";
import { kurzfassung, topDomId, topKey, videoKey } from "@/components/tagesordnung";
import { Input } from "@/components/ui";
import { VideoResultChip } from "@/components/video-result";
import { type AgendaHit, agendaHit, visibleStages } from "@/lib/agenda-view";
import { useAuth } from "@/lib/auth";
import { courseIcon, COURSE_LOCK_ICON } from "@/lib/course-icons";
import type { CourseStage } from "@/lib/course";
import { risVorlage } from "@/lib/ris";
import { punktHref, sucheHref } from "@/lib/routes";
import { firstSentence, listTitle, shortDay, splitNumber } from "@/lib/session-page";
import { reportUiEvent } from "@/lib/ui-events";
import { cn } from "@/lib/utils";

/** From this many items on the agenda has a search field. */
export const AGENDA_SEARCH_FROM = 10;

/** The items that match, with the reason where the row does not show it.
 *  Null while nothing is being searched. */
export function useAgendaSearch(ctx: Ctx, query: string): Map<string, AgendaHit> | null {
  const { course, itemsByNr } = ctx;
  return useMemo(() => {
    if (!query.trim()) return null;
    const hits = new Map<string, AgendaHit>();
    for (const stage of course.stages) for (const nr of stage.cells.flatMap((c) => c.items)) {
      const item = course.items[nr];
      const agenda = itemsByNr.get(nr);
      if (!agenda) continue;
      const hit = agendaHit({
        plain: [listTitle(item?.short_title ?? agenda.title, !!item?.applicant), nr, item?.applicant, stage.name, stage.subtitle],
        official: [agenda.title, item?.type_label],
        generated: [itemText(ctx, nr).text, item?.important_reason],
        documents: [agenda.template_number && `Vorlage ${agenda.template_number}`, ...(agenda.anlagen ?? []).map((a) => a.label)],
      }, query);
      if (hit) hits.set(nr, hit);
    }
    return hits;
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `ctx` is new on every render; these are the parts that are read
  }, [course, itemsByNr, ctx.outcomeByItem, ctx.decisionTextByItem, query]);
}

export function AgendaSearch({ value, onChange, className }: { value: string; onChange: (v: string) => void; className?: string }) {
  const ref = useRef<HTMLInputElement>(null);
  const reported = useRef(false);
  return (
    <div role="search" className={cn("relative", className)}>
      <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
      <Input ref={ref} data-search type="text" inputMode="search" enterKeyHint="search" autoComplete="off" value={value}
        aria-label="In dieser Tagesordnung suchen" placeholder="Punkt suchen"
        onChange={(e) => {
          onChange(e.target.value);
          if (!reported.current && e.target.value.trim().length > 2) { reported.current = true; reportUiEvent("agenda_searched"); }
        }}
        onKeyDown={(e) => {
          if (e.key === "Escape" && value) { e.preventDefault(); onChange(""); }
          // Closes the keyboard on a phone — the hits are already there.
          if (e.key === "Enter") ref.current?.blur();
        }}
        className="h-11 rounded-xl pl-9 pr-11 maus:h-10" />
      {value && (
        <button type="button" aria-label="Suche leeren" onClick={() => { onChange(""); ref.current?.focus(); }}
          className="absolute right-0 top-1/2 inline-flex h-11 w-11 -translate-y-1/2 items-center justify-center rounded-xl text-muted-foreground hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
          <X className="h-4 w-4" aria-hidden />
        </button>
      )}
    </div>
  );
}

/** Above the hits, in both views: how many there are, or where to look on. */
export function AgendaSearchResult({ query, hits, total }: { query: string; hits: number; total: number }) {
  const { user } = useAuth();
  const q = query.trim();
  return (
    <div className="mt-3 text-sm" role="status">
      {hits > 0 ? (
        <p className="text-muted-foreground"><strong className="font-semibold text-foreground">{hits}</strong> von {total} Punkten</p>
      ) : (
        <p className="text-foreground [overflow-wrap:anywhere]">
          Zu „{q}“ habe ich in dieser Tagesordnung nichts gefunden.{" "}
          <Link href={user ? `/council?tab=decisions&q=${encodeURIComponent(q)}` : sucheHref(q)} prefetch={false} className="textlink">In allen Beschlüssen suchen</Link>
        </p>
      )}
    </div>
  );
}

export function AgendaList({ ctx, query, hits, onVorschau, gewaehltId }: {
  ctx: Ctx; query: string; hits: Map<string, AgendaHit> | null;
  onVorschau?: (id: number) => void; gewaehltId: number | null;
}) {
  useEffect(() => { reportUiEvent("agenda_list_shown"); }, [ctx.ksinr]);
  const stages = visibleStages(ctx.course.stages, hits && new Set(hits.keys()));
  return (
    <div className="@container mt-4 space-y-5 [overflow-wrap:anywhere]">
      {stages.map(({ stage, index }) => (
        <StageSection key={index} ctx={ctx} stage={stage} index={index} searching={!!hits}>
          {stage.kind === "closed" ? <ClosedRow stage={stage} /> : stage.cells.flatMap((cell) => (
            // The formalities share one row, as they share one buoy — while
            // searching each hit stands on its own.
            cell.title && !hits
              ? [<FormalitiesRow key={cell.label} ctx={ctx} label={cell.label} nrs={cell.items} />]
              : cell.items.map((nr) => (
                <ItemRow key={nr} ctx={ctx} nr={nr} query={query} hit={hits?.get(nr)} onVorschau={onVorschau}
                  gewaehlt={gewaehltId != null && ctx.decisionByItem[topKey(nr)] === gewaehltId} />
              ))
          ))}
        </StageSection>
      ))}
    </div>
  );
}

/** Some items as rows, without the stages around them — the preparation page
 *  shows of each session what there is to prepare. */
export function AgendaItems({ ctx, nrs, className }: { ctx: Ctx; nrs: string[]; className?: string }) {
  return (
    <div className={cn("@container [overflow-wrap:anywhere]", className)}>
      <ul className="divide-y divide-border/60">
        {nrs.map((nr) => <ItemRow key={nr} ctx={ctx} nr={nr} query="" gewaehlt={false} counted={false} />)}
      </ul>
    </div>
  );
}

function StageSection({ ctx, stage, index, searching, children }: {
  ctx: Ctx; stage: CourseStage; index: number; searching: boolean; children: ReactNode;
}) {
  const closed = stage.kind === "closed";
  // A link to the number of a mere heading („Ö 6") lands on its stage.
  const headingOnly = !/–/.test(stage.range) && !ctx.course.items[stage.range];
  return (
    <section id={stageDomId(index)} aria-labelledby={`${stageDomId(index)}-name`} className={SPRUNGZIEL}>
      <div id={headingOnly ? topDomId(ctx.ksinr, stage.range) : undefined}
        className={cn(SPRUNGZIEL, "flex items-baseline justify-between gap-x-4 px-1 pb-1.5")}>
        <h3 id={`${stageDomId(index)}-name`} className="min-w-0 font-display text-base font-semibold leading-snug text-foreground">
          {stage.name}{" "}
          {stage.subtitle && <span className="ml-1 hidden font-sans text-meta font-normal text-muted-foreground @2xl:inline">{stage.subtitle}</span>}
        </h3>
        {!searching && (
          <p className={cn(KICKER, "flex-none tabular-nums")}>
            {closed && <span className="hidden @2xl:inline">{stage.range} · </span>}{stage.count} {stage.count === 1 ? "Punkt" : "Punkte"}
          </p>
        )}
      </div>
      <ul className={cn("divide-y divide-border/60 overflow-hidden rounded-xl border bg-card", closed ? "border-dashed border-border bg-card/40" : "border-border shadow-sm")}>
        {children}
      </ul>
    </section>
  );
}

/** The whole row is the link: it lies stretched over it, so the smaller links
 *  in the details stay reachable on top (as on the cards). */
const STRETCHED = "after:absolute after:inset-0 focus-visible:outline-none focus-visible:after:ring-2 focus-visible:after:ring-inset focus-visible:after:ring-ring";
const FOCUS = "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring";
const DETAIL_LINK = "relative z-[1] inline-flex min-h-6 items-center gap-1 text-primary hover:underline";

/** Phone: number | title over details | mark | arrow. From `@2xl`: number |
 *  mark | title over one sentence | details at the right | arrow. */
const ROW = "relative grid w-full grid-cols-[2.375rem_minmax(0,1fr)_auto_1rem] content-center gap-x-2.5 px-3 py-2.5 min-h-12 text-left "
  + "@2xl:grid-cols-[3rem_1.75rem_minmax(0,1fr)_auto_1rem] @2xl:gap-x-3 @2xl:px-4";
const ROW_LINK = "group/zeile transition-colors maus:hover:bg-accent/60 active:bg-accent";
const CELL = {
  number: "col-start-1 row-start-1 whitespace-nowrap font-mono text-[13px] font-medium leading-[1.375rem] tabular-nums text-muted-foreground",
  title: "col-start-2 row-start-1 min-w-0 self-center text-[15px] leading-[1.375rem] text-foreground [hyphens:auto] [hyphenate-limit-chars:14_5_5] @2xl:col-start-3",
  details: "col-start-2 col-end-4 row-start-2 min-w-0 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[13px] leading-5 text-muted-foreground empty:hidden "
    + "@2xl:col-start-4 @2xl:col-end-5 @2xl:row-start-1 @2xl:row-span-3 @2xl:max-w-[16.5rem] @2xl:flex-col @2xl:items-end @2xl:justify-center @2xl:self-center @2xl:text-right",
  mark: "col-start-3 row-start-1 -my-[3px] self-start empty:hidden @2xl:col-start-2 @2xl:row-span-3 @2xl:my-0 @2xl:flex @2xl:h-[1.375rem] @2xl:items-center @2xl:self-start @2xl:justify-self-center",
  arrow: "col-start-4 row-start-1 row-span-3 h-4 w-4 self-center text-muted-foreground @2xl:col-start-5",
};

function ItemNumber({ nr }: { nr: string }) {
  const { prefix, rest } = splitNumber(nr);
  return <span className={CELL.number}>{prefix && <span className="sr-only">{prefix} </span>}{rest}</span>;
}

function ItemRow({ ctx, nr, query, hit, onVorschau, gewaehlt, counted = true }: {
  ctx: Ctx; nr: string; query: string; hit?: AgendaHit; onVorschau?: (id: number) => void; gewaehlt: boolean;
  /** Does an opened row count for the list on the session page (`kern/wirkung.py`)? */
  counted?: boolean;
}) {
  const item = ctx.course.items[nr];
  const agenda = ctx.itemsByNr.get(nr);
  const domId = topDomId(ctx.ksinr, nr);
  const flash = ctx.flashTop === domId;
  const [offen, setOffen] = useState(false);
  if (!item || !agenda) return null;
  const key = topKey(nr);
  const outcome = ctx.outcomeByItem[key] ?? null;
  const decisionId = ctx.decisionByItem[key];
  const ziel = zielVon(ctx, nr);
  const { text, report, frame } = itemText(ctx, nr);
  const anlagen = agenda.anlagen ?? [];
  const vorlageUrl = !ziel && item.type === "motion" && agenda.kvonr ? risVorlage(agenda.kvonr) : null;
  const danach = danachText(ctx, nr);
  // Without a page of its own the row opens in place — if there is anything to see.
  const expandable = !ziel && !!(text || anlagen.length || vorlageUrl || danach);
  const Icon = courseIcon(item.icon);
  const title = listTitle(item.short_title, !!item.applicant);
  // „Der Bericht über … wurde zur Kenntnis genommen“ repeats title and result;
  // what a noted report says stands in the summary of its template.
  const line = outcome === "noted" ? kurzfassung(agenda) ?? text : text;
  const sentence = line && line !== item.short_title ? firstSentence(line) : null;

  const name = <Highlight text={title} query={query} />;

  return (
    <li id={domId} className={cn(SPRUNGZIEL, (flash || gewaehlt) && "bg-primary/[0.08] shadow-[inset_3px_0_0_hsl(var(--primary))]")}>
      <div className={cn(ROW, (ziel || expandable) && ROW_LINK)}>
        <ItemNumber nr={nr} />
        <h4 className={cn(CELL.title, !query && "line-clamp-4 @2xl:line-clamp-2", item.important ? "font-semibold" : ziel ? "font-medium" : "font-normal")} lang="de">
          {ziel ? (
            <a href={ziel} className={STRETCHED} onClick={(e) => {
              if (counted) reportUiEvent("agenda_list_opened");
              if (decisionId != null && onVorschau && !e.metaKey && !e.ctrlKey) { e.preventDefault(); onVorschau(decisionId); }
            }}>{name}</a>
          ) : expandable ? (
            <button type="button" aria-expanded={offen} onClick={() => setOffen((o) => !o)} className={cn(STRETCHED, "text-left")}>{name}</button>
          ) : name}
        </h4>
        <Details ctx={ctx} nr={nr} />
        {hit?.passage || hit?.document ? (
          <p className="col-start-2 row-start-3 min-w-0 text-[13px] leading-5 text-muted-foreground @2xl:col-start-3 @2xl:row-start-2">
            {hit.document && <FileText className="mr-1 inline h-3.5 w-3.5 align-[-0.15em]" aria-hidden />}
            <Highlight text={hit.document ?? hit.passage ?? ""} query={query} />
            {/* From tablet width on the star stands at the heading, for all rows. */}
            {hit.generated && <span className="ab-tablet:hidden"><KiStern text={report ? TEXT.kiBericht : ctx.phase === "protocol" ? TEXT.kiNachher : TEXT.kiVorher} /></span>}
          </p>
        ) : sentence && (
          <p className="col-start-3 row-start-2 hidden min-w-0 truncate text-[13px] leading-5 text-muted-foreground @2xl:block">{sentence}</p>
        )}
        <span className={CELL.mark}>
          {item.important ? (
            <span className={cn("flex h-7 w-7 items-center justify-center rounded-full", outcome ? OUTCOME_FILL_CLS[outcome] : "bg-primary text-primary-foreground")}>
              <Icon className="h-4 w-4" aria-hidden /><span className="sr-only">Wichtiger Punkt</span>
            </span>
          ) : <Icon className="hidden h-4 w-4 text-muted-foreground @2xl:block" aria-hidden />}
        </span>
        {ziel ? <ChevronRight className={cn(CELL.arrow, "transition-transform duration-fluss motion-safe:maus:group-hover/zeile:translate-x-0.5")} aria-hidden />
          : expandable && <ChevronDown className={cn(CELL.arrow, "transition-transform duration-fluss", offen && "rotate-180")} aria-hidden />}
      </div>
      {expandable && (
        <Aufklapp offen={offen}>
          <div className="space-y-1 px-3 pb-3 pl-[3.75rem] text-sm @2xl:pl-[7.25rem]">
            {text && (
              <p className="max-w-[46rem] text-foreground">
                {text}{(report || !frame) && <KiStern className="ml-1" text={report ? TEXT.kiBericht : ctx.phase === "protocol" ? TEXT.kiNachher : TEXT.kiVorher} />}
              </p>
            )}
            {danach && <p className="text-muted-foreground">{satzanfang(danach)}</p>}
            {(anlagen.length > 0 || vorlageUrl) && (
              <ul className="flex flex-col @2xl:flex-row @2xl:flex-wrap @2xl:gap-x-5">
                {anlagen.map((a, i) => <DocumentLink key={i} href={a.url}>{a.label}</DocumentLink>)}
                {vorlageUrl && <DocumentLink href={vorlageUrl}>Antrag im Ratsinfo</DocumentLink>}
              </ul>
            )}
          </div>
        </Aufklapp>
      )}
    </li>
  );
}

function DocumentLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <li>
      <a href={href} target="_blank" rel="noreferrer"
        className="inline-flex min-h-11 items-center gap-1.5 text-primary hover:underline maus:min-h-9">
        {children} <ExternalLink className="h-3.5 w-3.5 flex-none" aria-hidden />
      </a>
    </li>
  );
}

/** What sets an item apart: result, who asked for it, cost, amendments. */
function Details({ ctx, nr }: { ctx: Ctx; nr: string }) {
  const item = ctx.course.items[nr];
  const agenda = ctx.itemsByNr.get(nr);
  const key = topKey(nr);
  const outcome = ctx.outcomeByItem[key] ?? null;
  const video = outcome ? undefined : ctx.videoByItem[videoKey(nr)];
  const vote = ctx.voteByItem[key];
  const brand = item.applicant ? partyBrand(normalizeParty(item.applicant)) : null;
  // After the minutes the row leads to the decision; motions and the own note
  // stay on the page of the item.
  const page = ctx.punktSeite && item.own_page ? punktHref(ctx.ksinr, nr) : null;
  return (
    <div className={CELL.details}>
      {outcome && (
        <span className="inline-flex flex-wrap items-center gap-x-1 @2xl:justify-end">
          <OutcomeDot outcome={outcome} />{vote && <span>· {voteLabel(vote)}</span>}
        </span>
      )}
      {/* The chip links into the recording — above the link of the row. */}
      {video && <span className="relative z-[1] inline-flex"><VideoResultChip r={video} layout="inline" /></span>}
      {agenda?.dringlich && <span className="font-medium text-signal-ink">Dringlichkeitsantrag</span>}
      {item.applicant && (
        <span className="inline-flex min-w-0 items-center gap-1.5 text-foreground">
          {brand && <span className="h-2 w-2 flex-none rounded-full" style={{ backgroundColor: brand.bg }} aria-hidden />}
          <span className="min-w-0">{item.applicant}</span>
        </span>
      )}
      {ctx.ausDenUnterlagen && item.cost_label && !listTitle(item.short_title, false).includes(item.cost_label) && <span className="text-foreground">{item.cost_label}</span>}
      {ctx.antraege && item.amendments_label && (page
        ? <a href={`${page}#antraege`} className={cn(DETAIL_LINK, "@2xl:text-right")}>{item.amendments_label}</a>
        : <span className="text-foreground">{item.amendments_label}</span>)}
      {item.postponed > 0 && <span>{item.postponed === 1 ? "hier schon einmal vertagt" : `hier ${item.postponed}-mal vertagt`}</span>}
      {item.next_on_agenda && <span>wieder am {shortDay(item.next_on_agenda.session_date, ctx.data.session_date)}</span>}
      {page && ctx.notizen.has(nr) && (
        <a href={`${page}#notiz`} className={DETAIL_LINK}><NotebookPen className="h-3.5 w-3.5" aria-hidden /> Deine Notiz</a>
      )}
    </div>
  );
}

function FormalitiesRow({ ctx, label, nrs }: { ctx: Ctx; label: string; nrs: string[] }) {
  const linked = nrs.some((nr) => ctx.tops.includes(nr));
  const [offen, setOffen] = useState(linked);
  useEffect(() => { if (linked) setOffen(true); }, [linked]);
  return (
    <li id={topDomId(ctx.ksinr, nrs[0])} className={SPRUNGZIEL}>
      <button type="button" aria-expanded={offen} onClick={() => setOffen((o) => !o)} className={cn(ROW, ROW_LINK, FOCUS)}>
        <ItemNumber nr={label} />
        <span className={CELL.title}>Formalien</span>
        <span className="col-start-2 row-start-2 min-w-0 truncate text-[13px] leading-5 text-muted-foreground @2xl:col-start-3">
          {formalitiesLabel(nrs.map((nr) => ctx.itemsByNr.get(nr)?.title ?? ""))}
        </span>
        <ChevronDown className={cn(CELL.arrow, "transition-transform duration-fluss", offen && "rotate-180")} aria-hidden />
      </button>
      <Aufklapp offen={offen}>
        <ul className="border-t border-border/60 bg-muted/20">
          {nrs.map((nr, i) => (
            <li key={nr} id={i > 0 ? topDomId(ctx.ksinr, nr) : undefined}
              className={cn(SPRUNGZIEL, "flex gap-2.5 px-3 py-2 text-sm @2xl:gap-3 @2xl:px-4", ctx.flashTop === topDomId(ctx.ksinr, nr) && "bg-primary/[0.08]")}>
              <span className="w-[2.375rem] flex-none font-mono text-[13px] leading-5 text-muted-foreground @2xl:w-12">{splitNumber(nr).rest}</span>
              <span className="text-foreground">{ctx.itemsByNr.get(nr)?.title}</span>
            </li>
          ))}
        </ul>
      </Aufklapp>
    </li>
  );
}

/** The closed part: how many items, and on a tap why they are closed. */
function ClosedRow({ stage }: { stage: CourseStage }) {
  const [offen, setOffen] = useState(false);
  return (
    <li>
      <button type="button" aria-expanded={offen} onClick={() => setOffen((o) => !o)} className={cn(ROW, ROW_LINK, FOCUS)}>
        <span className="col-start-1 row-start-1 self-center text-muted-foreground"><COURSE_LOCK_ICON className="h-4 w-4" aria-hidden /></span>
        <span className={cn(CELL.title, "@2xl:col-start-2 @2xl:col-span-3")}>
          {stage.count === 1 ? "Ein Punkt" : `${stage.count} Punkte`} ohne öffentliche Überschrift
        </span>
        <ChevronDown className={cn(CELL.arrow, "transition-transform duration-fluss", offen && "rotate-180")} aria-hidden />
      </button>
      <Aufklapp offen={offen}>
        <div className="px-3 pb-3 @2xl:px-4">
          <p className="text-hinweis text-foreground">{TEXT.gesperrt}</p>
          <LottiErklaert className="mt-3" title="Lotti erklärt's einfach" text={TEXT.nichtoeffentlich} />
        </div>
      </Aufklapp>
    </li>
  );
}
