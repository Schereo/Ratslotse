"use client";

/** The decisions behind an answer, the cited ones first with their number —
 *  shared by the question page (`council-qa.tsx`) and the question block on
 *  the pages of topics, items and decisions (`frag-den-rat-chat.tsx`). */
import { useMemo, type ReactNode } from "react";
import Link from "next/link";
import { Landmark, MapPin, Sparkles } from "lucide-react";

import { MehrKnopf, QuellenAbschnitt } from "@/components/qa-bausteine";
import { fmtDatum } from "@/lib/qa-belege";
import { sourceHref } from "@/lib/routes";
import type { QaSource } from "@/lib/types";
import { cn } from "@/lib/utils";

export function QuellenBlock({ turn, idToNum, zitierte, showAll, setShowAll, flashId, ankerPrefix, onDazuFragen }: {
  turn: { sources: QaSource[]; qtype?: string | null }; idToNum: Map<number, number>; zitierte: QaSource[];
  showAll: boolean; setShowAll: (fn: (v: boolean) => boolean) => void; flashId: number | null;
  ankerPrefix: string; onDazuFragen?: (title: string) => void;
}) {
  // Der Ausklapper zeigt NUR die noch nicht gelisteten Treffer. Vorher lief
  // `turn.sources` komplett durch: die zitierten standen zweimal da — oben als
  // Pills in Fußnoten-Reihenfolge, unten nochmal in Relevanz-Reihenfolge, also
  // mit „durcheinandergewürfelten" Nummern (Tims Befund 10.08.).
  const weitere = useMemo(
    () => turn.sources.filter((s) => !idToNum.has(s.id)),
    [turn.sources, idToNum]);
  return (
    <QuellenAbschnitt icon={Landmark} titel="Beschlüsse"
      zusatz={zitierte.length > 0 ? `${zitierte.length} zitiert · ${turn.sources.length}` : `${turn.sources.length} gefunden`}>
      {/* Titel, Gremium und Datum bleiben vollständig lesbar — gerade der
          Projektname steht in amtlichen Titeln oft erst am Ende. Eine Stufe
          leiser als bis 11/2026 (16 px fett, je eine eigene Karte): Drei
          zitierte Beschlüsse füllten die halbe Spalte, und darunter sah man
          die Wortbeiträge kaum noch (Tim 08.11.2026). */}
      {zitierte.length > 0 && (
        <div className="-mx-1.5 flex flex-col">
          {zitierte.map((s) => (
            <ZitierterBeschluss key={s.id} s={s} nummer={idToNum.get(s.id)} id={`${ankerPrefix}-${s.id}`}
              fraktion={turn.qtype === "party"} hervor={flashId === s.id} />
          ))}
        </div>
      )}
      {/* Partei-Ehrlichkeit (RG-05). */}
      {turn.qtype === "party" && (
        <p className="mt-2 text-hinweis text-muted-foreground">
          Abstimmungsergebnisse einzelner Fraktionen erfasst das Ratsinformationssystem nicht —
          deshalb zeigt Ratslotse hier bewusst keine Stimm-Grafik.
        </p>
      )}
      {/* Ausklapper: die übrigen Treffer in Relevanz-Reihenfolge, mit Gremium ·
          Datum + Score. */}
      {weitere.length > 0 && (
        <MehrKnopf offen={showAll} anzahl={weitere.length} einheit={zitierte.length > 0 ? "weitere" : "gefunden"}
          onClick={() => setShowAll((v) => !v)} />
      )}
      {/* Wie gesucht wurde („Suchweg: …“), stand bis 23.11.2026 unter den
          Quellen — Tims Entscheidung: braucht niemand. `turn.mode` bleibt im
          Zustand, der Server schickt ihn weiter mit. */}
      {showAll && weitere.length > 0 && (
        <div className="-mx-1.5 mt-2 space-y-0.5">
          {zitierte.length > 0 && (
            <p className="px-1.5 pb-1 text-[12.5px] text-muted-foreground">
              Gefunden und gelesen, in der Antwort aber nicht zitiert:
            </p>
          )}
          <GefundeneBeschluesse sources={weitere} ankerPrefix={ankerPrefix} flashId={flashId} onDazuFragen={onDazuFragen} />
        </div>
      )}
    </QuellenAbschnitt>
  );
}

/** The row of a source: a link, or plain text once the decision is gone. */
export function SourceRow({ s, children, ...rest }: {
  s: QaSource; id?: string; title?: string; className?: string; children: ReactNode;
}) {
  const href = sourceHref(s);
  return href ? <Link href={href} prefetch={false} {...rest}>{children}</Link> : <div {...rest}>{children}</div>;
}

/** One cited decision: its number, the full title, committee and date. */
export function ZitierterBeschluss({ s, nummer, id, fraktion = false, hervor = false }: {
  s: QaSource; nummer?: number; id?: string;
  /** Name the faction behind it (questions about a party). */
  fraktion?: boolean;
  /** The reader points at this number in the text. */
  hervor?: boolean;
}) {
  return (
    <SourceRow s={s} id={id}
      title={`${s.title ?? ""} — ${s.committee} · ${fmtDatum(s.session_date)}`}
      className={cn(
        "flex w-full items-start gap-2.5 rounded-lg px-1.5 py-1.5 text-left transition-[background-color,box-shadow]",
        !s.gone && "hover:bg-muted",
        hervor && "bg-primary/10 ring-1 ring-primary/40",
      )}>
      <span aria-hidden className="mt-px flex h-5 min-w-5 shrink-0 items-center justify-center rounded-md bg-primary px-1 text-[11px] font-bold text-primary-foreground">
        {nummer}
      </span>
      <span className="min-w-0 flex-1">
        <span className="block break-words text-sm font-medium leading-snug">{s.title}</span>
        <span className="mt-0.5 block break-words font-mono text-[11.5px] text-muted-foreground">
          {[s.committee, fmtDatum(s.session_date)].filter(Boolean).join(" · ")}
        </span>
        {fraktion && s.factions && s.factions.length > 0 && (
          <span className="mt-1 inline-block rounded bg-muted px-1.5 text-meta font-medium text-muted-foreground">
            {s.factions[0]}
          </span>
        )}
      </span>
    </SourceRow>
  );
}

/** Decisions that were found and read but not cited, by relevance. */
export function GefundeneBeschluesse({ sources, ankerPrefix, flashId = null, onDazuFragen }: {
  sources: QaSource[]; ankerPrefix: string; flashId?: number | null; onDazuFragen?: (title: string) => void;
}) {
  return (
    <>
      {sources.map((s) => (
        <div key={s.id} id={`${ankerPrefix}-alle-${s.id}`}
          className={cn(
            "group flex w-full items-start gap-2 rounded-lg px-1.5 py-1.5 transition-colors",
            !s.gone && "hover:bg-muted",
            flashId === s.id && "ring-2 ring-primary",
          )}>
          <SourceRow s={s}
            className="flex min-w-0 flex-1 items-baseline gap-2 text-left">
            <span aria-hidden className="mt-[7px] h-1 w-1 shrink-0 self-start rounded-full bg-border" />
            <span className="min-w-0 flex-1">
              <span className="block break-words text-sm font-medium leading-snug">{s.title}</span>
              {/* Die Trefferstärke leise in der Zeile darunter — als eigene
                  Spalte neben dem Titel drückte „Score 96" den Titel
                  zusammen und las sich wie ein Teil davon. */}
              <span className="mt-0.5 block break-words font-mono text-[11.5px] text-muted-foreground">
                {[s.committee, fmtDatum(s.session_date)].filter(Boolean).join(" · ")}
                {typeof s.score === "number" && <> · Treffer {Math.round(s.score * 100)}&thinsp;%</>}
              </span>
              {s.location_matches?.[0] && (
                <span className="mt-1 flex items-center gap-1 text-[11.5px] text-muted-foreground">
                  <MapPin className="h-3 w-3" aria-hidden />
                  Ortsbezug: {s.location_matches[0].name}
                </span>
              )}
            </span>
          </SourceRow>
          {/* 5a/I-08: das Gespräch direkt an einer Quelle weiterführen. */}
          {onDazuFragen && !s.gone && (
            <button type="button" onClick={() => onDazuFragen(s.title ?? "")}
              title="Dazu fragen" aria-label={`Zu „${s.title}" weiterfragen`}
              className="shrink-0 self-center rounded-md p-1 text-muted-foreground opacity-60 transition-opacity hover:bg-background hover:text-primary focus:opacity-100 sm:opacity-0 sm:group-hover:opacity-100">
              <Sparkles className="h-3.5 w-3.5" aria-hidden />
            </button>
          )}
        </div>
      ))}
    </>
  );
}
