"use client";

/* Bausteine eines Tagesordnungspunkts — auf seiner eigenen Seite
   (`app/(app)/council/punkt/`) und beim Mitlesen
   (`app/(app)/council/sitzung/mitlesen/`) dieselben (Plan Sitzungsseite,
   Schritte 4 und 5). */

import Link from "next/link";
import { ArrowRight, ChevronDown, ExternalLink } from "lucide-react";
import { formatDate } from "@/components/ui";
import { OUTCOME_DOT_CLS, OUTCOME_WORD, normalizeParty, partyBrand, voteLabel } from "@/components/decision-ui";
import { FragDenRatChat, type ChatAblage } from "@/components/frag-den-rat-chat";
import { useVorschlagsfragen } from "@/lib/vorschlagsfragen";
import { KiStern } from "@/components/ki-stern";
import { localTodayISO } from "@/lib/live";
import { againOnAgenda, sessionPhase } from "@/lib/session-page";
import { decisionHref, punktHref, sitzungHref } from "@/lib/routes";
import type { ApiAntwort } from "@/lib/vertrag";
import type { DecisionOutcome } from "@/lib/types";
import { cn } from "@/lib/utils";
import { ART_WORT, belegEinklappen, kurzeTitel, ohneDatum, teileListe } from "@/lib/unterlagen";

export type Punkt = ApiAntwort<"/council/session/{ksinr}/item">;

const KICKER = "font-mono text-meta uppercase tracking-[0.06em] text-muted-foreground";

/** Wohin es von hier geht — solange davon noch etwas kommt. */
export function kommendeStationen(p: Punkt, now: Date) {
  const stopps = p.course_item.next_stops ?? [];
  const heute = localTodayISO(now);
  return stopps.some((s) => s.session_date.slice(0, 10) >= heute) ? stopps : [];
}

/** Was hinter dem Punkt liegt: Was „Wie es weitergeht“ schon zeigt, steht hier
 *  nicht noch einmal, und „diese Sitzung“ allein ist keine Vorgeschichte. */
export function bisherigeStationen(p: Punkt, now: Date): Punkt["history"] {
  const kommt = new Set(kommendeStationen(p, now).map((s) => s.ksinr));
  if (!kommt.size) return p.history;
  const bisher = p.history.filter((s) => s.current || !kommt.has(s.ksinr));
  return bisher.length > 1 ? bisher : [];
}

export function Vorgeschichte({ p, stationen = p.history, titel, bare }: {
  p: Punkt; stationen?: Punkt["history"]; titel: string | null; bare?: boolean;
}) {
  // Lag dieselbe Sache unter mehreren Nummern vor („26/0681“ im Ausschuss,
  // „26/0681/1“ im Rat), steht an jeder Station ihre Nummer.
  const mitNummer = stationen.some((s) => s.template_number);
  return (
    <section className={bare ? undefined : "rounded-2xl border border-border bg-card p-5 shadow-sm"}>
      {titel && <h2 className="mb-3 font-display text-base font-semibold text-foreground">{titel}</h2>}
      <ol className="relative space-y-5 border-l-2 border-primary/25 pl-5">
        {stationen.map((s, i) => {
          const o = s.outcome as DecisionOutcome | null;
          return (
            <li key={`${s.ksinr}-${i}`} className="relative">
              <span aria-hidden className={cn("absolute -left-[27px] top-1 h-3 w-3 rounded-full",
                s.current ? "bg-primary" : "border-2 border-primary/50 bg-card")} />
              <p className={cn("text-sm text-muted-foreground", s.current && "text-primary")}>
                <span className={cn("font-semibold tabular-nums", s.current ? "text-primary" : "text-foreground")}>{formatDate(s.session_date)}</span>
                {" · "}{s.committee}{s.current ? " · diese Sitzung" : ""}
                {mitNummer && (s.template_number ?? p.item.template_number)
                  ? ` · Vorlage\u00a0${s.template_number ?? p.item.template_number}` : ""}
              </p>
              {o && (
                <p className="mt-1 flex items-center gap-1.5 text-sm font-semibold text-foreground">
                  <span className={cn("h-2 w-2 rounded-full", OUTCOME_DOT_CLS[o])} aria-hidden />
                  {OUTCOME_WORD[o]}{s.vote ? <span className="font-normal text-muted-foreground"> · {voteLabel(s.vote)}</span> : null}
                </p>
              )}
              {s.text && <p className="mt-1 text-sm text-foreground">{s.text}</p>}
              {s.decision_id != null && (
                <Link href={decisionHref(s.decision_id)} className="mt-1 inline-flex min-h-11 items-center gap-1.5 text-sm font-medium text-primary hover:underline">
                  Zum Beschluss <ArrowRight className="h-4 w-4" aria-hidden /></Link>
              )}
              {!s.current && s.decision_id == null && (
                <Link href={sitzungHref(s.ksinr, [s.item_number])} className="mt-1 inline-flex min-h-11 items-center gap-1.5 text-sm text-primary hover:underline">
                  {s.item_number} in dieser Sitzung <ArrowRight className="h-4 w-4" aria-hidden /></Link>
              )}
            </li>
          );
        })}
      </ol>
    </section>
  );
}

/** Frühere Vorlagen, die der Text dieser Vorlage selbst nennt — keine Suche
 *  nach Ähnlichem (`cited_templates` in `council/store_outlook.py`). */
export function GenannteVorlagen({ p, bare }: { p: Punkt; bare?: boolean }) {
  const liste = p.cited_templates ?? [];
  if (!liste.length) return null;
  return (
    <section aria-labelledby="genannt" className={bare ? cn(p.history.length > 0 && "mt-5") : "rounded-2xl border border-border bg-card p-5 shadow-sm"}>
      <h2 id="genannt" className="font-display text-base font-semibold text-foreground">In der Vorlage genannt</h2>
      <ul className="divide-y divide-border/60">
        {liste.map((v) => {
          const o = v.outcome as DecisionOutcome | null;
          return (
            <li key={v.template_number} className="pt-3 [&:not(:last-child)]:pb-2">
              <p className="text-sm text-muted-foreground">
                <span className="font-semibold tabular-nums text-foreground">{formatDate(v.session_date)}</span>
                {" · "}{v.committee}{" · "}Vorlage{"\u00a0"}{v.template_number}
              </p>
              <p className="mt-1 text-[15px] font-medium leading-snug text-foreground">{v.title}</p>
              {o && (
                <p className="mt-1 flex items-center gap-1.5 text-sm font-semibold text-foreground">
                  <span className={cn("h-2 w-2 rounded-full", OUTCOME_DOT_CLS[o])} aria-hidden />
                  {OUTCOME_WORD[o]}{v.vote ? <span className="font-normal text-muted-foreground"> · {voteLabel(v.vote)}</span> : null}
                </p>
              )}
              <Link href={v.decision_id != null ? decisionHref(v.decision_id) : sitzungHref(v.ksinr, [v.item_number])}
                className="mt-1 inline-flex min-h-11 items-center gap-1.5 text-sm font-medium text-primary hover:underline">
                {v.decision_id != null ? "Zum Beschluss" : `${v.item_number} in dieser Sitzung`} <ArrowRight className="h-4 w-4" aria-hidden />
              </Link>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

type Unterlage = Punkt["documents"][number];
type Inhaltssatz = NonNullable<Punkt["dossier"]>["gists"][number];

const artVon = (d: Unterlage) => ART_WORT[d.doc_type ?? (d.kind === "template" ? "template" : d.kind === "protocol" ? "protocol" : "other")];

/** Eine Zeile der Gegenlese-Liste: Nummer, kurzer Name, Seiten; darunter der
 *  Inhaltssatz. Die ganze Zeile ist der Link (gestreckte Fläche), damit der
 *  KI-Stern am Inhaltssatz bedienbar bleibt. Bis 11/2026 stand jede Unterlage
 *  als eigene gestrichelte Karte da — beim Haushaltsentwurf 31 Karten (Tim,
 *  23.11.2026: „kompakter darstellen“). */
function UnterlageZeile({ d, name, satz, mitArt }: { d: Unterlage; name: string; satz?: Inhaltssatz; mitArt: boolean }) {
  const partei = d.applicants?.[0] ? normalizeParty(d.applicants[0]) : null;
  const brand = partei ? partyBrand(partei) : null;
  const merkmale = [
    mitArt ? artVon(d) : null,
    d.is_scan ? "Scan ohne Textebene" : null,
    d.after_session ? "kam nach dieser Sitzung dazu" : null,
    d.date ? formatDate(d.date) : null,
  ].filter(Boolean);
  return (
    <li className="relative flex items-start gap-3 px-3 py-2.5 hover:bg-accent">
      <span className="mt-0.5 inline-flex h-5 min-w-5 flex-none items-center justify-center rounded-md bg-muted px-1 font-mono text-[11px] font-medium text-muted-foreground">
        {d.list_no ?? "·"}
      </span>
      <span className="min-w-0 flex-1 [overflow-wrap:anywhere]">
        <span className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
          <a href={d.url} target="_blank" rel="noreferrer" title={d.label}
            className="text-[15px] font-medium leading-snug text-foreground after:absolute after:inset-0 focus-visible:outline-none focus-visible:after:ring-2 focus-visible:after:ring-inset focus-visible:after:ring-ring">
            {name}
          </a>
          {d.applicants && d.applicants.length > 0 && (
            <span className="inline-flex items-center gap-1.5 text-meta font-semibold text-foreground">
              {brand && <span aria-hidden className="h-2 w-2 rounded-full" style={{ backgroundColor: brand.bg }} />}
              {d.applicants.join(", ")}
            </span>
          )}
          {merkmale.length > 0 && <span className="text-meta text-muted-foreground">{merkmale.join(" · ")}</span>}
        </span>
        {satz && (
          // Der KI-Stern steht EINMAL an der Überschrift der Liste, nicht in jeder
          // Zeile — 30 Sterne in einer Liste waren Unruhe (Designsprache § KI-Stern).
          <span className="mt-0.5 line-clamp-2 text-meta leading-snug text-muted-foreground" title={satz.text}>
            {satz.text}
          </span>
        )}
      </span>
      <span className="mt-0.5 flex flex-none items-center gap-2 text-meta tabular-nums text-muted-foreground">
        {d.pages ? `${d.pages} S.` : null}
        <ExternalLink className="h-4 w-4" aria-hidden />
      </span>
    </li>
  );
}

/** Ab so vielen Einträgen trägt die Liste Zwischenzeilen je Art („Synopse · 3“)
 *  statt der Art in jeder Zeile. */
const GRUPPIEREN_AB = 6;

/** Eine Liste Unterlagen — gestrichelt gerahmt (extern, Designsprache § 4),
 *  Zeilen getrennt, bei vielen Einträgen nach Art gruppiert. */
function UnterlagenListe({ docs, namen, saetze, className }: {
  docs: Unterlage[]; namen: Map<string, string>; saetze: Map<number, Inhaltssatz>; className?: string;
}) {
  const gruppiert = docs.length >= GRUPPIEREN_AB;
  const zeilen: React.ReactNode[] = [];
  docs.forEach((d, i) => {
    const art = artVon(d);
    if (gruppiert && (i === 0 || artVon(docs[i - 1]) !== art)) {
      let n = 0;
      for (let k = i; k < docs.length && artVon(docs[k]) === art; k++) n++;
      zeilen.push(
        <li key={`gruppe-${i}`} className={cn("bg-muted/40 px-3 pb-1.5 pt-2", KICKER)}>
          {art} · {n}
        </li>);
    }
    zeilen.push(<UnterlageZeile key={d.url} d={d} name={namen.get(d.url) ?? ohneDatum(d.label)} mitArt={!gruppiert}
      satz={d.list_no != null ? saetze.get(d.list_no) : undefined} />);
  });
  return (
    <ul className={cn("divide-y divide-dashed divide-border overflow-hidden rounded-xl border border-dashed border-border", className)}>
      {zeilen}
    </ul>
  );
}

/** Die Gegenlese-Liste (Plan Vorlagen aufbereiten, § 6.1): je Dokument
 *  einmal, mit Nummer, Art, Antragsteller und Seiten — Lesestoff offen,
 *  viel Belegmaterial eingeklappt, Protokolle früherer Stationen zuletzt. */
export function Unterlagen({ p, titel, bare }: { p: Punkt; titel: string | null; bare?: boolean }) {
  const { lesestoff, beleg, protokolle } = teileListe(p.documents);
  const einklappen = belegEinklappen(lesestoff.length, beleg.length);
  // Der Inhaltssatz je Unterlage aus dem Dossier (Plan § 6.1) — über die Nummer
  // der Gegenlese-Liste, die Backend und Belege teilen.
  const saetze = new Map<number, Inhaltssatz>();
  for (const g of p.dossier?.gists ?? []) if (g.list_no != null) saetze.set(g.list_no, g);
  // Kurze Namen über ALLE Unterlagen des Punkts: Was alle Titel teilen, steht
  // nicht in jeder Zeile (der volle Titel bleibt im Tooltip).
  const kurz = kurzeTitel(p.documents.map((d) => d.label));
  const namen = new Map(p.documents.map((d, i) => [d.url, kurz[i]]));
  // Wenig Belegmaterial steht einfach mit in der Liste — in der Reihenfolge
  // des Backends, damit die Nummern aufsteigen.
  const offen = einklappen ? lesestoff : p.documents.filter((d) => d.kind !== "protocol");
  return (
    <section id="unterlagen" className={cn("scroll-mt-24", !bare && "rounded-2xl border border-border bg-card p-5 shadow-sm")}>
      {titel && (
        <h2 className="mb-3 font-display text-base font-semibold text-foreground">
          {titel} <span className="font-sans text-sm font-normal text-muted-foreground">{p.documents.length}</span>
          {saetze.size > 0 && (
            <KiStern className="ml-1" text="Die Sätze unter den Unterlagen sind automatisch aus den Dokumenten erstellt. Verbindlich sind die Dokumente im Ratsinfo." />
          )}
        </h2>
      )}
      {offen.length > 0 && <UnterlagenListe docs={offen} namen={namen} saetze={saetze} />}
      {einklappen && (
        <details className="group mt-3">
          <summary className="flex min-h-11 cursor-pointer list-none items-center gap-2 text-sm font-medium text-foreground">
            <ChevronDown className="h-4 w-4 text-muted-foreground transition-transform group-open:rotate-180" aria-hidden />
            Weitere Unterlagen <span className="text-muted-foreground">{beleg.length}</span>
          </summary>
          <UnterlagenListe docs={beleg} namen={namen} saetze={saetze} className="mt-2" />
        </details>
      )}
      {protokolle.length > 0 && <UnterlagenListe docs={protokolle} namen={namen} saetze={saetze} className="mt-3" />}
    </section>
  );
}

/** „Frag den Rat · zu diesem Punkt": Die Antwort entsteht hier, mit dem Punkt
 *  als Gegenstand (`ksinr` + `top` → `screen.refs`, Plan 3.10) — seit
 *  11.11.2026 direkt auf der Seite (`FragDenRatChat`). Ohne Konto führt eine
 *  Frage wie jeder Frage-Chip zur Anmeldung und danach zur Fragen-Seite. */
export function FragDenRat({ p, ablage }: {
  p: Punkt;
  /** Mitlesen: hebt das Gespräch je Punkt auf (s. `ChatAblage`). */
  ablage?: ChatAblage;
}) {
  const nr = p.item.item_number;
  const hat = (k: string) => p.documents.some((d) => d.kind === k);
  // Die festen Fragen sind nur noch der Rückfall: Passende zu genau diesem
  // Punkt kommen vom Modell (lib/vorschlagsfragen.ts).
  const rueckfall = [
    "Worum geht es dabei in einfachen Worten?",
    p.history.length > 1 ? "Was wurde dazu früher beschlossen?" : null,
    p.course_item.type === "motion" ? "Was sagt die Verwaltung zu diesem Antrag?" : null,
    hat("template") ? "Was kostet das?" : null,
  ].filter((x): x is string => !!x);
  const vorschlaege = useVorschlagsfragen(
    `/council/page-questions?ksinr=${p.ksinr}&nr=${encodeURIComponent(nr)}`, rueckfall);
  const ziel = (q: string) =>
    `/fragen?q=${encodeURIComponent(q)}&chip=1&ksinr=${p.ksinr}&top=${encodeURIComponent(nr)}`;
  const an = p.documents.length;
  return (
    <section aria-labelledby="frag-den-rat" className="rounded-2xl border border-border bg-card shadow-sm">
      <div className="border-b border-border p-4">
        <h2 id="frag-den-rat" className="font-display text-base font-semibold text-foreground">
          Frag den Rat
          <KiStern className="ml-1" text="Automatische Antwort aus den Unterlagen zu diesem Punkt. Kann unvollständig sein — Quellen prüfen." />
        </h2>
        <p className="text-sm text-muted-foreground">
          zu {nr}{an > 0 && ` und ${an === 1 ? "seiner Unterlage" : `seinen ${an} Unterlagen`}`}
        </p>
      </div>
      <FragDenRatChat seite={{ route: "/council/punkt", refs: { ksinr: p.ksinr, item_number: nr } }}
        vorschlaege={vorschlaege} fallbackHref={ziel} platzhalter="Deine Frage zu diesem Punkt …"
        ablage={ablage && { map: ablage, key: nr }} />
    </section>
  );
}

/** Was als Nächstes passiert. Stand, Vorlage und Antragsteller stehen schon im
 *  Kopf der Seite; hier wiederholten sie sich nur (23.12.2026). */
export function WieEsWeitergeht({ p, now }: { p: Punkt; now: Date }) {
  const naechster = p.course_item.next_on_agenda;
  const tag = p.session_date.slice(0, 10);
  const phase = sessionPhase(p, now);
  const ab = p.session_time ? `${p.session_time.slice(0, 5)} Uhr` : null;
  const erst = p.decision_id != null || p.has_protocol ? null
    : phase === "past" ? "Das Protokoll liegt noch nicht vor. Sobald es da ist, steht das Ergebnis hier."
    : phase === "live" ? `Die Sitzung läuft${ab ? ` seit ${ab}` : ""}. Das Ergebnis steht hier, sobald das Protokoll vorliegt.`
    : `Beraten wird ${tag === localTodayISO(now) ? "heute" : `am ${formatDate(tag)}`}${ab ? ` ab ${ab}` : ""}. Das Ergebnis steht hier, sobald das Protokoll vorliegt.`;
  // Sind alle späteren Stationen vorbei, stehen sie in der Vorgeschichte.
  const danach = kommendeStationen(p, now);
  const geplant = danach.some((s) => s.ksinr == null) && p.item.template_number;
  if (!erst && !naechster && !danach.length) return null;
  return (
    <section className="rounded-2xl border border-border bg-card p-4 text-sm shadow-sm" aria-labelledby="wie-weiter">
      <h2 id="wie-weiter" className="font-display text-base font-semibold text-foreground">Wie es weitergeht</h2>
      {erst && <p className="mt-1.5 text-foreground">{erst}</p>}
      {naechster && (
        <p className="mt-1.5 text-foreground">
          <Link href={sitzungHref(naechster.ksinr, [naechster.item_number])} className="textlink">
            Der Punkt {againOnAgenda(naechster, formatDate(naechster.session_date), now)}
          </Link>.
        </p>
      )}
      {danach.length > 0 && (
        <>
          <ol className="relative ml-1.5 mt-3 space-y-3 border-l-2 border-primary/25 pl-5">
            <Station tag={tag} hier>{p.committee} · diese Sitzung</Station>
            {danach.map((s) => (
              <Station key={`${s.committee}|${s.session_date}`} tag={s.session_date}>
                {s.ksinr != null && s.item_number
                  ? <Link href={punktHref(s.ksinr, s.item_number)} className="textlink">{s.committee}</Link>
                  : `${s.committee}${s.public ? "" : ", nichtöffentlich"}`}
              </Station>
            ))}
          </ol>
          {geplant && <p className="mt-3 text-meta text-muted-foreground">Geplant laut Vorlage {p.item.template_number}</p>}
        </>
      )}
    </section>
  );
}

/** Eine Station auf der Linie, ohne Ergebnis — wie in der Vorgeschichte. */
function Station({ tag, hier, children }: { tag: string; hier?: boolean; children: React.ReactNode }) {
  return (
    <li className="relative">
      <span aria-hidden className={cn("absolute -left-[27px] top-1 h-3 w-3 rounded-full",
        hier ? "bg-primary" : "border-2 border-primary/50 bg-card")} />
      <p className={hier ? "text-primary" : "text-muted-foreground"}>
        <span className={cn("font-semibold tabular-nums", hier ? "text-primary" : "text-foreground")}>{formatDate(tag)}</span>
        {" · "}{children}
      </p>
    </li>
  );
}
