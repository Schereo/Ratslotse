"use client";

// Shared small parts of the curated topic page (components/themenakte.tsx).

import { useState } from "react";
import Link from "next/link";
import { ArrowUpRight, ChevronDown } from "lucide-react";
import { parteiDot, ZITAT_CHIP } from "@/components/qa-bausteine";
import { apiUrl } from "@/lib/api";
import { cn } from "@/lib/utils";
import type { ApiAntwort } from "@/lib/vertrag";

export type Themenakte = ApiAntwort<"/council/themenakte/{key}">;
export type Bild = Themenakte["bilder"][number];
export type Kapitel = Themenakte["kapitel"][number];
/** A numbered source: what its number stands for. */
export type Quelle = Kapitel["quellen"][number];
/** A number at a statement, with the page it opens. */
export type Zitat = Kapitel["teile"][number]["stuecke"][number]["quellen"][number];

export const zahl = (n: number) => n.toLocaleString("de-DE");
export const mal = (n: number, eins: string, viele: string) => `${zahl(n)} ${n === 1 ? eins : viele}`;

/** „26.06.2023“ from the ISO date — without `new Date`, which slips to the
 *  previous day depending on the time zone. */
export function datumKurz(iso: string | null): string {
  if (!iso) return "";
  const [j, m, t] = iso.split("-");
  return t && m && j ? `${t}.${m}.${j}` : iso;
}

export const extern = (href: string) => href.startsWith("http");

/** Ours as a link, a page of the city or of the Ratsinfo in a new tab. */
export function Verweis({ href, className, children, ...rest }: {
  href: string; className?: string; children: React.ReactNode; title?: string; "aria-label"?: string;
}) {
  return extern(href)
    ? <a href={href} target="_blank" rel="noopener noreferrer" className={className} {...rest}>{children}</a>
    : <Link href={href} prefetch={false} className={className} {...rest}>{children}</Link>;
}

/** The address of a picture. `v` changes with the picture behind the number:
 *  the browser keeps the answer for a month. */
export const bildSrc = (akte: Themenakte, b: Bild, w: 640 | 1280) =>
  apiUrl(`/council/themenakte/${akte.key}/bild/${b.nr}?w=${w}${b.v ? `&v=${b.v}` : ""}`);

// Anchor the tooltip to the heading. Centering it on the star would
// push the page sideways when a long title runs to the edge of the phone.
export const STERN = "static ml-1.5 [&_[role=tooltip]]:left-0 [&_[role=tooltip]]:translate-x-0";

/** The heading of a section. Size and space carry the page — no sign, no
 *  line. `angabe` is one quiet fact to the right of it. */
export function Titel({ id, angabe, children }: { id: string; angabe?: React.ReactNode; children: React.ReactNode }) {
  return (
    <div className="mb-5 flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1 @4xl/thema:mb-6">
      <h2 id={id} className="relative min-w-0 text-balance font-display text-[1.75rem] font-bold leading-[1.1] tracking-tight text-foreground @4xl/thema:text-[2.125rem]">
        {children}
      </h2>
      {angabe && <p className="text-meta text-muted-foreground">{angabe}</p>}
    </div>
  );
}

/** A source as a quiet line with the arrow. */
export function QuelleLink({ label, href }: { label: string; href: string }) {
  return (
    <Verweis href={href} className="inline-block min-h-6 max-w-full text-meta leading-6 text-muted-foreground hover:text-primary hover:underline">
      {label}<ArrowUpRight className="ml-0.5 inline h-3 w-3 -translate-y-px" aria-hidden />
    </Verweis>
  );
}

/** The numbered chips behind a statement — the look of „Frag den Rat“. Each
 *  leads straight to its source: our page of the decision, the page of the
 *  minutes or the attachment in the Ratsinfo, or the city's press release. */
export function Zitate({ zitate, quellen }: { zitate: Zitat[]; quellen: Quelle[] }) {
  if (zitate.length === 0) return null;
  return (
    <span className="whitespace-nowrap">
      {zitate.map((z) => {
        const q = quellen.find((x) => x.nr === z.nr);
        const name = `Quelle ${z.nr}${q ? `: ${q.title ?? q.label}` : ""}${z.seite ? `, Seite ${z.seite}` : ""}`;
        return <Verweis key={`${z.nr}-${z.seite ?? 0}`} href={z.href} title={name} aria-label={name} className={ZITAT_CHIP}>{z.nr}</Verweis>;
      })}
    </span>
  );
}

/** Running text with its chips. They stay with the last word: a number alone
 *  at the start of a line would belong to nothing. */
export function TextMitZitaten({ stuecke, quellen }: { stuecke: { text: string; quellen: Zitat[] }[]; quellen: Quelle[] }) {
  return stuecke.map((st, j) => {
    const schnitt = st.quellen.length > 0 ? st.text.lastIndexOf(" ") + 1 : st.text.length;
    return (
      <span key={j}>
        {j > 0 && " "}{st.text.slice(0, schnitt)}
        {schnitt < st.text.length && (
          <span className="whitespace-nowrap">{st.text.slice(schnitt)}<Zitate zitate={st.quellen} quellen={quellen} /></span>
        )}
      </span>
    );
  });
}

/** „7 Quellen“, folded: the chips at the statements already lead to each
 *  source; the list is for whoever wants to see them together. */
export function QuellenListe({ id, quellen, className }: { id: string; quellen: Quelle[]; className?: string }) {
  const [offen, setOffen] = useState(false);
  if (quellen.length === 0) return null;
  return (
    <div className={className}>
      <button type="button" onClick={() => setOffen((o) => !o)} aria-expanded={offen} aria-controls={id}
        className="-ml-1.5 inline-flex min-h-11 items-center gap-1.5 rounded-md px-1.5 text-sm font-semibold text-primary outline-none hover:underline focus-visible:ring-2 focus-visible:ring-primary">
        {mal(quellen.length, "Quelle", "Quellen")}
        <ChevronDown className={cn("h-4 w-4 transition-transform", offen && "rotate-180")} aria-hidden />
      </button>
      <ol id={id} className={cn("mb-3 mt-1 gap-x-8 gap-y-3 @3xl/thema:grid-cols-2", offen ? "grid" : "hidden")}>
        {quellen.map((q) => (
          <li key={q.nr} className="min-w-0">
            <Verweis href={q.href} className="group/quelle flex min-h-6 items-start gap-2.5 rounded-md py-0.5">
              <span className="inline-flex h-6 min-w-6 shrink-0 items-center justify-center rounded bg-primary/10 px-1 text-meta font-semibold tabular-nums text-primary">{q.nr}</span>
              <span className="min-w-0 flex-1">
                {q.title && <span className="block text-pretty text-[0.9375rem] font-medium leading-snug text-foreground group-hover/quelle:text-primary">{q.title}</span>}
                <span className="block text-meta leading-6 text-muted-foreground group-hover/quelle:text-primary">
                  {q.label}<ArrowUpRight className="ml-0.5 inline h-3 w-3 -translate-y-px" aria-hidden />
                </span>
              </span>
            </Verweis>
          </li>
        ))}
      </ol>
    </div>
  );
}

/** Party dot and name. A group of several parties has no colour of its own
 *  (DESIGNSPRACHE § 2); in the dark a ring keeps the black dot visible. */
export function Partei({ name, className }: { name: string; className?: string }) {
  const dot = /^gruppe\b/i.test(name) ? parteiDot("") : parteiDot(name);
  return (
    <span className={cn("flex min-w-0 items-start gap-2.5 text-[0.9375rem] font-semibold leading-snug text-foreground", className)}>
      <span aria-hidden className="mt-[0.4em] h-2 w-2 shrink-0 rounded-full ring-1 ring-foreground/20 dark:ring-[1.5px] dark:ring-foreground/50"
        style={{ backgroundColor: dot.bg }} />
      <span className="min-w-0">{name}</span>
    </span>
  );
}

/** For, in part or open, critical — three looks of one tone, no colours for
 *  or against (DESIGNSPRACHE § 8). The legend stands below the table. */
export const ART_FORM: Record<string, string> = {
  yes: "bg-primary/[0.16]",
  partly: "bg-card shadow-[inset_0_0_0_1.5px_hsl(var(--primary)/0.45)]",
  no: "bg-muted",
};

/** „Alle 23 Beschlüsse“ below a shortened list. */
export function AlleZeigen({ children, onClick }: { children: React.ReactNode; onClick: () => void }) {
  return (
    <button type="button" onClick={onClick}
      className="-ml-1.5 inline-flex min-h-11 items-center gap-1.5 rounded-md px-1.5 text-sm font-semibold text-primary outline-none hover:underline focus-visible:ring-2 focus-visible:ring-primary">
      {children}<ChevronDown className="h-4 w-4" aria-hidden />
    </button>
  );
}
