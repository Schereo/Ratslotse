"use client";

/**
 * The deep-research report drawn as blocks (Recherche Plus, `council/report_plan.py`).
 *
 * The model chose the form — verdict, key figures, timeline, agenda, positions,
 * quotes, table — and this component draws each block in the patterns of
 * DESIGNSPRACHE § 5 (outcome badges, timeline rail, party dots, key-fact
 * tiles). Every text runs through `AntwortText`, so citation chips, appendix
 * markers, glossary terms and person badges behave exactly as in the Markdown
 * version; the numbers come from that version (`idToNum`), the headings carry
 * the same anchors as its `## ` lines, so the jump marks keep working.
 */
import { OutcomeBadge } from "@/components/decision-ui";
import { AntwortText, parteiDot } from "@/components/qa-bausteine";
import {
  ergebnisOutcome, haltungTon, mitBeleg, text, urteil, zeilen,
  type Daten, type SichtbarerBaustein, type Ton,
} from "@/lib/bausteine";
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

export function BerichtBausteine({ bausteine, ankerPrefix, ...belege }: Belege & {
  bausteine: SichtbarerBaustein[];
  ankerPrefix?: string;
}) {
  return (
    <div className="flex flex-col gap-4">
      {bausteine.map((b, i) => (
        <section key={i} className="min-w-0" aria-label={b.titel || undefined}>
          {b.titel && (
            <h3 id={ankerPrefix && b.anker !== null ? `${ankerPrefix}-${b.anker}` : undefined}
              className="mb-2 scroll-mt-16 font-display text-lg font-bold tracking-tight">
              {b.titel}
            </h3>
          )}
          <Inhalt b={b} {...belege} />
        </section>
      ))}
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
    case "quotes": return <Zitate d={d} {...belege} />;
    case "table": return <Tabelle d={d} {...belege} />;
    case "next_steps": return <NaechsteSchritte d={d} {...belege} />;
    case "gap":
      return (
        <div className="rounded-xl border border-dashed border-border px-3.5 py-2.5 text-hinweis italic text-muted-foreground">
          <Satz text={text(d.text)} {...belege} />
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

function Chip({ ton, children, gross }: { ton: Ton; children: React.ReactNode; gross?: boolean }) {
  return (
    <span className={cn("inline-flex shrink-0 items-center whitespace-nowrap rounded-full font-semibold",
      gross ? "px-3 py-1 text-sm" : "min-h-6 px-2.5 py-0.5 text-xs", TON[ton])}>
      {children}
    </span>
  );
}

function Urteil({ d, ...belege }: Belege & { d: Daten }) {
  const u = urteil(d.urteil);
  return (
    // On a phone the verdict sits above its sentence — next to it the text got a third of the width.
    <div className="flex flex-col items-start gap-2 sm:flex-row sm:gap-3">
      {u && <Chip ton={u.ton} gross>{u.label}</Chip>}
      <Satz text={text(d.text)} className="min-w-0 flex-1" {...belege} />
    </div>
  );
}

function Kennzahlen({ d, ...belege }: Belege & { d: Daten }) {
  return (
    <div className="grid gap-2 sm:grid-cols-2">
      {zeilen(d, "zahlen").map((z, i) => {
        const was = text(z.was);
        return (
          <div key={i} className="min-w-0 rounded-[10px] bg-muted/60 px-3.5 py-3">
            <div className="font-display text-2xl font-bold tabular-nums tracking-tight">{text(z.wert)}</div>
            {was && <div className="mt-0.5 text-meta text-foreground">{was}</div>}
            <div className="mt-1 font-mono text-meta text-muted-foreground">
              <AntwortText text={mitBeleg(text(z.stand) ? `Stand ${text(z.stand)}` : "", z.beleg)} {...belege} />
            </div>
          </div>
        );
      })}
    </div>
  );
}

function Zeitleiste({ d, ...belege }: Belege & { d: Daten }) {
  const stationen = zeilen(d, "stationen");
  return (
    <ol className="ml-1.5 border-l-2 border-primary/20">
      {stationen.map((z, i) => {
        const letzte = i === stationen.length - 1;
        const t = text(z.text);
        return (
          <li key={i} className="relative pb-3 pl-5 last:pb-0">
            <span aria-hidden className={cn("absolute -left-[6px] top-[7px] h-2.5 w-2.5 rounded-full border-2 border-primary",
              letzte ? "bg-primary ring-4 ring-primary/15" : "bg-card")} />
            <div className="font-mono text-meta tabular-nums text-muted-foreground">{text(z.datum)}</div>
            <div className="text-lese text-foreground">
              <AntwortText text={mitBeleg(t, z.beleg)} {...belege} />
            </div>
          </li>
        );
      })}
    </ol>
  );
}

function Tagesordnung({ d, ...belege }: Belege & { d: Daten }) {
  return (
    <ol className="flex flex-col divide-y divide-border/60">
      {zeilen(d, "punkte").map((z, i) => {
        const outcome = ergebnisOutcome(z.ergebnis);
        const t = text(z.text);
        return (
          <li key={i} className="py-2.5 first:pt-0 last:pb-0">
            <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
              <span className="min-w-0 font-semibold text-foreground">{text(z.titel)}</span>
              {outcome ? <OutcomeBadge outcome={outcome} />
                : text(z.ergebnis) && <Chip ton="neutral">{text(z.ergebnis)}</Chip>}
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
          <li key={i} className="py-2.5 first:pt-0 last:pb-0">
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

function Zitate({ d, ...belege }: Belege & { d: Daten }) {
  return (
    <div className="flex flex-col gap-3">
      {zeilen(d, "zitate").map((z, i) => {
        const wer = [text(z.wer), text(z.datum)].filter(Boolean).join(", ");
        return (
          <figure key={i} className="min-w-0">
            <blockquote className="border-l-2 border-primary/30 pl-3 text-lese italic text-foreground">
              „{text(z.zitat)}“
            </blockquote>
            <figcaption className="mt-1 pl-3 font-mono text-meta text-muted-foreground">
              <AntwortText text={mitBeleg(`— ${wer}`, z.beleg)} {...belege} />
            </figcaption>
          </figure>
        );
      })}
    </div>
  );
}

function Tabelle({ d, ...belege }: Belege & { d: Daten }) {
  const spalten = (Array.isArray(d.spalten) ? d.spalten : []).map(text);
  const reihen = (Array.isArray(d.zeilen) ? d.zeilen : []).filter(Array.isArray) as unknown[][];
  return (
    <div className="min-w-0">
      <div className="overflow-x-auto">
        <table className="w-full border-collapse text-sm">
          <thead>
            <tr>{spalten.map((s, i) => (
              <th key={i} className="border-b border-border px-2 py-1.5 text-left text-meta font-semibold text-muted-foreground">{s}</th>
            ))}</tr>
          </thead>
          <tbody>
            {reihen.map((r, i) => (
              <tr key={i} className="border-b border-border/60 last:border-0">
                {spalten.map((_, j) => (
                  <td key={j} className="px-2 py-1.5 align-top tabular-nums text-foreground">{text(r[j])}</td>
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
    <ul className="flex flex-col gap-1.5">
      {zeilen(d, "punkte").map((z, i) => {
        const t = text(z.text);
        return (
          <li key={i} className="flex gap-3">
            <span className="w-24 shrink-0 pt-0.5 font-mono text-meta tabular-nums text-muted-foreground">
              {text(z.datum) || "offen"}
            </span>
            <span className="min-w-0 text-lese text-foreground">
              <AntwortText text={mitBeleg(t, z.beleg)} {...belege} />
            </span>
          </li>
        );
      })}
    </ul>
  );
}
