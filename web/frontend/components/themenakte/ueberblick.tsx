"use client";

// „Worum es geht“: the short version in one glance — an opening sentence,
// four short blocks, the place with the fact sheet, the figures.

import { ArrowRight } from "lucide-react";
import Link from "next/link";
import { cn } from "@/lib/utils";
import { QuellenListe, Titel, Zitate, type Quelle, type Themenakte, type Zitat } from "./bausteine";

type Kennzahl = Themenakte["kennzahlen"][number];

/** The overview has one list of sources: a number per address, in the order
 *  of first use — fact sheet first, then the figures. */
function nummeriere() {
  const quellen: Quelle[] = [];
  const zitat = (q: { label: string; href: string }): Zitat => {
    let alt = quellen.find((x) => x.href === q.href);
    if (!alt) { alt = { nr: quellen.length + 1, title: null, label: q.label, href: q.href }; quellen.push(alt); }
    return { nr: alt.nr, seite: null, href: q.href };
  };
  return { quellen, zitat };
}

/** Five steps of the primary colour, loudest first — the legend below names
 *  each part, so the order carries the reading, not the hue. */
const ANTEIL_TON = ["bg-primary", "bg-primary/65", "bg-primary/45", "bg-primary/30", "bg-primary/20"];

/** One stacked bar with its legend: the parts add up to the whole. */
function AnteilBalken({ teile }: { teile: Kennzahl["teile"] }) {
  const ton = (i: number) => ANTEIL_TON[Math.min(i, ANTEIL_TON.length - 1)];
  return (
    <>
      <div aria-hidden className="flex h-2.5 gap-px overflow-hidden rounded-full">
        {teile.map((t, i) => <span key={t.label} style={{ flexGrow: t.value }} className={cn("basis-0", ton(i))} />)}
      </div>
      <ul className="mt-2 text-sm">
        {teile.map((t, i) => {
          const zeile = (
            <>
              <span aria-hidden className={cn("h-2.5 w-2.5 shrink-0 translate-y-[5px] rounded-[3px]", ton(i))} />
              <span className="min-w-0 flex-1 text-foreground group-hover/teil:text-primary group-hover/teil:underline">{t.label}</span>
              <span className="shrink-0 font-semibold tabular-nums text-foreground">{t.value_label}</span>
            </>
          );
          return (
            <li key={t.label}>
              {t.href
                ? <Link href={t.href} prefetch={false} className="group/teil flex min-h-6 items-start gap-2 py-1">{zeile}</Link>
                : <span className="flex items-start gap-2 py-1">{zeile}</span>}
            </li>
          );
        })}
      </ul>
    </>
  );
}

/** One figure: large, a short sentence — and its graphic beside it where the
 *  cell is wide enough, below it otherwise. */
function Zahl({ k, zitat, quellen, breit }: {
  k: Kennzahl; zitat: (q: { label: string; href: string }) => Zitat; quellen: Quelle[]; breit: boolean;
}) {
  const max = Math.max(...k.teile.map((t) => t.value), 0);
  // Parts under one group name make up a bar of their own ("Was es kostet" /
  // "Wie es bezahlt wird"); without groups all parts are one bar.
  const gruppen: { name: string | null; teile: Kennzahl["teile"] }[] = [];
  for (const t of k.teile) {
    const name = t.gruppe ?? null;
    const g = gruppen.find((x) => x.name === name);
    if (g) g.teile.push(t); else gruppen.push({ name, teile: [t] });
  }
  // Two years with the same categories can be read across, row for row.
  const jahre = gruppen.length === 2 && gruppen.every((g) => /^\d{4}$/.test(g.name ?? ""));
  // „13 Mio. €“ and „5,29 € je m²“ are one figure; „15.000“ and „Fahrräder
  // am Werktag“ are two lines.
  const [, mass, wovon] = /^((?:Mio\. €|€|%)(?: .{1,8}$)?)?\s*(.*)$/.exec(k.unit) ?? [];
  const zitate = k.quellen.map(zitat).filter((z, i, alle) => alle.findIndex((x) => x.nr === z.nr) === i);
  return (
    <li className="min-w-0 @container/zahl">
      <div className={cn("grid gap-x-8 gap-y-5", breit && "@lg/zahl:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]")}>
        <div className="min-w-0">
          <p className="font-display text-[2.5rem] font-bold leading-none tracking-tight text-primary tabular-nums @4xl/thema:text-[2.875rem]">
            {k.value}{mass && <span className="text-[0.62em] tracking-normal"> {mass}</span>}
            {wovon && <span className="mt-1.5 block font-sans text-[0.9375rem] font-semibold leading-snug tracking-normal text-foreground">{wovon}</span>}
          </p>
          <p className="mt-0.5 text-pretty text-[0.9375rem] leading-snug text-foreground">
            {k.label}<Zitate zitate={zitate} quellen={quellen} />
          </p>
        </div>
        {k.art === "shares" && (
          <div className={cn("grid content-start gap-4", jahre && "@xs/zahl:grid-cols-2 @xs/zahl:gap-x-5")}>
            {gruppen.map((g) => (
              <div key={g.name ?? ""} className="min-w-0">
                {g.name && <p className="mb-2 text-meta font-semibold text-muted-foreground">{g.name}</p>}
                <AnteilBalken teile={g.teile} />
              </div>
            ))}
          </div>
        )}
        {k.art === "bars" && k.teile.length > 0 && (
          <ul className="grid content-start gap-3 text-sm">
            {k.teile.map((t) => {
              const zeile = (
                <span className="flex items-baseline justify-between gap-3">
                  <span className="min-w-0 text-foreground group-hover/teil:text-primary group-hover/teil:underline">{t.label}</span>
                  <span className="shrink-0 font-semibold tabular-nums text-foreground">{t.value_label}</span>
                </span>
              );
              return (
                <li key={t.label}>
                  {t.href ? <Link href={t.href} prefetch={false} className="group/teil block min-h-6">{zeile}</Link> : zeile}
                  <span aria-hidden className="mt-1 block h-2.5 rounded-full bg-primary"
                    style={{ width: `${max > 0 ? (t.value / max) * 100 : 0}%` }} />
                </li>
              );
            })}
          </ul>
        )}
      </div>
      {k.hinweis && <p className="mt-3 text-pretty text-meta text-muted-foreground">{k.hinweis}</p>}
    </li>
  );
}

/** `karte`: the place of the topic, on top of the fact sheet. */
export function Ueberblick({ akte, karte }: { akte: Themenakte; karte?: React.ReactNode }) {
  const kurz = akte.kurzfassung ?? [];
  const bloecke = akte.abschnitte ?? [];
  const fakten = akte.steckbrief ?? [];
  const kennzahlen = akte.kennzahlen ?? [];
  const absaetze = kurz.length > 0 ? kurz : akte.description ? [akte.description] : [];
  const daneben = Boolean(karte) || fakten.length > 0;
  const { quellen, zitat } = nummeriere();
  // Numbered here, before anything renders: the chips look up their names.
  const faktZitate = fakten.map((f) => zitat(f.quelle));
  for (const k of kennzahlen) k.quellen.forEach(zitat);
  if (absaetze.length === 0 && bloecke.length === 0 && !daneben) return null;
  return (
    <section id="ueberblick" aria-labelledby="themenakte-ueberblick" className="scroll-mt-20">
      <div className={cn("grid gap-x-10 gap-y-8 @6xl/thema:gap-x-16", daneben && "@4xl/thema:grid-cols-[minmax(0,1fr)_21rem] @4xl/thema:items-start @6xl/thema:grid-cols-[minmax(0,1fr)_24rem]")}>
        <div className="min-w-0">
          <Titel id="themenakte-ueberblick">Worum es geht</Titel>
          {absaetze.map((a) => (
            <p key={a} className="text-pretty text-[1.1875rem] font-medium leading-normal tracking-[-0.01em] text-foreground @4xl/thema:text-[1.375rem] @4xl/thema:leading-[1.5]">{a}</p>
          ))}
          {bloecke.length > 0 && (
            <div className="mt-6 grid gap-x-10 gap-y-6 @2xl/thema:grid-cols-2 @4xl/thema:mt-8 @4xl/thema:gap-y-7">
              {bloecke.map((b) => (
                <div key={b.title} className="min-w-0">
                  <h3 className="font-display text-lg font-bold leading-tight text-foreground">{b.title}</h3>
                  <p className="mt-1.5 text-pretty text-quelle leading-relaxed text-foreground">{b.text}</p>
                  {b.kapitel && (
                    <a href={`#kapitel-${b.kapitel.key}`}
                      className="mt-1 inline-flex min-h-6 items-center gap-1 text-sm font-semibold text-primary hover:underline">
                      Mehr<span className="sr-only">: {b.kapitel.title}</span>
                      <ArrowRight className="h-3.5 w-3.5" aria-hidden />
                    </a>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
        {daneben && (
          <aside aria-label="Steckbrief" className="min-w-0 overflow-hidden rounded-[20px] border border-border bg-card shadow-sm">
            {karte}
            {karte && akte.lage?.legende && <p className="border-b border-border px-5 py-2 text-meta text-muted-foreground">{akte.lage.legende}</p>}
            {fakten.length > 0 && (
              // Below the text (medium widths) the rows stand in two columns —
              // one column there would leave half the card empty.
              <dl className="grid px-5 py-1.5 @2xl/thema:grid-cols-2 @2xl/thema:gap-x-10 @4xl/thema:grid-cols-1">
                {fakten.map((f, i) => (
                  <div key={f.label} className={cn("relative border-border/70 py-3", f.ort && "pl-9", i > 0 && "border-t", i === 1 && "@2xl/thema:border-t-0 @4xl/thema:border-t")}>
                    <dt className="text-meta text-muted-foreground">
                      {f.ort && (
                        <span className="absolute left-0 top-3 grid h-6 w-6 place-items-center rounded-full bg-primary text-xs font-bold text-primary-foreground">
                          <span className="sr-only">Auf der Karte: </span>{f.ort.nr}
                        </span>
                      )}
                      {f.label}
                    </dt>
                    <dd className="text-pretty text-[0.9375rem] font-medium leading-snug text-foreground">
                      {f.value}<Zitate zitate={[faktZitate[i]]} quellen={quellen} />
                    </dd>
                  </div>
                ))}
              </dl>
            )}
          </aside>
        )}
      </div>
      {kennzahlen.length > 0 && (
        <ul aria-label="In Zahlen" className={cn("mt-10 grid gap-x-14 gap-y-10 border-t border-border pt-8 @4xl/thema:mt-12 @4xl/thema:pt-9",
          kennzahlen.length > 1 && "@3xl/thema:grid-cols-2",
          // Four figures fill one row or two pairs; three columns would leave a hole.
          kennzahlen.length === 4 ? "@5xl/thema:grid-cols-4 @5xl/thema:gap-x-10"
            : kennzahlen.length > 2 && "@5xl/thema:grid-cols-3 @5xl/thema:gap-x-12")}>
          {kennzahlen.map((k) => <Zahl key={k.label} k={k} zitat={zitat} quellen={quellen} breit={kennzahlen.length < 3} />)}
        </ul>
      )}
      <QuellenListe id="ueberblick-quellen" quellen={quellen} className="mt-4" />
    </section>
  );
}
