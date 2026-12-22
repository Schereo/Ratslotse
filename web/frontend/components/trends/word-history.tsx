"use client";

import { useState, type FormEvent } from "react";
import { ArrowRight, Search } from "lucide-react";
import { Aufklapp } from "@/components/aufklapp";
import { Card, ChartSkeleton, Input, Segmented, Skeleton } from "@/components/ui";
import { ApiError } from "@/lib/api";
import { useFetch } from "@/lib/use-fetch";
import { reportUiEvent } from "@/lib/ui-events";
import { cn, formatDate } from "@/lib/utils";
import type { ApiAntwort } from "@/lib/vertrag";
import { ItemLink } from "./item-link";
import { YearBars } from "./year-bars";
import type { Overview } from "./view";

type History = ApiAntwort<"/council/trends/word">;
type Items = ApiAntwort<"/council/trends/word/items">;
type Source = "agenda" | "debate";

const FIRST = 6;
const UNIT = { agenda: ["Sitzung", "Sitzungen"], debate: ["Wortbeitrag", "Wortbeiträge"] } as const;
const counted = (n: number, s: Source) => `${n} ${UNIT[s][n === 1 ? 0 : 1]}`;
const peak = (values: number[]) => values.indexOf(Math.max(...values));

function YearItems({ word, source, year }: { word: string; source: Source; year: number }) {
  const [all, setAll] = useState(false);
  const { data, loading } = useFetch<Items>(`/council/trends/word/items?q=${encodeURIComponent(word)}&source=${source}&year=${year}`);
  if (loading) return <div className="space-y-3 py-3"><Skeleton className="h-9" /><Skeleton className="h-9" /></div>;
  if (!data) return null;
  const shown = all ? data.items : data.items.slice(0, FIRST);
  return (
    <div className="pt-2">
      <ul className="divide-y divide-border/60">
        {shown.map((i) => (
          <li key={`${i.ksinr}-${i.item_number}-${i.title}`}>
            <ItemLink item={i} extra={i.contributions ? counted(i.contributions, "debate") : undefined} />
          </li>
        ))}
      </ul>
      {shown.length < data.items.length && (
        <button type="button" onClick={() => setAll(true)} className="mt-2 text-sm font-medium text-primary hover:underline">
          Alle {data.items.length} Punkte
        </button>
      )}
    </div>
  );
}

function Chart({ h, source, note }: { h: History; source: Source; note: string | null }) {
  const values = h[source];
  const [year, setYear] = useState(() => peak(values));
  const [open, setOpen] = useState(false);
  if (values.every((n) => n === 0)) {
    const where = source === "agenda" ? "auf keiner Tagesordnung" : "in keinem Protokoll einer Debatte";
    return <p className="mt-5 text-sm text-muted-foreground">„{h.word}“ habe ich seit {h.first_year} {where} gefunden.</p>;
  }
  const n = values[year];
  return (
    <div className="mt-5">
      <p className="flex flex-wrap items-baseline gap-x-3 text-sm text-foreground" aria-live="polite">
        <span><strong className="font-semibold">{h.word}</strong>: {n === 0 ? "nicht" : counted(n, source)} im Jahr {h.first_year + year}</span>
        {n > 0 && (
          <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className="font-medium text-primary hover:underline">
            {open ? "Liste schließen" : "Worum ging es?"}
          </button>
        )}
      </p>
      <YearBars values={values} firstYear={h.first_year} selected={year} onSelect={setYear} unit={UNIT[source][1]} floor={10} className="mt-3" />
      {(h.forms.length > 0 || note) && (
        <p className="mt-2 text-meta text-muted-foreground">
          {[h.forms.length > 0 && `Mitgezählt: ${h.forms.join(", ")}.`, note].filter(Boolean).join(" ")}
        </p>
      )}
      <Aufklapp offen={open && n > 0}>
        <YearItems key={`${source}-${year}`} word={h.word} source={source} year={h.first_year + year} />
      </Aufklapp>
    </div>
  );
}

/** One word over the years, on the agendas or in the debates. Pure counting. */
export function WordHistory({ data }: { data: Overview }) {
  const [word, setWord] = useState(data.suggestions[0]);
  const [source, setSource] = useState<Source>("agenda");
  const [input, setInput] = useState("");
  const { data: h, loading, error } = useFetch<History>(`/council/trends/word?q=${encodeURIComponent(word)}`, { quiet: true });

  const take = (next: string, from?: Source) => {
    if (next !== word) reportUiEvent("trend_word_counted");
    setWord(next);
    if (from) setSource(from);
  };
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (input.trim()) take(input.trim());
  };
  const pick = (label: string, from?: Source) => { setInput(""); take(label, from); };
  const minutes = source === "debate" && h?.minutes_until ? `Protokolle bis ${formatDate(h.minutes_until)}.` : null;

  return (
    <Card className="p-4 sm:p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="font-display text-base font-semibold text-foreground">Ein Wort durch die Jahre</h3>
          <p className="mt-0.5 text-sm text-muted-foreground">
            {source === "agenda" ? "In wie vielen Sitzungen es auf der Tagesordnung stand." : "In wie vielen Wortbeiträgen es laut Protokoll vorkam."}
          </p>
        </div>
        <Segmented value={source} onChange={setSource} options={[
          { value: "agenda", label: "Tagesordnung" }, { value: "debate", label: "Debatte" },
        ]} />
      </div>
      <div className="mt-4 flex flex-wrap items-center gap-2">
        <form onSubmit={submit} role="search" className="relative w-full sm:w-56">
          <Search aria-hidden className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
          <Input value={input} onChange={(e) => setInput(e.target.value)} maxLength={40} enterKeyHint="search"
            aria-label="Wort eingeben" placeholder="Wort eingeben" className="px-9" />
          {input.trim() && (
            <button type="submit" aria-label="Wort zählen" className="absolute right-1 top-1/2 -translate-y-1/2 rounded-md p-2 text-primary hover:bg-accent">
              <ArrowRight aria-hidden className="h-4 w-4" />
            </button>
          )}
        </form>
        {data.suggestions.map((s) => (
          <button key={s} type="button" aria-pressed={s === word} onClick={() => pick(s)}
            className={cn("rounded-full border px-3 py-1.5 text-sm transition-colors",
              s === word ? "border-primary bg-primary font-medium text-primary-foreground" : "border-input bg-card text-foreground hover:bg-accent")}>
            {s}
          </button>
        ))}
      </div>
      {/* The height of the chart, so that the next word does not make the page jump. */}
      <div className="min-h-64">
        {loading ? <div className="pt-5"><ChartSkeleton bars={12} /></div>
          : h ? <Chart key={`${h.word}-${source}`} h={h} source={source} note={minutes} />
            : <p role="alert" className="pt-5 text-sm text-foreground">{error instanceof ApiError ? error.message : "Das hat nicht geklappt. Versuch es noch einmal."}</p>}
      </div>
      <h4 className="mt-6 text-sm font-semibold text-foreground">Zum ersten Mal im Rat</h4>
      <p className="mt-0.5 text-sm text-muted-foreground">Ein Wort je Jahr, das vorher weder auf einer Tagesordnung noch in einem Protokoll stand.</p>
      <ol className="mt-3 grid grid-cols-2 gap-x-4 gap-y-3 @2xl:grid-cols-4 @4xl:grid-cols-5">
        {data.new_words.map((n) => (
          <li key={n.word}>
            <button type="button" aria-pressed={n.word === word} onClick={() => pick(n.word, "debate")}
              className={cn("group w-full border-l-2 py-0.5 pl-2.5 text-left transition-colors",
                n.word === word ? "border-primary" : "border-border hover:border-primary/50")}>
              <span className="block text-xs tabular-nums text-muted-foreground">{n.year}</span>
              <span lang="de" className={cn("block hyphens-auto text-sm font-medium group-hover:text-primary", n.word === word ? "text-primary" : "text-foreground")}>{n.word}</span>
            </button>
          </li>
        ))}
      </ol>
    </Card>
  );
}
