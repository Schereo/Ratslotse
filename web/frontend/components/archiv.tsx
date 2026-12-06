/**
 * Building blocks of the ways into the public council pages: the council
 * archive (`/council/archiv`) and the search without an account (`/suche`).
 *
 * Server components on purpose — no "use client". Both pages render
 * completely on the server for guests, crawlers and agents, and the search
 * field is a plain GET form: it works without JavaScript, and its address
 * (`/suche?q=…`) is the one an agent fills in.
 */
import Link from "next/link";
import { ChevronRight, Search } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { shortCommittee } from "@/lib/committees";
import { sitzungHref } from "@/lib/routes";
import { cn, formatDate } from "@/lib/utils";

export const KICKER = "font-mono text-meta uppercase tracking-[0.06em] text-muted-foreground";
export const TITEL = "font-display text-2xl font-bold leading-tight tracking-tight text-foreground [overflow-wrap:anywhere] sm:text-3xl";

const ZAHL = new Intl.NumberFormat("de-DE");
export const zahl = (n: number) => ZAHL.format(n);

/** The search field: a plain form, so it works before (and without) any
 *  JavaScript. */
export function SuchFeld({ q = "", autoFocus = false, className }: {
  q?: string; autoFocus?: boolean; className?: string;
}) {
  return (
    <form action="/suche" method="get" role="search" className={cn("flex gap-2", className)}>
      <label htmlFor="suche-q" className="sr-only">Stichwort</label>
      <Input id="suche-q" name="q" type="search" defaultValue={q} autoFocus={autoFocus}
        placeholder="Stichwort, z. B. Radweg oder Fliegerhorst" maxLength={200}
        enterKeyHint="search" className="h-11 min-w-0 flex-1" />
      <Button type="submit" className="h-11 shrink-0">
        <Search aria-hidden /> Suchen
      </Button>
    </form>
  );
}

/** „Mo., 11.05.2026" — the weekday helps to tell two sessions of a week apart. */
export function datumMitTag(iso: string): string {
  const tag = new Date(`${iso.slice(0, 10)}T12:00:00Z`).toLocaleDateString("de-DE", {
    weekday: "short", timeZone: "Europe/Berlin",
  });
  return `${tag} ${formatDate(iso)}`;
}

function anzahl(n: number, eins: string, viele: string): string {
  return `${zahl(n)} ${n === 1 ? eins : viele}`;
}

export type ArchivSitzung = {
  ksinr: number;
  committee: string;
  session_date: string;
  decisions: number;
  items: number;
  has_protocol: boolean;
};

/** What a session holds, in one line: decisions, agenda items, protocol. */
function sitzungInhalt(s: ArchivSitzung, heute: string): string {
  const teile: string[] = [];
  if (s.decisions) teile.push(anzahl(s.decisions, "Beschluss", "Beschlüsse"));
  if (s.items) teile.push(anzahl(s.items, "öffentlicher Punkt", "öffentliche Punkte"));
  else teile.push(s.session_date.slice(0, 10) >= heute ? "Tagesordnung folgt" : "keine öffentlichen Punkte");
  if (s.has_protocol) teile.push("Protokoll");
  return teile.join(" · ");
}

/** One session in a list: date (and committee, where the list mixes them),
 *  what it holds, the way to its page. */
export function SitzungZeile({ s, mitGremium, heute }: { s: ArchivSitzung; mitGremium: boolean; heute: string }) {
  return (
    <li>
      <Link href={sitzungHref(s.ksinr)} prefetch={false}
        className="group flex min-h-11 items-center gap-3 rounded-lg px-3 py-2.5 transition-colors hover:bg-muted focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary">
        <span className="min-w-0 flex-1">
          <span className="block text-quelle font-medium text-foreground">
            {mitGremium ? <>{shortCommittee(s.committee)} <span className="font-normal text-muted-foreground">· {datumMitTag(s.session_date)}</span></>
              : datumMitTag(s.session_date)}
          </span>
          <span className="mt-0.5 block text-meta text-muted-foreground">{sitzungInhalt(s, heute)}</span>
        </span>
        <ChevronRight aria-hidden className="h-4 w-4 shrink-0 text-muted-foreground group-hover:text-primary" />
      </Link>
    </li>
  );
}

/** A group of sessions under a heading (a year or a month). */
export function SitzungsGruppe({ titel, id, sitzungen, mitGremium, heute }: {
  titel: string; id?: string; sitzungen: ArchivSitzung[]; mitGremium: boolean; heute: string;
}) {
  return (
    <section aria-labelledby={id} className="mt-8 first:mt-6">
      <h2 id={id} className="scroll-mt-24 font-display text-lg font-bold text-foreground">
        {titel} <span className="font-sans text-meta font-normal text-muted-foreground">· {anzahl(sitzungen.length, "Sitzung", "Sitzungen")}</span>
      </h2>
      <Card className="mt-2 p-1.5">
        <ul className="divide-y divide-border/60">
          {sitzungen.map((s) => <SitzungZeile key={s.ksinr} s={s} mitGremium={mitGremium} heute={heute} />)}
        </ul>
      </Card>
    </section>
  );
}

/** Today in Berlin as `YYYY-MM-DD` — to tell an upcoming session from one
 *  without public items. */
export function heuteBerlin(): string {
  return new Intl.DateTimeFormat("sv-SE", { timeZone: "Europe/Berlin" }).format(new Date());
}
