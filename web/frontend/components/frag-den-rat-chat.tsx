"use client";

import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { ArrowRight, FileText, RotateCcw, Square, X } from "lucide-react";

import { AnswerBlocks, UNFOLD_MS, type AnswerBlock, type AnswerBlockKey } from "@/components/answer-blocks";
import {
  AnlagenBlock, AntwortText, DebattenBlock, PresseBlock,
  type AnlagenHinweis, type DebattenHinweis, type PresseHinweis,
} from "@/components/qa-bausteine";
import { QuellenBlock } from "@/components/quellen-block";
import { KiStern } from "@/components/ki-stern";
import { StromText } from "@/components/strom-text";
import { useChatBridge } from "@/components/notiz/chat-bridge";
import { docRefHref, docRefName, type DocRefAttrs } from "@/lib/doc-ref";
import { GespraecheEinwilligung } from "@/components/gespraeche-einwilligung";
import { reportBadgeEvent } from "@/components/badges";
import { apiUrl } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { chipMerken } from "@/lib/chip-frage";
import { limitArt } from "@/lib/frage-limit";
import { anlagenBuchstaben, zitatNummern } from "@/lib/qa-belege";
import { ASK_SCHRITTE, type AskSchritt } from "@/lib/qa-schritte";
import { decisionHref } from "@/lib/routes";
import { leseSseStrom } from "@/lib/sse";
import type { QaSource } from "@/lib/types";
import { ScrollZeile } from "@/components/ui/scroll-zeile";
import { cn } from "@/lib/utils";

/** Was die Seite dem Archiv über sich sagt — derselbe `screen` wie in Lottis
 *  Fenster und auf der Fragen-Seite (`AskBody.screen`): Der Server schlägt den
 *  Gegenstand an der Kennung nach (`qa.seiten_gegenstand`), „das" in „Was
 *  kostet das?" wird zu ihm. */
export type ChatSeite = {
  route: string;
  refs: { ksinr?: number; item_number?: string; decision_id?: number; document_id?: number; page?: number;
    /** The topic page (`/council/thema`): its slug pins the curated dossier. */
    slug?: string };
};

/** Ein Vorschlag: die Frage selbst oder ein paar Worte, die sie zeigen —
 *  gestellt wird immer die ganze Frage. */
export type ChatVorschlag = string | { label: string; frage: string };
const vorschlag = (v: ChatVorschlag) => (typeof v === "string" ? { label: v, frage: v } : v);

type Runde = {
  key: number;
  question: string;
  /** Die Stelle in einer Unterlage, zu der gefragt wurde (Verweis aus der Notiz). */
  bezug?: DocRefAttrs;
  answer: string;
  sources: QaSource[];
  attachments?: AnlagenHinweis[];
  press?: PresseHinweis[];
  debates?: DebattenHinweis[];
  followups: string[];
  /** Je Tabelle der Antwort ihre Lesehilfen (report_table.analyse_answer). */
  tabellenHilfen?: unknown[] | null;
  schritt: AskSchritt | null;
  fehler?: "netz" | "server" | "limit" | "tag";
  fehlerText?: string;
  abgebrochen?: boolean;
  /** The server judged the question to be about something else than this page
   *  (`done.other_topic`, topic page only): no answer, a way on instead. */
  anderesThema?: boolean;
};

const GESPRAECH_KEY = "ratslotse:qa-gespraech";

/**
 * „Frag den Rat" direkt auf der Seite eines Punkts oder Beschlusses (Tims
 * Wunsch 11.11.2026): Die Antwort entsteht hier, statt auf die Fragen-Seite
 * zu springen. Derselbe Weg wie dort (`POST /council/ask`, Strom über
 * `lib/sse.ts`), dasselbe Gespräch im Konto — „Auf der Fragen-Seite
 * weiterlesen" öffnet es dort mit allem, was nur die große Fläche kann
 * (Gründliche Recherche, Verlauf, Teilen).
 *
 * Ohne Konto bleiben Vorschläge und Feld Links auf die Fragen-Seite: Die
 * schickt zur Anmeldung und stellt die Frage danach (`fallbackHref`).
 */
export function FragDenRatChat({ seite, vorschlaege, fallbackHref, platzhalter, rollen = false, gross = false, fuss, kompakt = false, neben }: {
  seite: ChatSeite;
  vorschlaege: ChatVorschlag[];
  /** Ohne Konto: wohin eine Frage führt. */
  fallbackHref: (frage: string) => string;
  platzhalter: string;
  /** Das Gespräch bekommt eine feste Höchsthöhe und rollt in sich, statt die
   *  Seite mit jeder Antwort länger zu machen (Themenseite, Tim 19.12.2026). */
  rollen?: boolean;
  /** Das Feld zuerst und groß, die Vorschläge als Pillen darunter — so steht
   *  es im Auftakt der Themenseite (Tim, 21.12.2026). */
  gross?: boolean;
  /** Was bei `gross` rechts neben den Pillen steht. */
  fuss?: React.ReactNode;
  /** Just the field in the flow of the page, without a card around it; the
   *  conversation gets its own frame once there is one (topic pages). */
  kompakt?: boolean;
  /** Stands in the row of the field, behind it. */
  neben?: React.ReactNode;
}) {
  const { user } = useAuth();
  const [einstellung, setEinstellung] = useState<number | null | undefined>(
    () => (user ? user.saves_conversations ?? null : undefined));
  useEffect(() => { if (user) setEinstellung((e) => e ?? user.saves_conversations ?? null); }, [user]);
  const [runden, setRunden] = useState<Runde[]>([]);
  const [frage, setFrage] = useState("");
  const [laedt, setLaedt] = useState(false);
  const [gespraechId, setGespraechId] = useState<number | null>(null);
  const [wartend, setWartend] = useState<{ text: string; ausVorschlag: boolean } | null>(null);
  const abbruch = useRef<AbortController | null>(null);
  const naechster = useRef(1);
  const endeRef = useRef<HTMLDivElement | null>(null);
  const formRef = useRef<HTMLFormElement | null>(null);
  // `rollen`: Die neue Frage wandert an den oberen Rand des Fensters und
  // bleibt dort stehen, die Antwort füllt den Platz darunter — so liest man
  // von vorn, ohne dass der Text beim Schreiben wegläuft. Wer selbst rollt,
  // behält seine Stelle.
  const boxRef = useRef<HTMLDivElement | null>(null);
  const letzteRef = useRef<HTMLDivElement | null>(null);
  const folgen = useRef(false);
  useEffect(() => {
    const box = boxRef.current;
    const ziel = letzteRef.current;
    if (!rollen || !folgen.current || !box || !ziel) return;
    // Gemessen, nicht aus offsetTop gerechnet: das hängt am nächsten positionierten Vorfahren.
    const abstand = ziel.getBoundingClientRect().top - box.getBoundingClientRect().top;
    box.scrollTop += abstand - 12;
  }, [rollen, runden]);
  useEffect(() => () => abbruch.current?.abort(), []);
  // Ein Verweis aus der Notiz („Im Chat fragen“): Er bleibt als Bezug stehen,
  // bis man ihn wegnimmt — auch Nachfragen meinen dann diese Stelle.
  const [bezug, setBezug] = useState<DocRefAttrs | null>(null);
  const bridge = useChatBridge();
  const register = bridge?.register;
  useEffect(() => {
    if (!register || !user) return;
    return register((ref) => {
      setBezug(ref);
      requestAnimationFrame(() => {
        formRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
        formRef.current?.querySelector<HTMLInputElement>("input")?.focus({ preventScroll: true });
      });
    });
  }, [register, user]);

  const patchLetzte = (fn: (r: Runde) => Partial<Runde>) =>
    setRunden((rs) => rs.map((r, i) => (i === rs.length - 1 ? { ...r, ...fn(r) } : r)));

  /** `entschieden`: Die Einwilligung kam gerade erst — der Zustand, den diese
   *  Funktion sieht, ist dann noch der alte. */
  const fragen = async (roh: string, ausVorschlag: boolean, entschieden = false) => {
    const text = roh.trim();
    if (text.length < 4 || laedt) return;
    // Erst die Einwilligung (dieselbe wie auf der Fragen-Seite und in Lottis
    // Fenster): Ohne sie würde die Frage still verworfen.
    if (!entschieden && (einstellung === null || einstellung === undefined)) {
      setWartend({ text, ausVorschlag });
      return;
    }
    // A turned-away question is no part of the conversation: its sentence is
    // ours, not an answer a follow-up could mean.
    const beantwortet = runden.filter((r) => r.answer && !r.fehler && !r.anderesThema);
    const verlauf = beantwortet.slice(-4)
      .map((r) => ({ question: r.question.slice(0, 300), answer: r.answer.slice(0, 600) }));
    const vorherige = (beantwortet.slice(-1)[0]?.answer ?? "").slice(0, 8000);
    const ctrl = new AbortController();
    abbruch.current = ctrl;
    setFrage("");
    setLaedt(true);
    const stelle = bezug;
    setRunden((rs) => [...rs.map((r) => ({ ...r, followups: [] })), {
      key: naechster.current++, question: text, answer: "", sources: [], followups: [], schritt: "expand",
      ...(stelle ? { bezug: stelle } : {}),
    }]);
    if (rollen) folgen.current = true;
    else requestAnimationFrame(() => endeRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" }));
    try {
      const res = await fetch(apiUrl("/council/ask"), {
        method: "POST", credentials: "include", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          question: text, history: verlauf, conversation_id: gespraechId,
          previous_answer: vorherige, from_suggestion: ausVorschlag,
          // `page`: Das Gespräch gehört auf die Fragen-Seite, nicht in Lottis Fenster.
          screen: { ...seite, surface: "page",
            // Nur Kennung und Seite — den Text holt der Server selbst.
            refs: stelle ? { ...seite.refs, document_id: stelle.documentId, ...(stelle.page ? { page: stelle.page } : {}) }
              : seite.refs },
        }),
        signal: ctrl.signal,
      });
      if (!res.ok || !res.body) {
        let detail: unknown = null;
        try { detail = (await res.json())?.detail; } catch { /* egal */ }
        if (res.status === 429) {
          patchLetzte(() => (limitArt(detail) === "tag"
            ? { fehler: "tag", fehlerText: String(detail), schritt: null } : { fehler: "limit", schritt: null }));
        } else {
          patchLetzte(() => ({ fehler: "server", schritt: null,
            fehlerText: typeof detail === "string" ? detail : undefined }));
        }
        setFrage(text);
        return;
      }
      let fertig = false;
      let gefeiert = false;
      await leseSseStrom(res.body, (msg) => {
        if (msg.type === "step") patchLetzte(() => ({ schritt: msg.step as AskSchritt }));
        else if (msg.type === "sources") patchLetzte(() => ({
          sources: (msg.sources as QaSource[]) ?? [],
          attachments: (msg.attachments as AnlagenHinweis[]) ?? [],
          press: (msg.press_releases as PresseHinweis[]) ?? [],
          debates: (msg.debates as DebattenHinweis[]) ?? [],
        }));
        else if (msg.type === "token") {
          if (!gefeiert) { gefeiert = true; reportBadgeEvent("frage"); }
          patchLetzte((r) => ({ answer: r.answer + (msg.text as string) }));
        } else if (msg.type === "replace") patchLetzte(() => ({ answer: (msg.text as string) ?? "" }));
        else if (msg.type === "abbruch") patchLetzte(() => ({ abgebrochen: true }));
        else if (msg.type === "suggestions") patchLetzte(() => ({ followups: ((msg.questions as string[]) ?? []).slice(0, 3) }));
        else if (msg.type === "done") {
          fertig = true;
          patchLetzte(() => ({ schritt: null, ...(msg.other_topic === true ? { anderesThema: true } : {}),
            ...(Array.isArray(msg.table_analysis) ? { tabellenHilfen: msg.table_analysis as unknown[] } : {}) }));
          if (msg.conversation_id != null) setGespraechId(msg.conversation_id as number);
          else if ("conversation_id" in msg) setGespraechId(null);
        } else if (msg.type === "error") {
          fertig = true;
          patchLetzte(() => ({ fehler: "server", fehlerText: (msg.message as string) ?? undefined, schritt: null }));
        }
      });
      if (!fertig && !ctrl.signal.aborted) {
        patchLetzte((r) => (r.answer ? { abgebrochen: true, schritt: null } : { fehler: "netz", schritt: null }));
      }
    } catch (e) {
      if ((e as Error)?.name === "AbortError") return;
      patchLetzte(() => ({ fehler: "netz", schritt: null }));
      setFrage(text);
    } finally {
      if (abbruch.current === ctrl) { abbruch.current = null; setLaedt(false); }
    }
  };

  const stopp = () => {
    abbruch.current?.abort();
    abbruch.current = null;
    setLaedt(false);
    patchLetzte((r) => ({ abgebrochen: Boolean(r.answer) || undefined, schritt: null,
      ...(r.answer ? {} : { fehler: "netz" as const }) }));
  };

  // Ohne Konto: Links wie bisher — die Fragen-Seite führt durch die Anmeldung.
  if (!user) {
    return (
      <>
        {!gross && <Vorschlaege fragen={vorschlaege} href={fallbackHref} />}
        <form className={gross ? GROSS_FELD : "flex gap-2 px-4 pb-4"} onSubmit={(e) => {
          e.preventDefault();
          const q = frage.trim();
          if (q.length < 4) return;
          chipMerken(q);
          window.location.assign(fallbackHref(q));
        }}>
          <Feld wert={frage} setzen={setFrage} platzhalter={platzhalter} gross={gross} />
          <Senden gross={gross} />
        </form>
        {gross && (
          <Pillen fuss={fuss}>
            {vorschlaege.map(vorschlag).map((v) => (
              <Link key={v.frage} href={fallbackHref(v.frage)} prefetch={false} onClick={() => chipMerken(v.frage)}
                title={v.frage} className={PILLE}>{v.label}</Link>
            ))}
          </Pillen>
        )}
      </>
    );
  }

  const letzte = runden[runden.length - 1];
  const chips = (runden.length === 0 ? vorschlaege : (!laedt && letzte?.followups.length ? letzte.followups : [])).map(vorschlag);
  return (
    <>
      {runden.length > 0 && (
        <div ref={boxRef} {...(rollen
          // Ein rollender Bereich muss auch ohne Maus erreichbar sein.
          ? { role: "log", "aria-label": "Gespräch", tabIndex: 0,
              onWheel: () => { folgen.current = false; }, onTouchMove: () => { folgen.current = false; },
              onKeyDown: () => { folgen.current = false; } }
          : { "aria-live": "polite" as const })}
          className={cn("space-y-4", gross ? GROSS_RAND : "px-4 pt-4", rollen
            && "max-h-[min(32rem,65svh)] overflow-y-auto overscroll-contain border-b border-border pb-0 outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary",
            kompakt && "mb-3 rounded-2xl border bg-card shadow-sm")}>
          {runden.map((r, i) => (
            <div key={r.key} ref={i === runden.length - 1 ? letzteRef : undefined}>
              <RundeAnsicht r={r} gross={gross} stern={rollen} woanders={fallbackHref}
                nochmal={() => { setRunden((rs) => rs.filter((x) => x.key !== r.key)); void fragen(r.question, false); }} />
            </div>
          ))}
          <div ref={endeRef} />
          {/* The text fades out where the box goes on: on a phone the evidence
              starts below its edge, and nothing said so. As the last child it
              lies below the text once the end is reached, and covers nothing. */}
          {rollen && <div aria-hidden className={cn("pointer-events-none sticky bottom-0 !-mt-4 h-8 bg-gradient-to-t from-card to-transparent",
            kompakt && "rounded-b-2xl")} />}
        </div>
      )}
      {wartend && (einstellung === null || einstellung === undefined) && (
        <div className={gross ? GROSS_RAND : kompakt ? "mb-3" : "px-4 pt-4"}>
          <GespraecheEinwilligung kompakt onEntschieden={(merken) => {
            setEinstellung(merken ? 1 : 0);
            const w = wartend;
            setWartend(null);
            void fragen(w.text, w.ausVorschlag, true);
          }} />
        </div>
      )}
      {!gross && chips.length > 0 && (
        <ul className={cn("space-y-2", kompakt ? "mb-3" : "p-4 pb-0")}>
          {chips.map((v) => (
            <li key={v.frage}>
              <button type="button" onClick={() => void fragen(v.frage, true)} disabled={laedt}
                className="flex min-h-11 w-full items-center justify-between gap-2 rounded-xl border border-primary/30 bg-primary/[0.04] px-3 py-2 text-left text-sm text-foreground hover:bg-primary/[0.08] disabled:opacity-60">
                {v.label} <ArrowRight className="h-4 w-4 flex-none text-primary" aria-hidden />
              </button>
            </li>
          ))}
        </ul>
      )}
      {bezug && (
        <div className={cn("flex items-center gap-2 text-sm", gross ? GROSS_RAND : "px-4 pt-4")}>
          <span className="flex-none text-muted-foreground">Zu</span>
          <span className="flex min-w-0 flex-1"><BezugChip r={bezug} /></span>
          <button type="button" onClick={() => setBezug(null)} aria-label={`Bezug entfernen: ${docRefName(bezug)}`}
            className="ml-auto inline-flex h-11 w-11 flex-none items-center justify-center rounded-lg text-muted-foreground hover:bg-accent hover:text-foreground">
            <X className="h-4 w-4" aria-hidden />
          </button>
        </div>
      )}
      <form ref={formRef} className={gross ? GROSS_FELD : cn("flex gap-2", !kompakt && "p-4")} onSubmit={(e) => { e.preventDefault(); void fragen(frage, false); }}>
        <Feld wert={frage} setzen={setFrage} gross={gross} className={kompakt ? "bg-card text-[0.9375rem]" : undefined}
          platzhalter={bezug ? `Deine Frage zu ${bezug.page ? `Seite ${bezug.page}` : "dieser Unterlage"} …`
            : runden.length ? "Nachfragen …" : platzhalter} />
        {laedt ? (
          <button type="button" onClick={stopp} aria-label="Antwort anhalten"
            className={cn("inline-flex flex-none items-center justify-center rounded-xl border border-border text-foreground hover:bg-accent", gross ? "h-[2.625rem] w-[2.625rem] ab-tablet:h-[2.875rem] ab-tablet:w-[2.875rem]" : "h-11 w-11")}>
            <Square className="h-4 w-4" aria-hidden />
          </button>
        ) : <Senden gross={gross} disabled={!gross && frage.trim().length < 4} />}
        {neben}
      </form>
      {gross && (
        <Pillen fuss={fuss} umbruch={runden.length > 0}>
          {chips.map((v) => (
            <button key={v.frage} type="button" onClick={() => void fragen(v.frage, true)} disabled={laedt}
              title={v.label === v.frage ? undefined : v.frage} className={cn(PILLE, "disabled:opacity-60")}>{v.label}</button>
          ))}
        </Pillen>
      )}
      {gespraechId != null && einstellung === 1 && !laedt && (
        <p className={cn("text-sm", gross ? "px-3.5 pb-3 ab-tablet:px-6" : !kompakt && "-mt-2 px-4 pb-3")}>
          <Link href="/fragen" prefetch={false} onClick={() => {
            try { sessionStorage.setItem(GESPRAECH_KEY, String(gespraechId)); } catch { /* privat */ }
          }} className="inline-flex min-h-11 items-center gap-1 font-medium text-primary hover:underline">
            Auf der Fragen-Seite weiterlesen <ArrowRight className="h-4 w-4" aria-hidden />
          </Link>
        </p>
      )}
    </>
  );

}

/** One question and its answer, built like on the question page: the text
 *  with its chips, and the same list of evidence — decisions, speeches,
 *  attachments, press releases. Until 22.12.2026 only the cited decisions
 *  were shown; an answer that rested on a press release or an attachment
 *  stood there without any source (Tim). `gross`: with room the list stands
 *  beside the text, as the evidence column does over there. */
function RundeAnsicht({ r, gross, stern, nochmal, woanders }: {
  r: Runde; gross: boolean; nochmal: () => void;
  /** The AI star at the end of the answer — where no heading carries it. */
  stern: boolean;
  /** Where the same question goes when it is about another topic. */
  woanders: (frage: string) => string;
}) {
  const idToNum = useMemo(() => zitatNummern(r.answer, r.sources.map((s) => s.id)), [r.answer, r.sources]);
  const buchstaben = useMemo(() => anlagenBuchstaben(r.answer, r.attachments), [r.answer, r.attachments]);
  const zitierte = useMemo(() => {
    const byId = new Map(r.sources.map((s) => [s.id, s]));
    return [...idToNum.keys()].map((id) => byId.get(id)).filter((s): s is QaSource => !!s);
  }, [idToNum, r.sources]);
  const [offen, setOffen] = useState<ReadonlySet<AnswerBlockKey>>(new Set());
  const [alleBeschluesse, setAlleBeschluesse] = useState(false);
  // The text uncovers a little behind the stream; what stands beside it waits.
  const [schreibt, setSchreibt] = useState(false);
  const klappe = (key: AnswerBlockKey, auf: boolean) => setOffen((alt) => {
    const neu = new Set(alt);
    if (auf) neu.add(key); else neu.delete(key);
    return neu;
  });
  const anker = `frage-${r.key}-anlage`;
  const zurAnlage = (nr: number) => {
    const war = offen.has("attachments");
    klappe("attachments", true);
    window.setTimeout(() => document.getElementById(`${anker}-${nr}`)?.scrollIntoView({ behavior: "smooth", block: "nearest" }),
      war ? 0 : UNFOLD_MS);
  };
  const belege: AnswerBlock[] = [];
  if (r.sources.length > 0) {
    belege.push({ key: "sources", hint: zitierte.length > 0 ? `${zitierte.length} zitiert · ${r.sources.length}` : `${r.sources.length} gefunden`,
      render: () => (
        <QuellenBlock turn={r} idToNum={idToNum} zitierte={zitierte} showAll={alleBeschluesse} setShowAll={setAlleBeschluesse}
          flashId={null} ankerPrefix={`frage-${r.key}-quelle`} />
      ) });
  }
  const { debates = [], attachments = [], press = [] } = r;
  if (debates.length > 0) belege.push({ key: "speeches", hint: debates.length, render: () => <DebattenBlock debates={debates} /> });
  if (attachments.length > 0) {
    belege.push({ key: "attachments", hint: buchstaben.size > 0 ? `${buchstaben.size} zitiert · ${attachments.length}` : attachments.length,
      render: () => <AnlagenBlock attachments={attachments} buchstaben={buchstaben} ankerPrefix={anker} /> });
  }
  if (press.length > 0) belege.push({ key: "press", hint: `${press.length} · extern`, render: () => <PresseBlock press_releases={press} /> });
  const mitBelegen = belege.length > 0 && Boolean(r.answer) && !r.schritt && !schreibt && !r.anderesThema && !r.fehler;
  // Beside the text there is room: what the answer cites stands open there, as
  // in the evidence column of the question page. Below the text it stays
  // folded, else every answer looks twice as long (Tim, 21.12.2026).
  const rundeRef = useRef<HTMLDivElement | null>(null);
  const zitiertBeschluss = zitierte.length > 0;
  const zitiertAnlage = buchstaben.size > 0;
  useLayoutEffect(() => {
    if (!mitBelegen || !rundeRef.current || getComputedStyle(rundeRef.current).display !== "grid") return;
    const auf: AnswerBlockKey[] = [];
    if (zitiertBeschluss) auf.push("sources");
    if (zitiertAnlage) auf.push("attachments");
    setOffen(new Set(auf));
  }, [mitBelegen, zitiertBeschluss, zitiertAnlage]);
  return (
    <div ref={rundeRef} className={cn(gross && "@4xl/thema:grid @4xl/thema:grid-cols-[minmax(0,2fr)_minmax(0,1fr)] @4xl/thema:items-start @4xl/thema:gap-x-10")}>
      <div className="min-w-0">
        {r.bezug && <p className="mb-1 flex justify-end"><BezugChip r={r.bezug} /></p>}
        <p className={cn("ml-auto w-fit max-w-[92%] text-foreground", gross
          ? "rounded-[18px] rounded-br-[6px] border border-primary/[0.18] bg-primary/[0.07] px-3.5 py-2.5 text-[14.5px] leading-[1.55]"
          : "rounded-2xl rounded-br-md bg-primary/[0.08] px-3 py-2 text-sm")}>
          {r.question}
        </p>
        <div className={cn("relative text-foreground", gross ? "mt-3 text-lese" : "mt-2 text-[14.5px] leading-relaxed")}>
          {r.answer ? (
            <StromText text={r.answer} live laeuft={r.schritt != null} sofort={Boolean(r.abgebrochen || r.fehler)} onSchreibt={setSchreibt}>
              {(sichtbar, schreibmarke) => (
                <AntwortText text={schreibmarke ? sichtbar : sichtbar.trimEnd()} idToNum={idToNum} tabellenHilfen={r.tabellenHilfen}
                  ende={schreibmarke ?? (stern && !r.schritt && !r.anderesThema ? STERN_AM_ENDE : null)}
                  anlBuchstaben={buchstaben} onAnlage={zurAnlage} quelleHref={(n) => {
                    const id = [...idToNum.entries()].find(([, nr]) => nr === n)?.[0];
                    return id != null ? decisionHref(id) : "#";
                  }} />
              )}
            </StromText>
          ) : r.schritt ? (
            <p className="flex items-center gap-2 text-sm text-muted-foreground" role="status">
              <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-muted border-t-primary" aria-hidden />
              {ASK_SCHRITTE[r.schritt] ?? "Antwort wird formuliert"} …
            </p>
          ) : null}
          {r.anderesThema && (
            <Link href={woanders(r.question)} prefetch={false} onClick={() => chipMerken(r.question)}
              className="mt-2 inline-flex min-h-11 items-center gap-2 rounded-xl border border-primary/30 bg-primary/[0.04] px-3 py-2 text-sm font-medium text-foreground hover:bg-primary/[0.08]">
              Im ganzen Ratsarchiv fragen <ArrowRight className="h-4 w-4 flex-none text-primary" aria-hidden />
            </Link>
          )}
          {r.abgebrochen && <p className="mt-1 text-hinweis text-muted-foreground">Die Antwort ist hier abgebrochen.</p>}
          {r.fehler && (
            <div className="mt-1 text-sm text-muted-foreground">
              <p>{r.fehler === "limit" ? "Gerade kamen viele Fragen — bitte einen Moment warten."
                : r.fehler === "tag" ? (r.fehlerText || "Für heute sind keine Fragen mehr frei.")
                : r.fehlerText || "Das hat gerade nicht geklappt."}</p>
              {r.fehler !== "tag" && (
                <button type="button" onClick={nochmal}
                  className="mt-1 inline-flex min-h-11 items-center gap-1.5 font-medium text-primary hover:underline">
                  <RotateCcw className="h-4 w-4" aria-hidden /> Nochmal versuchen
                </button>
              )}
            </div>
          )}
        </div>
      </div>
      {mitBelegen && (
        <div className={cn("mt-3 min-w-0 motion-safe:animate-in motion-safe:fade-in-0", gross
          // It stays beside the text while the conversation rolls, and rolls
          // by itself once unfolded: never taller than the box.
          && "@4xl/thema:sticky @4xl/thema:top-0 @4xl/thema:mt-0 @4xl/thema:max-h-[calc(min(32rem,65svh)-3.5rem)] @4xl/thema:overflow-y-auto")}>
          <AnswerBlocks blocks={belege} open={offen} onToggle={klappe} />
          {gross && <div aria-hidden className="pointer-events-none sticky bottom-0 hidden h-8 bg-gradient-to-t from-card to-transparent @4xl/thema:block" />}
        </div>
      )}
    </div>
  );
}

/** Die Stelle als Chip — derselbe wie in der Notiz, hier nur zum Öffnen. */
function BezugChip({ r }: { r: DocRefAttrs }) {
  return (
    <a href={docRefHref(r)} target="_blank" rel="noreferrer" title={`${docRefName(r)} öffnen`}
      className="inline-flex min-w-0 max-w-full items-center gap-1 rounded-md border border-primary/30 bg-primary/[0.06] px-1.5 text-[13px] leading-6 text-foreground hover:bg-primary/[0.1]">
      <FileText className="h-3.5 w-3.5 flex-none text-primary" aria-hidden />
      <span className="truncate">{r.label}</span>
      {r.page && <span className="flex-none text-muted-foreground">S. {r.page}</span>}
    </a>
  );
}

/** Das große Feld (`gross`): Rahmen und Ring sitzen am Feld samt Knopf. */
const GROSS_FELD = "mx-3.5 mt-3.5 flex h-[3.375rem] items-center gap-1 rounded-2xl border-[1.5px] border-primary/45 bg-card pl-3.5 pr-1.5 transition-shadow focus-within:border-primary focus-within:ring-2 focus-within:ring-primary/40 ab-tablet:mx-6 ab-tablet:mt-6 ab-tablet:h-[3.75rem] ab-tablet:pl-5";
/** Gespräch und Einwilligung über dem großen Feld, auf seiner Flucht. */
// Until 22.12.2026 the star stood behind „Anderes Thema fragen →“, as if the
// arrow pointed at it (Tim). It marks the text, so it ends the text. The box
// scrolls and would cut a card centred on the star: the card opens above the
// line, at the left edge — beside the evidence column at the star itself.
const STERN_AM_ENDE = (
  <KiStern text="Automatische Antwort aus dem Ratsarchiv. Kann unvollständig sein — Quellen prüfen."
    className="static ml-1 [&_[role=tooltip]]:bottom-auto [&_[role=tooltip]]:left-0 [&_[role=tooltip]]:mb-0 [&_[role=tooltip]]:-translate-y-full [&_[role=tooltip]]:translate-x-0 @4xl/thema:[&_[role=tooltip]]:left-auto" />
);
const GROSS_RAND = "px-3.5 pt-3.5 ab-tablet:px-6 ab-tablet:pt-6";
const PILLE = "inline-flex min-h-9 items-center whitespace-nowrap rounded-full bg-primary/[0.09] px-4 text-sm font-medium text-primary transition-colors hover:bg-primary/[0.16]";

/** Vorschläge als Pillen: auf dem Handy eine Zeile, die zur Seite rollt, mit
 *  Platz nebeneinander. `umbruch`: Nachfragen aus der Antwort sind ganze
 *  Sätze, sie brechen um. */
function Pillen({ children, fuss, umbruch = false }: { children: React.ReactNode[]; fuss?: React.ReactNode; umbruch?: boolean }) {
  return (
    <div className="flex flex-col gap-x-6 gap-y-1 pb-2.5 pt-3.5 ab-tablet:flex-row ab-tablet:items-start ab-tablet:justify-between ab-tablet:px-6 ab-tablet:pb-5">
      {children.length > 0 && (umbruch
        ? <div className="flex min-w-0 flex-wrap gap-2 px-3.5 [&>*]:h-auto [&>*]:whitespace-normal [&>*]:py-1.5 [&>*]:text-left ab-tablet:px-0">{children}</div>
        : <ScrollZeile className="flex min-w-0 gap-2 px-3.5 py-0.5 ab-tablet:flex-wrap ab-tablet:px-0 [&>*]:shrink-0">{children}</ScrollZeile>)}
      {fuss && <div className="ml-auto px-3.5 ab-tablet:px-0">{fuss}</div>}
    </div>
  );
}

function Vorschlaege({ fragen, href }: { fragen: ChatVorschlag[]; href: (q: string) => string }) {
  return (
    <ul className="space-y-2 p-4">
      {fragen.map(vorschlag).map(({ frage: q, label }) => (
        <li key={q}>
          <Link href={href(q)} prefetch={false} onClick={() => chipMerken(q)}
            className="flex min-h-11 items-center justify-between gap-2 rounded-xl border border-primary/30 bg-primary/[0.04] px-3 py-2 text-sm text-foreground hover:bg-primary/[0.08]">
            {label} <ArrowRight className="h-4 w-4 flex-none text-primary" aria-hidden />
          </Link>
        </li>
      ))}
    </ul>
  );
}

function Feld({ wert, setzen, platzhalter, gross = false, className }: {
  wert: string; setzen: (s: string) => void; platzhalter: string; gross?: boolean; className?: string;
}) {
  return (
    <>
      <label className="sr-only" htmlFor="seiten-frage">{platzhalter}</label>
      <input id="seiten-frage" value={wert} onChange={(e) => setzen(e.target.value)} placeholder={platzhalter}
        className={gross
          ? "h-full min-w-0 flex-1 text-ellipsis bg-transparent text-base text-foreground outline-none placeholder:text-muted-foreground focus-visible:outline-none ab-tablet:text-lg"
          : cn("min-h-11 min-w-0 flex-1 rounded-xl border border-input bg-background px-3 text-sm", className)} />
    </>
  );
}

function Senden({ disabled = false, gross = false }: { disabled?: boolean; gross?: boolean }) {
  return (
    <button type="submit" aria-label="Frage stellen" disabled={disabled}
      className={cn("inline-flex flex-none items-center justify-center rounded-xl bg-primary text-primary-foreground hover:bg-primary/90 disabled:opacity-50",
        gross ? "h-[2.625rem] w-[2.625rem] ab-tablet:h-[2.875rem] ab-tablet:w-[2.875rem]" : "h-11 w-11")}>
      <ArrowRight className={gross ? "h-5 w-5" : "h-4 w-4"} aria-hidden />
    </button>
  );
}
