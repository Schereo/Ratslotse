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
 * Motion (§ 7), each with a reason: the blocks arrive one after the other in
 * reading order; timeline and Verfahrensstand open chronologically with the
 * rail growing to the next station; key figures count up to their value; the
 * current step of a procedure breathes. Hover only where there is a target —
 * the rows that open a decision. Reduced motion shows the end state at once.
 */
import Link from "next/link";
import type { CSSProperties, ReactNode } from "react";
import {
  CalendarClock, Check, ChevronRight, CircleDashed, Contrast, Hash, History, Hourglass,
  ListChecks, Route, Table2, Users, Vote, X, type LucideIcon,
} from "lucide-react";
import { OutcomeBadge } from "@/components/decision-ui";
import { AntwortText, parteiDot } from "@/components/qa-bausteine";
import { STAFFEL, staffelStil } from "@/components/staffel";
import {
  abstandText, datumDe, ergebnisOutcome, haltungTon, mitBeleg, outcome, stationen, text, urteil,
  zahlenSpalten, zahlTeile, zeilen,
  type BausteinTyp, type Daten, type SichtbarerBaustein, type Station, type Ton,
} from "@/lib/bausteine";
import { decisionHref, planHref } from "@/lib/routes";
import { useCountUp } from "@/lib/use-countup";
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

/** A small sign before each heading: the form of the report at a glance. */
const ZEICHEN: Partial<Record<BausteinTyp, LucideIcon>> = {
  figures: Hash, timeline: History, agenda: ListChecks, positions: Users, table: Table2,
  next_steps: CalendarClock, procedure: Route, vote: Vote,
};

/** Data blocks stand on a card of their own — prose stays on the page. */
const KARTE = "rounded-xl border border-border/70 bg-card";

export function BerichtBausteine({ bausteine, ankerPrefix, ...belege }: Belege & {
  bausteine: SichtbarerBaustein[];
  ankerPrefix?: string;
}) {
  return (
    <div className="flex flex-col gap-5">
      {bausteine.map((b, i) => {
        const Zeichen = ZEICHEN[b.typ];
        return (
          <section key={i} className={cn("min-w-0", STAFFEL)} style={staffelStil(i)}
            aria-label={b.titel || undefined}>
            {b.titel && (
              <h3 id={ankerPrefix && b.anker !== null ? `${ankerPrefix}-${b.anker}` : undefined}
                className="mb-2.5 flex scroll-mt-16 items-center gap-2 font-display text-lg font-bold tracking-tight">
                {Zeichen && <Zeichen aria-hidden className="h-4 w-4 shrink-0 text-primary/70" strokeWidth={2.25} />}
                {b.titel}
              </h3>
            )}
            <Inhalt b={b} {...belege} />
          </section>
        );
      })}
    </div>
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

function Chip({ ton, children, gross, className }: { ton: Ton; children: ReactNode; gross?: boolean; className?: string }) {
  return (
    <span className={cn("inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-full font-semibold",
      gross ? "px-3 py-1 text-sm" : "min-h-6 px-2.5 py-0.5 text-xs", TON[ton], className)}>
      {children}
    </span>
  );
}

/** Mono kicker as in § 5 („AKTUELLER STAND“), optionally with a count on the right. */
function Kicker({ children, rechts, className }: { children: ReactNode; rechts?: ReactNode; className?: string }) {
  return (
    <div className={cn("flex items-baseline justify-between gap-3 font-mono text-[10.5px] font-semibold uppercase tracking-wider text-muted-foreground", className)}>
      <span className="min-w-0">{children}</span>
      {rechts && <span className="shrink-0 normal-case tracking-normal">{rechts}</span>}
    </div>
  );
}

const URTEIL_ZEICHEN: Record<Ton, LucideIcon> = { pos: Check, neg: X, mix: Contrast, neutral: Hourglass };

function Urteil({ d, ...belege }: Belege & { d: Daten }) {
  const u = urteil(d.urteil);
  const Zeichen = u ? URTEIL_ZEICHEN[u.ton] : null;
  return (
    // On a phone the verdict sits above its sentence — next to it the text got a third of the width.
    <div className="flex flex-col items-start gap-2 sm:flex-row sm:gap-3">
      {u && Zeichen && (
        // The answer arrives first: the badge pops in (small part, § 7 allows the overshoot).
        <Chip ton={u.ton} gross className="animate-pop-in">
          <Zeichen aria-hidden className="h-3.5 w-3.5" strokeWidth={2.75} />
          {u.label}
        </Chip>
      )}
      <Satz text={text(d.text)} className="min-w-0 flex-1" {...belege} />
    </div>
  );
}

/** A key figure counting up to its value — the number stays in its own format all the way. */
function ZahlHoch({ wert }: { wert: string }) {
  const teile = zahlTeile(wert);
  const faktor = 10 ** (teile?.nachkomma ?? 0);
  const n = useCountUp(teile ? Math.round(teile.wert * faktor) : 0, Boolean(teile), 900);
  if (!teile) return <>{wert}</>;
  const zahl = (n / faktor).toLocaleString("de-DE", {
    minimumFractionDigits: teile.nachkomma, maximumFractionDigits: teile.nachkomma, useGrouping: teile.gruppiert,
  });
  return <>{teile.vor}{zahl}{teile.nach}</>;
}

const STAND_DATUM = /^(\d|Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember|Anfang|Mitte|Ende)/;

function Kennzahlen({ d, ...belege }: Belege & { d: Daten }) {
  return (
    // Two columns on a phone too: four tiles under each other filled a whole screen.
    <div className="grid grid-cols-2 gap-2">
      {zeilen(d, "zahlen").map((z, i) => {
        const was = text(z.was);
        // „Stand August 2026“ — but a document as the stand („Vorlage 26/0839“) stays as it is.
        const stand = text(z.stand);
        const standText = STAND_DATUM.test(stand) ? `Stand ${stand}` : stand;
        return (
          <div key={i} className={cn(KARTE, STAFFEL, "min-w-0 px-3 py-2.5 sm:px-3.5 sm:py-3")} style={staffelStil(i)}>
            <div className="break-words font-display text-xl font-bold tabular-nums tracking-tight sm:text-2xl">
              <ZahlHoch wert={text(z.wert)} />
            </div>
            {was && <div className="mt-0.5 text-meta text-foreground">{was}</div>}
            <div className="mt-1 font-mono text-meta text-muted-foreground">
              <AntwortText text={mitBeleg(standText, z.beleg)} {...belege} />
            </div>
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

/**
 * One station on a rail: dot, the rail down to the next station (grows from
 * the top), content. `art` sets the dot and whether the rail is solid
 * (behind us) or dashed (ahead, „noch nicht“, § 4).
 */
function Schiene({ i, letzte, punkt, gestrichelt, children, className }: {
  i: number; letzte: boolean; punkt: "voll" | "hohl" | "jetzt" | "plan"; gestrichelt?: boolean;
  children: ReactNode; className?: string;
}) {
  return (
    <li className={cn("zeitleiste-auf relative pl-6", !letzte && "pb-3.5", className)} style={stufe(i)}>
      {!letzte && (
        <span aria-hidden style={stufe(i)} className={cn("zeitleiste-schiene absolute bottom-0 left-[4px] top-[14px] w-0",
          gestrichelt ? "border-l-2 border-dashed border-border" : "border-l-2 border-primary/30")} />
      )}
      <span aria-hidden className={cn(
        "absolute left-0 top-[6px] h-2.5 w-2.5 rounded-full border-2 transition-transform duration-tipp ease-out-strong group-hover/zeile:scale-125",
        punkt === "voll" && "border-primary bg-primary",
        punkt === "hohl" && "border-primary/60 bg-card",
        punkt === "jetzt" && "verfahren-jetzt border-primary bg-primary ring-4 ring-primary/15",
        punkt === "plan" && "border-border bg-card")} />
      {children}
    </li>
  );
}

function Zeitleiste({ d, ...belege }: Belege & { d: Daten }) {
  const liste = zeilen(d, "stationen");
  return (
    <ol>
      {liste.map((z, i) => {
        const letzte = i === liste.length - 1;
        return (
          <Schiene key={i} i={i} letzte={letzte} punkt={letzte ? "jetzt" : "hohl"} className="group/zeile">
            <div className="font-mono text-meta tabular-nums text-muted-foreground transition-colors duration-tipp group-hover/zeile:text-primary">
              {text(z.datum)}
            </div>
            <div className="text-lese text-foreground">
              <AntwortText text={mitBeleg(text(z.text), z.beleg)} {...belege} />
            </div>
          </Schiene>
        );
      })}
    </ol>
  );
}

function Tagesordnung({ d, ...belege }: Belege & { d: Daten }) {
  return (
    <ol className="flex flex-col divide-y divide-border/60">
      {zeilen(d, "punkte").map((z, i) => {
        const erg = ergebnisOutcome(z.ergebnis);
        const t = text(z.text);
        return (
          <li key={i} className={cn(STAFFEL, "py-2.5 first:pt-0 last:pb-0")} style={staffelStil(i)}>
            <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
              <span className="min-w-0 font-semibold text-foreground">{text(z.titel)}</span>
              {erg ? <OutcomeBadge outcome={erg} />
                : text(z.ergebnis) && <Chip ton="neutral">{text(z.ergebnis)}</Chip>}
              {text(z.abstimmung) && <span className="text-meta text-muted-foreground">{text(z.abstimmung)}</span>}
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

function Positionen({ d, ...belege }: Belege & { d: Daten }) {
  return (
    <ul className="flex flex-col divide-y divide-border/60">
      {zeilen(d, "positionen").map((z, i) => {
        const wer = text(z.wer);
        const dot = parteiDot(wer);
        const haltung = text(z.haltung);
        const t = text(z.text);
        return (
          <li key={i} className={cn(STAFFEL, "py-2.5 first:pt-0 last:pb-0")} style={staffelStil(i)}>
            <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
              <span aria-hidden className="h-2 w-2 shrink-0 rounded-full"
                style={{ background: dot.bg, boxShadow: dot.ring ? "inset 0 0 0 1px rgba(0,0,0,.15)" : undefined }} />
              <span className="font-bold text-foreground">{wer}</span>
              {haltung && <Chip ton={haltungTon(haltung)}>{haltung}</Chip>}
            </div>
            {t && (
              <div className="mt-0.5 pl-4 text-lese text-foreground">
                <AntwortText text={mitBeleg(t, z.beleg)} {...belege} />
              </div>
            )}
          </li>
        );
      })}
    </ul>
  );
}

function Tabelle({ d, ...belege }: Belege & { d: Daten }) {
  const spalten = (Array.isArray(d.spalten) ? d.spalten : []).map(text);
  const reihen = (Array.isArray(d.zeilen) ? d.zeilen : []).filter(Array.isArray) as unknown[][];
  const rechts = zahlenSpalten(spalten.length, reihen);
  return (
    <div className="min-w-0">
      <div className={cn(KARTE, "overflow-x-auto")}>
        <table className="w-full border-collapse text-sm">
          <thead>
            <tr className="bg-muted/40">{spalten.map((s, i) => (
              <th key={i} className={cn("border-b border-border px-3 py-2 text-meta font-semibold text-muted-foreground",
                rechts[i] ? "text-right" : "text-left")}>{s}</th>
            ))}</tr>
          </thead>
          <tbody>
            {reihen.map((r, i) => (
              // Row highlight under the pointer: an aid for reading across a wide row.
              <tr key={i} className="border-b border-border/60 transition-colors duration-tipp last:border-0 hover:bg-muted/40">
                {spalten.map((_, j) => (
                  <td key={j} className={cn("px-3 py-2 align-top tabular-nums text-foreground",
                    rechts[j] && "whitespace-nowrap text-right")}>{text(r[j])}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {text(d.beleg) && (
        <div className="mt-1 text-meta text-muted-foreground">
          <AntwortText text={mitBeleg("Quelle:", d.beleg)} {...belege} />
        </div>
      )}
    </div>
  );
}

function NaechsteSchritte({ d, ...belege }: Belege & { d: Daten }) {
  return (
    <ul className="flex flex-col gap-2">
      {zeilen(d, "punkte").map((z, i) => {
        const abstand = abstandText(z.datum);
        return (
          <li key={i} className={cn(STAFFEL, "flex gap-3")} style={staffelStil(i)}>
            <div className="w-24 shrink-0 pt-0.5">
              <div className="font-mono text-meta tabular-nums text-muted-foreground">{text(z.datum) || "offen"}</div>
              {abstand && <div className="text-[11px] font-semibold text-primary">{abstand}</div>}
            </div>
            <span className="min-w-0 text-lese text-foreground">
              <AntwortText text={mitBeleg(text(z.text), z.beleg)} {...belege} />
            </span>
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
      <Kicker rechts={rechts}>{text(d.kennung)}</Kicker>
      {text(d.titel) && <div className="mt-0.5 line-clamp-2 text-sm font-semibold text-foreground">{text(d.titel)}</div>}
      {text(d.amt) && <div className="text-meta text-muted-foreground">Federführend: {text(d.amt)}</div>}
      <ol className="mt-3">
        {liste.map((st, i) => {
          const vorbei = aktuell === -1 || i < aktuell;
          const jetzt = i === aktuell;
          return (
            <Schiene key={i} i={i} letzte={i === liste.length - 1}
              gestrichelt={!vorbei}
              punkt={jetzt ? "jetzt" : vorbei && st.status === "erledigt" ? "voll" : vorbei ? "hohl" : "plan"}>
              <div className={cn(jetzt && "-ml-2 -mt-1 rounded-lg bg-primary/[0.06] px-2 py-1.5")}>
                {jetzt && (
                  <div className="font-mono text-[10.5px] font-semibold uppercase tracking-wider text-primary">
                    {st.status === "laeuft" ? "Läuft gerade" : "Als Nächstes"}
                  </div>
                )}
                <StationZeile st={st} />
              </div>
            </Schiene>
          );
        })}
      </ol>
      {text(d.plan) && (
        <Link href={planHref(text(d.plan))}
          className="group mt-3 inline-flex items-center gap-0.5 text-meta font-medium text-primary hover:underline">
          Plan auf der Karte
          <ChevronRight aria-hidden className="h-3.5 w-3.5 transition-transform duration-tipp ease-out-strong group-hover:translate-x-0.5" />
        </Link>
      )}
    </div>
  );
}

function StationZeile({ st }: { st: Station }) {
  const abstand = st.status === "geplant" || st.status === "laeuft" ? abstandText(st.datum) : "";
  const zusatz = [
    st.gremium && st.gremium !== st.schritt ? st.gremium : "",
    st.status === "geplant" ? st.art : "",
    STATUS_TEXT[st.status] ?? "",
    st.oeffentlich === false ? "nicht öffentlich" : "",
  ].filter(Boolean).join(" · ");
  const inhalt = (
    <>
      {st.datum && (
        <div className="flex items-baseline gap-2">
          <span className="font-mono text-meta tabular-nums text-muted-foreground">{datumDe(st.datum)}</span>
          {abstand && <span className="text-[11px] font-semibold text-primary">{abstand}</span>}
        </div>
      )}
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <span className="font-semibold text-foreground">{st.schritt}</span>
        <OutcomeBadge outcome={st.ergebnis} />
        {st.abstimmung && <span className="text-meta text-muted-foreground">{st.abstimmung}</span>}
      </div>
      {zusatz && <div className="text-meta text-muted-foreground">{zusatz}</div>}
      {st.fensterVon && st.fensterBis && (
        <div className="text-meta text-foreground">
          Öffentliche Beteiligung {datumDe(st.fensterVon)} bis {datumDe(st.fensterBis)}
          {st.status === "laeuft" && abstandText(st.fensterBis) && (
            <span className="text-muted-foreground"> · endet {abstandText(st.fensterBis)}</span>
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
  const art = text(d.abstimmung);
  const zaehlung = (Array.isArray(d.zaehlung) ? d.zaehlung : []).map(text).filter(Boolean);
  const antrag = (Array.isArray(d.antrag_von) ? d.antrag_von : []).map(text).filter(Boolean);
  const teil = zeilen(d, "teilabstimmungen");
  return (
    <div className={cn(KARTE, "min-w-0 px-4 py-3.5")}>
      <Kicker>{[text(d.gremium), datumDe(d.datum)].filter(Boolean).join(" · ")}</Kicker>
      <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className="inline-flex animate-pop-in"><OutcomeBadge outcome={outcome(d.ergebnis)} /></span>
        {art && <span className="font-display text-xl font-bold tracking-tight">{art[0].toUpperCase() + art.slice(1)}</span>}
        {zaehlung.length > 0 && <span className="text-meta text-foreground">{zaehlung.join(" · ")}</span>}
      </div>
      <div className="mt-1.5 text-lese text-foreground">
        <AntwortText text={mitBeleg(text(d.titel), String(d.beleg ?? ""))} {...belege} />
      </div>
      {antrag.length > 0 && <div className="text-meta text-muted-foreground">Antrag: {antrag.join(", ")}</div>}
      {teil.length > 0 && (
        <div className="mt-3 border-t border-border/60 pt-2.5">
          <Kicker>Im selben Tagesordnungspunkt</Kicker>
          <ul className="mt-1 flex flex-col">
            {teil.map((z, i) => {
              const zeile = (
                <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 py-1">
                  <span className="min-w-0 text-sm text-foreground">{text(z.titel)}</span>
                  <OutcomeBadge outcome={outcome(z.ergebnis)} />
                  {text(z.abstimmung) && <span className="text-meta text-muted-foreground">{text(z.abstimmung)}</span>}
                </div>
              );
              return (
                <li key={i} className={STAFFEL} style={staffelStil(i)}>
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
