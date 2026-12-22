"use client";

/**
 * What stands next to the text of a „Frag den Rat“ answer, besides its
 * sources: the profile above it („Worum geht es?“), the hint that its sources
 * are old, and the block of its question type (history, money, party).
 *
 * Shared by the conversation (`council-qa.tsx`) and the shared answer
 * (`geteilte-antwort.tsx`, app/g) — a shared answer shows the whole answer
 * (Tim, 08.12.2026), and a second copy of these blocks would drift.
 */
import Link from "next/link";
import { useMemo, useRef, useState } from "react";
import { BookOpen, ChevronLeft, ChevronRight, FlaskConical, History, SearchX } from "lucide-react";

import { fmtDatumKurz } from "@/lib/qa-belege";
import { themaHref } from "@/lib/routes";
import type { QaSource } from "@/lib/types";
import { cn } from "@/lib/utils";

export type Steckbrief = { name: string; slug: string; beschreibung: string };
export type AktenStand = {
  latest: string; months: number; level: "fresh" | "quiet" | "old";
  last_session: string | null; next_session: string | null;
};
/** What the question-type block reads of an answer. */
export type BausteinTurn = { qtype?: string | null; timeline?: unknown; sources: QaSource[] };

export const OUTCOME_BADGE: Record<string, string> = {
  accepted: "bg-emerald-500/10 text-emerald-700 dark:text-emerald-400",
  rejected: "bg-signal/10 text-signal-ink",
  postponed: "bg-amber-500/10 text-amber-700 dark:text-amber-400",
  noted: "bg-muted text-muted-foreground",
};
export const OUTCOME_LABEL: Record<string, string> = {
  accepted: "Angenommen", rejected: "Abgelehnt", postponed: "Vertagt",
  noted: "Zur Kenntnis", no_decision: "Kein Beschluss", settled: "Gilt als behandelt",
};

const fmtDatum = (d?: string | null) =>
  d ? new Date(d).toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit", year: "numeric" }) : "";
const fmtEur = (n: number) =>
  n >= 1_000_000 ? `${(n / 1_000_000).toLocaleString("de-DE", { maximumFractionDigits: 1 })} Mio. €`
    : `${Math.round(n).toLocaleString("de-DE")} €`;

/** The cited sources of an answer, in the order of their numbers. */
function zitierteVon(turn: BausteinTurn, idToNum: Map<number, number>): QaSource[] {
  const byId = new Map(turn.sources.map((s) => [s.id, s]));
  return [...idToNum.keys()].map((id) => byId.get(id)).filter(Boolean) as QaSource[];
}

/** Blätter-Pfeile am Steckbrief-Karussell: dasselbe stille Rund wie an der
 *  Vorschlags-Zeile, und wie dort nur für die Maus (`maus:` = pointer fine) —
 *  Touch wischt die Karten selbst. Am Anschlag gedimmt statt versteckt. */
const PFEIL_KNOPF = "hidden maus:flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-border bg-card text-muted-foreground shadow-sm transition-colors hover:bg-muted disabled:pointer-events-none disabled:opacity-40";

/** „Worum geht es?" — Steckbrief zu den in der Frage genannten Objekten.
 *
 *  Die Beschreibungen liegen seit dem Themen-Ausbau in der Datenbank, wurden
 *  von der Frage-Antwort aber nie gezeigt. Echte Nutzerfragen wie „Was ist die
 *  GSG, was macht sie?" beantworten Beschlüsse schlecht — sie dokumentieren
 *  Entscheidungen, nicht Hintergrund. Der Baustein steht deshalb ÜBER der
 *  Antwort: erst wissen, worum es geht, dann was beschlossen wurde. */
export function SteckbriefBaustein({ steckbriefe }: {
  steckbriefe: Steckbrief[];
}) {
  const [offen, setOffen] = useState<string | null>(null);
  const [aktiv, setAktiv] = useState(0);
  const spur = useRef<HTMLDivElement>(null);
  const liste = steckbriefe.slice(0, 3);
  if (liste.length === 0) return null;

  // Ein Steckbrief bleibt eine Karte — erst ab zwei wird gewischt (Tims
  // Wunsch 15.08.: zwei Kästen untereinander schoben die eigentliche Antwort
  // aus dem Bild, bevor man sie gelesen hatte).
  const karussell = liste.length > 1;

  const springeZu = (i: number) => spur.current?.scrollTo({
    left: i * (spur.current?.clientWidth || 0), behavior: "smooth",
  });
  // Vom Ist-Scrollstand aus rechnen, nicht vom `aktiv`-State: Der hinkt
  // während der smooth-Animation hinterher, ein schneller Doppelklick
  // landete sonst wieder auf derselben Karte.
  const blaettern = (richtung: -1 | 1) => {
    const el = spur.current;
    if (!el) return;
    const page = Math.round(el.scrollLeft / Math.max(el.clientWidth, 1));
    springeZu(Math.min(Math.max(page + richtung, 0), liste.length - 1));
  };

  return (
    <div className="flex flex-col gap-1.5">
      <div
        ref={spur}
        onScroll={karussell ? (e) => {
          const el = e.currentTarget;
          setAktiv(Math.round(el.scrollLeft / Math.max(el.clientWidth, 1)));
        } : undefined}
        className={cn(
          "flex",
          karussell
            // snap-Punkte statt freiem Scrollen: Eine halbe Karte am Rand
            // sieht nach Fehler aus, nicht nach „da kommt noch was".
            ? "snap-x snap-mandatory gap-2.5 overflow-x-auto scrollbar-none -mx-1 px-1"
            : "flex-col",
        )}
      >
        {liste.map((s) => {
          const lang = s.beschreibung.length > 180;
          const auf = offen === s.slug;
          return (
            <div key={s.slug}
              className={cn(
                "rounded-xl border border-border bg-muted/30 px-3.5 py-2.5",
                karussell && "w-full shrink-0 snap-start",
              )}
            >
              <p className="flex items-center gap-1.5 font-mono text-[10px] font-medium uppercase tracking-[0.12em] text-muted-foreground">
                <BookOpen className="h-3.5 w-3.5" aria-hidden /> Worum geht es?
              </p>
              {/* Leserolle `quelle` (16), eine Stufe unter der Antwort (17):
                  Bis 10/2026 stand hier 13 px — „ziemlich klein“ (Tim). Die
                  Karte ist Inhalt, kein Hinweis; DESIGNSPRACHE § 3. */}
              <p className="mt-1.5 text-quelle text-foreground">
                <strong className="font-semibold">{s.name}:</strong>{" "}
                {auf || !lang ? s.beschreibung : `${s.beschreibung.slice(0, 180).trimEnd()} …`}
              </p>
              <div className="mt-1 flex items-center gap-3">
                {lang && (
                  <button type="button" onClick={() => setOffen(auf ? null : s.slug)}
                    className="text-meta font-medium text-primary hover:underline">
                    {auf ? "Weniger" : "Mehr"}
                  </button>
                )}
                {/* Bis 10/2026 „/council/entity?slug=…" — die Seite gab es nie,
                    der Link lief in eine 404. Gefunden von tests/test_interne_links.py. */}
                <Link href={themaHref(s.slug)}
                  className="text-meta font-medium text-primary hover:underline">
                  Alle Beschlüsse dazu
                </Link>
              </div>
            </div>
          );
        })}
      </div>
      {karussell && (
        /* Touch wischt, die Punkte zeigen die Position — ihre Klickfläche ist
           24 px hoch, nur der sichtbare Punkt bleibt zierlich. Für die Maus
           stehen Pfeile daneben (gleiches Muster wie an der Vorschlags-Zeile):
           Horizontal-Scrollen hat am Desktop keine natürliche Geste, und die
           Punkte allein waren dort zu kleine Ziele (Tims Befund 19.08.). Die
           Pfeile werden am Rand nur gedimmt, nicht ausgeblendet — sonst
           verschöbe sich der Indikator unter dem Zeiger. */
        <div className="flex items-center justify-center gap-2">
          <button type="button" aria-label="Vorheriger Steckbrief"
            disabled={aktiv <= 0} onClick={() => blaettern(-1)}
            className={PFEIL_KNOPF}>
            <ChevronLeft className="h-3.5 w-3.5" aria-hidden />
          </button>
          <div className="flex items-center" role="tablist"
               aria-label={`${liste.length} Steckbriefe`}>
            {liste.map((s, i) => (
              <button
                key={s.slug}
                type="button"
                role="tab"
                aria-selected={i === aktiv}
                aria-label={s.name}
                onClick={() => springeZu(i)}
                className="group flex h-6 items-center px-[3px]"
              >
                <span
                  aria-hidden
                  className={cn(
                    "h-1.5 rounded-full transition-[width,background-color] duration-200",
                    i === aktiv
                      ? "w-4 bg-primary"
                      : "w-1.5 bg-muted-foreground/30 group-hover:bg-muted-foreground/55",
                  )}
                />
              </button>
            ))}
          </div>
          <button type="button" aria-label="Nächster Steckbrief"
            disabled={aktiv >= liste.length - 1} onClick={() => blaettern(1)}
            className={PFEIL_KNOPF}>
            <ChevronRight className="h-3.5 w-3.5" aria-hidden />
          </button>
        </div>
      )}
    </div>
  );
}

/** Ehrlichkeits-Hinweis bei ALTEM Stand — das Gegenstück zur dünnen Beleglage.
 *
 *  Dort sind es zu wenige Belege, hier sind es alte: Zu Neu-Donnerschwee endet
 *  die Aktenlage 2021/2023, die Antwort erzählte trotzdem im Präsens vom
 *  „geplanten" Wohnquartier (echte Nutzerfrage, 21.09.2026). Die Daten stehen
 *  ohnehin an jeder Quelle — dieser Satz sagt, was sie zusammen bedeuten.
 *
 *  Der Satz spricht ausdrücklich über die ANTWORT („die jüngste Quelle dieser
 *  Antwort"), nicht über den Rat. Der Wert kommt seit dem Nachtrag aus den
 *  ZITIERTEN Beschlüssen; ein „seit über vier Jahren hat der Rat dazu nichts
 *  entschieden" wäre damit zu weit gegriffen — im Bestand kann sehr wohl ein
 *  jüngerer Beschluss liegen, den diese Antwort nur nicht zitiert.
 *
 *  Kein Ausweg-Knopf: Eine gründlichere Recherche findet keine Beschlüsse, die
 *  es nicht gibt. */
export function AlterStand({ stand }: { stand: AktenStand }) {
  const jahre = Math.floor(stand.months / 12);
  const dauer = jahre >= 1
    ? `${jahre === 1 ? "einem Jahr" : `${jahre} Jahren`}`
    : `${stand.months} Monaten`;
  return (
    <p className="flex items-start gap-2 rounded-xl border border-border bg-card px-3.5 py-3 text-[12.5px] leading-relaxed text-muted-foreground">
      <History className="mt-0.5 h-3.5 w-3.5 shrink-0 text-signal-ink" aria-hidden />
      <span>
        Ältere Aktenlage: Die jüngste Quelle dieser Antwort ist vom{" "}
        <strong className="font-medium text-foreground">{fmtDatum(stand.latest)}</strong>{" "}
        — über {dauer} alt.
      </span>
    </p>
  );
}

/** Ehrlichkeits-Hinweis bei dünner Beleglage.
 *
 *  Das einzige begründete 👎 („Falschinfo", Giftmüll am Fliegerhorst) traf eine
 *  Frage mit genau dieser Signatur: wenige, schwache Treffer — und trotzdem eine
 *  Antwort im selbstbewussten Ton. Der Hinweis sagt es offen und bietet den
 *  Ausweg an, der hier wirklich hilft (die Recherche liest auch Anlagen und
 *  Protokolle). */
export function DuenneBeleglage({ onGruendlich, mitSteckbrief }: {
  onGruendlich?: () => void; mitSteckbrief?: boolean;
}) {
  return (
    <div className="rounded-xl border border-border bg-card px-3.5 py-3">
      <p className="flex items-start gap-2 text-[12.5px] leading-relaxed text-muted-foreground">
        <SearchX className="mt-0.5 h-3.5 w-3.5 shrink-0 text-signal-ink" aria-hidden />
        <span>
          {mitSteckbrief
            /* Mit Steckbrief ist die EINORDNUNG belegt, nur die Beschlusslage
               dünn — dann wäre ein pauschales „mit Vorsicht" schlicht falsch. */
            ? "Der Rat hat zu dieser Frage wenig entschieden — die Einordnung oben stammt aus den Ratsunterlagen, die Beschlusslage darunter ist dünn."
            : "Zu dieser Frage habe ich nur wenige passende Beschlüsse gefunden. Die Antwort kann deshalb unsicher sein — prüfe bitte die Quellen."}
        </span>
      </p>
      {onGruendlich && (
        <button type="button" onClick={onGruendlich}
          className="mt-2 inline-flex items-center gap-1.5 rounded-[10px] border border-border bg-card px-3 py-1.5 text-xs font-medium transition-colors hover:bg-muted">
          <FlaskConical className="h-3 w-3" aria-hidden /> Gründlich recherchieren
        </button>
      )}
    </div>
  );
}

/* ---------------------- Fragetyp-Bausteine (RG-03/04) --------------------- */

/** Hat diese Antwort einen Fragetyp-Baustein — und welchen? Dieselben
 *  Bedingungen, unter denen `Baustein` etwas zeichnet: Die Liste „Mehr dazu“
 *  bietet nur an, was es gibt. */
export function bausteinArt(turn: BausteinTurn, zitierte: QaSource[]): "history" | "money" | "party" | null {
  if (turn.qtype === "history") {
    // Ein Zeitstrahl braucht ZEIT: Mindestens zwei verschiedene Sitzungstermine —
    // fünf Beschlüsse derselben Ratssitzung („Was wurde am 01.06. beschlossen?")
    // sind eine Aufzählung, kein Verlauf (Tims Befund 09.08.). Und liegt die
    // Akte-Zeitleiste vor, erzählt sie den Verlauf vollständiger — zwei
    // Zeitstrahlen untereinander wären derselbe Verlauf zweimal.
    const termine = new Set(zitierte.map((s) => s.session_date).filter(Boolean));
    return !turn.timeline && zitierte.length >= 2 && termine.size >= 2 ? "history" : null;
  }
  if (turn.qtype === "money") return zitierte.some((s) => (s.amount_eur ?? 0) > 0) ? "money" : null;
  if (turn.qtype === "party") return turn.sources.some((s) => (s.factions?.length ?? 0) > 0) ? "party" : null;
  return null;
}

export function Baustein({ turn, idToNum, onJump }: {
  turn: BausteinTurn; idToNum: Map<number, number>; onJump: (id: number) => void;
}) {
  const zitierteQuellen = useMemo(() => zitierteVon(turn, idToNum), [turn, idToNum]);

  const art = bausteinArt(turn, zitierteQuellen);
  if (art === "history") {
    const stationen = [...zitierteQuellen].sort((a, b) => (a.session_date ?? "").localeCompare(b.session_date ?? ""));
    return (
      <div className="rounded-xl border border-border bg-card p-3.5">
        <div className="flex flex-col">
          {stationen.map((s, i) => {
            const letzte = i === stationen.length - 1;
            return (
              <div key={s.id} className="relative flex gap-3 pb-3.5 last:pb-0">
                <div className="flex w-4 shrink-0 flex-col items-center">
                  <span className={cn(
                    "mt-1 h-2.5 w-2.5 shrink-0 rounded-full border-2",
                    letzte ? "border-primary bg-primary shadow-[0_0_0_3px_hsl(var(--primary)/0.15)]" : "border-primary/45 bg-card",
                  )} />
                  {!letzte && <span className="mt-1 w-0.5 flex-1 rounded-full bg-border" />}
                </div>
                <div className={cn("min-w-0 flex-1", letzte && "rounded-[10px] bg-primary/[0.06] p-2")}>
                  {letzte && (
                    <p className="font-mono text-[9px] font-bold uppercase tracking-[0.14em] text-primary">Aktueller Stand</p>
                  )}
                  <p className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
                    <span className="font-mono text-[10px] uppercase tracking-wide text-muted-foreground">
                      {fmtDatum(s.session_date)} · {s.committee}
                    </span>
                    {s.outcome && (
                      <span className={cn("rounded px-1.5 py-px text-[9.5px] font-semibold", OUTCOME_BADGE[s.outcome] ?? "bg-muted text-muted-foreground")}>
                        {OUTCOME_LABEL[s.outcome] ?? s.outcome}
                      </span>
                    )}
                  </p>
                  <p className="mt-0.5 text-[12.5px] font-semibold leading-snug">
                    {s.title}
                    <button type="button" onClick={() => onJump(s.id)} aria-label={`Quelle ${idToNum.get(s.id)} anzeigen`}
                      className="ml-1 inline-flex h-4 min-w-4 -translate-y-[2px] items-center justify-center rounded bg-primary/10 px-1 align-baseline text-[10px] font-semibold leading-none text-primary hover:bg-primary/20">
                      {idToNum.get(s.id)}
                    </button>
                  </p>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    );
  }

  if (art === "money") {
    const mitBetrag = zitierteQuellen.filter((s) => (s.amount_eur ?? 0) > 0);
    const max = Math.max(...mitBetrag.map((s) => s.amount_eur ?? 0));
    const gross = mitBetrag[0];
    // Kostenentwicklung (10.08.26): Beträge mit Datum, chronologisch — als
    // ehrliche ZEITREIHE ohne Steigerungs-Behauptung. Ein „von X auf Y"-Delta
    // gibt es NUR innerhalb derselben Vorlagen-Familie (Revisions-Suffix
    // gestrippt) — Beträge verschiedener Vorlagen können verschiedene Dinge
    // messen (Planungskosten vs. Gesamtkosten), da wäre ein Pfeil gelogen.
    const basis = (nr: string | null | undefined) => (nr ?? "").replace(/-\d+$/, "");
    const zeitreihe = mitBetrag
      .filter((s) => s.session_date)
      .sort((a, b) => a.session_date.localeCompare(b.session_date));
    const termineGeld = new Set(zeitreihe.map((s) => s.session_date));
    const familien = new Map<string, typeof zeitreihe>();
    for (const s of zeitreihe) {
      const b = basis(s.template_number);
      if (!b) continue;
      familien.set(b, [...(familien.get(b) ?? []), s]);
    }
    const delta = [...familien.values()]
      .filter((f) => f.length >= 2 && f[0].amount_eur !== f[f.length - 1].amount_eur)
      .sort((a, b) => (b[b.length - 1].amount_eur ?? 0) - (a[a.length - 1].amount_eur ?? 0))[0];
    return (
      <div className="rounded-xl border border-border bg-card p-3.5">
        <p className="font-mono text-[10px] uppercase tracking-[0.12em] text-muted-foreground">Aus den zitierten Beschlüssen</p>
        <p className="mt-1 flex items-baseline gap-1.5">
          <span className="text-[26px] font-bold tabular-nums tracking-tight sm:text-[28px]">{fmtEur(gross.amount_eur ?? 0)}</span>
          <FussnotenChip id={gross.id} idToNum={idToNum} onJump={onJump} />
        </p>
        <p className="max-w-full truncate text-[11.5px] text-muted-foreground">{gross.title}</p>
        {delta && (
          <p className="mt-2 flex flex-wrap items-center gap-x-1.5 gap-y-0.5 rounded-lg bg-primary/[0.06] px-2.5 py-1.5 text-[12px]">
            <span className="font-medium">Entwicklung derselben Vorlage:</span>
            <span className="tabular-nums">{fmtEur(delta[0].amount_eur ?? 0)}</span>
            <span className="text-muted-foreground">({fmtDatumKurz(delta[0].session_date)})</span>
            <span aria-hidden>→</span>
            <span className="font-semibold tabular-nums">{fmtEur(delta[delta.length - 1].amount_eur ?? 0)}</span>
            <span className="text-muted-foreground">({fmtDatumKurz(delta[delta.length - 1].session_date)})</span>
            <FussnotenChip id={delta[0].id} idToNum={idToNum} onJump={onJump} />
            <FussnotenChip id={delta[delta.length - 1].id} idToNum={idToNum} onJump={onJump} />
          </p>
        )}
        {zeitreihe.length >= 2 && termineGeld.size >= 2 ? (
          <div className="mt-2.5 flex flex-col gap-1.5">
            <p className="font-mono text-[9px] uppercase tracking-[0.12em] text-muted-foreground">Beträge im Zeitverlauf</p>
            {zeitreihe.slice(-5).map((s) => (
              <div key={s.id} className="flex items-center gap-2">
                <span className="w-[64px] shrink-0 font-mono text-[10px] text-muted-foreground">{fmtDatumKurz(s.session_date)}</span>
                <span className="h-1.5 flex-1 overflow-hidden rounded-full bg-primary/[0.12]">
                  <span className="block h-full rounded-full bg-primary" style={{ width: `${Math.max(6, Math.round(((s.amount_eur ?? 0) / max) * 100))}%` }} />
                </span>
                <span className="shrink-0 text-[12px] font-semibold tabular-nums">{fmtEur(s.amount_eur ?? 0)}</span>
                <FussnotenChip id={s.id} idToNum={idToNum} onJump={onJump} />
              </div>
            ))}
          </div>
        ) : mitBetrag.length > 1 && (
          <div className="mt-2.5 flex flex-col gap-1.5">
            {mitBetrag.slice(1, 4).map((s) => (
              <div key={s.id} className="flex items-center gap-2">
                <span className="w-[110px] shrink-0 truncate text-[11px] text-muted-foreground sm:w-[130px]">{s.title}</span>
                <span className="h-1.5 flex-1 overflow-hidden rounded-full bg-primary/[0.12]">
                  <span className="block h-full rounded-full bg-primary" style={{ width: `${Math.max(6, Math.round(((s.amount_eur ?? 0) / max) * 100))}%` }} />
                </span>
                <span className="shrink-0 text-[12px] font-semibold tabular-nums">{fmtEur(s.amount_eur ?? 0)}</span>
                <FussnotenChip id={s.id} idToNum={idToNum} onJump={onJump} />
              </div>
            ))}
          </div>
        )}
      </div>
    );
  }

  if (art === "party") {
    const zaehler = new Map<string, number>();
    for (const s of turn.sources) for (const f of s.factions ?? []) zaehler.set(f, (zaehler.get(f) ?? 0) + 1);
    const dominant = [...zaehler.entries()].sort((a, b) => b[1] - a[1])[0];
    if (!dominant) return null;
    const zitiertMit = zitierteQuellen.filter((s) => (s.factions ?? []).includes(dominant[0])).length;
    return (
      <div className="flex items-center gap-2 rounded-[10px] border border-border bg-card px-3 py-2 text-[12.5px]">
        <span aria-hidden className="h-2 w-2 shrink-0 rounded-full bg-signal" />
        <span className="min-w-0 flex-1">
          Anträge der {dominant[0]}-Fraktion zu diesem Thema: <strong>{dominant[1]}</strong>
          {zitiertMit > 0 ? <span className="text-muted-foreground"> · {zitiertMit} zitiert</span> : null}
        </span>
      </div>
    );
  }

  return null;
}

function FussnotenChip({ id, idToNum, onJump }: {
  id: number; idToNum: Map<number, number>; onJump: (id: number) => void;
}) {
  if (!idToNum.has(id)) return null;
  return (
    <button type="button" onClick={() => onJump(id)} aria-label={`Quelle ${idToNum.get(id)} anzeigen`}
      className="inline-flex h-4 min-w-4 items-center justify-center rounded bg-primary/10 px-1 text-[10px] font-semibold leading-none text-primary hover:bg-primary/20">
      {idToNum.get(id)}
    </button>
  );
}
