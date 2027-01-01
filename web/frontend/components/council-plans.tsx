"use client";

// <PlansView> — „Pläne der Stadt“ in der Analyse (Schalter `plaene`,
// docs/plan-ziele-plaene.md § 3.1). Ersetzt hinter dem Schalter die Ziel-Seite.
//
// DIE ERZÄHLUNG: Ein Plan ist eine Strecke in der Zeit. Jede Zeile trägt
// deshalb ihr Zeitband auf EINER gemeinsamen Achse — vom Beginn des Bestands
// (2006) bis zehn Jahre nach vorn, der Strich für heute läuft quer durch alle.
// Über 30 Jahre sind zu breit für einen Blick: Die Achse zoomt stufenlos (zwei
// Finger, am Schreibtisch Plus und Minus), alle Zeilen scrollen gemeinsam
// seitwärts (components/plans/plan-zoom.tsx).
//
// Since 27.12.2026: the head shows the same idea once in large — what was
// reported last on the left of today, what the plans name next on the right.
// A row says the state of its reports in two short lines, always two; why a
// report is not due yet and what the city counts stands in the opened row. A
// sign on a band says under the mouse what it was, a click opens it
// (components/plans/plan-lane.tsx).
//
// Gebaut wird alles im Backend (council/plan_pages.py): Gruppen, Sortierung,
// Zeitraum, Lagen auf der Achse, die beiden Zeilen zum Bericht. Hier wird nur
// gezeichnet.
//
// Was die Seite NICHT zeigt, steht in § 3.4: keine Note, keine Quote über
// Pläne, kein Fortschrittsbalken, kein Rot.
//
// ZWEI WEGE DURCH DIE LISTE. Nach Status gegliedert (die Vorgabe) — oder als
// eine Liste in einer von drei Reihenfolgen: zuletzt berichtet, endet bald,
// lange kein Bericht. Welche Pläne in welcher Folge, rechnet das Backend
// (`views`); beim Wechsel gleiten die Zeilen an ihren neuen Platz (lib/flip.ts).
// Ein Tipp auf eine Zeile klappt auf, worum es im Plan geht — Zweck, zwei
// Kernpunkte, der letzte Bericht —, der Titel führt zum Plan.

import { PLANS_URL } from "@/lib/analysis-urls";
import { PlanZoomProvider, ZoomButtons, ZoomLane, useZoomTicks } from "@/components/plans/plan-zoom";
import { useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { ArrowRight, ChevronDown, ChevronRight, Info, MessageCircleQuestion } from "lucide-react";
import { Aufklapp } from "@/components/aufklapp";
import { AbrufFehler } from "@/components/abruf-fehler";
import { alsFilterwechsel } from "@/components/scroll-memory";
import { EmptyState, ScrollZeile } from "@/components/ui";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import {
  AROUND, AROUND_ITEM, AroundItem, AroundSide, AroundToday, CHIPS, COLUMNS, COUNT, COUNT_LABEL, COUNTER_LABELS, COUNTERS, FIELD, GROUP, LANE_CELL,
  Legend, PAGE, REPORT_CELL, STAGE, StageHead, TIMING, TITLE_CELL,
} from "@/components/plans/frame";
import { LaneCell } from "@/components/plans/plan-lane";
import { PlansSkeleton } from "@/components/plans/skeleton";
import { AxisGrid, TimeAxis } from "@/components/plans/time-band";
import { FieldIcon } from "@/components/trends/field-icon";
import { STAFFEL, staffelStil } from "@/components/staffel";
import { useFetch } from "@/lib/use-fetch";
import { bandTransition } from "@/components/plans/band-transition";
import { useFlip } from "@/lib/flip";
import { decisionHref, fragenHref, planHref } from "@/lib/routes";
import { reportUiEvent } from "@/lib/ui-events";
import { cn } from "@/lib/utils";
import { byField, formatDate, type PlanAxis, type PlanCard, type PlanGroup, type PlanOverview, type PlanView, statusSummary } from "@/lib/plans";

/** Der Weg von der Zeile zur Planseite: Das Band der Zeile wird zum Band im Kopf des Plans
 *  (components/plans/band-transition.ts). Wo der Browser das nicht kann, ist es ein gewöhnlicher Link. */
function openPlan(e: React.MouseEvent, band: HTMLElement | null) {
  bandTransition(e, band);
}

function HowCounted() {
  return (
    <Popover>
      <PopoverTrigger asChild>
        <button type="button" className="inline-flex items-center gap-1 whitespace-nowrap align-baseline font-medium text-primary hover:underline">
          <Info className="h-3.5 w-3.5" aria-hidden /> Wie wird gezählt?
        </button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-80 max-w-[calc(100vw-2rem)] p-3 text-xs leading-relaxed text-muted-foreground">
        Welche Pläne hier stehen, legt ein von Hand gepflegtes Register fest: Pläne mit Maßnahmen und
        Ratsbeschluss, Rahmenpläne und Strategien, Pflicht- und Fachpläne. Die Berichte findet Ratslotse
        über die Titel der Tagesordnungspunkte im Ratsinformationssystem. Nichtöffentliche Sitzungen,
        Mitteilungen ohne Vorlage und Berichte außerhalb des Ratsinformationssystems sieht Ratslotse nicht —
        „kein Bericht“ heißt deshalb „keinen gefunden“.
      </PopoverContent>
    </Popover>
  );
}

type AroundRow = { key: string; planKey: string; when: string; plan: string; what: string };

function AroundRows({ rows, next }: { rows: AroundRow[]; next?: boolean }) {
  return rows.map((row) => (
    <li key={row.key} className="min-w-0">
      <Link href={planHref(row.planKey)} prefetch={false}
        className={cn(AROUND_ITEM, "group/a rounded-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring")}>
        <AroundItem next={next} when={row.when} plan={row.plan} what={row.what} />
      </Link>
    </li>
  ));
}

/** So many on each side of today. */
const SIDE = 2;

function Stage({ data, onCounter }: { data: PlanOverview; onCounter: () => void }) {
  // Towards today: the oldest first, the latest right beside the line.
  const past = data.recent.slice(0, SIDE).reverse().map((r): AroundRow => ({
    key: `${r.plan_key}-${r.date}-${r.template_number ?? r.title}`, planKey: r.plan_key,
    when: formatDate(r.date), plan: r.plan_title, what: r.oral ? `${r.title} · mündlich, ohne Text` : r.title,
  }));
  const next = data.upcoming.slice(0, SIDE).map((u): AroundRow => ({
    key: `${u.plan_key}-${u.kind}`, planKey: u.plan_key, when: u.date_label, plan: u.plan_title, what: u.text,
  }));
  return (
    <section aria-labelledby="plans-title" className={STAGE}>
      <StageHead howCounted={<HowCounted />}>
        <ul className={COUNTERS}>
          {data.groups.filter((g) => g.plans.length > 0).map((g) => (
            <li key={g.key}>
              <a href={`#plans-${g.key}`} onClick={onCounter} className="group block rounded-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
                <span className={COUNT}>{g.plans.length}</span>
                <span className={cn(COUNT_LABEL, "group-hover:text-primary")}>{COUNTER_LABELS[g.key]}</span>
              </a>
            </li>
          ))}
        </ul>
      </StageHead>
      {(past.length > 0 || next.length > 0) && (
        <div className={AROUND}>
          {past.length > 0 ? <AroundSide title="Zuletzt im Rat berichtet"><AroundRows rows={past} /></AroundSide> : <div />}
          <AroundToday />
          {next.length > 0 && <AroundSide next title="Als Nächstes laut Plan"><AroundRows next rows={next} /></AroundSide>}
        </div>
      )}
    </section>
  );
}

function FieldChips({ data, field, setField }: {
  data: PlanOverview; field: string | null; setField: (f: string | null) => void;
}) {
  const chip = "inline-flex h-8 shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full px-3 text-xs font-medium transition-[color,background-color,transform] duration-tipp ease-out-strong active:scale-[0.96]";
  const on = "bg-primary text-primary-foreground";
  const off = "border border-input bg-card text-foreground hover:bg-accent";
  return (
    <ScrollZeile role="group" aria-label="Nach Themenfeld filtern" className={CHIPS}>
      <button type="button" aria-pressed={field === null} onClick={() => setField(null)} className={cn(chip, field === null ? on : off)}>
        Alle <span className={cn("tabular-nums", field !== null && "opacity-70")}>{data.count}</span>
      </button>
      {data.fields.map((f) => (
        <button key={f.key} type="button" aria-pressed={field === f.key}
          onClick={() => setField(field === f.key ? null : f.key)} className={cn(chip, field === f.key ? on : off)}>
          {f.label} <span className={cn("tabular-nums", field !== f.key && "opacity-70")}>{f.count}</span>
        </button>
      ))}
    </ScrollZeile>
  );
}

type ViewKey = "status" | PlanView["key"];

/** Gliederung oder Reihenfolge: „Nach Status“ ist die Vorgabe, die anderen drei legen alle Pläne
 *  in EINE Liste. Leere Ansichten (unter dem gewählten Themenfeld) bleiben wählbar und sagen es dann. */
function ViewChips({ views, view, setView }: {
  views: readonly PlanView[]; view: ViewKey; setView: (v: ViewKey) => void;
}) {
  const chip = "inline-flex h-8 shrink-0 items-center whitespace-nowrap rounded-full px-3 text-xs font-medium transition-[color,background-color,transform] duration-tipp ease-out-strong active:scale-[0.96]";
  const on = "bg-foreground text-background";
  const off = "border border-input bg-card text-foreground hover:bg-accent";
  const options: { key: ViewKey; label: string }[] = [{ key: "status", label: "Nach Status" }, ...views.map((v) => ({ key: v.key, label: v.label }))];
  return (
    <ScrollZeile role="group" aria-label="Reihenfolge der Pläne" className={cn(CHIPS, "items-center")}>
      {options.map((o) => (
        <button key={o.key} type="button" aria-pressed={view === o.key} onClick={() => setView(o.key)}
          className={cn(chip, view === o.key ? on : off)}>
          {o.label}
        </button>
      ))}
    </ScrollZeile>
  );
}

/** The state of the reports, two lines in every row (`report_brief`). */
function ReportState({ plan }: { plan: PlanCard }) {
  const { head, detail } = plan.report_brief;
  const none = plan.report_count === 0;
  return (
    <p className="flex min-w-0 flex-wrap items-baseline gap-x-1.5 text-meta @5xl:block">
      <span className={cn("@5xl:block", none ? "text-muted-foreground" : "font-semibold text-foreground")}>{head}</span>
      {detail && <span className="text-muted-foreground @5xl:block"><span aria-hidden className="@5xl:hidden">· </span>{detail}</span>}
    </p>
  );
}

/** Was eine aufgeklappte Zeile zeigt: worum es im Plan geht, daneben was zuletzt berichtet wurde
 *  und was die Stadt zählt. Ohne Zitat — die Belege stehen auf der Planseite, einen Tipp weiter. */
function RowBrief({ plan, onOpen }: { plan: PlanCard; onOpen: (e: React.MouseEvent) => void }) {
  const { brief, latest_report: latest, status_brief: status, report_state: state } = plan;
  const label = "text-meta font-semibold text-foreground";
  // Why nothing is due yet; a gap in the reports as a full sentence.
  const quiet = state.state === "not_yet_due" ? [state.label, state.hint].filter(Boolean).join(": ") : plan.report_note;
  const beside = latest || status || quiet;
  return (
    <div className="relative z-[1] px-4 pb-5 pt-1">
      <div className={cn("grid gap-x-10 gap-y-4 rounded-xl bg-primary/[0.05] p-4", brief && beside && "@3xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]")}>
        {brief && (
          <div className="min-w-0 max-w-[72ch]">
            <p className="break-words text-[15px] font-medium leading-snug text-foreground">{brief.purpose}</p>
            <ul className="mt-2.5 space-y-1.5">
              {brief.points.map((point) => (
                <li key={point} className="flex gap-2 text-[14px] leading-snug text-foreground">
                  <span aria-hidden className="mt-[7px] h-1.5 w-1.5 shrink-0 rounded-full bg-primary/60" />
                  <span className="min-w-0 break-words">{point}</span>
                </li>
              ))}
            </ul>
          </div>
        )}
        {beside && (
          <div className="min-w-0 max-w-[72ch] space-y-3 text-[14px] leading-snug">
            {latest && (
              <div>
                <p className={label}>Letzter Bericht</p>
                <p className="mt-0.5 break-words text-foreground">
                  {latest.decision_id != null ? (
                    <Link href={decisionHref(latest.decision_id)} prefetch={false} className="textlink">{latest.title}</Link>
                  ) : latest.title}
                </p>
                <p className="mt-0.5 text-meta text-muted-foreground">
                  {[formatDate(latest.date), latest.committee, latest.oral && "mündlich, ohne Text"].filter(Boolean).join(" · ")}
                </p>
              </div>
            )}
            {quiet && <p className="text-meta text-muted-foreground">{quiet}</p>}
            {status && (
              // In den Worten der Stadt, mit Herkunft und Stichtag — keine Quote, kein Balken (§ 3.1).
              <div>
                <p className={label}>Stand der Maßnahmen</p>
                <p className="mt-0.5 text-foreground">{statusSummary(status)}</p>
                <p className="mt-0.5 text-meta text-muted-foreground">{status.origin_label}, Stand {status.as_of_label}</p>
              </div>
            )}
          </div>
        )}
        <Link href={planHref(plan.key)} prefetch={false} onClick={onOpen}
          className="inline-flex min-h-11 items-center gap-1.5 self-start text-[14px] font-medium text-primary hover:underline @3xl:col-span-full @3xl:min-h-6">
          {brief && brief.count > brief.points.length ? `Zum Plan mit allen ${brief.count} Kernpunkten` : "Zum Plan"}
          <ArrowRight className="h-4 w-4 shrink-0" aria-hidden />
        </Link>
      </div>
    </div>
  );
}

function PlanRow({ plan, axis, showField, index, stagger, extra }: {
  plan: PlanCard; axis: PlanAxis; showField: boolean; index: number;
  /** Ein Zusatz unter dem Titel, den nur diese Ansicht braucht („noch 4 Jahre, 1 Monat“). */
  extra?: string | null;
  /** Nur beim ersten Auftritt der Liste läuft die Zeile gestaffelt ein — danach gleitet sie (FLIP). */
  stagger: boolean;
}) {
  const [open, setOpen] = useState(false);
  // Jahreslinien nur, wo beim aktuellen Zoom auch eine Zahl steht — sonst ein Gitter alle paar Pixel.
  const ticks = useZoomTicks(axis.ticks);
  // Aufklappen lohnt, wo es etwas zu zeigen gibt; sonst führt die ganze Zeile zum Plan, wie bisher.
  const expandable = !!plan.brief || !!plan.latest_report;
  const goto = (e: React.MouseEvent) => openPlan(e, e.currentTarget.closest("li")?.querySelector<HTMLElement>("[data-band-shape]") ?? null);
  // Das Band liegt über der Tippfläche der Zeile — sonst erreichen Wischen und Zoomen den
  // Ausschnitt nie. Ein Tipp aufs Band tut dasselbe wie einer auf die Zeile.
  const tapRow = (e: React.MouseEvent<HTMLElement>) => {
    const li = e.currentTarget.closest("li");
    (li?.querySelector<HTMLElement>(":scope > button") ?? li?.querySelector<HTMLElement>("h4 a"))?.click();
  };
  const Chevron = expandable ? ChevronDown : ChevronRight;
  const chevron = cn("mt-0.5 h-4 w-4 shrink-0 text-muted-foreground transition-transform ease-out-strong",
    expandable ? cn("duration-weg", open && "rotate-180") : "duration-fluss group-hover:translate-x-0.5");
  return (
    <li data-flip={plan.key} className={cn(stagger && STAFFEL, "group relative border-t border-border/70", open ? "bg-primary/[0.02]" : "hover:bg-primary/[0.04]")}
      style={stagger ? staffelStil(index) : undefined}>
      <div className={COLUMNS}>
        <div className={TITLE_CELL}>
          <h4 className="flex items-start gap-2">
            <Link href={planHref(plan.key)} prefetch={false} onClick={goto}
              className={cn("min-w-0 flex-1 break-words py-px text-quelle font-semibold leading-snug text-foreground hover:text-primary focus-visible:outline-none",
                expandable ? "relative z-[1] rounded-sm hover:underline focus-visible:ring-2 focus-visible:ring-ring"
                  : "after:absolute after:inset-0 after:content-[''] group-hover:text-primary focus-visible:after:ring-2 focus-visible:after:ring-inset focus-visible:after:ring-ring")}>
              {plan.title}
            </Link>
            <Chevron className={cn(chevron, "@5xl:hidden")} aria-hidden />
          </h4>
          <p className={TIMING}>
            {[showField ? plan.kicker : plan.timing, extra, plan.status === "expired" || plan.status === "concluded" ? plan.status_label : null,
              plan.measure_count ? `${plan.measure_count} Maßnahmen` : null].filter(Boolean).join(" · ")}
          </p>
          {plan.status === "superseded" && plan.successor && <p className={TIMING}>abgelöst durch {plan.successor.title}</p>}
        </div>
        <LaneCell plan={plan} axis={axis} ticks={ticks} onRow={tapRow} />
        <div className={REPORT_CELL}>
          <div className="min-w-0 flex-1"><ReportState plan={plan} /></div>
          <Chevron className={cn(chevron, "hidden @5xl:block")} aria-hidden />
        </div>
      </div>
      {expandable && (
        <>
          {/* Die Tippfläche der Zeile: liegt über dem Kopf der Zeile, unter Titel-Link und Aufklapp-Inhalt. */}
          <button type="button" aria-expanded={open} onClick={() => { if (!open) reportUiEvent("plan_row_opened"); setOpen(!open); }}
            aria-label={`${plan.title}: ${open ? "Kurzfassung schließen" : "Kurzfassung zeigen"}`}
            className="absolute inset-0 h-full w-full cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring" />
          <Aufklapp offen={open}><RowBrief plan={plan} onOpen={goto} /></Aufklapp>
        </>
      )}
    </li>
  );
}

function ZoomedGrid({ axis }: { axis: PlanAxis }) {
  return <AxisGrid ticks={useZoomTicks(axis.ticks)} today={axis.today} />;
}

/** Die Jahreszahlen der Kopfzeile — wie viele eine Zahl tragen, hängt am Zoom. */
function ZoomedAxis({ axis }: { axis: PlanAxis }) {
  return <TimeAxis ticks={useZoomTicks(axis.ticks)} today={axis.today} every />;
}

/** Rows of the plans that are over, before "Alle anzeigen". */
const SHOWN = 4;

function GroupCard({ group, axis, splitByField, showField, stagger, hint, remaining = false }: {
  group: { key: string; label: string; plans: PlanCard[] }; axis: PlanAxis;
  /** Die lange Gruppe bekommt Zwischenzeilen je Themenfeld. */
  splitByField: boolean;
  /** Steht das Themenfeld im Kicker jeder Zeile? Nicht, wenn es schon darüber steht oder gefiltert ist. */
  showField: boolean;
  stagger: boolean;
  /** Ein Satz unter dem Kopf: was diese Ansicht zeigt. */
  hint?: string;
  /** „Endet bald“: Jede Zeile sagt, wie lange der Plan noch läuft. */
  remaining?: boolean;
}) {
  const fields = splitByField ? byField(group.plans) : [{ key: "all", label: "", plans: group.plans }];
  // What is over takes a third of the page: the first few stand there, the rest is a tap away.
  const [all, setAll] = useState(false);
  const short = group.key === "ended" && !all && group.plans.length > SHOWN + 1;
  let index = 0;
  return (
    <section id={`plans-${group.key}`} aria-labelledby={`plans-${group.key}-title`}
      className={GROUP}>
      {/* Die Achse bleibt beim Scrollen stehen: 31 Zeilen ohne Jahreszahlen wären nur noch Striche. */}
      <div className={cn(COLUMNS, "sticky top-[calc(env(safe-area-inset-top)+3.8125rem)] z-10 bg-card/95 backdrop-blur desk:top-0")}>
        <div className="flex items-baseline gap-2 px-4 pb-1 pt-3.5 @2xl:pb-3">
          <h3 id={`plans-${group.key}-title`} className="font-display text-lg font-bold leading-tight text-foreground">{group.label}</h3>
          <span className="text-sm tabular-nums text-muted-foreground">{group.plans.length}</span>
        </div>
        <div className={cn(LANE_CELL, "@container/axis relative")}>
          <ZoomLane label="Zeitachse, mit den Pfeiltasten verschieben"><ZoomedAxis axis={axis} /></ZoomLane>
          {/* Am Schreibtisch die Lupen auf der Achse; auf dem Telefon zoomen zwei Finger. */}
          <ZoomButtons className="absolute inset-y-0 right-0 hidden desk:flex" />
        </div>
      </div>
      {hint && (
        <div className="border-t border-border/70 px-4 py-2.5">
          <p className="max-w-[76ch] text-hinweis text-muted-foreground">{hint}</p>
        </div>
      )}
      {group.plans.length === 0 && (
        <p className="border-t border-border/70 px-4 py-4 text-hinweis text-muted-foreground">In diesem Themenfeld steht hier kein Plan.</p>
      )}
      {fields.map((f) => (
        <div key={f.key}>
          {f.label && (
            <div className={cn(COLUMNS, "border-t border-border/70")}>
              <h4 className={FIELD}>
                <FieldIcon plain field={f.key} />{f.label}
              </h4>
              <div aria-hidden className={cn(LANE_CELL, "hidden @2xl:block")}>
                <ZoomLane><ZoomedGrid axis={axis} /></ZoomLane>
              </div>
            </div>
          )}
          <ul>
            {f.plans.slice(0, short ? SHOWN : undefined).map((plan) => <PlanRow key={plan.key} plan={plan} axis={axis} showField={showField && !f.label} index={index++} stagger={stagger}
              extra={remaining && plan.ends_in ? `noch ${plan.ends_in}` : null} />)}
          </ul>
        </div>
      ))}
      {short && (
        <button type="button" onClick={() => setAll(true)}
          className="flex min-h-11 w-full items-center justify-center gap-1.5 border-t border-border/70 px-4 text-sm font-medium text-primary hover:bg-primary/[0.04] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring">
          Alle {group.plans.length} anzeigen <ChevronDown className="h-4 w-4" aria-hidden />
        </button>
      )}
    </section>
  );
}

/** Wo man nachfragen kann (§ 3.5): Pläne, zu denen kein aktueller Bericht zu
 *  finden ist. Die Zeile nennt die Tatsache mit Datum, nie eine Wertung, und
 *  bietet die vorbereitete Frage an. Der feste Satz darunter sagt, was
 *  Ratslotse nicht sieht. */
function FollowUps({ items, caveat }: { items: PlanOverview["follow_ups"]; caveat: string }) {
  if (items.length === 0) return null;
  return (
    <section aria-labelledby="plans-follow-ups" className="@container rounded-2xl border border-border bg-card p-4 shadow-sm sm:p-6">
      <h3 id="plans-follow-ups" className="font-display text-lg font-bold leading-tight text-foreground">Wo man nachfragen kann</h3>
      <p className="mt-0.5 max-w-[76ch] text-sm text-muted-foreground">Zu diesen Plänen hat Ratslotse keinen aktuellen Bericht im Rat gefunden.</p>
      <ul className="mt-3 grid grid-cols-1 gap-x-10 @3xl:grid-cols-2">
        {items.map((item) => (
          <li key={item.key} className="flex items-start gap-3 border-t border-border/70 py-3">
            <FieldIcon plain field={item.policy_field} />
            <div className="min-w-0 flex-1">
              <Link href={planHref(item.key)} prefetch={false}
                className="hyphens-auto break-words text-[15px] font-semibold leading-snug text-foreground hover:text-primary hover:underline">
                {item.title}
              </Link>
              <p className="mt-0.5 text-meta text-muted-foreground">{item.fact}</p>
              <Link href={fragenHref({ q: item.question })} prefetch={false} onClick={() => reportUiEvent("plan_question_taken")}
                className="mt-1 inline-flex min-h-8 items-center gap-1.5 whitespace-nowrap text-[13px] font-medium text-primary hover:underline">
                <MessageCircleQuestion className="h-4 w-4 shrink-0" aria-hidden /> Den Rat fragen
              </Link>
            </div>
          </li>
        ))}
      </ul>
      <p className="mt-3 max-w-[76ch] text-meta text-muted-foreground">{caveat}</p>
    </section>
  );
}

export function PlansView() {
  const { data, loading, error, refetch } = useFetch<PlanOverview>(PLANS_URL, { shared: true });
  // In the address, so that coming back from a plan finds the same list.
  const address = useSearchParams();
  const [field, showField] = useState<string | null>(address.get("feld"));
  const [view, showView] = useState<ViewKey>((address.get("folge") as ViewKey | null) ?? "status");
  const show = (f: string | null, v: ViewKey) => {
    showField(f);
    showView(v);
    const here = new URL(window.location.href);
    if (f) here.searchParams.set("feld", f); else here.searchParams.delete("feld");
    if (v !== "status") here.searchParams.set("folge", v); else here.searchParams.delete("folge");
    if (here.href === window.location.href) return;
    alsFilterwechsel(here.pathname + here.search);
    window.history.replaceState(null, "", here);
  };
  const setField = (f: string | null) => show(f, view);
  const setView = (v: ViewKey) => show(field, v);
  // Sobald einmal sortiert oder gefiltert wurde, gleiten die Zeilen; gestaffelt einlaufen sie nur beim ersten Auftritt.
  const [moved, setMoved] = useState(false);
  const { root, capture } = useFlip<HTMLDivElement>(`${view}|${field ?? ""}`);
  if (loading) return <PlansSkeleton />;
  if (!data) return <AbrufFehler error={error} onRetry={refetch} was="Diese Übersicht" />;
  if (data.count === 0) {
    return <EmptyState mascot="sleep" title="Noch keine Pläne" hint="Das Register der Pläne ist leer." />;
  }
  const change = (apply: () => void) => { capture(); setMoved(true); apply(); };
  const groups = data.groups
    .map((g) => ({ ...g, plans: field ? g.plans.filter((p) => p.policy_field === field) : g.plans }))
    .filter((g) => g.plans.length > 0);
  const references = field ? data.references.filter((p) => p.policy_field === field) : data.references;
  const chosen = data.views.find((v) => v.key === view) ?? null;
  const byKey = new Map(data.groups.flatMap((g) => g.plans).map((p) => [p.key, p]));
  const ordered = chosen
    ? chosen.plans.map((key) => byKey.get(key)).filter((p): p is PlanCard => !!p && (!field || p.policy_field === field))
    : [];
  const years = Number(data.axis.end.slice(0, 4)) - Number(data.axis.start.slice(0, 4)) + 1;
  return (
    <PlanZoomProvider years={years} today={data.axis.today}>
    <div className={PAGE}>
      <Stage data={data} onCounter={() => show(null, "status")} />
      <div className="space-y-1.5">
        <FieldChips data={data} field={field} setField={(f) => change(() => setField(f))} />
        <ViewChips views={data.views} view={view} setView={(v) => change(() => setView(v))} />
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 pt-1">
          <Legend />
          <Popover>
            <PopoverTrigger asChild>
              <button type="button" className="text-meta font-medium text-primary hover:underline">Alle Zeichen</button>
            </PopoverTrigger>
            <PopoverContent className="w-auto p-3"><Legend all /></PopoverContent>
          </Popover>
        </div>
      </div>
      <div ref={root} className={PAGE}>
        {chosen ? (
          <GroupCard key={chosen.key} group={{ key: chosen.key, label: chosen.label, plans: ordered }} axis={data.axis}
            splitByField={false} showField={!field} stagger={false} hint={chosen.hint} remaining={chosen.key === "ending"} />
        ) : groups.map((g) => (
          // Nach Feldern gegliedert wird nur die lange Gruppe — und nur, solange kein Feld gewählt ist.
          <GroupCard key={g.key} group={g} axis={data.axis} splitByField={!field && g.plans.length > 12} showField={!field} stagger={!moved} />
        ))}
      </div>
      <FollowUps items={field ? data.follow_ups.filter((f) => f.policy_field === field) : data.follow_ups}
        caveat={data.follow_up_caveat} />
      {references.length > 0 && (
        <section aria-labelledby="plans-references" className="rounded-2xl border border-border bg-card p-4 shadow-sm sm:px-6">
          <h3 id="plans-references" className="font-display text-lg font-bold leading-tight text-foreground">Steuerungskonzepte und Pläne Dritter</h3>
          <ul className="-mx-2 mt-2 divide-y divide-border/70">
            {references.map((plan) => (
              <li key={plan.key}>
                <Link href={planHref(plan.key)} prefetch={false}
                  className="flex items-center gap-3 rounded-md px-2 py-3 hover:bg-muted/50">
                  <span className="min-w-0 flex-1">
                    <span className="block break-words text-[15px] font-semibold text-foreground">{plan.title}</span>
                    <span className="block text-meta text-muted-foreground">{plan.kicker}</span>
                  </span>
                  <ChevronRight className="h-4 w-4 shrink-0 text-muted-foreground" aria-hidden />
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
    </PlanZoomProvider>
  );
}
