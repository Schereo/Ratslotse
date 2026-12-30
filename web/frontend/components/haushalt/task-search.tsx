"use client";

// What a single task costs: first the search, then the explanations (switch
// `haushalt-kompakt`, page /haushalt/produkte).
//
// Until 12/2026 the page explained the names of the thirteen budget areas
// first. The search field — the reason people open this page — came after four
// and a half screens on a phone. Now the field, the filters and the list open
// the page; what explains the list stands below it, or beside it where there
// is room for both.
//
// THE SEARCH KNOWS EVERYDAY WORDS. The plan calls the registry office
// "Personenstandswesen", and it has no task called "Schwimmbad" at all. The
// backend (`council/budget_words.py`) therefore also looks into the
// descriptions, the grants and the municipal companies, and says where it found
// something. This list shows exactly that: a row whose name does not contain
// the word carries the line that does.
//
// ONE LIST FOR EVERY WIDTH: the same row, with the bar next to the name from
// 672 px of list width. The first ten rows, the rest behind one tap — closed
// they stay in the page, they are the links a search engine follows.

import { type ReactNode, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { ChevronDown, Search, X } from "lucide-react";
import { AbrufFehler } from "@/components/abruf-fehler";
import { ANKER_KLASSE } from "@/components/haushalt/abschnitte";
import { Beleg } from "@/components/haushalt/source";
import { KLARTEXT, netto, PRODUKTE_URL, SteckbriefTeil } from "@/components/haushalt/section-produkte";
import { GlossaryText } from "@/components/glossary-text";
import {
  amount, bereichSlug, type Produkt, type ProdukteAntwort, SPIELRAUM_TEXT, type Spielraum,
} from "@/lib/haushalt";
import { useFetch } from "@/lib/use-fetch";
import { cn } from "@/lib/utils";

const PAGE = "/haushalt/produkte";
const LEVELS: Spielraum[] = ["low", "medium", "high"];
const FIRST_ROWS = 10;
/** Words that lead somewhere — checked against the plan of 2027. */
const EXAMPLES = ["Kita", "Feuerwehr", "Stadtarchiv", "Spielplatz", "Theater"];

/** The reader names an office only where the plan does: one row of the draft
 *  2027 carries a line of the table in this column. */
function officeOf(p: Produkt): string | null {
  return p.office && !p.office.startsWith("Leistung:") ? p.office : null;
}

/** The typed words in bold inside the line that was found. */
function Found({ text, query }: { text: string; query: string }) {
  const words = query.split(/[\s,;:?!]+/).filter((w) => w.length > 2)
    .map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  if (!words.length) return <>{text}</>;
  return (
    <>
      {text.split(new RegExp(`(${words.join("|")})`, "gi")).map((part, i) => (
        i % 2 ? <strong key={i} className="font-semibold text-foreground">{part}</strong> : part))}
    </>
  );
}

/** An amount at the end of a row. A surplus is named, not only signed. */
function Amount({ euro, note }: { euro: number; note?: string }) {
  const a = amount(Math.abs(euro));
  return (
    <span className="flex-none text-right">
      <span className="block font-display text-[16px] font-bold leading-tight tabular-nums">
        {euro < 0 && "+"}{a.value}
      </span>
      <span className="block text-[12px] leading-tight text-muted-foreground">
        {a.unit}{note ? ` ${note}` : euro < 0 ? " Überschuss" : ""}
      </span>
    </span>
  );
}

const ROW = "grid min-h-14 grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 px-3.5 py-2.5 transition-colors sm:px-4 @2xl/tasks:grid-cols-[minmax(0,1fr)_minmax(0,220px)_104px]";

function TaskRow({ p, max, open, href, query }: {
  p: Produkt;
  /** The longest bar; `null`: nothing to compare with. */
  max: number | null;
  open: boolean; href: string; query: string;
}) {
  const cost = netto(p);
  // A surplus has no bar either: on the scale of what the tasks cost the
  // taxes would press every other bar flat.
  const bar = max != null && cost > 0;
  const plain = KLARTEXT[p.product_name]?.split(" · ")[1];
  // "Amt für" in every row would only push the rest into a second line.
  const sub = [plain, officeOf(p)?.replace(/^Amt für /, ""), p.controllability && SPIELRAUM_TEXT[p.controllability].kurz]
    .filter(Boolean).join(" · ");
  const e = p.evidence;
  return (
    <Link href={href} scroll={false} prefetch={false} aria-expanded={open}
      className={cn(ROW, "group", !open && "hover:bg-accent/60")}>
      <span className={cn("min-w-0", !bar && "@2xl/tasks:col-span-2")}>
        <span className="block text-[14px] font-semibold leading-snug [overflow-wrap:anywhere] group-hover:text-primary sm:text-[14.5px]">
          {p.product_name}
        </span>
        {sub && <span className="mt-0.5 block text-[12.5px] leading-snug text-muted-foreground">{sub}</span>}
        {e && (
          <span className="mt-1 block text-[12.5px] leading-snug text-foreground/80 [overflow-wrap:anywhere]">
            {e.kind === "grant" && "Zuschuss: "}
            <Found text={e.text} query={query} />
            {e.amount != null && <>, <span className="whitespace-nowrap tabular-nums">{amount(e.amount).value}&nbsp;{amount(e.amount).unit}</span></>}
            {e.year != null && <span className="text-muted-foreground"> (Plan {e.year})</span>}
          </span>
        )}
      </span>
      {bar && (
        <span aria-hidden className="col-span-2 row-start-2 mt-2 h-1.5 overflow-hidden rounded-full bg-muted @2xl/tasks:col-span-1 @2xl/tasks:col-start-2 @2xl/tasks:row-start-1 @2xl/tasks:mt-0">
          <span className="block h-full rounded-full bg-primary/70"
            style={{ width: `${Math.min(Math.max((cost / max) * 100, 1), 100)}%` }} />
        </span>
      )}
      <span className="col-start-2 row-start-1 flex justify-end @2xl/tasks:col-start-3"><Amount euro={cost} /></span>
    </Link>
  );
}

/** A filter as a pill that opens the select of the device (the chevron comes
 *  from globals.css, like at every select). */
function FilterPill({ label, value, onChange, children }: {
  label: string; value: string; onChange: (v: string) => void; children: ReactNode;
}) {
  return (
    <select aria-label={label} value={value} onChange={(e) => onChange(e.target.value)}
      className={cn(
        "h-11 min-w-0 flex-1 cursor-pointer truncate rounded-xl border bg-card pl-3 text-base maus:text-[14px] font-semibold outline-none transition-colors focus-visible:border-primary sm:max-w-[250px] sm:flex-none",
        value ? "border-primary/50 text-primary" : "border-border text-foreground hover:border-primary/40",
      )}>
      {children}
    </select>
  );
}

/** A group of finds that are no tasks: companies, grants. */
function FindGroup({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="overflow-hidden rounded-2xl border border-border bg-card shadow-sm">
      <h2 className="px-3.5 pt-3 text-[12.5px] font-semibold text-muted-foreground sm:px-4">{title}</h2>
      <ul className="divide-y divide-border/70">{children}</ul>
    </div>
  );
}

const FIND = "flex min-h-14 items-center justify-between gap-4 px-3.5 py-2.5 transition-colors hover:bg-accent/60 sm:px-4";

/** Two letters that follow each other — how alike two names look. Only for
 *  the suggestions below an empty list: "Feuerwer" leads to the fire brigade. */
function pairs(s: string): Set<string> {
  const out = new Set<string>();
  for (const w of s.toLowerCase().split(/[^a-zäöüß0-9]+/)) {
    for (let i = 0; i < w.length - 1; i++) out.add(w.slice(i, i + 2));
  }
  return out;
}

function similarNames(query: string, all: Produkt[]): string[] {
  const q = pairs(query);
  if (q.size < 2) return [];
  return all
    .map((p) => {
      const n = pairs(p.product_name);
      let shared = 0;
      for (const x of q) if (n.has(x)) shared += 1;
      return { name: p.product_name, value: (2 * shared) / (q.size + n.size) };
    })
    .filter((x) => x.value >= 0.35)
    .sort((a, b) => b.value - a.value)
    .slice(0, 3).map((x) => x.name);
}

export function TaskSearch({ decidedYear }: {
  /** The latest year with a decided budget; `null` while it is loading. */
  decidedYear: number | null;
}) {
  const router = useRouter();
  const params = useSearchParams();
  const number = params.get("nr") ?? "";

  // The words and filters live in the address: whoever comes back from an
  // area or a company finds the list as they left it.
  const [typed, setTyped] = useState(() => params.get("q") ?? "");
  const [query, setQuery] = useState(() => (params.get("q") ?? "").trim());
  const [office, setOffice] = useState(() => params.get("amt") ?? "");
  const [level, setLevel] = useState<Spielraum | "">(
    () => LEVELS.find((l) => l === params.get("spielraum")) ?? "");
  const [all, setAll] = useState(false);
  const field = useRef<HTMLInputElement>(null);
  const openRow = useRef<HTMLLIElement>(null);

  useEffect(() => {
    const t = setTimeout(() => setQuery(typed.trim().length > 1 ? typed.trim() : ""), 250);
    return () => clearTimeout(t);
  }, [typed]);

  const address = (nr: string) => {
    const p = new URLSearchParams();
    if (query) p.set("q", query);
    if (office) p.set("amt", office);
    if (level) p.set("spielraum", level);
    if (nr) p.set("nr", nr);
    return p.size ? `${PAGE}?${p}` : PAGE;
  };
  const wanted = address(number);
  useEffect(() => {
    const { pathname, search, hash } = window.location;
    if (pathname === PAGE && new URLSearchParams(search).toString() !== new URLSearchParams(wanted.split("?")[1] ?? "").toString()) {
      window.history.replaceState(null, "", wanted + hash);
    }
  }, [wanted]);

  const base = useFetch<ProdukteAntwort>(PRODUKTE_URL, { shared: true, quiet: true });
  const year = base.data?.year ?? null;
  const filtered = Boolean(query || office || level);
  const request = new URLSearchParams();
  if (year != null) request.set("year", String(year));
  if (query) { request.set("q", query); request.set("everyday", "true"); }
  if (office) request.set("office", office);
  if (level) request.set("controllability", level);
  const search = useFetch<ProdukteAntwort>(
    filtered && year != null ? `/council/budget/products?${request}` : null, { quiet: true });
  // While the next answer is on its way the last one stays, dimmed — with the
  // word it belongs to. The new word above the old list once said "Zu „Kita“
  // habe ich nichts gefunden", because nothing had been found for the word before.
  const answer = filtered ? search.data : base.data;
  const [last, setLast] = useState({ answer, query });
  if (answer && answer !== last.answer) setLast({ answer, query });
  const shown = answer ?? last.answer;
  const asked = answer ? query : last.query;
  const waiting = filtered && search.loading;

  // A link to one task (`?nr=`) from another page: go there once.
  const arrived = useRef(false);
  const ready = base.data != null;
  useEffect(() => {
    if (!ready || arrived.current) return;
    arrived.current = true;
    if (number) openRow.current?.scrollIntoView({ block: "start" });
  }, [ready, number]);

  if (base.error && !base.data) {
    return <AbrufFehler error={base.error} onRetry={base.refetch} was="Die Liste der Aufgaben" />;
  }
  if (!base.data || !shown || year == null) return <TaskSearchLoading />;

  const total = base.data.products.length;
  const tasks = shown.products;
  const years = base.data.all_years ?? [];
  const offices = (base.data.facets?.aemter ?? []).filter((a) => !a.office.startsWith("Leistung:"));
  const levels = base.data.facets?.spielraum ?? {};
  // The bars compare what is on the list: among the hits of a search a scale
  // from the whole budget would leave slivers.
  const max = tasks.length > 1 ? Math.max(...tasks.map(netto), 1) : null;
  const meant = filtered ? shown.search ?? null : null;
  const finds = (meant?.companies.length ?? 0) + (meant?.grants.length ?? 0);
  const draft = decidedYear != null && year > decidedYear;
  const visible = (p: Produkt, i: number) => all || i < FIRST_ROWS || p.product_no === number;
  const more = tasks.filter((p, i) => !visible(p, i)).length;
  const reset = () => { setTyped(""); setQuery(""); setOffice(""); setLevel(""); field.current?.focus(); };
  const ask = (w: string) => { setTyped(w); setQuery(w); setOffice(""); setLevel(""); };

  const chips = (words: string[]) => (
    <div className="flex flex-wrap justify-center gap-2">
      {words.map((w) => (
        <button key={w} type="button" onClick={() => ask(w)}
          className="min-h-11 rounded-xl border border-border bg-card px-3.5 text-[14px] font-semibold text-primary transition-colors hover:border-primary/50">
          {w}
        </button>
      ))}
    </div>
  );

  return (
    <div id="produkte" className={cn(ANKER_KLASSE, "flex flex-col gap-4")}>
      <div className="hh-tafel @container/search rounded-2xl p-4 sm:p-5">
        <p className="text-[15px] leading-snug sm:text-[16px]">
          <strong className="font-display text-[24px] font-bold leading-none tracking-tight tabular-nums">{total}</strong>{" "}
          <span className="font-display font-bold">einzelne Aufgaben, von der Kita bis zum Stadtarchiv</span>
        </p>
        <div className="mt-3 flex flex-col gap-2.5 @3xl/search:flex-row">
          <label className="relative block min-w-0 flex-1">
            <Search aria-hidden className="pointer-events-none absolute left-3.5 top-1/2 h-[18px] w-[18px] -translate-y-1/2 text-muted-foreground" />
            <input
              ref={field} type="search" value={typed} onChange={(e) => setTyped(e.target.value)}
              placeholder="Kita, Feuerwehr …" aria-label="Aufgaben durchsuchen"
              enterKeyHint="search" autoComplete="off"
              className="h-12 w-full rounded-xl border border-border bg-card pl-11 pr-12 text-[16px] outline-none transition-colors placeholder:text-muted-foreground hover:border-primary/40 focus:border-primary @3xl/search:h-11 [&::-webkit-search-cancel-button]:appearance-none"
            />
            {typed && (
              <button type="button" aria-label="Suche leeren"
                onClick={() => { setTyped(""); setQuery(""); field.current?.focus(); }}
                className="absolute right-0 top-0 grid h-full w-12 place-items-center rounded-xl text-muted-foreground transition-colors hover:text-foreground">
                <X aria-hidden className="h-[18px] w-[18px]" />
              </button>
            )}
          </label>
          <div className="flex gap-2.5">
            <FilterPill label="Amt" value={office} onChange={setOffice}>
              <option value="">Alle Ämter</option>
              {offices.map((a) => <option key={a.office} value={a.office}>{a.office} ({a.count})</option>)}
            </FilterPill>
            <FilterPill label="Spielraum der Stadt" value={level} onChange={(v) => setLevel(v as Spielraum | "")}>
              <option value="">Spielraum</option>
              {LEVELS.map((l) => (
                <option key={l} value={l} disabled={!levels[l]}>{SPIELRAUM_TEXT[l].kurz} ({levels[l] ?? 0})</option>
              ))}
            </FilterPill>
          </div>
        </div>
      </div>

      <div className="@container/page">
        <div className="grid gap-x-6 gap-y-4 @5xl/page:grid-cols-[minmax(0,1fr)_320px]">
          <div className="@container/tasks flex min-w-0 flex-col gap-3">
            <div className="flex min-h-6 items-center justify-between gap-x-4 px-1">
              <p aria-live="polite" className="text-[14px] text-muted-foreground">
                <strong className="font-semibold text-foreground">
                  {!filtered ? `${total} Aufgaben`
                    : waiting ? "Suche läuft …"
                      : search.error ? null
                        : `${tasks.length} von ${total} Aufgaben`}
                </strong>
                {tasks.length > 0 && !waiting && !search.error && (
                  <> · Zuschuss der Stadt, <span className="whitespace-nowrap">{draft ? "Entwurf" : "Plan"} {year}<Beleg q="teilhaushalt" /></span></>
                )}
              </p>
              {filtered && (
                <button type="button" onClick={reset}
                  className="-my-3 inline-flex min-h-11 flex-none items-center gap-1.5 text-[13.5px] font-semibold text-primary hover:underline">
                  <X aria-hidden className="h-4 w-4" /> Zurücksetzen
                </button>
              )}
            </div>

            {number && !base.data.products.some((p) => p.product_no === number) && (
              <p className="rounded-xl border border-dashed border-border bg-card p-4 text-[13.5px] text-muted-foreground">
                Eine Aufgabe mit der Nummer „{number}“ habe ich für {year} nicht gefunden.
              </p>
            )}

            {filtered && search.error ? (
              <AbrufFehler error={search.error} onRetry={search.refetch} was="Die Suche" />
            ) : (
              <div className={cn("flex flex-col gap-3 transition-opacity", waiting && "opacity-60")} aria-busy={waiting}>
                {meant && meant.plan_words.length > 0 && (
                  <p className="px-1 text-[13.5px] leading-snug text-foreground/85">
                    {meant.plan_words_sure ? "Im Haushaltsplan steht das unter" : "Am nächsten kommt im Haushaltsplan"}{" "}
                    {meant.plan_words.map((w, i) => (
                      <span key={w}>
                        {i > 0 && (i === meant.plan_words.length - 1 ? " und " : ", ")}
                        <strong className="font-semibold">„{w}“</strong>
                      </span>
                    ))}.
                  </p>
                )}
                {tasks.length === 0 && finds > 0 && (
                  <p className="px-1 text-[13.5px] leading-snug text-foreground/85 [overflow-wrap:anywhere]">
                    Unter den Aufgaben habe ich zu <strong className="font-semibold">„{asked}“</strong> nichts gefunden, aber hier:
                  </p>
                )}
                {tasks.length > 0 && (
                  <div className="overflow-hidden rounded-2xl border border-border bg-card shadow-sm">
                    <ul id="aufgaben-liste" className="divide-y divide-border/70">
                      {tasks.map((p, i) => {
                        const open = p.product_no === number;
                        const firstSurplus = !filtered && netto(p) < 0 && (i === 0 || netto(tasks[i - 1]) >= 0);
                        return (
                          <li key={p.product_no} hidden={!visible(p, i)} ref={open ? openRow : undefined}
                            className={cn("scroll-mt-20", open && "bg-primary/[0.04]")}>
                            {firstSurplus && all && (
                              <p className="border-b border-border/70 bg-muted/40 px-3.5 py-2.5 text-[12.5px] leading-snug text-muted-foreground sm:px-4">
                                <span className="font-semibold text-foreground/80">Ab hier: Überschüsse.</span>{" "}
                                Diese Aufgaben bringen der Stadt mehr ein, als sie kosten. Hier werden
                                Steuern, Zinsen und Umlagen verbucht.
                              </p>
                            )}
                            <TaskRow p={p} max={max} open={open} href={address(open ? "" : p.product_no)} query={asked} />
                            {open && (
                              <SteckbriefTeil aktiv={p} year={year} alleJahre={years} imTreffer
                                aufSchliessen={() => router.push(address(""), { scroll: false })} />
                            )}
                          </li>
                        );
                      })}
                    </ul>
                    {(more > 0 || (all && tasks.length > FIRST_ROWS)) && (
                      <button type="button" onClick={() => setAll((a) => !a)} aria-expanded={all} aria-controls="aufgaben-liste"
                        className="flex min-h-12 w-full items-center justify-center gap-1.5 border-t border-border/70 px-4 text-[14px] font-semibold text-primary transition-colors hover:bg-accent/60">
                        {all ? "Weniger zeigen" : filtered ? `Alle ${tasks.length} Treffer zeigen` : `Alle ${tasks.length} Aufgaben zeigen`}
                        <ChevronDown aria-hidden className={cn("h-4 w-4 transition-transform motion-reduce:transition-none", all && "rotate-180")} />
                      </button>
                    )}
                  </div>
                )}
                {meant && meant.companies.length > 0 && (
                  <FindGroup title={meant.companies.length > 1 ? "Städtische Unternehmen" : "Städtisches Unternehmen"}>
                    {meant.companies.map((c) => (
                      <li key={c.key}>
                        <Link href={`/haushalt/konzern?g=${c.key}`} prefetch={false} className={FIND}>
                          <span className="min-w-0">
                            <span className="block text-[14px] font-semibold leading-snug sm:text-[14.5px]">{c.name}</span>
                            <span className="mt-0.5 block text-[12.5px] leading-snug text-muted-foreground">
                              {c.amount != null ? "Ausgleich, den die Stadt dafür zahlt" : "Eigene Rechnung neben dem Haushalt"}
                            </span>
                          </span>
                          {c.amount != null
                            ? <Amount euro={c.amount} />
                            : <ChevronDown aria-hidden className="h-4 w-4 flex-none -rotate-90 text-muted-foreground" />}
                        </Link>
                      </li>
                    ))}
                  </FindGroup>
                )}
                {meant && meant.grants.length > 0 && (
                  <FindGroup title={meant.grants.length > 1 ? "Zuschüsse der Stadt" : "Zuschuss der Stadt"}>
                    {meant.grants.map((g) => {
                      const inner = (
                        <>
                          <span className="min-w-0">
                            <span className="block text-[14px] font-semibold leading-snug [overflow-wrap:anywhere] sm:text-[14.5px]">{g.description}</span>
                            {g.area && <span className="mt-0.5 block text-[12.5px] leading-snug text-muted-foreground">{g.area}</span>}
                          </span>
                          <Amount euro={g.amount} />
                        </>
                      );
                      return (
                        <li key={`${g.area}-${g.description}`}>
                          {g.area
                            ? <Link href={`/haushalt/bereich?name=${bereichSlug(g.area)}`} prefetch={false} className={FIND}>{inner}</Link>
                            : <span className={cn(FIND, "hover:bg-transparent")}>{inner}</span>}
                        </li>
                      );
                    })}
                  </FindGroup>
                )}
                {tasks.length === 0 && finds === 0 && (
                  <EmptyList query={asked} office={office} level={level}
                    similar={similarNames(asked, base.data.products)} chips={chips} onReset={reset} />
                )}
              </div>
            )}
          </div>

          <Reading base={base.data} year={year} draft={draft} decidedYear={decidedYear} total={total} />
        </div>
      </div>
    </div>
  );
}

function EmptyList({ query, office, level, similar, chips, onReset }: {
  query: string; office: string; level: string; similar: string[];
  chips: (words: string[]) => ReactNode; onReset: () => void;
}) {
  return (
    <div className="flex flex-col items-center gap-4 rounded-2xl border border-dashed border-border bg-card px-4 py-8 text-center">
      <p className="max-w-[46ch] text-[14.5px] leading-relaxed text-foreground/90 [overflow-wrap:anywhere]">
        {query
          ? <>Zu <strong className="font-semibold">„{query}“</strong> habe ich {office || level ? "mit diesen Filtern " : ""}nichts gefunden.</>
          : <>Mit diesen Filtern habe ich nichts gefunden.</>}
      </p>
      {office || level ? (
        <button type="button" onClick={onReset}
          className="min-h-11 rounded-xl border border-border bg-card px-4 text-[14px] font-semibold text-primary transition-colors hover:border-primary/50">
          Alle Aufgaben zeigen
        </button>
      ) : (
        <>
          <p className="text-[13px] text-muted-foreground">
            {similar.length ? "Meintest du:" : "Diese Wörter führen zu einer Aufgabe:"}
          </p>
          {chips(similar.length ? similar : EXAMPLES)}
        </>
      )}
    </div>
  );
}

/** What helps to read the list — below it on a phone, beside it on a wide
 *  page. Quiet text without a card of its own: a short list next to it leaves
 *  no frame around nothing. */
function Reading({ base, year, draft, decidedYear, total }: {
  base: ProdukteAntwort; year: number; draft: boolean; decidedYear: number | null; total: number;
}) {
  const withOffice = base.products.filter((p) => p.office).length;
  const described = base.facets?.mit_feld?.short_description ?? 0;
  const text = "text-[13.5px] leading-relaxed text-foreground/85";
  const head = "font-display text-[15px] font-bold leading-snug";
  return (
    <aside aria-label="Zum Lesen der Liste" className="@container/reading min-w-0">
      <div className="grid gap-x-8 gap-y-5 px-1 @2xl/reading:grid-cols-3 @5xl/page:px-0 @5xl/page:pt-8">
        <div>
          <h2 className={head}>Was hier steht</h2>
          <p className={cn(text, "mt-1.5")}>
            Der Haushalt gliedert die Arbeit der Stadt in <GlossaryText text="Produkte" />: einzelne
            Aufgaben mit eigener Nummer, Budget und zuständigem Amt. Der Betrag ist der Zuschuss,
            also die geplanten Ausgaben minus die eigenen Einnahmen der Aufgabe.
          </p>
          <p className={cn(text, "mt-1.5")}>
            {total - withOffice > 0 && <>{total - withOffice} der {total} sind Stiftungen ohne zuständiges Amt. </>}
            Die Namen stehen im Wortlaut des Plans.
            {draft && <> {year} ist der Entwurf der Verwaltung, der Rat hat ihn noch nicht beschlossen.</>}
            {decidedYear != null && year < decidedYear && (
              <> {year} ist das jüngste Jahr mit einzelnen Aufgaben; die Beträge lassen sich nicht mit {decidedYear} verrechnen.</>
            )}
          </p>
        </div>
        <div>
          <h2 className={head}>Was „Spielraum“ heißt</h2>
          <p className={cn(text, "mt-1.5")}>
            Bei den meisten Aufgaben schätzt die Stadt selbst ein, wie stark sich die Kosten
            verändern lassen.<Beleg q="teilhaushalt" />
          </p>
          <dl className={cn(text, "mt-1.5 grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-1")}>
            <dt className="font-semibold">kaum</dt><dd>Gesetze und Fallzahlen bestimmen sie.</dd>
            <dt className="font-semibold">etwas</dt><dd>Über das Wie lässt sich entscheiden, über das Ob meist nicht.</dd>
            <dt className="font-semibold">viel</dt><dd>Der Rat kann Umfang und Zuschnitt weitgehend bestimmen.</dd>
          </dl>
        </div>
        <div>
          <h2 className={head}>Wie vollständig das ist</h2>
          <p className={cn(text, "mt-1.5")}>
            {base.coverage_percent == null ? (
              <>Nicht jeder Bereich liegt für jedes Jahr auslesbar vor, die Liste ist also ein Ausschnitt. </>
            ) : (
              <>Die {total} Aufgaben erklären{" "}
                <strong className="font-semibold">{base.coverage_percent.toLocaleString("de-DE", { maximumFractionDigits: 1 })}&nbsp;%</strong>{" "}
                der für {year} geplanten Ausgaben.<Beleg q="plan" /> </>
            )}
            Bei {described} von {total} steht die Beschreibung aus dem Plan {year}, bei weiteren die aus
            einem früheren Plan, dann mit seinem Jahr.
          </p>
          <a href="#bereiche"
            className="mt-1 inline-flex min-h-11 items-center text-[13.5px] font-semibold text-primary hover:underline">
            Was heißt „Soziales“, „Finanzmanagement“?
          </a>
        </div>
      </div>
    </aside>
  );
}

/** The frame of the search while the list is on its way — same height, so
 *  nothing moves when it arrives. */
export function TaskSearchLoading() {
  const bar = "animate-pulse rounded-md bg-foreground/10 motion-reduce:animate-none";
  return (
    <div className="flex flex-col gap-4" aria-busy="true">
      <span className="sr-only">Aufgaben werden geladen …</span>
      <div className="hh-tafel rounded-2xl p-4 sm:p-5">
        <div className={cn(bar, "h-6 w-[min(420px,90%)]")} />
        <div className={cn(bar, "mt-3 h-12 w-full rounded-xl sm:h-11")} />
        <div className={cn(bar, "mt-2.5 h-11 w-full rounded-xl lg:hidden")} />
      </div>
      <div className="overflow-hidden rounded-2xl border border-border bg-card shadow-sm">
        {Array.from({ length: 6 }, (_, i) => (
          <div key={i} className="flex min-h-[76px] items-center justify-between gap-4 border-b border-border/70 px-4 last:border-b-0">
            <div className="flex-1"><div className={cn(bar, "h-4 w-[min(260px,70%)]")} /><div className={cn(bar, "mt-2 h-3 w-[min(200px,50%)]")} /></div>
            <div className={cn(bar, "h-6 w-14")} />
          </div>
        ))}
      </div>
    </div>
  );
}
