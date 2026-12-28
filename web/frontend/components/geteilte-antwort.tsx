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
import dynamic from "next/dynamic";
import { useMemo, useState } from "react";
import { Landmark } from "lucide-react";

import { AkteZeitleiste, STATIONEN_KURZ, type AkteZeitleisteDaten } from "@/components/akte-zeitleiste";
import { AnswerBlocks, counted, splitBlocks, StationsHint, UNFOLD_MS, type AnswerBlock, type AnswerBlockKey } from "@/components/answer-blocks";
import {
  AlterStand, Baustein, bausteinArt, DuenneBeleglage, OUTCOME_BADGE, OUTCOME_LABEL, SteckbriefBaustein,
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
import { SourceRow } from "@/components/quellen-block";
import type { QaOrtPin } from "@/components/qa-orte-karte";
import { sichtbareBausteine, type BerichtBaustein } from "@/lib/bausteine";
import { anlagenBuchstaben } from "@/lib/qa-belege";
import type { QaSource } from "@/lib/types";
import { cn } from "@/lib/utils";

const QaOrteKarte = dynamic(() => import("@/components/qa-orte-karte"),
  { ssr: false, loading: () => <div className="h-44" aria-hidden /> });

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
  /** Der Baustein, der offen bleibt (council/answer_blocks.py). */
  lead_block?: string | null;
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
  const [offen, setOffen] = useState<ReadonlySet<AnswerBlockKey>>(new Set());
  const klappe = (key: AnswerBlockKey, auf: boolean) => setOffen((alt) => {
    const neu = new Set(alt);
    if (auf) neu.add(key); else neu.delete(key);
    return neu;
  });
  const fragetypTurn = { qtype: share.qtype, timeline: share.timeline, sources: share.sources };
  const fragetyp = bausteinArt(fragetypTurn, share.sources);

  // Dieselben Bausteine in derselben Reihenfolge wie im Gespräch.
  const alleBausteine: AnswerBlock[] = [];
  if ((share.sessions ?? []).some((s) => s.n_agenda > 0)) {
    alleBausteine.push({ key: "agenda", print: true,
      render: () => <TagesordnungBlock sessions={share.sessions ?? []} /> });
  }
  if (share.timeline && share.timeline.stations.length >= 2) {
    const daten = share.timeline;
    alleBausteine.push({ key: "timeline", hint: <StationsHint count={daten.count} span={daten.span} />, print: true,
      render: (lead) => (
        <AkteZeitleiste daten={daten} idToNum={idToNum} onJump={springe}
          sichtbar={lead ? STATIONEN_KURZ : undefined} />
      ) });
  } else if (fragetyp === "history") {
    alleBausteine.push({ key: "timeline", print: true,
      render: () => <Baustein turn={fragetypTurn} idToNum={idToNum} onJump={springe} /> });
  }
  if ((share.parties?.length ?? 0) >= 2) {
    // RG-09: Die verdichteten Fraktions-Positionen gehören zur Antwort.
    alleBausteine.push({ key: "parties", hint: counted(share.parties?.length ?? 0, "Position", "Positionen"), print: true,
      render: () => <ParteienListe parties={share.parties ?? []} /> });
  }
  if (share.chart && share.chart.series.length >= 2) {
    const chart = share.chart;
    alleBausteine.push({ key: "chart", hint: <span className="block truncate">{chart.title}</span>, print: true, render: () => <GrafikKarte chart={chart} /> });
  }
  if (fragetyp === "money") {
    alleBausteine.push({ key: "money", print: true,
      render: () => <Baustein turn={fragetypTurn} idToNum={idToNum} onJump={springe} /> });
  }
  if ((share.planning_procedures?.length ?? 0) > 0) {
    alleBausteine.push({ key: "outlook", print: true,
      hint: counted(Math.min(share.planning_procedures?.length ?? 0, 5), "Beratung", "Beratungen"),
      render: () => <WieEsWeitergeht planning_procedures={share.planning_procedures ?? []} /> });
  }
  if (ortsPins.length > 0) {
    alleBausteine.push({ key: "map", hint: counted(ortsPins.length, "Ort", "Orte"), lazy: true,
      render: () => (
        <div data-block-frame className="overflow-hidden rounded-xl border border-border print:hidden">
          <QaOrteKarte pins={ortsPins} onPin={springe} />
          <p className="border-t border-border bg-muted/30 px-3 py-1.5 text-[11px] text-muted-foreground">
            {ortsPins.length === 1 ? "1 Ort" : `${ortsPins.length} Orte`} aus den zitierten Beschlüssen
          </p>
        </div>
      ) });
  }
  const { open: offenerBaustein, rest } = splitBlocks(alleBausteine, share.lead_block);
  // Dieselben Belege-Bausteine wie im Gespräch (Debatten, Anlagen, Presse) —
  // Externes gestrichelt gerahmt.
  const belege: AnswerBlock[] = [];
  if ((share.debates?.length ?? 0) > 0) {
    belege.push({ key: "speeches", hint: share.debates?.length, print: true,
      render: () => <DebattenBlock debates={share.debates ?? []} /> });
  }
  if ((share.attachments?.length ?? 0) > 0) {
    belege.push({ key: "attachments", hint: share.attachments?.length, print: true,
      render: () => <AnlagenBlock attachments={share.attachments ?? []} ankerPrefix="anlage" buchstaben={anlBuchstaben} /> });
  }
  if ((share.press_releases?.length ?? 0) > 0) {
    belege.push({ key: "press", hint: `${share.press_releases?.length} · extern`, print: true,
      render: () => <PresseBlock press_releases={share.press_releases ?? []} /> });
  }
  // Eine Anlagen-Fußnote klappt die Anlagen auf und springt zur Karte.
  const zurAnlage = (nr: number) => {
    const faehrt = !offen.has("attachments");
    if (faehrt) klappe("attachments", true);
    window.setTimeout(() => document.getElementById(`anlage-${nr}`)
      ?.scrollIntoView({ behavior: "smooth", block: "center" }), faehrt ? UNFOLD_MS : 0);
  };

  return (
    <div className="mt-4 flex flex-col gap-3.5">
      {/* „Worum geht es?" über der Antwort: erst wissen, worum es geht. */}
      {steckbriefe.length > 0 && <SteckbriefBaustein steckbriefe={steckbriefe} />}

      {bausteine.length > 0 ? (
        <BerichtBausteine bausteine={bausteine} idToNum={idToNum} onJump={springe}
          anlBuchstaben={anlBuchstaben} onAnlage={zurAnlage} />
      ) : (
        <div className="whitespace-pre-wrap text-lese text-foreground">
          <AntwortText text={share.answer} idToNum={idToNum} onJump={springe}
            anlBuchstaben={anlBuchstaben} onAnlage={zurAnlage}
            berichtKoepfe={share.research} tabellenHilfen={share.table_analysis} />
        </div>
      )}

      {share.records_state?.level === "old" && <AlterStand stand={share.records_state} />}
      {share.evidence_level === "duenn" && !share.research && (
        <DuenneBeleglage mitSteckbrief={steckbriefe.length > 0} />
      )}
      {share.key_facts && <KeyFactsCard facts={share.key_facts} idToNum={idToNum} onJump={springe} />}
      {offenerBaustein?.render(true)}
      {fragetyp === "party" && <Baustein turn={fragetypTurn} idToNum={idToNum} onJump={springe} />}

      {/* Für eine Verfahrensfrage IST die Geschäftsordnung der Beleg — wie im
          Gespräch vor den Beschlüssen, die nur Beispiele sind. */}
      {share.rules_of_procedure && (
        <div className="mt-2.5"><RulesOfProcedureBlock card={share.rules_of_procedure} /></div>
      )}
      <GeteilteQuellen share={share} idToNum={idToNum} />
      {/* Alles Weitere wie im Gespräch zum Aufklappen (`answer-blocks.tsx`). */}
      <AnswerBlocks blocks={[...rest, ...belege]} open={offen} onToggle={klappe} />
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
    <SourceRow s={q}
      className={cn("flex w-full items-start gap-2.5 rounded-lg px-1.5 py-1.5 transition-colors", !q.gone && "hover:bg-muted")}>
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
    </SourceRow>
  );
}
