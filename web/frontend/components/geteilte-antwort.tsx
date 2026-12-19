"use client";

/**
 * The body of a shared answer (app/g): everything the conversation shows
 * under the question, in the same order and with the same building blocks —
 * Tim, 08.12.2026: „die ganze antwort sollte geteilt werden". Until then the
 * page drew the text, the parties, the rules card and the sources; chart,
 * key facts, history, agenda, outlook, „Ältere Aktenlage“, profiles, map,
 * question-type block, the reading aids of a table and the blocks of a
 * research report were missing.
 *
 * Everything comes from the server's copy of the answer
 * (`_antwort_festhalten` → `qa_share_lesen`); this only draws it. A citation
 * chip jumps to its row in „Beschlüsse“ further down.
 */
import Link from "next/link";
import dynamic from "next/dynamic";
import { useMemo, useState } from "react";
import { Landmark } from "lucide-react";

import { AkteZeitleiste, type AkteZeitleisteDaten } from "@/components/akte-zeitleiste";
import {
  AlterStand, Baustein, DuenneBeleglage, OUTCOME_BADGE, OUTCOME_LABEL, SteckbriefBaustein,
  type AktenStand, type Steckbrief,
} from "@/components/antwort-beilagen";
import { BerichtBausteine } from "@/components/bericht-bausteine";
import { WieEsWeitergeht, type Planung } from "@/components/deep-recherche";
import { KeyFactsCard, type KeyFacts } from "@/components/key-facts";
import {
  AnlagenBlock, AntwortText, DebattenBlock, GrafikKarte, MehrKnopf, ParteienListe, PresseBlock,
  QuellenAbschnitt, RulesOfProcedureBlock, TagesordnungBlock,
  type AnlagenHinweis, type DebattenHinweis, type ParteiMeinung, type PresseHinweis, type QaGrafik,
  type RulesOfProcedureCard, type SitzungsInfo,
} from "@/components/qa-bausteine";
import type { QaOrtPin } from "@/components/qa-orte-karte";
import { sichtbareBausteine, type BerichtBaustein } from "@/lib/bausteine";
import { anlagenBuchstaben } from "@/lib/qa-belege";
import type { QaSource } from "@/lib/types";
import { cn } from "@/lib/utils";

const QaOrteKarte = dynamic(() => import("@/components/qa-orte-karte"), { ssr: false });

/** `GET /api/council/qa-share/{token}` — older shares lack the newer fields. */
export type GeteilteAntwortDaten = {
  question: string; answer: string; sources: QaSource[]; created: string;
  debates?: DebattenHinweis[]; press_releases?: PresseHinweis[];
  attachments?: AnlagenHinweis[]; parties?: ParteiMeinung[];
  rules_of_procedure?: RulesOfProcedureCard | null;
  chart?: QaGrafik | null;
  more_sources?: QaSource[];
  qtype?: string | null;
  evidence_level?: string | null;
  planning_procedures?: Planung[];
  sessions?: SitzungsInfo[];
  records_state?: AktenStand | null;
  timeline?: AkteZeitleisteDaten | null;
  key_facts?: KeyFacts | null;
  steckbriefe?: Steckbrief[];
  research?: boolean;
  bausteine?: BerichtBaustein[];
  table_analysis?: unknown[] | null;
};

const fmtDatum = (d?: string | null) =>
  d ? new Date(d).toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit", year: "numeric" }) : "";

export function GeteilteAntwort({ share }: { share: GeteilteAntwortDaten }) {
  // The stored sources are the cited ones, in the order of their numbers.
  const idToNum = useMemo(() => new Map(share.sources.map((q, i) => [q.id, i + 1] as const)),
    [share.sources]);
  const anlBuchstaben = useMemo(() => anlagenBuchstaben(share.answer, share.attachments),
    [share.answer, share.attachments]);
  const springe = (id: number) => {
    const nr = idToNum.get(id);
    if (nr) document.getElementById(`source-${nr}`)?.scrollIntoView({ behavior: "smooth", block: "center" });
  };
  const bausteine = useMemo(
    () => (share.research ? sichtbareBausteine(share.bausteine) : []),
    [share.research, share.bausteine]);
  // Pins of the cited sources — the same coordinate once (as in the conversation).
  const ortsPins = useMemo<QaOrtPin[]>(() => {
    const gesehen = new Set<string>();
    const pins: QaOrtPin[] = [];
    for (const s of share.sources) {
      if (s.lat == null || s.lon == null) continue;
      const key = `${s.lat.toFixed(4)},${s.lon.toFixed(4)}`;
      if (gesehen.has(key)) continue;
      gesehen.add(key);
      pins.push({ id: s.id, nummer: idToNum.get(s.id) ?? 0, name: s.ort_name ?? s.title ?? "", lat: s.lat, lon: s.lon });
    }
    return pins;
  }, [share.sources, idToNum]);
  const steckbriefe = share.steckbriefe ?? [];

  return (
    <div className="mt-4 flex flex-col gap-3.5">
      {/* „Worum geht es?" über der Antwort: erst wissen, worum es geht. */}
      {steckbriefe.length > 0 && <SteckbriefBaustein steckbriefe={steckbriefe} />}

      {bausteine.length > 0 ? (
        <BerichtBausteine bausteine={bausteine} idToNum={idToNum} onJump={springe}
          anlBuchstaben={anlBuchstaben} />
      ) : (
        <div className="whitespace-pre-wrap text-lese text-foreground">
          <AntwortText text={share.answer} idToNum={idToNum} onJump={springe}
            anlBuchstaben={anlBuchstaben} anlageHref={(nr) => `#anlage-${nr}`}
            berichtKoepfe={share.research} tabellenHilfen={share.table_analysis} />
        </div>
      )}

      {share.records_state?.level === "old" && <AlterStand stand={share.records_state} />}
      {share.evidence_level === "duenn" && !share.research && (
        <DuenneBeleglage mitSteckbrief={steckbriefe.length > 0} />
      )}
      {share.key_facts && <KeyFactsCard facts={share.key_facts} idToNum={idToNum} onJump={springe} />}
      {(share.sessions?.length ?? 0) > 0 && <TagesordnungBlock sessions={share.sessions ?? []} />}
      {/* RG-09: Die verdichteten Fraktions-Positionen gehören zur Antwort. */}
      {(share.parties?.length ?? 0) >= 2 && <ParteienListe parties={share.parties ?? []} />}
      {share.chart && <GrafikKarte chart={share.chart} />}
      {share.timeline && <AkteZeitleiste daten={share.timeline} idToNum={idToNum} onJump={springe} />}
      <Baustein turn={{ qtype: share.qtype, timeline: share.timeline, sources: share.sources }}
        idToNum={idToNum} onJump={springe} />
      {(share.planning_procedures?.length ?? 0) > 0 && (
        <WieEsWeitergeht planning_procedures={share.planning_procedures ?? []} />
      )}
      {ortsPins.length > 0 && (
        <div className="overflow-hidden rounded-xl border border-border print:hidden">
          <QaOrteKarte pins={ortsPins} onPin={springe} />
          <p className="border-t border-border bg-muted/30 px-3 py-1.5 text-[11px] text-muted-foreground">
            {ortsPins.length === 1 ? "1 Ort" : `${ortsPins.length} Orte`} aus den zitierten Beschlüssen
          </p>
        </div>
      )}

      {/* Für eine Verfahrensfrage IST die Geschäftsordnung der Beleg — wie im
          Gespräch vor den Beschlüssen, die nur Beispiele sind. */}
      {share.rules_of_procedure && (
        <div className="mt-2.5"><RulesOfProcedureBlock card={share.rules_of_procedure} /></div>
      )}
      <GeteilteQuellen share={share} idToNum={idToNum} />
      {/* Dieselben Belege-Bausteine wie im Gespräch (Debatten, Anlagen,
          Presse) — Externes gestrichelt gerahmt. */}
      {(share.debates?.length ?? 0) > 0 && <DebattenBlock debates={share.debates ?? []} />}
      {(share.attachments?.length ?? 0) > 0 && (
        <AnlagenBlock attachments={share.attachments ?? []} ankerPrefix="anlage" buchstaben={anlBuchstaben} />
      )}
      {(share.press_releases?.length ?? 0) > 0 && <PresseBlock press_releases={share.press_releases ?? []} />}
    </div>
  );
}

/** „Beschlüsse“ wie im Gespräch: die zitierten mit ihrer Nummer, darunter
 *  aufklappbar die übrigen Treffer. */
function GeteilteQuellen({ share, idToNum }: { share: GeteilteAntwortDaten; idToNum: Map<number, number> }) {
  const [alle, setAlle] = useState(false);
  const weitere = share.more_sources ?? [];
  if (share.sources.length === 0 && weitere.length === 0) return null;
  const gesamt = share.sources.length + weitere.length;
  return (
    <QuellenAbschnitt icon={Landmark} titel="Beschlüsse" className="mt-1"
      zusatz={share.sources.length > 0 ? `${share.sources.length} zitiert · ${gesamt}` : `${gesamt} gefunden`}>
      {share.sources.length > 0 && (
        <ol className="-mx-1.5 flex flex-col">
          {share.sources.map((q) => (
            <li key={q.id} id={`source-${idToNum.get(q.id)}`} className="scroll-mt-20">
              <QuellenZeile q={q} nummer={idToNum.get(q.id)} />
            </li>
          ))}
        </ol>
      )}
      {weitere.length > 0 && (
        <MehrKnopf offen={alle} anzahl={weitere.length} einheit={share.sources.length > 0 ? "weitere" : "gefunden"}
          onClick={() => setAlle((v) => !v)} />
      )}
      {alle && weitere.length > 0 && (
        <div className="-mx-1.5 mt-2">
          {share.sources.length > 0 && (
            <p className="px-1.5 pb-1 text-[12.5px] text-muted-foreground">
              Gefunden und gelesen, in der Antwort aber nicht zitiert:
            </p>
          )}
          {weitere.map((q) => <QuellenZeile key={q.id} q={q} />)}
        </div>
      )}
    </QuellenAbschnitt>
  );
}

function QuellenZeile({ q, nummer }: { q: QaSource; nummer?: number }) {
  return (
    <Link href={`/council/decision?id=${q.id}`}
      className="flex w-full items-start gap-2.5 rounded-lg px-1.5 py-1.5 transition-colors hover:bg-muted">
      {nummer != null ? (
        <span aria-hidden className="mt-px flex h-5 min-w-5 shrink-0 items-center justify-center rounded-md bg-primary px-1 text-[11px] font-bold text-primary-foreground">
          {nummer}
        </span>
      ) : (
        <span aria-hidden className="mt-[7px] h-1.5 w-1.5 shrink-0 rounded-full bg-muted-foreground/40" />
      )}
      <span className="min-w-0 flex-1">
        <span className="block break-words text-sm font-medium leading-snug">{q.title}</span>
        <span className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 font-mono text-[11.5px] text-muted-foreground">
          {[q.committee, fmtDatum(q.session_date)].filter(Boolean).join(" · ")}
          {q.outcome && OUTCOME_LABEL[q.outcome] && (
            <span className={cn("rounded px-1.5 py-px font-sans text-[10px] font-semibold",
              OUTCOME_BADGE[q.outcome] ?? "bg-muted text-muted-foreground")}>
              {OUTCOME_LABEL[q.outcome]}
            </span>
          )}
        </span>
      </span>
    </Link>
  );
}
