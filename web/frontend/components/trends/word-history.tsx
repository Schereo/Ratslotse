"use client";

import { Fragment, useId, useState, type CSSProperties, type FormEvent } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { ArrowRight, Search } from "lucide-react";
import { Aufklapp } from "@/components/aufklapp";
import { Card, ChartSkeleton, Input, Segmented, Skeleton } from "@/components/ui";
import { ApiError } from "@/lib/api";
import { useEarlyInput } from "@/lib/use-early-input";
import { useFetch } from "@/lib/use-fetch";
import { useImBild } from "@/lib/use-im-bild";
import { reportUiEvent } from "@/lib/ui-events";
import { cn, formatDate } from "@/lib/utils";
import type { ApiAntwort } from "@/lib/vertrag";
import { fieldColour } from "./field-icon";
import { Head, NEW_WORDS, WORD_CHART } from "./frame";
import { ItemLink, useItemHref } from "./item-link";
import { ReadCard, useSpot } from "./reading";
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

/** A subject the agenda of several sessions named: one line per committee with
 *  every date as a link, so that the sessions the column counts can be found
 *  again. The year stands above the list. */
function ItemWithSessions({ item }: { item: Items["items"][number] }) {
  const href = useItemHref();
  const committees = [...new Set(item.sessions.map((s) => s.committee))];
  return (
    <div className="py-2">
      <Link href={href(item)} prefetch={false} className="block text-sm leading-snug text-foreground hover:text-primary hover:underline">{item.title}</Link>
      {committees.map((committee) => (
        <p key={committee} className="mt-0.5 text-meta text-muted-foreground">
          {committee}:{" "}
          {item.sessions.filter((s) => s.committee === committee).map((s, i) => (
            <Fragment key={s.ksinr}>
              {i > 0 && ", "}
              <Link href={href({ ...s, title: item.title })} prefetch={false} aria-label={`${committee}, ${formatDate(s.date)}`} className="tabular-nums hover:text-primary hover:underline">{formatDate(s.date).slice(0, 6)}</Link>
            </Fragment>
          ))}
        </p>
      ))}
    </div>
  );
}

/** `total`: what the column of the year counts. */
function YearItems({ word, source, year, total }: { word: string; source: Source; year: number; total: number }) {
  const [all, setAll] = useState(false);
  const { data, loading } = useFetch<Items>(`/council/trends/word/items?q=${encodeURIComponent(word)}&source=${source}&year=${year}`);
  if (loading) return <div className="space-y-3 py-3"><Skeleton className="h-9" /><Skeleton className="h-9" /></div>;
  if (!data) return null;
  const shown = all ? data.items : data.items.slice(0, FIRST);
  return (
    <div className="pt-3">
      <p className="pb-2 text-meta text-muted-foreground">
        {data.items.length} {data.items.length === 1 ? "Punkt" : "Punkte"} {source === "agenda" ? `in ${counted(total, "agenda")}` : `mit ${total} ${total === 1 ? "Wortbeitrag" : "Wortbeiträgen"}`}
      </p>
      <ul className="grid gap-x-8 @3xl:grid-cols-2">
        {shown.map((i) => (
          <li key={`${i.ksinr}-${i.item_number}-${i.title}`} className="border-t border-border/60">
            {i.sessions.length > 1
              ? <ItemWithSessions item={i} />
              : <ItemLink item={i} extra={i.contributions ? counted(i.contributions, "debate") : undefined} />}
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

/** The columns stay when the word changes and move to their new height, in the
 *  colour of the field the word belongs to. */
function Chart({ h, source, note, onSource }: { h: History; source: Source; note: string | null; onSource: (s: Source) => void }) {
  const values = h[source];
  const subject = `${source}-${h.word}`;
  const [picked, setPicked] = useState({ subject, year: peak(values) });
  const [over, setOver] = useState<number | null>(null);
  const [open, setOpen] = useState("");
  const [box, inView] = useImBild<HTMLDivElement>();
  if (values.every((n) => n === 0)) {
    const where = source === "agenda" ? "auf keiner Tagesordnung" : "in keinem Protokoll einer Debatte";
    const other: Source = source === "agenda" ? "debate" : "agenda";
    const there = h[other].reduce((sum, n) => sum + n, 0);
    return (
      <div className="pt-6 text-quelle text-foreground">
        <p>„{h.word}“ habe ich seit {h.first_year} {where} gefunden.</p>
        {there > 0 && (
          <button type="button" onClick={() => onSource(other)} className="mt-1 min-h-9 font-medium text-primary hover:underline">
            {counted(there, other)} {other === "debate" ? "in der Debatte" : "mit dem Wort auf der Tagesordnung"}
          </button>
        )}
      </div>
    );
  }
  const year = picked.subject === subject ? picked.year : peak(values);
  const shown = over ?? year;
  const examples = source === "agenda" ? h.agenda_examples : h.debate_examples;
  const max = Math.max(FLOOR, ...values);
  const listed = open === subject;
  return (
    <div ref={box} className="pt-6">
      <div aria-live="polite">
        <p key={h.word} className="gb-einblenden font-display text-3xl font-bold leading-tight tracking-tight text-foreground [overflow-wrap:anywhere]">{h.word}</p>
        <p className="mt-1 text-quelle text-foreground">{values[shown] === 0 ? "Nicht" : counted(values[shown], source)} im Jahr {h.first_year + shown}</p>
        {/* Always one line: the columns below must not move while the pointer passes over them. */}
        <p className="min-h-5 truncate text-sm text-muted-foreground">{examples[shown] && `Zum Beispiel: ${examples[shown]}`}</p>
      </div>
      <button type="button" aria-expanded={listed} onClick={() => setOpen(listed ? "" : subject)}
        className={cn("mt-0.5 min-h-6 text-sm font-medium text-primary hover:underline", values[year] === 0 && "invisible")}>
        {listed ? "Liste schließen" : `Alle Punkte aus ${h.first_year + year}`}
      </button>
      <YearColumns years={values.length} firstYear={h.first_year} selected={year} onSelect={(i) => setPicked({ subject, year: i })} over={over} onOver={setOver}
        label={`${UNIT[source][1]} je Jahr`} name={(i) => `${h.first_year + i}: ${counted(values[i], source)}${examples[i] ? `, zum Beispiel ${examples[i]}` : ""}`} className="mt-1 h-52">
        {(i, chosen) => (
          <span aria-hidden className="absolute inset-x-0 bottom-0 top-0 overflow-y-clip">
            {/* A full column pushed down as far as its year falls short of the peak. */}
            <span style={{ transform: `translateY(${values[i] > 0 ? (1 - Math.max(values[i] / max, 0.018)) * 100 : 101}%)`, "--from-y": "101%", animationDelay: `${i * 28}ms`, transitionDelay: `${i * 12}ms` } as CSSProperties}
              className={cn("absolute inset-x-0 bottom-0 top-8 transition-transform duration-buehne ease-out-strong", inView ? "gb-schub" : "opacity-0")}>
              {chosen && values[i] > 0 && (
                <span className={cn("absolute bottom-full mb-1 whitespace-nowrap font-display text-lg font-bold leading-none tabular-nums text-foreground",
                  i === 0 ? "left-0" : i === values.length - 1 ? "right-0" : "left-1/2 -translate-x-1/2")}>{values[i]}</span>
              )}
              <span className={cn("block h-full rounded-t-[4px] transition-colors duration-fluss",
                chosen ? "bg-[hsl(var(--field))]" : i === year ? "bg-[hsl(var(--field)/0.6)]" : "bg-[hsl(var(--field)/0.32)]")} />
            </span>
          </span>
        )}
      </YearColumns>
      {(h.forms.length > 0 || note) && (
        <p className="mt-2 text-meta text-muted-foreground">
          {[h.forms.length > 0 && `Mitgezählt: ${h.forms.join(", ")}.`, note].filter(Boolean).join(" ")}
        </p>
      )}
      <Aufklapp offen={listed && values[year] > 0}>
        <YearItems key={`${subject}-${year}`} word={h.word} source={source} year={h.first_year + year} total={values[year]} />
      </Aufklapp>
    </div>
  );
}

/** One new word per year on a line; a tap counts it above. Wide, the words
 *  stand above and below the line in turn, narrow in two columns. */
function NewWords({ words, chosen, onChoose }: { words: Overview["new_words"]; chosen: string; onChoose: (word: string) => void }) {
  const [box, inView] = useImBild<HTMLOListElement>();
  const { on, spot } = useSpot<number>();
  const first = on === null ? null : words[on];
  return (
    <ol ref={box} className={NEW_WORDS}>
      <li aria-hidden className={cn("absolute inset-x-0 top-1/2 -mt-px hidden h-0.5 bg-border [animation-duration:1300ms] [animation-timing-function:linear] @4xl:block", inView ? "gb-balken-auf" : "opacity-0")} />
      {words.map((n, i) => {
        const active = n.word === chosen;
        const above = i % 2 === 0;
        // Each word when the line gets there.
        const turn = { animationDelay: `${(i / words.length) * 1300}ms` };
        return (
          <li key={n.word} {...spot(i)} style={fieldColour(n.field)} className="group @4xl:relative @4xl:min-w-0 @4xl:flex-1">
            <button type="button" aria-pressed={active} onClick={() => onChoose(n.word)} style={turn}
              className={cn("w-full border-l-[3px] py-0.5 pl-2.5 text-left transition-colors", inView ? "gb-einblenden" : "opacity-0",
                "@4xl:absolute @4xl:w-40 @4xl:border-l-0 @4xl:px-0 @4xl:py-0",
                // The first and the last word stay inside the card.
                i === 0 ? "@4xl:left-0" : i === words.length - 1 ? "@4xl:right-0 @4xl:text-right" : "@4xl:left-1/2 @4xl:-translate-x-1/2 @4xl:text-center",
                above ? "@4xl:bottom-1/2 @4xl:pb-3" : "@4xl:top-1/2 @4xl:pt-3",
                active ? "border-[hsl(var(--field))]" : "border-[hsl(var(--field)/0.4)] hover:border-[hsl(var(--field))]")}>
              <span className="block text-xs tabular-nums text-muted-foreground">{n.year}</span>
              <span className={cn("block hyphens-auto text-sm font-semibold leading-tight @4xl:text-[13px] group-hover:text-[hsl(var(--field))]", active ? "text-[hsl(var(--field))]" : "text-foreground")}>{n.word}</span>
            </button>
            <span aria-hidden className={cn("pointer-events-none absolute top-1/2 hidden h-4 w-4 -translate-y-1/2 @4xl:block",
              i === 0 ? "left-0" : i === words.length - 1 ? "right-0" : "left-1/2 -translate-x-1/2")}>
              <span style={turn} className={cn("block h-full w-full rounded-full border-2 border-card bg-[hsl(var(--field))] transition-[box-shadow,transform] duration-fluss ease-out-strong group-hover:scale-150",
                inView ? "gb-tupfen" : "opacity-0", active && "ring-2 ring-[hsl(var(--field))]")} />
            </span>
          </li>
        );
      })}
      {on !== null && first?.first_date && (
        // On the other side of the line, so that the word stays readable.
        <li aria-hidden className="pointer-events-none absolute inset-0 hidden @4xl:block">
          <ReadCard x={on === 0 ? 0 : on === words.length - 1 ? 100 : ((on + 0.5) / words.length) * 100} top={50} below={on % 2 === 0}
            head={`Zuerst am ${formatDate(first.first_date)}`} note={first.first_committee} />
        </li>
      )}
    </ol>
  );
}

const historyUrl = (word: string) => `/council/trends/word?q=${encodeURIComponent(word)}`;

/** One word over the years, on the agendas or in the debates. Pure counting.
 *  The first word comes with the page, every other one is asked for. `alone`:
 *  on the page for guests, right under its title — nothing is reported there,
 *  events are counted per account. */
export function WordHistory({ data, alone = false, start }: {
  data: Pick<Overview, "first_word" | "suggestions" | "new_words">; alone?: boolean;
  /** The word an address asks for (`/analyse?wort=`). */ start?: string;
}) {
  const { first_word: first } = data;
  // The address keeps word and source, so that coming back from an item finds
  // the columns as they were.
  const address = useSearchParams();
  const [word, setWord] = useState(start || address.get("wort")?.slice(0, 40) || first.word);
  const [source, setSource] = useState<Source>(address.get("quelle") === "debatte" ? "debate" : "agenda");
  const note = (w: string, s: Source) => {
    const here = new URL(window.location.href);
    here.searchParams.set("wort", w);
    if (s === "debate") here.searchParams.set("quelle", "debatte"); else here.searchParams.delete("quelle");
    window.history.replaceState(null, "", here);
  };
  const chooseSource = (s: Source) => { setSource(s); note(word, s); };
  const [input, setInput] = useState(""), field = useId();
  useEarlyInput({ [field]: setInput });
  const { data: h, loading, error } = useFetch<History>(historyUrl(word), { quiet: true, initial: { path: historyUrl(first.word), data: first } });
  // The last word stays until the next one is counted, so that its columns can move over.
  const [before, setBefore] = useState<History | null>(null);
  if (h && h !== before) setBefore(h);
  const shown = h ?? (loading ? before : null);

  const take = (next: string, from?: Source) => {
    if (next !== word && !alone) reportUiEvent("trend_word_counted");
    setWord(next);
    if (from) setSource(from);
    note(next, from ?? source);
  };
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (input.trim()) take(input.trim());
  };
  const pick = (label: string, from?: Source) => { setInput(""); take(label, from); };
  const minutes = source === "debate" && shown?.minutes_until ? `Protokolle bis ${formatDate(shown.minutes_until)}.` : null;

  return (
    <Card className="p-4 sm:p-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <Head of="word" level={alone ? 2 : 3} text={source === "agenda" ? undefined : "In wie vielen Wortbeiträgen es laut Protokoll vorkam."} />
        </div>
        <Segmented value={source} onChange={chooseSource} options={[
          { value: "agenda", label: "Tagesordnung" }, { value: "debate", label: "Debatte" },
        ]} />
      </div>
      <div className="mt-4 flex flex-wrap items-center gap-2">
        {/* Before JavaScript is there, the form leads to the page that answers it. */}
        <form action="/analyse" onSubmit={submit} role="search" className="relative w-full sm:w-56">
          <Search aria-hidden className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
          <Input id={field} name="wort" value={input} onChange={(e) => setInput(e.target.value)} maxLength={40} enterKeyHint="search"
            aria-label="Wort eingeben" placeholder="Wort eingeben" className="px-9" />
          {input.trim() && (
            <button type="submit" aria-label="Wort zählen" className="absolute right-1 top-1/2 -translate-y-1/2 rounded-md p-2 text-primary hover:bg-accent">
              <ArrowRight aria-hidden className="h-4 w-4" />
            </button>
          )}
        </form>
        {data.suggestions.map((s) => (
          <button key={s.word} type="button" aria-pressed={s.word === word} onClick={() => pick(s.word)} style={fieldColour(s.field)}
            className={cn("rounded-full border px-3 py-1.5 text-sm transition-colors",
              s.word === word ? "border-[hsl(var(--field))] bg-[hsl(var(--field))] font-medium text-card" : "border-[hsl(var(--field)/0.45)] bg-card text-foreground hover:bg-[hsl(var(--field)/0.1)]")}>
            {s.word}
          </button>
        ))}
      </div>
      {/* The height of the chart, so that the next word does not make the page jump. */}
      <div aria-busy={loading} className={cn(WORD_CHART, "transition-opacity", loading && shown && "opacity-60")} style={fieldColour(shown?.field)}>
        {shown ? <Chart h={shown} source={source} note={minutes} onSource={chooseSource} />
          : loading ? <div className="pt-6"><ChartSkeleton bars={12} /></div>
            : <p role="alert" className="pt-6 text-quelle text-foreground">{error instanceof ApiError ? error.message : "Das hat nicht geklappt. Versuch es noch einmal."}</p>}
      </div>
      <Head of="newWords" level={alone ? 3 : 4} className="mt-4 border-t border-border/60 pt-5" />
      <NewWords words={data.new_words} chosen={word} onChoose={(w) => pick(w, "debate")} />
    </Card>
  );
}
