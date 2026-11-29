"use client";

// SPIELPLÄTZE: die Bewertungen der Stadt aus dem Anhang zur Spielleitplanung
// (council/spielplaetze.py::page_block). Die Punktzahl ist die der Stadt —
// keine Rangfolge, keine Farbe nach Güte. Zeile: Name, Größe, Typ, Punktzahl;
// die Merkmale klappen in der Zeile auf.

import { useMemo, useState } from "react";
import { ChevronDown, ExternalLink, Search, X } from "lucide-react";
import { Aufklapp } from "@/components/aufklapp";
import { ChipPopover } from "@/components/filter-chips";
import { Kicker } from "@/components/plans/parts";
import { Input } from "@/components/ui";
import type { PlanPlaygrounds, Playground } from "@/lib/plans";
import { cn } from "@/lib/utils";

/** So viele Zeilen stehen offen; der Rest hinter „Alle zeigen“. */
const VISIBLE = 20;

const nf = new Intl.NumberFormat("de-DE");

function Detail({ label, value, points }: { label: string; value: string | null; points?: number | null }) {
  return (
    <div className="min-w-0">
      <dt className="text-meta text-muted-foreground">{label}</dt>
      <dd className="text-[14px] tabular-nums text-foreground">
        {value}
        {value != null && points != null && <span className="text-muted-foreground"> · </span>}
        {points != null && <span>{points} Pkt.</span>}
      </dd>
    </div>
  );
}

function Details({ p, max }: { p: Playground; max: number }) {
  return (
    <div className="pb-3 pr-1 @xl:pl-12">
      {p.scored ? (
        <dl className="grid grid-cols-2 gap-x-4 gap-y-2 @xl:grid-cols-5">
          <Detail label="Größe" value={p.area_m2 != null ? `${nf.format(p.area_m2)} m²` : null} points={p.area_points} />
          <Detail label="Geräte" value={p.devices != null ? String(p.devices) : null} points={p.device_points} />
          <Detail label="Erlebniseigenschaften" value={p.experiences != null ? String(p.experiences) : null} points={p.experience_points} />
          <Detail label="Altersgruppe" value={null} points={p.age_points} />
          <Detail label="Inklusion" value={null} points={p.inclusion_points} />
        </dl>
      ) : (
        <p className="text-hinweis text-muted-foreground">Dieser Typ hat in der Tabelle der Stadt keine Punktzahl.</p>
      )}
      <p className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-meta text-muted-foreground">
        {p.school_score != null && p.score != null && (
          <span>Schulhof: {p.school_score} Punkte, nach Abschlag {p.score} von {max}</span>
        )}
        <span>Unterbezirk {p.subdistrict}</span>
        <a href={p.source_url} target="_blank" rel="noopener noreferrer" className="textlink">
          S. {p.page} <ExternalLink className="ml-0.5 inline h-3 w-3 -translate-y-px" aria-hidden />
        </a>
      </p>
    </div>
  );
}

export function PlanPlaygrounds({ block }: { block: PlanPlaygrounds }) {
  const [area, setArea] = useState("");
  const [type, setType] = useState("");
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState<string | null>(null);
  const [showAll, setShowAll] = useState(false);
  const q = query.trim().toLowerCase();
  const filtered = useMemo(
    () => block.items.filter((p) => (!area || p.area === area) && (!type || p.type === type)
      && (!q || p.name.toLowerCase().includes(q) || p.code.toLowerCase() === q)),
    [block.items, area, type, q]);
  const filtering = Boolean(area || type || q);
  const folds = !filtering && filtered.length > VISIBLE + 3;
  const rows = folds && !showAll ? filtered.slice(0, VISIBLE) : filtered;

  return (
    <section aria-labelledby="plan-playgrounds" className="@container rounded-2xl border border-border bg-card p-4 shadow-sm sm:p-5">
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-x-3 gap-y-0.5">
        <Kicker className="text-[11px] font-medium tracking-[0.1em]"><span id="plan-playgrounds">{block.title}</span></Kicker>
        <p className="font-mono text-meta text-muted-foreground">{filtering ? `${filtered.length} von ${block.items.length}` : block.items.length}</p>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative min-w-0 flex-1 basis-48">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
          <Input type="search" value={query} onChange={(e) => setQuery(e.target.value)}
            aria-label="Spielplatz suchen" placeholder="Spielplatz suchen"
            className="pl-9 pr-9 [&::-webkit-search-cancel-button]:hidden" />
          {q && (
            <button type="button" onClick={() => setQuery("")} aria-label="Suche leeren"
              className="absolute right-1 top-1/2 flex h-8 w-8 -translate-y-1/2 items-center justify-center rounded-md text-muted-foreground hover:text-foreground">
              <X className="h-4 w-4" aria-hidden />
            </button>
          )}
        </div>
        <ChipPopover label="Bezirk" value={area} onChange={setArea}
          options={block.areas.map((a) => ({ value: a.area, label: `Bezirk ${a.area}`, sub: String(a.count) }))} />
        <ChipPopover label="Typ" value={type} onChange={setType}
          options={block.types.filter((t) => t.count > 0).map((t) => ({ value: t.type, label: t.type, sub: String(t.count) }))} />
      </div>
      {filtered.length === 0 ? (
        <p className="mt-3 rounded-xl border border-dashed border-border px-3.5 py-3 text-hinweis text-muted-foreground">
          Kein Spielplatz passt zu dieser Auswahl.
        </p>
      ) : (
        <ul className="mt-2 divide-y divide-border/70 border-y border-border/70">
          {rows.map((p) => {
            const isOpen = open === p.code;
            return (
              <li key={p.code}>
                <button type="button" onClick={() => setOpen(isOpen ? null : p.code)} aria-expanded={isOpen}
                  className="grid min-h-11 w-full grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-0.5 py-2.5 text-left hover:bg-primary/[0.03] @xl:grid-cols-[3rem_minmax(0,1fr)_6rem_13rem_4.5rem_1rem]">
                  <span className="hidden font-mono text-meta text-muted-foreground @xl:col-start-1 @xl:row-start-1 @xl:inline">{p.code}</span>
                  <span className="min-w-0 break-words text-[14px] font-medium leading-snug text-foreground @xl:col-start-2 @xl:row-start-1">
                    <span className="font-mono text-meta font-normal text-muted-foreground @xl:hidden">{p.code} </span>{p.name}
                  </span>
                  <span className="col-span-2 row-start-2 text-meta tabular-nums text-muted-foreground @xl:col-span-1 @xl:col-start-3 @xl:row-start-1 @xl:text-right">
                    {p.area_m2 != null ? `${nf.format(p.area_m2)} m²` : ""}
                  </span>
                  <span className="col-span-2 row-start-3 text-meta text-muted-foreground @xl:col-span-1 @xl:col-start-4 @xl:row-start-1">{p.type}</span>
                  <span className="col-start-2 row-start-1 text-right font-mono text-meta tabular-nums text-foreground @xl:col-start-5">
                    {p.score != null ? `${p.score} Pkt.` : ""}
                  </span>
                  <span className="hidden @xl:col-start-6 @xl:row-start-1 @xl:flex">
                    <ChevronDown className={cn("h-4 w-4 shrink-0 text-muted-foreground transition-transform duration-weg ease-in-out-strong", isOpen && "rotate-180")} aria-hidden />
                  </span>
                </button>
                <Aufklapp offen={isOpen}><Details p={p} max={block.max_score} /></Aufklapp>
              </li>
            );
          })}
        </ul>
      )}
      {folds && (
        <button type="button" onClick={() => setShowAll((v) => !v)} aria-expanded={showAll}
          className="mt-1 inline-flex min-h-11 items-center gap-1 text-[13px] font-medium text-primary hover:underline">
          <ChevronDown className={cn("h-3.5 w-3.5 transition-transform duration-weg ease-in-out-strong", showAll && "rotate-180")} aria-hidden />
          {showAll ? "Weniger zeigen" : `Alle ${filtered.length} zeigen`}
        </button>
      )}
      <p className="mt-3 text-meta text-muted-foreground">
        Punktzahl der Stadt, höchstens {block.max_score}. Quelle:{" "}
        <a href={block.source_url} target="_blank" rel="noopener noreferrer" className="textlink">
          {block.source_label}
          <ExternalLink className="ml-1 inline h-3 w-3 -translate-y-px" aria-hidden />
        </a>
      </p>
    </section>
  );
}
