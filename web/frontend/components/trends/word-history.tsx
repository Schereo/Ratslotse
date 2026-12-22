"use client";

import { useState, type FormEvent } from "react";
import { ArrowRight, Search } from "lucide-react";
import { Aufklapp } from "@/components/aufklapp";
import { Card, ChartSkeleton, Input, Segmented, Skeleton } from "@/components/ui";
import { ApiError } from "@/lib/api";
import { useFetch } from "@/lib/use-fetch";
import { useImBild } from "@/lib/use-im-bild";
import { reportUiEvent } from "@/lib/ui-events";
import { cn, formatDate } from "@/lib/utils";
import type { ApiAntwort } from "@/lib/vertrag";
import { ItemLink } from "./item-link";
import { YearColumns } from "./year-columns";
import type { Overview } from "./view";

type History = ApiAntwort<"/council/trends/word">;
type Items = ApiAntwort<"/council/trends/word/items">;
type Source = "agenda" | "debate";

const FIRST = 6;
/** The scale reaches at least this far, so that three mentions stay small. */
const FLOOR = 10;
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
    <div className="pt-3">
      <ul className="grid gap-x-8 @3xl:grid-cols-2">
        {shown.map((i) => (
          <li key={`${i.ksinr}-${i.item_number}-${i.title}`} className="border-t border-border/60">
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
  const [box, inView] = useImBild<HTMLDivElement>();
  if (values.every((n) => n === 0)) {
    const where = source === "agenda" ? "auf keiner Tagesordnung" : "in keinem Protokoll einer Debatte";
    return <p className="pt-6 text-quelle text-foreground">„{h.word}“ habe ich seit {h.first_year} {where} gefunden.</p>;
  }
  const n = values[year];
  const max = Math.max(FLOOR, ...values);
  return (
    <div ref={box} className="pt-6">
      <div aria-live="polite">
        <p className="font-display text-3xl font-bold leading-tight tracking-tight text-foreground [overflow-wrap:anywhere]">{h.word}</p>
        <p className="mt-1 text-quelle text-foreground">{n === 0 ? "Nicht" : counted(n, source)} im Jahr {h.first_year + year}</p>
      </div>
      {n > 0 && (
        <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className="mt-0.5 min-h-6 text-sm font-medium text-primary hover:underline">
          {open ? "Liste schließen" : "Worum ging es?"}
        </button>
      )}
      <YearColumns years={values.length} firstYear={h.first_year} selected={year} onSelect={setYear}
        label={`${UNIT[source][1]} je Jahr`} name={(i) => `${h.first_year + i}: ${counted(values[i], source)}`} className="mt-1 h-52">
        {(i, chosen) => (
          <>
            <span aria-hidden className={cn("mb-1 whitespace-nowrap tabular-nums",
              chosen ? "font-display text-lg font-bold leading-none text-foreground" : "text-xs text-muted-foreground opacity-0 transition-opacity group-hover:opacity-100",
              i === 0 && "self-start", i === values.length - 1 && "self-end")}>{values[i]}</span>
            <span aria-hidden style={{ height: `${(values[i] / max) * 84}%`, minHeight: values[i] > 0 ? 3 : 0, animationDelay: `${i * 18}ms` }}
              className={cn("block w-full shrink-0 rounded-t-[4px] transition-colors", inView ? "gb-saeule-auf" : "opacity-0",
                chosen ? "bg-primary" : "bg-primary/25 group-hover:bg-primary/45")} />
          </>
        )}
      </YearColumns>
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

/** One new word per year on a line; a tap counts it above. Wide, the words
 *  stand above and below the line in turn, narrow in two columns. */
function NewWords({ words, chosen, onChoose }: { words: Overview["new_words"]; chosen: string; onChoose: (word: string) => void }) {
  return (
    <ol className="relative mt-4 grid grid-cols-2 gap-x-4 gap-y-3 @2xl:grid-cols-4 @4xl:flex @4xl:h-32 @4xl:gap-0">
      <li aria-hidden className="absolute inset-x-0 top-1/2 hidden h-px bg-border @4xl:block" />
      {words.map((n, i) => {
        const active = n.word === chosen;
        const above = i % 2 === 0;
        return (
          <li key={n.word} className="group @4xl:relative @4xl:min-w-0 @4xl:flex-1">
            <button type="button" aria-pressed={active} onClick={() => onChoose(n.word)}
              className={cn("w-full border-l-2 py-0.5 pl-2.5 text-left transition-colors",
                "@4xl:absolute @4xl:w-40 @4xl:border-l-0 @4xl:px-0 @4xl:py-0",
                // The first and the last word stay inside the card.
                i === 0 ? "@4xl:left-0" : i === words.length - 1 ? "@4xl:right-0 @4xl:text-right" : "@4xl:left-1/2 @4xl:-translate-x-1/2 @4xl:text-center",
                above ? "@4xl:bottom-1/2 @4xl:pb-3" : "@4xl:top-1/2 @4xl:pt-3",
                active ? "border-primary" : "border-border hover:border-primary/50")}>
              <span className="block text-xs tabular-nums text-muted-foreground">{n.year}</span>
              <span className={cn("block hyphens-auto text-sm font-semibold leading-tight group-hover:text-primary @4xl:text-[13px]", active ? "text-primary" : "text-foreground")}>{n.word}</span>
            </button>
            <span aria-hidden className={cn("pointer-events-none absolute top-1/2 hidden h-3.5 w-3.5 -translate-y-1/2 rounded-full border-2 border-card transition-colors @4xl:block",
              i === 0 ? "left-0" : i === words.length - 1 ? "right-0" : "left-1/2 -translate-x-1/2",
              active ? "bg-signal" : "bg-primary group-hover:bg-signal")} />
          </li>
        );
      })}
    </ol>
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
    <Card className="p-4 sm:p-6">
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
      <div className="min-h-[23rem]">
        {loading ? <div className="pt-6"><ChartSkeleton bars={12} /></div>
          : h ? <Chart key={`${h.word}-${source}`} h={h} source={source} note={minutes} />
            : <p role="alert" className="pt-6 text-quelle text-foreground">{error instanceof ApiError ? error.message : "Das hat nicht geklappt. Versuch es noch einmal."}</p>}
      </div>
      <h4 className="mt-4 border-t border-border/60 pt-5 font-display text-base font-semibold text-foreground">Zum ersten Mal im Rat</h4>
      <p className="mt-0.5 text-sm text-muted-foreground">Ein Wort je Jahr, das vorher weder auf einer Tagesordnung noch in einem Protokoll stand.</p>
      <NewWords words={data.new_words} chosen={word} onChoose={(w) => pick(w, "debate")} />
    </Card>
  );
}
