"use client";

/**
 * The deep-research report drawn as blocks (Recherche Plus, `council/report_plan.py`).
 *
 * The model chose the form — verdict, key figures, timeline, agenda, positions,
 * table, Verfahrensstand, vote — and this component draws each block in the
 * patterns of DESIGNSPRACHE § 5 (outcome badges, timeline rail, party dots,
 * key-fact tiles). Every text runs through `AntwortText`, so citation chips,
 * appendix markers, glossary terms and person badges behave exactly as in the
 * Markdown version; the numbers come from that version (`idToNum`), the
 * headings carry the same anchors as its `## ` lines, so the jump marks keep
 * working.
 *
 * Motion (§ 7), each with a reason, and only once a block is in view
 * (`useImBild`) — below the fold it would play for nobody: the blocks arrive
 * in reading order; timeline and Verfahrensstand open chronologically with
 * the rail growing to the next station; key figures count up to their value;
 * the current step of a procedure breathes. Hover only where there is a
 * target — the rows that open a decision. Reduced motion shows the end state.
 */
import Link from "next/link";
import { createContext, Fragment, useContext, type CSSProperties, type ReactNode } from "react";
import {
  ArrowDown, ArrowUp, CalendarClock, Check, ChevronRight, CircleDashed, Contrast, Hash, History, Hourglass,
  ListChecks, Route, Table2, Users, Vote, X, type LucideIcon,
} from "lucide-react";
import { OutcomeBadge } from "@/components/decision-ui";
import { AntwortText, parteiDot } from "@/components/qa-bausteine";
import { STAFFEL, staffelStil } from "@/components/staffel";
import {
  abstandText, datumDe, ergebnisOutcome, fensterLage, haltungTon, kalenderblatt, mitBeleg, outcome,
  seitText, stationen, tabellenAuswertung, text, urteil, zahlenSpalten, zahlTeile, zeilen, zeitachse,
  type BausteinTyp, type Daten, type SichtbarerBaustein, type Station, type Ton,
} from "@/lib/bausteine";
import { decisionHref, planHref } from "@/lib/routes";
import { useCountUp } from "@/lib/use-countup";
import { useImBild } from "@/lib/use-im-bild";
import { cn } from "@/lib/utils";

type Belege = {
  idToNum: Map<number, number>;
  onJump?: (id: number) => void;
  anlBuchstaben?: Map<number, string>;
  onAnlage?: (nr: number) => void;
};

const TON: Record<Ton, string> = {
  pos: "bg-green-50 text-green-700 dark:bg-green-950/40 dark:text-green-300",
  neg: "bg-red-50 text-red-700 dark:bg-red-950/40 dark:text-red-300",
  mix: "bg-amber-50 text-amber-800 dark:bg-amber-950/40 dark:text-amber-300",
  neutral: "bg-muted text-muted-foreground",
};
const TON_SCHRIFT: Record<Ton, string> = {
  pos: "text-green-700 dark:text-green-300",
  neg: "text-red-700 dark:text-red-300",
  mix: "text-amber-800 dark:text-amber-300",
  neutral: "text-foreground",
};
/** The stance as a 3-px edge of a position card — a line, never an area (§ 2). */
const TON_KANTE: Record<Ton, string> = {
  pos: "border-l-green-600 dark:border-l-green-500",
  neg: "border-l-red-600 dark:border-l-red-500",
  mix: "border-l-amber-500",
  neutral: "border-l-border",
};
const TON_ZEICHEN: Partial<Record<Ton, LucideIcon>> = { pos: Check, neg: X, mix: Contrast };

/** A sign before each heading: the form of the report at a glance. */
const ZEICHEN: Partial<Record<BausteinTyp, LucideIcon>> = {
  figures: Hash, timeline: History, agenda: ListChecks, positions: Users, table: Table2,
  next_steps: CalendarClock, procedure: Route, vote: Vote,
};

/** Data blocks stand on a card of their own (§ 4) — prose stays on the page. */
const KARTE = "rounded-xl border border-border/70 bg-card shadow-[0_1px_2px_rgba(0,0,0,0.04)]";
const KICKER = "font-mono text-[10.5px] font-semibold uppercase tracking-wider";

/** Is the block in view yet? Its motion starts only then. */
const ImBild = createContext(true);
const useAktiv = () => useContext(ImBild);

export function BerichtBausteine({ bausteine, ankerPrefix, ...belege }: Belege & {
  bausteine: SichtbarerBaustein[];
  ankerPrefix?: string;
}) {
  return (
    <div className="flex flex-col gap-6">
      {bausteine.map((b, i) => (
        <Abschnitt key={i} b={b} i={i}
          anker={ankerPrefix && b.anker !== null ? `${ankerPrefix}-${b.anker}` : undefined}>
          <Inhalt b={b} {...belege} />
        </Abschnitt>
      ))}
    </div>
  );
}

/** What stands at the right end of a heading: an honest count or period (§ 5). */
function randnotiz(b: SichtbarerBaustein): string {
  if (b.typ === "timeline") {
    const achse = zeitachse(zeilen(b.daten, "stationen").map((z) => z.datum));
    if (!achse) return "";
    const von = achse[0].jahr, bis = achse[achse.length - 1].jahr;
    return von === bis ? String(von) : `${von}–${bis}`;
  }
  if (b.typ === "agenda") return `${zeilen(b.daten, "punkte").length} Punkte`;
  return "";
}

function Abschnitt({ b, i, anker, children }: {
  b: SichtbarerBaustein; i: number; anker?: string; children: ReactNode;
}) {
  const [ref, da, gewartet] = useImBild<HTMLElement>();
  const Zeichen = ZEICHEN[b.typ];
  const rechts = randnotiz(b);
  return (
    // Waiting below the fold it is invisible; in view it arrives like a list row.
    // Staggered by position only with its siblings at the start — on a scroll it comes at once.
    <section ref={ref} aria-label={b.titel || undefined} style={gewartet ? undefined : staffelStil(i)}
      className={cn("min-w-0 print:!opacity-100", da ? STAFFEL : "opacity-0")}>
      {b.titel && (
        <div className="mb-3 flex items-center gap-2.5">
          {Zeichen && (
            <span aria-hidden className="grid h-7 w-7 shrink-0 place-items-center rounded-lg bg-primary/10 text-primary">
              <Zeichen className="h-4 w-4" />
            </span>
          )}
          <h3 id={anker} className="min-w-0 scroll-mt-16 font-display text-lg font-bold leading-snug tracking-tight">
            {b.titel}
          </h3>
          <span aria-hidden className="h-px min-w-3 flex-1 bg-border" />
          {rechts && <span className="shrink-0 font-mono text-meta tabular-nums text-muted-foreground">{rechts}</span>}
        </div>
      )}
      <ImBild.Provider value={da}>{children}</ImBild.Provider>
    </section>
  );
}

function Inhalt({ b, ...belege }: Belege & { b: SichtbarerBaustein }) {
  const d = b.daten;
  switch (b.typ) {
    case "answer": case "section":
      return <Satz text={text(d.text)} {...belege} />;
    case "verdict": return <Urteil d={d} {...belege} />;
    case "figures": return <Kennzahlen d={d} {...belege} />;
    case "timeline": return <Zeitleiste d={d} {...belege} />;
    case "agenda": return <Tagesordnung d={d} {...belege} />;
    case "positions": return <Positionen d={d} {...belege} />;
    case "table": return <Tabelle d={d} {...belege} />;
    case "next_steps": return <NaechsteSchritte d={d} {...belege} />;
    case "procedure": return <Verfahrensstand d={d} />;
    case "vote": return <Abstimmung d={d} {...belege} />;
    case "gap":
      return (
        <div className="flex gap-2.5 rounded-xl border border-dashed border-border px-3.5 py-2.5 text-hinweis italic text-muted-foreground">
          <CircleDashed aria-hidden className="mt-[3px] h-4 w-4 shrink-0" />
          <Satz text={text(d.text)} className="text-muted-foreground" {...belege} />
        </div>
      );
  }
}

/** A text with citation chips — the same renderer as the answer. */
function Satz({ text: t, className, ...belege }: Belege & { text: string; className?: string }) {
  if (!t) return null;
  return (
    <div className={cn("whitespace-pre-wrap text-lese text-foreground", className)}>
      <AntwortText text={t} {...belege} />
    </div>
  );
}

function Chip({ ton, children, className }: { ton: Ton; children: ReactNode; className?: string }) {
  return (
    <span className={cn("inline-flex min-h-6 shrink-0 items-center gap-1 whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-semibold",
      TON[ton], className)}>
      {children}
    </span>
  );
}

/** Staggered arrival of a row — only once its block is in view. */
function reihe(aktiv: boolean, i: number): { className?: string; style?: CSSProperties } {
  return aktiv ? { className: STAFFEL, style: staffelStil(i) } : {};
}

const URTEIL_ZEICHEN: Record<Ton, LucideIcon> = { pos: Check, neg: X, mix: Contrast, neutral: Hourglass };

/**
 * The verdict is the headline of the report: a disc with its sign, the word
 * in display type, the sentence next to it (on a phone below). The tone lives
 * in disc and word only — the card stays a card.
 */
function Urteil({ d, ...belege }: Belege & { d: Daten }) {
  const aktiv = useAktiv();
  const u = urteil(d.urteil);
  if (!u) return <Satz text={text(d.text)} {...belege} />;
  const Zeichen = URTEIL_ZEICHEN[u.ton];
  return (
    <div className={cn(KARTE, "flex flex-col gap-3 px-4 py-4 sm:flex-row sm:items-center sm:gap-4")}>
      <div className="flex shrink-0 items-center gap-3">
        <span aria-hidden className={cn("grid h-10 w-10 place-items-center rounded-full", TON[u.ton], aktiv && "animate-pop-in")}>
          <Zeichen className="h-5 w-5" strokeWidth={2.5} />
        </span>
        <span className={cn("font-display text-2xl font-bold tracking-tight", TON_SCHRIFT[u.ton])}>{u.label}</span>
      </div>
      <span aria-hidden className="hidden w-px self-stretch bg-border sm:block" />
      <Satz text={text(d.text)} className="min-w-0 flex-1" {...belege} />
    </div>
  );
}

/**
 * A key figure: the number large, what comes before („rund“) and its unit
 * („Mio. €“, „ha“) smaller beside it — and it counts up to its value in its
 * own format all the way.
 */
function Wert({ wert, groesse }: { wert: string; groesse: string }) {
  const aktiv = useAktiv();
  const teile = zahlTeile(wert);
  const faktor = 10 ** (teile?.nachkomma ?? 0);
  const n = useCountUp(teile ? Math.round(teile.wert * faktor) : 0, Boolean(teile) && aktiv, 900);
  if (!teile) return <div className="font-display text-xl font-bold tracking-tight">{wert}</div>;
  const zahl = (n / faktor).toLocaleString("de-DE", {
    minimumFractionDigits: teile.nachkomma, maximumFractionDigits: teile.nachkomma, useGrouping: teile.gruppiert,
  });
  const vor = teile.vor.trim(), nach = teile.nach.trim();
  return (
    <div className="flex flex-wrap items-baseline gap-x-1.5 font-display font-bold tracking-tight">
      {vor && <span className="text-sm font-semibold text-muted-foreground">{vor}</span>}
      <span className={cn("tabular-nums leading-none", groesse)}>{zahl}</span>
      {nach && <span className="text-base font-semibold text-muted-foreground">{nach}</span>}
    </div>
  );
}

const STAND_DATUM = /^(\d|Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember|Anfang|Mitte|Ende)/;

function Kennzahlen({ d, ...belege }: Belege & { d: Daten }) {
  const aktiv = useAktiv();
  const zahlen = zeilen(d, "zahlen");
  const n = zahlen.length;
  // „57.339.000 € netto“ does not fit half a phone: then one column there.
  const lang = zahlen.some((z) => text(z.wert).length > 11);
  return (
    // One figure stands alone and large; three sit in a row from tablet width;
    // on a phone two columns — four tiles under each other filled a whole screen.
    <div className={cn("grid gap-2", n === 1 || lang ? "grid-cols-1" : "grid-cols-2",
      n === 3 ? "sm:grid-cols-3" : n > 1 && "sm:grid-cols-2")}>
      {zahlen.map((z, i) => {
        const wert = text(z.wert);
        const was = text(z.was);
        // „Stand August 2026“ — but a document as the stand („Vorlage 26/0839“) stays as it is.
        const stand = text(z.stand);
        const standText = STAND_DATUM.test(stand) ? `Stand ${stand}` : stand;
        // Of three short ones the first gets the full width on a phone: one above, two below.
        const breit = n === 3 && !lang && i === 0;
        const r = reihe(aktiv, i);
        return (
          <div key={i} style={r.style}
            className={cn(KARTE, "min-w-0 px-3.5 py-3", breit && "col-span-2 sm:col-span-1", r.className)}>
            <span aria-hidden className="mb-2.5 block h-[3px] w-6 rounded-full bg-primary" />
            {/* Large amounts 22–30 (§ 3): alone 30, three in a row 22 — „57.339.000“ has to fit a third. */}
            <Wert wert={wert} groesse={n === 1 ? "text-[1.875rem]" : n === 3 ? "text-2xl sm:text-[1.375rem]" : "text-2xl"} />
            {was && <div className="mt-1.5 text-sm text-foreground">{was}</div>}
            {(standText || text(z.beleg)) && (
              <div className="mt-1 font-mono text-meta text-muted-foreground">
                <AntwortText text={mitBeleg(standText, z.beleg)} {...belege} />
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}

/** Chronological opening (`.zeitleiste-auf` in app/globals.css): row i starts after row i-1. */
function stufe(i: number): CSSProperties {
  return { "--zl-i": Math.max(0, Math.min(i, 15)) } as CSSProperties;
}

type Punkt = "voll" | "hohl" | "jetzt" | "zuletzt" | "plan";

/**
 * One station on a rail: an optional date column (from tablet width), the
 * dot with the rail down to the next station (grows from the top), the
 * content. The rail is solid behind us and dashed ahead („noch nicht“, § 4).
 */
function Halt({ i, letzte, punkt, gestrichelt, links, children, className }: {
  i: number; letzte: boolean; punkt: Punkt; gestrichelt?: boolean;
  links?: ReactNode; children: ReactNode; className?: string;
}) {
  const aktiv = useAktiv();
  return (
    <li className={cn("group/zeile flex gap-3", aktiv && "zeitleiste-auf")} style={aktiv ? stufe(i) : undefined}>
      {links !== undefined && (
        <div className="hidden w-[4.25rem] shrink-0 text-right font-mono tabular-nums sm:block">{links}</div>
      )}
      <div aria-hidden className="relative w-2.5 shrink-0">
        {!letzte && (
          <span style={aktiv ? stufe(i) : undefined}
            className={cn("absolute bottom-0 left-[4px] top-[16px] w-0", aktiv && "zeitleiste-schiene",
              gestrichelt ? "border-l-2 border-dashed border-border" : "border-l-2 border-primary/30")} />
        )}
        <span className={cn(
          "absolute left-0 top-[6px] h-2.5 w-2.5 rounded-full border-2 transition-transform duration-tipp ease-out-strong group-hover/zeile:scale-125",
          punkt === "voll" && "border-primary bg-primary",
          punkt === "hohl" && "border-primary/60 bg-card",
          punkt === "jetzt" && "verfahren-jetzt border-primary bg-primary ring-4 ring-primary/15",
          punkt === "zuletzt" && "border-primary bg-primary ring-4 ring-primary/15",
          punkt === "plan" && "border-border bg-card")} />
      </div>
      <div className={cn("min-w-0 flex-1", className)}>{children}</div>
    </li>
  );
}

/** More time between two stations, more rail between them — four steps, not a scale. */
const ABSTAND = ["pb-3.5", "pb-6", "pb-9", "pb-12"] as const;

function Zeitleiste({ d, ...belege }: Belege & { d: Daten }) {
  const liste = zeilen(d, "stationen");
  const achse = zeitachse(liste.map((z) => z.datum));
  return (
    <ol>
      {liste.map((z, i) => {
        const letzte = i === liste.length - 1;
        const p = achse?.[i];
        const seit = letzte ? seitText(z.datum) : "";
        return (
          <Halt key={i} i={i} letzte={letzte} punkt={letzte ? "zuletzt" : "hohl"}
            className={cn(!letzte && ABSTAND[p?.abstand ?? 0])}
            links={p ? (
              <>
                <div className="text-meta text-foreground transition-colors duration-tipp group-hover/zeile:text-primary">{p.kurz}</div>
                {/* The year is set stronger where it changes — the eye finds the years without a heading. */}
                <div className={cn("text-[11px]", p.neuesJahr ? "font-semibold text-foreground" : "text-muted-foreground")}>{p.jahr}</div>
              </>
            ) : <div className="text-meta text-muted-foreground">{text(z.datum)}</div>}>
            <div className={cn(letzte && "-mt-1.5 rounded-lg bg-primary/[0.06] px-3 py-2")}>
              {letzte && (
                <div className={cn(KICKER, "flex flex-wrap gap-x-2 text-primary")}>
                  Zuletzt
                  {seit && <span className="font-medium normal-case tracking-normal text-muted-foreground">{seit}</span>}
                </div>
              )}
              <div className="font-mono text-meta tabular-nums text-muted-foreground sm:hidden">{text(z.datum)}</div>
              <div className="text-lese text-foreground">
                <AntwortText text={mitBeleg(text(z.text), z.beleg)} {...belege} />
              </div>
            </div>
          </Halt>
        );
      })}
    </ol>
  );
}

function Tagesordnung({ d, ...belege }: Belege & { d: Daten }) {
  const aktiv = useAktiv();
  return (
    <ol className="flex flex-col divide-y divide-border/60">
      {zeilen(d, "punkte").map((z, i) => {
        const erg = ergebnisOutcome(z.ergebnis);
        const t = text(z.text);
        const r = reihe(aktiv, i);
        return (
          <li key={i} style={r.style} className={cn("py-3 first:pt-0 last:pb-0", r.className)}>
            {/* The outcomes stand in one column at the right edge: read down it, and the session is told. */}
            <div className="flex items-start justify-between gap-3">
              <span className="min-w-0 font-semibold text-foreground">{text(z.titel)}</span>
              <span className="flex shrink-0 flex-col items-end gap-0.5">
                {erg ? <OutcomeBadge outcome={erg} />
                  : text(z.ergebnis) && <Chip ton="neutral" className="max-w-[11rem] whitespace-normal text-right">{text(z.ergebnis)}</Chip>}
                {text(z.abstimmung) && <span className="text-[11px] text-muted-foreground">{text(z.abstimmung)}</span>}
              </span>
            </div>
            {t && (
              <div className="mt-0.5 text-lese text-foreground">
                <AntwortText text={mitBeleg(t, z.beleg)} {...belege} />
              </div>
            )}
          </li>
        );
      })}
    </ol>
  );
}

/** Each position a card; the stance is its left edge and a chip with a sign. */
function Positionen({ d, ...belege }: Belege & { d: Daten }) {
  const aktiv = useAktiv();
  return (
    <ul className="grid gap-2 sm:grid-cols-2">
      {zeilen(d, "positionen").map((z, i) => {
        const wer = text(z.wer);
        const dot = parteiDot(wer);
        const haltung = text(z.haltung);
        const ton = haltungTon(haltung);
        const Zeichen = TON_ZEICHEN[ton];
        const t = text(z.text);
        // An id stays a chip in the sentence; a source in words („Ratsprotokoll
        // vom …“) becomes the foot of the card, in mono like every attribution (§ 3).
        const beleg = text(z.beleg);
        const alsChip = /\[(?:\d+|A\d+)\]|^\d{2,7}$/.test(beleg);
        const fuss = !alsChip && !t.toLowerCase().includes("laut ") ? beleg : "";
        const r = reihe(aktiv, i);
        return (
          <li key={i} style={r.style}
            className={cn(KARTE, "flex min-w-0 flex-col border-l-[3px] px-3.5 py-3", TON_KANTE[ton], r.className)}>
            <div className="flex flex-wrap items-start justify-between gap-x-2 gap-y-1.5">
              <span className="flex min-w-0 items-baseline gap-2">
                <span aria-hidden className="h-2 w-2 shrink-0 -translate-y-px rounded-full dark:ring-1 dark:ring-white/35"
                  style={{ background: dot.bg, boxShadow: dot.ring ? "inset 0 0 0 1px rgba(0,0,0,.15)" : undefined }} />
                <span className="min-w-0 font-bold leading-snug text-foreground">{wer}</span>
              </span>
              {haltung && (
                <Chip ton={ton}>
                  {Zeichen && <Zeichen aria-hidden className="h-3 w-3" strokeWidth={2.75} />}
                  {haltung}
                </Chip>
              )}
            </div>
            {t && (
              <div className="mt-1.5 text-[0.9375rem] leading-relaxed text-foreground">
                <AntwortText text={alsChip ? mitBeleg(t, beleg) : t} {...belege} />
              </div>
            )}
            {fuss && <div className="mt-auto pt-2 font-mono text-[11px] text-muted-foreground">{fuss}</div>}
          </li>
        );
      })}
    </ul>
  );
}

/** Direction of a change, no verdict — the colours of the budget's number table (`haushalt/zahlen-tabelle.tsx`). */
const RICHTUNG = {
  1: "text-emerald-700 dark:text-emerald-400",
  0: "text-muted-foreground",
  [-1]: "text-signal-ink",
} as const;

/** The highest value of a column on a primary tint with an arrow up, the lowest outlined with an arrow down. */
function Marke({ art, children }: { art: "max" | "min"; children: ReactNode }) {
  const Pfeil = art === "max" ? ArrowUp : ArrowDown;
  return (
    // The negative margin puts the digits back in line with the unmarked cells above and below.
    <span className={cn("-my-0.5 -mr-1.5 inline-flex items-center gap-0.5 rounded-md px-1.5 py-0.5 sm:gap-1",
      art === "max" ? "bg-primary/10 font-semibold text-primary" : "border border-border bg-card font-medium text-foreground")}>
      <Pfeil aria-hidden className="h-3 w-3" strokeWidth={2.5} />
      <span className="sr-only">{art === "max" ? "größter Wert: " : "kleinster Wert: "}</span>
      {children}
    </span>
  );
}

/**
 * A table of values. Where the first column is time, a strip between two
 * rows says how far they lie apart and how each value changed — uneven steps
 * („1980, 1984, … 2015, 2025“) otherwise make a jump look bigger or smaller
 * than it is. Lowest and highest value of a column are marked. All of it is
 * worked out by the server (`council/report_table.py`) and explained in one
 * line below the table.
 */
function Tabelle({ d, ...belege }: Belege & { d: Daten }) {
  const aktiv = useAktiv();
  const spalten = (Array.isArray(d.spalten) ? d.spalten : []).map(text);
  const reihen = (Array.isArray(d.zeilen) ? d.zeilen : []).filter(Array.isArray) as unknown[][];
  // The first column names the row („2025“, „Grundsteuer B“) and stays left even when it is a number.
  const rechts = zahlenSpalten(spalten.length, reihen).map((r, j) => r && j > 0);
  const a = tabellenAuswertung(d, reihen.length, spalten.length);
  const punkte = Boolean(a?.spalten.some((s) => s?.delta.some((x) => x?.text.includes("Pkt."))));
  const quelle = text(d.beleg);
  return (
    <div className="min-w-0">
      <div className={cn(KARTE, "overflow-x-auto")}>
        <table className="w-full border-collapse text-sm">
          <thead>
            <tr className="bg-muted/40">{spalten.map((s, i) => (
              // Tighter on a phone: four columns with their marks have to fit 358 px.
              <th key={i} className={cn("border-b border-border px-2 py-2 font-mono text-[10px] font-semibold uppercase text-muted-foreground sm:px-3 sm:text-[11px] sm:tracking-wider",
                rechts[i] ? "text-right" : "text-left")}>{s}</th>
            ))}</tr>
          </thead>
          <tbody>
            {reihen.map((zeile, i) => {
              const r = reihe(aktiv, i);
              const zwischen = Boolean(a && (a.abstand[i] || a.spalten.some((s) => s?.delta[i])));
              return (
                <Fragment key={i}>
                  {zwischen && a && (
                    // Between two rows: the distance in time and the change of each value.
                    <tr style={r.style} className={cn("border-y border-border/50 bg-muted/40 font-mono text-[11px]", r.className)}>
                      {spalten.map((_, j) => {
                        const delta = a.spalten[j]?.delta[i];
                        return (
                          <td key={j} className={cn("whitespace-nowrap px-2 py-[3px] tabular-nums sm:px-3", rechts[j] && "text-right",
                            j === 0 ? "text-muted-foreground" : delta ? RICHTUNG[delta.richtung] : "")}>
                            {j === 0 ? a.abstand[i] : delta?.text}
                          </td>
                        );
                      })}
                    </tr>
                  )}
                  {/* Row highlight under the pointer: an aid for reading across a wide row. */}
                  <tr style={r.style}
                    className={cn("transition-colors duration-tipp hover:bg-muted/40", r.className,
                      !a?.zwischen && "border-b border-border/60 last:border-0")}>
                    {spalten.map((_, j) => {
                      const marke = a?.spalten[j]?.max.has(i) ? "max" : a?.spalten[j]?.min.has(i) ? "min" : null;
                      return (
                        <td key={j} className={cn("px-2 py-2 align-top tabular-nums text-foreground sm:px-3",
                          j === 0 && "font-semibold",
                          rechts[j] && "whitespace-nowrap text-right")}>
                          {marke ? <Marke art={marke}>{text(zeile[j])}</Marke> : text(zeile[j])}
                        </td>
                      );
                    })}
                  </tr>
                </Fragment>
              );
            })}
          </tbody>
        </table>
      </div>
      {a && (a.marken || a.zwischen) && (
        // What the marks mean, said once — a graphic without its key is a riddle.
        <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-muted-foreground">
          {a.marken && (
            <span className="inline-flex flex-wrap items-center gap-x-2 gap-y-1">
              <span className="inline-flex items-center gap-1 rounded-md bg-primary/10 px-1.5 py-0.5 font-semibold text-primary">
                <ArrowUp aria-hidden className="h-3 w-3" strokeWidth={2.5} />größter
              </span>
              <span className="inline-flex items-center gap-1 rounded-md border border-border bg-card px-1.5 py-0.5 font-medium text-foreground">
                <ArrowDown aria-hidden className="h-3 w-3" strokeWidth={2.5} />kleinster
              </span>
              Wert der Spalte
            </span>
          )}
          {a.zwischen && (
            <span>Zwischen den Zeilen: Abstand und Veränderung{punkte && " (Pkt. = Prozentpunkte)"}</span>
          )}
        </div>
      )}
      {quelle && (
        <div className="mt-1.5 font-mono text-meta text-muted-foreground">
          <AntwortText text={/\[(?:\d+|A\d+)\]|^\d{2,7}$/.test(quelle) ? mitBeleg("Quelle:", quelle) : `Quelle: ${quelle}`} {...belege} />
        </div>
      )}
    </div>
  );
}

/** A date as a leaf of a wall calendar; without a date a dashed leaf („noch nicht“, § 4). */
function Kalenderblatt({ datum }: { datum: unknown }) {
  const aktiv = useAktiv();
  const blatt = kalenderblatt(datum);
  if (!blatt) {
    return (
      <span aria-hidden className="grid h-[3.25rem] w-11 shrink-0 place-items-center rounded-lg border border-dashed border-border text-muted-foreground">
        <Hourglass className="h-4 w-4" />
      </span>
    );
  }
  const heuer = blatt.jahr === new Date().getFullYear();
  return (
    <span aria-hidden className={cn("flex h-[3.25rem] w-11 shrink-0 flex-col overflow-hidden rounded-lg border border-border/70 bg-card text-center shadow-[0_1px_2px_rgba(0,0,0,0.04)]",
      aktiv && "animate-pop-in")}>
      <span className="bg-primary/10 py-px font-mono text-[10px] font-semibold uppercase tracking-wider text-primary">
        {heuer ? blatt.monat : `${blatt.monat} ${String(blatt.jahr).slice(2)}`}
      </span>
      <span className="grid flex-1 place-items-center font-display text-lg font-bold leading-none tabular-nums text-foreground">{blatt.tag}</span>
    </span>
  );
}

function NaechsteSchritte({ d, ...belege }: Belege & { d: Daten }) {
  const aktiv = useAktiv();
  return (
    <ul className="flex flex-col gap-3">
      {zeilen(d, "punkte").map((z, i) => {
        const datum = text(z.datum);
        const abstand = abstandText(z.datum);
        const r = reihe(aktiv, i);
        return (
          <li key={i} style={r.style} className={cn("flex gap-3", r.className)}>
            <Kalenderblatt datum={z.datum} />
            <div className="min-w-0 flex-1 self-center">
              {/* The leaf shows the date; the line says it for screen readers and adds the distance. */}
              <div className="flex flex-wrap items-baseline gap-x-2 font-mono text-meta tabular-nums text-muted-foreground">
                <span className={cn(kalenderblatt(z.datum) && "sr-only")}>{datum || "ohne Termin"}</span>
                {abstand && <span className="font-sans text-xs font-semibold text-primary">{abstand}</span>}
              </div>
              <div className="text-lese text-foreground">
                <AntwortText text={mitBeleg(text(z.text), z.beleg)} {...belege} />
              </div>
            </div>
          </li>
        );
      })}
    </ul>
  );
}

const STATUS_TEXT: Partial<Record<Station["status"], string>> = {
  protokoll_aus: "Protokoll steht noch aus",
  ohne_ergebnis: "kein Ergebnis verzeichnet",
  aussteht: "steht aus",
};

/** One small box per step (the boxes of „Maßnahmen“, § 5): where the procedure stands, before reading a word. */
function Schritte({ liste, aktuell }: { liste: Station[]; aktuell: number }) {
  const aktiv = useAktiv();
  return (
    <span aria-hidden className="flex items-center gap-1">
      {liste.map((st, i) => {
        const vorbei = aktuell === -1 || i < aktuell;
        return (
          <span key={i} style={aktiv ? { animationDelay: `${Math.min(i, 8) * 55}ms` } : undefined}
            className={cn("h-2.5 w-2.5 rounded-[3px] border", aktiv && "animate-pop-in",
              i === aktuell ? "border-primary bg-card ring-2 ring-primary/25"
                : vorbei && st.status === "erledigt" ? "border-primary bg-primary"
                  : vorbei ? "border-primary/40 bg-primary/15" : "border-dashed border-muted-foreground/50")} />
        );
      })}
    </span>
  );
}

/**
 * The window of a public participation as a band (the grammar of the
 * Zeitband, § 5): one tone from start to end, today a 1.5-px stroke in signal
 * orange — a marker, no fill. With its axis: start and end under the ends,
 * „heute“ above the stroke — a bar with a line in it says nothing by itself
 * (Tim, 04.12.2026). Pictorial; the same dates stand as text for screen readers.
 */
function Fensterband({ von, bis }: { von: string; bis: string }) {
  const lage = fensterLage(von, bis);
  const links = lage === null ? 0 : Math.round(lage * 100);
  return (
    <div aria-hidden className="mt-1 max-w-[19rem]">
      <div className="relative h-4">
        {lage !== null && (
          // Kept inside the band's width: near an end the word hangs to the inside.
          <span className={cn("absolute bottom-0.5 font-mono text-[10.5px] font-semibold leading-none text-signal-ink",
            links < 12 ? "" : links > 88 ? "-translate-x-full" : "-translate-x-1/2")} style={{ left: `${links}%` }}>
            heute
          </span>
        )}
      </div>
      <div className="relative h-2 rounded-full border border-primary/45 bg-primary/20">
        {lage !== null && (
          <span className="absolute -bottom-1 -top-1 w-[1.5px] rounded-full bg-signal" style={{ left: `${links}%` }} />
        )}
      </div>
      <div className="mt-1.5 flex justify-between gap-3 font-mono text-[10.5px] leading-none tabular-nums text-muted-foreground">
        <span>Beginn {datumDe(von)}</span>
        <span>Ende {datumDe(bis)}</span>
      </div>
    </div>
  );
}

/**
 * Verfahrensstand — filled by the server from the database. Done stations on
 * a solid rail, the current one in the primary/6 box of the timeline (RG-03)
 * with a breathing dot, what lies ahead dashed („noch nicht“, § 4) with the
 * distance in days. A station with a decision opens it.
 */
function Verfahrensstand({ d }: { d: Daten }) {
  const { liste, aktuell } = stationen(d);
  const bplan = text(d.art) === "bplan";
  const naechste = liste.find((s) => s.status === "geplant");
  const rechts = bplan
    ? (aktuell === -1 ? "abgeschlossen" : `Schritt ${aktuell + 1} von ${liste.length}`)
    : naechste ? `nächste Beratung ${abstandText(naechste.datum)}`.trim() : "";
  return (
    <div className={cn(KARTE, "min-w-0 px-4 py-3.5")}>
      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1.5">
        <span className={cn(KICKER, "text-muted-foreground")}>{text(d.kennung)}</span>
        <span className="flex items-center gap-2.5">
          <Schritte liste={liste} aktuell={aktuell} />
          {rechts && <span className="font-mono text-[11px] font-medium text-muted-foreground">{rechts}</span>}
        </span>
      </div>
      {text(d.titel) && <div className="mt-1 line-clamp-2 font-semibold text-foreground">{text(d.titel)}</div>}
      {text(d.amt) && <div className="text-meta text-muted-foreground">Federführend: {text(d.amt)}</div>}
      <ol className="mt-3.5">
        {liste.map((st, i) => {
          const vorbei = aktuell === -1 || i < aktuell;
          const jetzt = i === aktuell;
          const letzte = i === liste.length - 1;
          return (
            <Halt key={i} i={i} letzte={letzte} gestrichelt={!vorbei}
              className={cn(!letzte && "pb-3.5")}
              punkt={jetzt ? "jetzt" : vorbei && st.status === "erledigt" ? "voll" : vorbei ? "hohl" : "plan"}>
              <div className={cn(jetzt && "-mt-1.5 rounded-lg bg-primary/[0.06] px-3 py-2")}>
                {jetzt && <div className={cn(KICKER, "text-primary")}>{st.status === "laeuft" ? "Läuft gerade" : "Als Nächstes"}</div>}
                <StationZeile st={st} />
              </div>
            </Halt>
          );
        })}
      </ol>
      {text(d.plan) && (
        <Link href={planHref(text(d.plan))}
          className="group mt-3 inline-flex min-h-6 items-center gap-0.5 text-meta font-medium text-primary hover:underline">
          Plan auf der Karte
          <ChevronRight aria-hidden className="h-3.5 w-3.5 transition-transform duration-tipp ease-out-strong group-hover:translate-x-0.5" />
        </Link>
      )}
    </div>
  );
}

function StationZeile({ st }: { st: Station }) {
  const abstand = st.status === "geplant" ? abstandText(st.datum) : "";
  const zusatz = [
    st.gremium && st.gremium !== st.schritt ? st.gremium : "",
    st.status === "geplant" ? st.art : "",
    STATUS_TEXT[st.status] ?? "",
    st.oeffentlich === false ? "nicht öffentlich" : "",
  ].filter(Boolean).join(" · ");
  const endet = st.status === "laeuft" ? abstandText(st.fensterBis) : "";
  const inhalt = (
    <>
      {st.datum && (
        <div className="flex items-baseline gap-2">
          <span className="font-mono text-meta tabular-nums text-muted-foreground">{datumDe(st.datum)}</span>
          {abstand && <span className="text-xs font-semibold text-primary">{abstand}</span>}
        </div>
      )}
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <span className="font-semibold text-foreground">{st.schritt}</span>
        <OutcomeBadge outcome={st.ergebnis} />
        {st.abstimmung && <span className="text-meta text-muted-foreground">{st.abstimmung}</span>}
      </div>
      {zusatz && <div className="text-meta text-muted-foreground">{zusatz}</div>}
      {st.fensterVon && st.fensterBis && (
        <div className="mt-1.5">
          {st.status === "laeuft" ? (
            <>
              {/* The band carries the dates on its axis; the sentence names what it shows. */}
              <div className="text-meta text-foreground">
                Öffentliche Beteiligung läuft
                <span className="sr-only"> vom {datumDe(st.fensterVon)} bis {datumDe(st.fensterBis)}</span>
                {endet && <span className="font-semibold text-primary"> · endet {endet}</span>}
              </div>
              <Fensterband von={st.fensterVon} bis={st.fensterBis} />
            </>
          ) : (
            <div className="text-meta text-foreground">
              Öffentliche Beteiligung {datumDe(st.fensterVon)} bis {datumDe(st.fensterBis)}
            </div>
          )}
        </div>
      )}
    </>
  );
  if (!st.beschluss) return inhalt;
  return <ZeilenLink href={decisionHref(st.beschluss)}>{inhalt}</ZeilenLink>;
}

/** A row that opens a decision: soft surface and a chevron under the pointer — a target, so a hand (§ 6). */
function ZeilenLink({ href, children, className }: { href: string; children: ReactNode; className?: string }) {
  return (
    <Link href={href} className={cn("group/link -mx-2 flex items-center gap-2 rounded-lg px-2 py-0.5",
      "transition-colors duration-tipp hover:bg-muted/60 focus-visible:bg-muted/60", className)}>
      <div className="min-w-0 flex-1">{children}</div>
      <ChevronRight aria-hidden className="h-4 w-4 shrink-0 -translate-x-1 text-muted-foreground opacity-0 transition duration-fluss ease-out-strong group-hover/link:translate-x-0 group-hover/link:opacity-100 group-focus-visible/link:opacity-100" />
    </Link>
  );
}

/** Abstimmung as text, never as a graphic (§ 8) — like the vote tile of the Eckdaten. */
function Abstimmung({ d, ...belege }: Belege & { d: Daten }) {
  const aktiv = useAktiv();
  const art = text(d.abstimmung);
  const zaehlung = (Array.isArray(d.zaehlung) ? d.zaehlung : []).map(text).filter(Boolean);
  const antrag = (Array.isArray(d.antrag_von) ? d.antrag_von : []).map(text).filter(Boolean);
  const teil = zeilen(d, "teilabstimmungen");
  return (
    <div className={cn(KARTE, "min-w-0 px-4 py-3.5")}>
      <div className={cn(KICKER, "text-muted-foreground")}>{[text(d.gremium), datumDe(d.datum)].filter(Boolean).join(" · ")}</div>
      <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1.5">
        <span className={cn("inline-flex", aktiv && "animate-pop-in")}><OutcomeBadge outcome={outcome(d.ergebnis)} /></span>
        {art && <span className="font-display text-2xl font-bold leading-none tracking-tight">{art[0].toUpperCase() + art.slice(1)}</span>}
        {zaehlung.map((z, i) => (
          <Chip key={i} ton={/gegen/i.test(z) ? "neg" : "neutral"}>{z}</Chip>
        ))}
      </div>
      <div className="mt-2 text-lese text-foreground">
        <AntwortText text={mitBeleg(text(d.titel), String(d.beleg ?? ""))} {...belege} />
      </div>
      {antrag.length > 0 && <div className="text-meta text-muted-foreground">Antrag: {antrag.join(", ")}</div>}
      {teil.length > 0 && (
        <div className="mt-3 border-t border-border/60 pt-2.5">
          <div className={cn(KICKER, "text-muted-foreground")}>Im selben Tagesordnungspunkt</div>
          <ul className="mt-1 flex flex-col">
            {teil.map((z, i) => {
              const r = reihe(aktiv, i);
              const zeile = (
                <div className="flex items-start justify-between gap-3 py-1.5">
                  <span className="min-w-0 text-sm text-foreground">{text(z.titel)}</span>
                  <span className="flex shrink-0 flex-col items-end gap-0.5">
                    <OutcomeBadge outcome={outcome(z.ergebnis)} />
                    {text(z.abstimmung) && <span className="text-[11px] text-muted-foreground">{text(z.abstimmung)}</span>}
                  </span>
                </div>
              );
              return (
                <li key={i} style={r.style} className={r.className}>
                  {typeof z.beschluss === "number"
                    ? <ZeilenLink href={decisionHref(z.beschluss)}>{zeile}</ZeilenLink> : zeile}
                </li>
              );
            })}
          </ul>
        </div>
      )}
    </div>
  );
}
