"use client";

/**
 * The session folder (`/werkzeuge/mappe?ksinr=…`): one session as one document
 * to prepare from — an overview of the agenda, then every item with what is to
 * be decided, what it costs, what motions ask for, what is still open and
 * which page of which document says so. Read on the screen or printed, where
 * each item leaves room to write.
 *
 * All sentences come from the item page (`web/backend/app/session_folder.py`);
 * here they only stand closer together.
 */
import { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, ArrowRight, Printer, Star } from "lucide-react";
import { datumMitTag } from "@/components/archiv";
import { CommitteePicture } from "@/components/committee-picture";
import { OUTCOME_DOT_CLS, OUTCOME_WORD, normalizeParty, partyBrand, voteLabel } from "@/components/decision-ui";
import { KiStern } from "@/components/ki-stern";
import { Button, DetailSkeleton, ErrorState, formatDate } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { shortCommittee } from "@/lib/committees";
import { mappeHref, punktHref, sitzungHref } from "@/lib/routes";
import { sessionKicker } from "@/lib/session-page";
import type { DecisionOutcome } from "@/lib/types";
import { aussagenGruppen, ohneDatum } from "@/lib/unterlagen";
import type { ApiAntwort } from "@/lib/vertrag";
import { cn } from "@/lib/utils";

type Folder = ApiAntwort<"/tools/session-folders/{ksinr}">;
type Item = Folder["items"][number];
type Facts = NonNullable<Item["facts"]>;
type Statement = Facts["sections"][number]["statements"][number];

const KICKER = "font-mono text-meta uppercase tracking-[0.06em] text-muted-foreground";
const TEXT = "text-[15.5px] leading-[1.55] text-foreground";
const anchor = (nr: string) => `punkt-${nr.replace(/[^\p{L}\d]+/gu, "-")}`;

/** On paper the folder leaves the app: smaller type, page numbers, and the
 *  item headings stay with what they head. Kept with the page because no other
 *  page prints like this. */
const PRINT = `
@page { size: A4; margin: 15mm 14mm 16mm; @bottom-right { content: counter(page) " / " counter(pages); font: 8pt sans-serif; color: #555; } }
@media print {
  .mappe { zoom: 0.76; max-width: none !important; }
  .mappe a { color: inherit !important; text-decoration: none !important; }
  .mappe-kopf { break-inside: avoid; break-after: avoid; }
  .mappe-blatt { border: 0 !important; box-shadow: none !important; border-radius: 0 !important; background: none !important; }
  .mappe-zeile, .mappe-uebersicht li { break-inside: avoid; }
}`;

export function SessionFolder({ ksinr }: { ksinr: number }) {
  const { data, isPending, error, refetch, isFetching } = useQuery({
    queryKey: ["session-folder", ksinr],
    queryFn: () => api.get<Folder>(`/tools/session-folders/${ksinr}`),
  });
  const [lines, setLines] = useState(true);
  if (isPending) return <DetailSkeleton />;
  if (error || !data) {
    const missing = error instanceof ApiError && error.status === 404;
    return (
      <div className="mx-auto max-w-[1120px]">
        <AllFolders />
        <h1 className="mb-4 font-display text-[28px] font-bold leading-tight tracking-tight text-foreground">Sitzungsmappe</h1>
        {missing
          ? <ErrorState title="Hier gibt es noch keine Mappe" hint="Zu dieser Sitzung steht noch keine Tagesordnung im Ratsinfo." />
          : <ErrorState onRetry={() => void refetch()} busy={isFetching} />}
      </div>
    );
  }
  const detailed = data.items.filter((i): i is Item & { facts: Facts } => i.facts != null);
  return (
    <div className="mappe mx-auto max-w-[1120px]">
      <style>{PRINT}</style>
      <AllFolders />
      <header className="print-keep mt-1 flex flex-col gap-4 breit:flex-row breit:items-start breit:justify-between">
        <div className="min-w-0 max-w-[46rem]">
          <p className={KICKER}>Sitzungsmappe · {sessionKicker(data)}</p>
          <h1 className="mt-1 font-display text-[28px] font-bold leading-tight tracking-tight text-foreground sm:text-[32px]">
            {shortCommittee(data.committee)}
          </h1>
          <p className="mt-1 text-sm text-foreground">
            {[shortCommittee(data.committee) !== data.committee && data.committee, data.location].filter(Boolean).join(" · ")}
          </p>
          {data.summary && <p className={cn(TEXT, "mt-3")}>{data.summary}</p>}
        </div>
        <div className="flex shrink-0 flex-col gap-1 print:hidden breit:items-end">
          <div className="flex flex-wrap gap-2 breit:flex-nowrap">
            <Button onClick={() => window.print()}><Printer aria-hidden /> Drucken oder als PDF</Button>
            <Button asChild variant="secondary"><Link href={sitzungHref(ksinr)}>Zur Sitzung</Link></Button>
          </div>
          <label className="inline-flex min-h-11 cursor-pointer items-center gap-2 text-sm text-foreground">
            <input type="checkbox" checked={lines} onChange={(e) => setLines(e.target.checked)} className="h-4 w-4 accent-primary" />
            Im Ausdruck Platz für Notizen lassen
          </label>
        </div>
      </header>

      <Overview data={data} />

      <div className="mt-6 grid items-start gap-6 breit:grid-cols-[minmax(0,1fr)_250px] print:mt-8 print:block">
        <div className="flex min-w-0 flex-col gap-4 print:gap-6">
          {detailed.map((item) => <ItemSheet key={item.item_number} item={item} ksinr={ksinr} lines={lines} />)}
        </div>
        <SideList items={detailed} />
      </div>

      <p className="mt-10 hidden border-t border-border pt-3 text-meta text-muted-foreground print:block">
        Automatisch aus den Unterlagen im Ratsinformationssystem zusammengestellt, gedruckt am {formatDate(new Date().toISOString())}.
        Verbindlich sind die Unterlagen. ratslotse.de{mappeHref(ksinr)}
      </p>
    </div>
  );
}

function AllFolders() {
  return (
    <Link href="/werkzeuge/mappe"
      className="inline-flex min-h-11 items-center gap-2 rounded-lg text-sm text-muted-foreground transition-colors hover:text-foreground print:hidden">
      <ArrowLeft aria-hidden className="h-4 w-4 shrink-0" /> Alle Mappen
    </Link>
  );
}

/** Every public item in one line — what carries an own sheet below leads there. */
function Overview({ data }: { data: Folder }) {
  return (
    <section aria-labelledby="mappe-uebersicht" className="mappe-uebersicht mappe-blatt mt-6 rounded-xl border border-border bg-card px-4 pb-1 pt-4 shadow-sm sm:px-6 print:p-0">
      <h2 id="mappe-uebersicht" className="font-display text-xl font-bold text-foreground">Tagesordnung</h2>
      <ol className="mt-2 border-t border-border">
        {rows(data.items).map((run, i, all) => {
          const stage = run[0].stage;
          return (
            <li key={run[0].item_number} className="border-b border-border/70 last:border-0">
              {stage && stage !== (all[i - 1]?.[0].stage ?? null) && (
                <p className={cn(KICKER, "pb-0.5 pt-3 print:pt-2")}>{stage}</p>
              )}
              {run[0].facts ? <OverviewRow item={run[0]} /> : <Formalities run={run} />}
            </li>
          );
        })}
        {data.closed_count > 0 && (
          <li className="py-2.5 text-sm text-muted-foreground">
            Dazu {data.closed_count === 1 ? "ein Punkt" : `${data.closed_count} Punkte`} in nichtöffentlicher Sitzung.
          </li>
        )}
      </ol>
    </section>
  );
}

/** Items without a sheet of their own, side by side in one line — six rows
 *  „Genehmigung der Tagesordnung …" pushed the agenda onto a second page. */
function rows(items: Item[]): Item[][] {
  const out: Item[][] = [];
  for (const item of items) {
    const last = out[out.length - 1];
    if (!item.facts && last && !last[0].facts && last[0].stage === item.stage) last.push(item);
    else out.push([item]);
  }
  return out;
}

const NUMBER = "w-14 shrink-0 whitespace-nowrap font-mono text-meta tabular-nums text-muted-foreground";

function Formalities({ run }: { run: Item[] }) {
  const last = run.length > 1 ? `–${run[run.length - 1].item_number.replace(/^\D+/, "")}` : "";
  return (
    <div className="flex items-baseline gap-2 py-2.5 print:py-1.5">
      <span className={NUMBER}>{run[0].item_number}{last}</span>
      <span className="min-w-0 flex-1 text-sm leading-snug text-muted-foreground">{run.map((i) => i.short_title).join(" · ")}</span>
    </div>
  );
}

function OverviewRow({ item }: { item: Item & { facts: Facts } | Item }) {
  const summary = item.important_reason ?? item.summary;
  return (
    <a href={`#${anchor(item.item_number)}`} className="group flex items-baseline gap-2 py-2.5 print:py-1.5">
      <span className={NUMBER}>{item.item_number}</span>
      <span className="min-w-0 flex-1">
        <span className="text-[15.5px] font-semibold leading-snug text-foreground group-hover:text-primary">
          {item.short_title}{item.important && <Important />}
        </span>
        {summary && <span className="mt-0.5 hidden max-w-[46rem] text-sm leading-snug text-muted-foreground sm:block print:block print:max-w-none">{summary}</span>}
        <span className="mt-0.5 block text-meta text-muted-foreground sm:hidden print:hidden">
          {[item.type_label, item.cost_label].filter(Boolean).join(" · ")}
        </span>
      </span>
      <span className="hidden w-32 shrink-0 text-right text-meta text-muted-foreground sm:block print:block">
        {item.type_label}
        {item.cost_label && <span className="block tabular-nums text-foreground">{item.cost_label}</span>}
      </span>
    </a>
  );
}

/** The star stays with the last word (U+2060, as in `ki-stern.tsx`). */
function Important() {
  return (
    <span className="whitespace-nowrap">{"\u2060"}<span className="ml-1.5 inline-flex translate-y-[2px] text-signal-ink">
      <Star aria-label="wichtig" className="h-3.5 w-3.5 fill-current" />
    </span></span>
  );
}

/** The agenda next to the sheets, where there is room for it. */
function SideList({ items }: { items: Item[] }) {
  return (
    <nav aria-label="Punkte der Mappe" className="sticky top-6 hidden max-h-[calc(100dvh-3rem)] overflow-y-auto breit:block print:hidden">
      <ul className="space-y-0.5">
        {items.map((i) => (
          <li key={i.item_number}>
            <a href={`#${anchor(i.item_number)}`} className="flex gap-2 rounded-lg px-2 py-1.5 text-[13.5px] leading-snug text-muted-foreground hover:bg-accent hover:text-foreground">
              <span className="w-[3.2rem] shrink-0 whitespace-nowrap font-mono text-xs leading-[1.55] tabular-nums">{i.item_number}</span>
              <span className="line-clamp-3 min-w-0 [overflow-wrap:anywhere]">{i.short_title}{i.important && <Important />}</span>
            </a>
          </li>
        ))}
      </ul>
    </nav>
  );
}

function ItemSheet({ item, ksinr, lines }: { item: Item & { facts: Facts }; ksinr: number; lines: boolean }) {
  const f = item.facts;
  const head = [item.item_number, item.type_label, f.template_number && `Vorlage\u00a0${f.template_number}`].filter(Boolean).join(" · ");
  return (
    <article id={anchor(item.item_number)} aria-labelledby={`${anchor(item.item_number)}-t`}
      className="mappe-blatt scroll-mt-24 rounded-xl border border-border bg-card px-4 py-4 shadow-sm sm:px-6 sm:py-5 breit:scroll-mt-6 print:px-0 print:py-0">
      <div className="mappe-kopf print:border-t-2 print:border-foreground/80 print:pt-3">
        <p className={KICKER}>{head}{item.stage ? ` · ${item.stage}` : ""}</p>
        <h2 id={`${anchor(item.item_number)}-t`} className="mt-1 text-pretty font-display text-xl font-bold leading-snug text-foreground [overflow-wrap:anywhere]">
          <Link href={punktHref(ksinr, item.item_number)} prefetch={false} className="hover:text-primary hover:underline">{item.short_title}</Link>
        </h2>
        {(f.applicant ?? f.office) && <p className="mt-1 text-meta text-muted-foreground">Von: {f.applicant ?? f.office}</p>}
        {item.summary && <p className={cn(TEXT, "mt-2")}>{item.summary}{f.sections.length > 0 && <span className="print:hidden"><KiStern /></span>}</p>}
      </div>
      {item.important_reason && <Row label="Warum wichtig" accent><p className={TEXT}>{item.important_reason}</p></Row>}
      {f.proposal && <Row label="Beschlussvorschlag"><p className={cn(TEXT, "whitespace-pre-line")}>{f.proposal}</p></Row>}
      {f.sections.slice(0, 1).map((s) => <Section key={s.key} s={s} />)}
      <Motions f={f} />
      {f.sections.slice(1).map((s) => <Section key={s.key} s={s} />)}
      {f.next_stops.length > 0 && (
        <Row label="Geht danach in">
          <ul>{f.next_stops.map((s) => (
            <li key={`${s.committee}${s.session_date}`} className={TEXT}>
              <span className="tabular-nums">{formatDate(s.session_date)}</span> {s.committee}
            </li>
          ))}</ul>
        </Row>
      )}
      {f.history.length > 0 && <Row label="Bisher"><History f={f} /></Row>}
      {f.documents.length > 0 && <Row label="Unterlagen"><Documents f={f} /></Row>}
      {lines && (
        <div aria-hidden className="mappe-zeile mt-3 hidden print:block">
          <p className="text-sm font-semibold text-muted-foreground">Notizen</p>
          {[0, 1, 2, 3].map((n) => <div key={n} className="h-8 border-b border-dotted border-foreground/40" />)}
        </div>
      )}
    </article>
  );
}

function Row({ label, accent, children }: { label: string; accent?: boolean; children: React.ReactNode }) {
  return (
    <div className="mappe-zeile mt-3 grid gap-x-6 gap-y-0.5 border-t border-border/70 pt-3 sm:grid-cols-[9.5rem_minmax(0,1fr)] print:mt-2 print:grid-cols-[10.5rem_minmax(0,1fr)] print:pt-2">
      <h3 className={cn("font-sans text-sm font-semibold tracking-normal [text-wrap:wrap] leading-[1.7] text-muted-foreground", accent && "text-signal-ink")}>{label}</h3>
      <div className="min-w-0 [overflow-wrap:anywhere]">{children}</div>
    </div>
  );
}

/** A section of the dossier — dates and open questions get rows of their own:
 *  they are what one looks for in the meeting. */
function Section({ s }: { s: Facts["sections"][number] }) {
  if (s.none) return <Row label={s.title}><p className={TEXT}>Laut Vorlage keine.</p></Row>;
  const groups = aussagenGruppen(s.statements);
  const own = groups.filter((g) => g.kind === "dates" || g.kind === "open");
  const plain = groups.filter((g) => g.kind !== "dates" && g.kind !== "open");
  return (
    <>
      {plain.length > 0 && (
        <Row label={s.title}>
          {plain.map((g, i) => (
            <div key={i} className={cn(i > 0 && "mt-1.5")}>
              {g.label && <p className="text-meta font-medium text-muted-foreground">{g.label}</p>}
              <Statements list={g.aussagen} />
            </div>
          ))}
        </Row>
      )}
      {own.map((g) => (
        <Row key={g.kind} label={g.kind === "dates" ? "Termine" : "Noch offen"} accent={g.kind === "open"}>
          <Statements list={g.aussagen} />
        </Row>
      ))}
    </>
  );
}

function Statements({ list }: { list: Statement[] }) {
  return (
    <ul className={cn("space-y-1", list.length > 1 && "list-disc pl-4 marker:text-muted-foreground")}>
      {list.map((a, i) => (
        <li key={i} className={TEXT}>
          {/* The sentence may say „ab diesem Datum" — the date stands before it. */}
          {a.date && <span className="font-medium tabular-nums">{formatDate(a.date)}: </span>}
          {a.text}<Source a={a} />
        </li>
      ))}
    </ul>
  );
}

/** Where the sentence stands: number in the list of documents and page. */
function Source({ a }: { a: { list_no: number | null; page?: number | null; url: string | null } }) {
  if (!a.list_no) return null;
  const label = `[${a.list_no}${a.page ? `, S.\u00a0${a.page}` : ""}]`;
  const cls = "whitespace-nowrap font-mono text-[11px] text-muted-foreground";
  // The hard space keeps the number with the last word.
  return (
    <>{"\u00a0"}{a.url
      ? <a href={a.url} target="_blank" rel="noreferrer" aria-label={`Unterlage ${a.list_no}${a.page ? `, Seite ${a.page}` : ""} öffnen`}
          className={cn(cls, "rounded px-0.5 hover:bg-primary/10 hover:text-primary")}>{label}</a>
      : <span className={cls}>{label}</span>}</>
  );
}

function Motions({ f }: { f: Facts }) {
  const kinds = [
    { list: f.amendments.filter((a) => a.doc_type !== "motion"), one: "Änderungsantrag", many: "Änderungsanträge" },
    { list: f.amendments.filter((a) => a.doc_type === "motion"), one: "Antrag dazu", many: "Anträge dazu" },
  ];
  return kinds.map(({ list, one, many }) => list.length > 0 && (
    <Row key={one} label={list.length === 1 ? one : many}>
      <ul className="space-y-2">
        {list.map((a) => {
          const brand = a.applicants[0] ? partyBrand(normalizeParty(a.applicants[0]) ?? "") : null;
          return (
            <li key={a.list_no} className={TEXT}>
              {a.applicants.length > 0 && (
                <span className="font-semibold">
                  <span aria-hidden className="mr-1.5 inline-block h-2 w-2 rounded-full" style={{ backgroundColor: brand?.bg ?? "hsl(var(--muted-foreground))" }} />
                  {a.applicants.join(", ")}:{" "}
                </span>
              )}
              {a.text ?? ohneDatum(a.label)}
              {a.reason && <span className="text-muted-foreground"> {a.reason}</span>}
              <Source a={a} />
              {a.outcome && <Outcome outcome={a.outcome} />}
            </li>
          );
        })}
      </ul>
    </Row>
  ));
}

function Outcome({ outcome, vote }: { outcome: string; vote?: string | null }) {
  const o = outcome as DecisionOutcome;
  return (
    <span className="ml-1.5 inline-flex items-baseline gap-1.5 whitespace-nowrap text-sm font-medium">
      <span aria-hidden className={cn("h-2 w-2 rounded-full", OUTCOME_DOT_CLS[o])} />
      {OUTCOME_WORD[o]}{vote ? `, ${voteLabel(vote)}` : ""}
    </span>
  );
}

function History({ f }: { f: Facts }) {
  return (
    <ul className="space-y-1.5">
      {f.history.map((h) => (
        <li key={`${h.ksinr}${h.item_number}`} className={TEXT}>
          <Link href={punktHref(h.ksinr, h.item_number)} prefetch={false} className="hover:text-primary hover:underline">
            <span className="tabular-nums">{formatDate(h.session_date)}</span> {shortCommittee(h.committee)}
          </Link>
          {h.outcome && <Outcome outcome={h.outcome} vote={h.vote} />}
          {h.text && <span className="block text-sm text-muted-foreground">{h.text}</span>}
        </li>
      ))}
    </ul>
  );
}

function Documents({ f }: { f: Facts }) {
  return (
    <ol className="space-y-0.5">
      {f.documents.map((d) => (
        <li key={d.list_no} className="flex items-baseline gap-2 text-sm leading-snug text-foreground">
          <span className="shrink-0 font-mono text-[11px] text-muted-foreground">[{d.list_no}]</span>
          <span className="min-w-0">
            <a href={d.url} target="_blank" rel="noreferrer" className="py-0.5 hover:text-primary hover:underline">{ohneDatum(d.label)}</a>
            {d.pages ? <span className="text-muted-foreground"> · {d.pages === 1 ? "1 Seite" : `${d.pages.toLocaleString("de-DE")} Seiten`}</span> : null}
          </span>
        </li>
      ))}
    </ol>
  );
}

/** `/werkzeuge/mappe` without a session: which one? */
export function FolderChoice() {
  const { data, isPending, isError, refetch, isFetching } = useQuery({
    queryKey: ["session-folders"],
    queryFn: () => api.get<ApiAntwort<"/tools/session-folders">>("/tools/session-folders"),
  });
  if (isPending) return <DetailSkeleton />;
  if (isError || !data) return <ErrorState onRetry={() => void refetch()} busy={isFetching} />;
  const list = data.upcoming.length ? data.upcoming : data.recent;
  return (
    <section aria-labelledby="mappen">
      <h2 id="mappen" className="font-display text-lg font-bold text-foreground">
        {data.upcoming.length ? "Nächste Sitzungen" : "Letzte Sitzungen"}
      </h2>
      {!data.upcoming.length && (
        <p className="mt-0.5 text-sm text-muted-foreground">Kommende Sitzungen stehen hier, sobald ihre Tagesordnung im Ratsinfo ist.</p>
      )}
      <ul className="mt-3 grid gap-2.5 breit:grid-cols-2">
        {list.map((s) => (
          <li key={s.ksinr}>
            <Link href={mappeHref(s.ksinr)} className="card-interactive group flex min-h-[4.5rem] items-center gap-3.5 rounded-xl border border-border bg-card p-3">
              <CommitteePicture committee={s.committee} active={false} className="h-12 w-12" />
              <span className="min-w-0 flex-1">
                <span className="block font-medium leading-snug text-foreground">{shortCommittee(s.committee)}</span>
                <span className="mt-0.5 block text-meta tabular-nums text-muted-foreground">
                  {datumMitTag(s.session_date)}{s.session_time ? `, ${s.session_time} Uhr` : ""}{s.own ? " · dein Gremium" : ""}
                </span>
              </span>
              <ArrowRight aria-hidden className="h-4 w-4 shrink-0 text-primary transition-transform duration-fluss group-hover:translate-x-0.5" />
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
