"use client";

import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import Link from "next/link";
import { ArrowRight, Search } from "lucide-react";
import { Input } from "@/components/ui";
import { ApiError } from "@/lib/api";
import { useEarlyInput } from "@/lib/use-early-input";
import { useFetch } from "@/lib/use-fetch";
import { useImBild } from "@/lib/use-im-bild";
import { cn } from "@/lib/utils";
import type { ApiAntwort } from "@/lib/vertrag";
import { recordYear, recordYears, roadAt, roadOver } from "@/lib/word-ride";

type History = ApiAntwort<"/council/trends/word">;

/** The tallest column, and Lotti on the bike (`lotti-bike.webp`: twelve
 *  pictures of one turn of the wheels side by side). */
const HEIGHT = 92, BIKE = 104, FRAMES = 12, RIDE = 2300;
const historyUrl = (word: string) => `/council/trends/word?q=${encodeURIComponent(word)}`;
const ease = (p: number) => (p < 0.5 ? 2 * p * p : 1 - (-2 * p + 2) ** 2 / 2);

/** Lotti rides over the columns to the year with the most sessions. A year
 *  further left starts at the left edge again: nobody rides backwards, and a
 *  mirrored Lotti would mirror the lettering on the box. */
function Rider({ values, start }: { values: number[]; start: boolean }) {
  const box = useRef<HTMLDivElement>(null), wheels = useRef<HTMLDivElement>(null);
  const stop = useRef<number | null>(null);
  useEffect(() => {
    const el = box.current, area = el?.parentElement;
    if (!el || !area) return;
    const road = roadOver(values), record = recordYear(values);
    const goal = record === null ? 0.5 : (record + 0.5) / values.length;
    const place = (x: number) => {
      const w = area.clientWidth, px = x * w;
      const back = roadAt(road, (px - 24) / w) * HEIGHT, front = roadAt(road, (px + 24) / w) * HEIGHT;
      return `translate(${px - BIKE / 2}px, ${-(back + front) / 2}px) rotate(${-Math.atan2(front - back, 48)}rad)`;
    };
    const settle = () => { el.style.transform = place(goal); };
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (!start && !calm) { el.style.transform = place(-0.4); return; }
    const from = stop.current !== null && stop.current <= goal ? stop.current : -0.4;
    settle();
    window.addEventListener("resize", settle);
    const running: Animation[] = [];
    if (!calm && from !== goal) {
      const duration = Math.max(700, RIDE * Math.min(1, Math.abs(goal - from)));
      const steps = Array.from({ length: 61 }, (_, i) => ({ transform: place(from + (goal - from) * ease(i / 60)) }));
      const ride = el.animate(steps, { duration, easing: "linear" });
      ride.onfinish = () => { stop.current = goal; };
      running.push(ride);
      const roll = wheels.current?.animate([{ transform: "translateX(0)" }, { transform: "translateX(-100%)" }],
        { duration: 640, iterations: duration / 640, easing: `steps(${FRAMES})` });
      if (roll) running.push(roll);
    }
    return () => { window.removeEventListener("resize", settle); running.forEach((a) => a.cancel()); };
  }, [values, start]);
  return (
    <div ref={box} aria-hidden className="absolute bottom-0 left-0 origin-bottom overflow-hidden" style={{ width: BIKE, aspectRatio: "240 / 211" }}>
      <div ref={wheels} className="h-full bg-[url('/insta/lotti-bike.webp')] bg-[length:100%_100%]" style={{ width: `${FRAMES * 100}%` }} />
    </div>
  );
}

function Ride({ h }: { h: History }) {
  const [box, inView] = useImBild<HTMLDivElement>();
  const values = h.agenda, record = recordYear(values), top = Math.max(1, ...values), road = roadOver(values);
  const point = (x: number, y: number) => `${(x * 1000).toFixed(1)},${((1 - y) * HEIGHT + 2).toFixed(1)}`;
  // Beyond the first and the last year the road runs level to the edge of the card.
  const line = [point(-1, road[0]), ...road.map((y, i) => point(i / (road.length - 1), y)), point(2, road[road.length - 1])].join(" ");
  const year = (i: number) => h.first_year + i;
  return (
    <div ref={box} className="relative overflow-hidden bg-[linear-gradient(#1b3f74,#54508c_38%,#a0679b_66%,#dd8582)] px-11 pt-3" role="img"
      aria-label={record === null ? `${h.word}: keine Sitzung` : `${h.word}: ${values.map((v, i) => `${year(i)} ${v}`).join(", ")}`}>
      <div className="relative" style={{ height: HEIGHT + BIKE * 0.88 }}>
        <div className="absolute inset-x-0 bottom-0 flex" style={{ height: HEIGHT }}>
          {values.map((v, i) => (
            <span key={i} className="relative flex-1 overflow-y-clip">
              <span className={cn("absolute inset-x-[12%] inset-y-0 rounded-t-[4px] transition-[transform,background-color] duration-buehne ease-out-strong", i === record ? "bg-[#fff3df]" : "bg-white/45")}
                style={{ transform: `translateY(${v > 0 ? (1 - Math.max(v / top, 0.04)) * 100 : 101}%)`, transitionDelay: `${i * 12}ms` }} />
            </span>
          ))}
        </div>
        <svg aria-hidden viewBox={`0 0 1000 ${HEIGHT + 4}`} preserveAspectRatio="none" className="absolute inset-x-0 bottom-0 w-full overflow-visible" style={{ height: HEIGHT + 4 }}>
          <polyline key={h.word} points={line} fill="none" stroke="white" strokeWidth="3" strokeLinejoin="round" vectorEffect="non-scaling-stroke" className="gb-einblenden" />
        </svg>
        <Rider values={values} start={inView} />
      </div>
      <div aria-hidden className="relative h-7 bg-[hsl(212_55%_11%/0.55)] -mx-11 text-xs font-semibold tabular-nums leading-7 text-white">
        {[0, record, values.length - 1].map((i, k) => i !== null && (k === 1 || record === null || Math.abs(i - record) > 2) && (
          <span key={k} className={cn("absolute", k === 0 ? "left-9" : k === 2 ? "right-9" : "-translate-x-1/2 text-sm font-bold text-[#ffe2b8]")}
            style={k === 1 ? { left: `calc(2.75rem + (100% - 5.5rem) * ${(i + 0.5) / values.length})` } : undefined}>{year(i)}</span>
        ))}
      </div>
    </div>
  );
}

/** The game of our films in small: type a word, and Lotti rides to the year it
 *  was on the most agendas. Year by year it goes on `/analyse`. */
export function WordRide({ first, words }: { first: History; words: string[] }) {
  const [word, setWord] = useState(first.word), [input, setInput] = useState(""), field = useId();
  useEarlyInput({ [field]: setInput });
  const { data, loading, error } = useFetch<History>(historyUrl(word), { quiet: true, initial: { path: historyUrl(first.word), data: first } });
  // The last word stays until the next one is counted.
  const [before, setBefore] = useState(first);
  if (data && data !== before) setBefore(data);
  const h = data ?? before, record = recordYear(h.agenda), most = record === null ? 0 : h.agenda[record];
  const years = recordYears(h.agenda, h.first_year);
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (input.trim()) setWord(input.trim());
  };
  return (
    <section aria-labelledby="wort" className="overflow-hidden rounded-2xl border border-border bg-card shadow-sm">
      <Ride h={h} />
      <div className="p-4 sm:p-5">
        <h2 id="wort" className="font-display text-xl font-bold leading-tight tracking-tight text-foreground">Wie oft kam dein Wort im Rat vor?</h2>
        <p aria-live="polite" className={cn("mt-1 min-h-12 text-pretty text-quelle text-foreground transition-opacity [overflow-wrap:anywhere]", loading && "opacity-60")}>
          {!data && !loading ? (error instanceof ApiError ? error.message : "Das hat nicht geklappt. Versuch es noch einmal.")
            : record === null ? `„${h.word}“ habe ich seit ${h.first_year} auf keiner Tagesordnung gefunden.`
              : most === 1 ? <>„{h.word}“ stand zuerst <b className="font-semibold">{h.first_year + record}</b> auf der Tagesordnung: in <b className="font-semibold">einer Sitzung</b>.</>
                : years ? <>„{h.word}“ stand am häufigsten <b className="font-semibold">{years}</b> auf der Tagesordnung: {years.length > 4 && "jeweils "}in <b className="font-semibold">{most} Sitzungen</b>.</>
                  : <>„{h.word}“ stand in mehreren Jahren in <b className="font-semibold">{most} Sitzungen</b> auf der Tagesordnung, öfter nie.</>}
        </p>
        {/* Without JavaScript the form leads to the word search itself. */}
        <form action="/analyse" onSubmit={submit} role="search" className="relative mt-3">
          <Search aria-hidden className="pointer-events-none absolute left-3.5 top-1/2 h-5 w-5 -translate-y-1/2 text-muted-foreground" />
          <Input id={field} name="wort" value={input} onChange={(e) => setInput(e.target.value)} maxLength={40} enterKeyHint="search" autoComplete="off"
            aria-label="Dein Wort" placeholder="Dein Wort" className="h-12 rounded-xl pl-11 pr-24 text-base" />
          <button type="submit" className="absolute right-1.5 top-1/2 h-9 -translate-y-1/2 rounded-lg bg-primary px-3.5 text-sm font-semibold text-primary-foreground transition-opacity hover:opacity-90">Zählen</button>
        </form>
        <div className="mt-2.5 flex flex-wrap gap-1.5">
          {words.map((w) => (
            <button key={w} type="button" aria-pressed={w === word} onClick={() => { setInput(""); setWord(w); }}
              className={cn("min-h-9 rounded-full border px-3 text-sm transition-colors", w === word ? "border-primary bg-primary/10 font-medium text-primary" : "border-border text-foreground hover:bg-accent")}>{w}</button>
          ))}
        </div>
        <Link href={`/analyse?wort=${encodeURIComponent(h.word)}`} prefetch={false} className="mt-3 inline-flex min-h-9 items-center gap-1.5 text-sm font-semibold text-primary hover:underline">
          Jahr für Jahr ansehen <ArrowRight aria-hidden className="h-4 w-4" />
        </Link>
      </div>
    </section>
  );
}
