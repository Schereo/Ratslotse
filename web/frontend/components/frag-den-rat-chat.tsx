"use client";

import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { ArrowRight, ChevronUp, FileText, RotateCcw, Sparkles, Square, X } from "lucide-react";

import { AnswerBlocks, UNFOLD_MS, type AnswerBlock, type AnswerBlockKey } from "@/components/answer-blocks";
import {
  AnlagenBlock, AntwortText, DebattenBlock, PresseBlock,
  type AnlagenHinweis, type DebattenHinweis, type PresseHinweis,
} from "@/components/qa-bausteine";
import { BelegeSpalte, useBleibtStehen } from "@/components/belege-spalte";
import { QuellenBlock } from "@/components/quellen-block";
import { KiStern } from "@/components/ki-stern";
import { StromText } from "@/components/strom-text";
import { useChatBridge } from "@/components/notiz/chat-bridge";
import { docRefHref, docRefName, type DocRefAttrs } from "@/lib/doc-ref";
import { GespraecheEinwilligung } from "@/components/gespraeche-einwilligung";
import { reportBadgeEvent } from "@/components/badges";
import { apiUrl } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { FrageZaehler } from "@/components/frage-zaehler";
import { chipEinloesen, chipMerken } from "@/lib/chip-frage";
import { FRAGE_MAX, frageZaehler, limitArt } from "@/lib/frage-limit";
import { mitRuecksprung } from "@/lib/public-routes";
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
  /** `stopp`: halted by the reader before the first word — no failure. */
  fehler?: "netz" | "server" | "limit" | "tag" | "stopp";
  fehlerText?: string;
  abgebrochen?: boolean;
  /** The server judged the question to be about something else than this page
   *  (`done.other_topic`, topic page only): no answer, a way on instead. */
  anderesThema?: boolean;
};

const GESPRAECH_KEY = "ratslotse:qa-gespraech";

/** Gespräche einer Seite mit mehreren Gegenständen (Mitlesen): je Punkt eines,
 *  solange die Seite offen ist. Der Aufrufer hält die Ablage und gibt dem Chat
 *  je Punkt einen eigenen `key`. */
export type ChatAblage = Map<string, { runden: Runde[]; gespraechId: number | null; frage: string; laedt: boolean }>;

/** Beim Weggehen bricht eine laufende Antwort ab — so kommt sie auch zurück. */
function abgelegteRunden(runden: Runde[]): Runde[] {
  return runden.map((r) => (r.schritt == null ? r
    : { ...r, schritt: null, ...(r.answer ? { abgebrochen: true } : { fehler: "netz" as const }) }));
}

/**
 * „Frag den Rat" direkt auf der Seite eines Punkts oder Beschlusses (Tims
 * Wunsch 11.11.2026): Die Antwort entsteht hier, statt auf die Fragen-Seite
 * zu springen. Derselbe Weg wie dort (`POST /council/ask`, Strom über
 * `lib/sse.ts`), dasselbe Gespräch im Konto — „Auf der Fragen-Seite
 * weiterlesen" öffnet es dort mit allem, was nur die große Fläche kann
 * (Gründliche Recherche, Verlauf, Teilen).
 *
 * Ohne Konto sind Vorschläge und Feld Links: über die Anmeldung zurück auf
 * diese Seite, wo die Frage dann gestellt wird (`zurueck`) — oder auf die
 * Fragen-Seite, die selbst zur Anmeldung schickt (`fallbackHref`).
 */
export function FragDenRatChat({ seite, vorschlaege, fallbackHref, zurueck, platzhalter, rollen = false, gross = false, tafel = false, fuss, kompakt = false, neben, ablage, gerufen }: {
  seite: ChatSeite;
  vorschlaege: ChatVorschlag[];
  /** The question page with this question: for guests without `zurueck`, and
   *  for a question about something else than this page. */
  fallbackHref: (frage: string) => string;
  /** The address of this page. A guest comes back here after signing in and
   *  gets the answer here, where „das“ still means this page: the question
   *  page knew nothing of the decision, and answered „Worum geht es dabei?“
   *  with a housing directive from 2015 (24.12.2026). */
  zurueck?: string;
  platzhalter: string;
  /** Das Gespräch bekommt eine feste Höchsthöhe und rollt in sich, statt die
   *  Seite mit jeder Antwort länger zu machen (Themenseite, Tim 19.12.2026). */
  rollen?: boolean;
  /** Das Feld zuerst und groß, die Vorschläge als Pillen darunter — so steht
   *  es im Auftakt der Themenseite (Tim, 21.12.2026). */
  gross?: boolean;
  /** On the tinted surface of `FragTafel`: the white field first, the
   *  suggestions below it as plain rows — on a phone as one row to scroll. */
  tafel?: boolean;
  /** Was bei `gross` rechts neben den Pillen steht. */
  fuss?: React.ReactNode;
  /** Just the field in the flow of the page, without a card around it; the
   *  conversation gets its own frame once there is one (topic pages). */
  kompakt?: boolean;
  /** Stands in the row of the field, behind it. */
  neben?: React.ReactNode;
  /** Wo dieses Gespräch liegt, wenn der Chat verschwindet (s. `ChatAblage`). */
  ablage?: { map: ChatAblage; key: string };
  /** A reference from the note wants to be asked about: whoever has folded the
   *  chat away opens it now, before the field takes the focus. */
  gerufen?: () => void;
}) {
  const { user } = useAuth();
  const [einstellung, setEinstellung] = useState<number | null | undefined>(
    () => (user ? user.saves_conversations ?? null : undefined));
  useEffect(() => { if (user) setEinstellung((e) => e ?? user.saves_conversations ?? null); }, [user]);
  const [abgelegt] = useState(() => ablage?.map.get(ablage.key));
  const [runden, setRunden] = useState<Runde[]>(() => abgelegteRunden(abgelegt?.runden ?? []));
  const [frage, setFrage] = useState(abgelegt?.frage ?? "");
  const [laedt, setLaedt] = useState(false);
  const [gespraechId, setGespraechId] = useState<number | null>(abgelegt?.gespraechId ?? null);
  useEffect(() => { ablage?.map.set(ablage.key, { runden, gespraechId, frage, laedt }); });
  const [wartend, setWartend] = useState<{ text: string; ausVorschlag: boolean } | null>(null);
  const abbruch = useRef<AbortController | null>(null);
  const naechster = useRef((abgelegt?.runden.at(-1)?.key ?? 0) + 1);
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
    if (!rollen || !box || !ziel) return;
    const folge = () => {
      if (!folgen.current) return;
      // Gemessen, nicht aus offsetTop gerechnet: das hängt am nächsten positionierten Vorfahren.
      const abstand = ziel.getBoundingClientRect().top - box.getBoundingClientRect().top;
      // Die erste Frage steht schon richtig; ab der zweiten liegt bei `gross` die
      // Trennlinie gerade über der Kante.
      box.scrollTop = runden.length === 1 ? 0 : box.scrollTop + abstand + (gross ? 1 : -12);
    };
    folge();
    // Der Text deckt sich noch auf, wenn der Strom schon zu Ende ist.
    const beobachter = new ResizeObserver(folge);
    beobachter.observe(ziel);
    return () => beobachter.disconnect();
  }, [rollen, gross, runden]);
  useEffect(() => () => abbruch.current?.abort(), []);
  // Ein Verweis aus der Notiz („Im Chat fragen“): Er bleibt als Bezug stehen,
  // bis man ihn wegnimmt — auch Nachfragen meinen dann diese Stelle.
  const [bezug, setBezug] = useState<DocRefAttrs | null>(null);
  const bridge = useChatBridge();
  const register = bridge?.register;
  const gerufenRef = useRef(gerufen);
  useEffect(() => { gerufenRef.current = gerufen; });
  useEffect(() => {
    if (!register || !user) return;
    return register((ref) => {
      gerufenRef.current?.();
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

  // Back from signing in with the question asked as a guest (`zurueck`). It is
  // asked at once only if it was tapped in this very tab (lib/chip-frage.ts);
  // any other link just fills the field.
  const fragenRef = useRef(fragen);
  useEffect(() => { fragenRef.current = fragen; });
  const angemeldet = Boolean(user);
  useEffect(() => {
    if (!angemeldet || !zurueck) return;
    const uhr = window.setTimeout(() => {
      const adresse = new URL(window.location.href);
      const q = (adresse.searchParams.get("frage") ?? "").trim().slice(0, FRAGE_MAX);
      if (!q) return;
      adresse.searchParams.delete("frage");
      window.history.replaceState(window.history.state, "", adresse);
      formRef.current?.scrollIntoView({ block: "center" });
      if (chipEinloesen(q)) void fragenRef.current(q, true);
      else setFrage((da) => da || q);
    }, 0);
    return () => window.clearTimeout(uhr);
  }, [angemeldet, zurueck]);

  const stopp = () => {
    abbruch.current?.abort();
    abbruch.current = null;
    setLaedt(false);
    patchLetzte((r) => ({ abgebrochen: Boolean(r.answer) || undefined, schritt: null,
      ...(r.answer ? {} : { fehler: "stopp" as const }) }));
  };

  if (!user) {
    const gastHref = (q: string) => (zurueck
      ? mitRuecksprung("/login", `${zurueck}${zurueck.includes("?") ? "&" : "?"}frage=${encodeURIComponent(q)}`)
      : fallbackHref(q));
    return (
      <>
        {!gross && !tafel && <Vorschlaege fragen={vorschlaege} href={gastHref} />}
        <form className={gross ? GROSS_FELD : tafel ? TAFEL_FELD : "flex gap-2 px-4 pb-4"} onSubmit={(e) => {
          e.preventDefault();
          const q = frage.trim();
          if (q.length < 4) return;
          chipMerken(q);
          window.location.assign(gastHref(q));
        }}>
          <Feld wert={frage} setzen={setFrage} platzhalter={platzhalter} gross={gross} tafel={tafel} />
          <Senden gross={gross} />
        </form>
        {tafel && (
          <TafelFragen>
            {vorschlaege.map(vorschlag).map((v) => (
              <Link key={v.frage} href={gastHref(v.frage)} prefetch={false} onClick={() => chipMerken(v.frage)}
                className={TAFEL_FRAGE}>{v.label} <TafelPfeil /></Link>
            ))}
          </TafelFragen>
        )}
        {gross && (
          <Pillen fuss={fuss}>
            {vorschlaege.map(vorschlag).map((v) => (
              <Link key={v.frage} href={gastHref(v.frage)} prefetch={false} onClick={() => chipMerken(v.frage)}
                title={v.frage} className={PILLE}>{v.label}</Link>
            ))}
          </Pillen>
        )}
      </>
    );
  }

  const letzte = runden[runden.length - 1];
  const chips = (runden.length === 0 ? vorschlaege : (!laedt && letzte?.followups.length ? letzte.followups : [])).map(vorschlag);
  const weiterlesen = gespraechId != null && einstellung === 1 && !laedt && (
    <Link href="/fragen" prefetch={false} onClick={() => {
      try { sessionStorage.setItem(GESPRAECH_KEY, String(gespraechId)); } catch { /* privat */ }
    }} className="inline-flex min-h-11 items-center gap-1 text-sm font-medium text-primary hover:underline">
      Auf der Fragen-Seite weiterlesen <ArrowRight className="h-4 w-4" aria-hidden />
    </Link>
  );
  return (
    <>
      {runden.length > 0 && (
        <div ref={boxRef} {...(rollen
          // Ein rollender Bereich muss auch ohne Maus erreichbar sein.
          ? { role: "log", "aria-label": "Gespräch", tabIndex: 0,
              onWheel: () => { folgen.current = false; }, onTouchMove: () => { folgen.current = false; },
              onKeyDown: () => { folgen.current = false; }, onPointerDown: () => { folgen.current = false; } }
          : { "aria-live": "polite" as const })}
          className={cn(gross ? GROSS_RAND : "space-y-4 px-4 pt-4", tafel && "mb-3 border-t border-border bg-card",
            // Beside the documents the box may use the height of the window,
            // less its own head, field and follow-up questions.
            rollen && (tafel ? "max-h-[min(32rem,60svh)] breit:max-h-[max(18rem,calc(100svh-23rem))]" : "max-h-[min(32rem,65svh)]"),
            rollen && "overflow-y-auto overscroll-contain [scrollbar-color:hsl(var(--border))_transparent] [scrollbar-width:thin] border-b border-border pb-0 outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary",
            kompakt && "mb-3 rounded-2xl border bg-card shadow-sm")}>
          {runden.map((r, i) => (
            <div key={r.key} ref={i === runden.length - 1 ? letzteRef : undefined}
              className={cn(gross && (i === runden.length - 1 ? "pb-4" : "pb-8"), gross && i > 0 && "border-t border-border pt-6")}>
              <RundeAnsicht r={r} gross={gross} stern={rollen && !tafel} woanders={fallbackHref}
                nochmal={() => { setRunden((rs) => rs.filter((x) => x.key !== r.key)); void fragen(r.question, false); }} />
            </div>
          ))}
          <div ref={endeRef} />
          {/* The text fades out where the box goes on: on a phone the evidence
              starts below its edge, and nothing said so. As the last child it
              lies below the text once the end is reached, and covers nothing. */}
          {rollen && <div aria-hidden className={cn("pointer-events-none sticky bottom-0 z-[2] !-mt-4 mb-px h-8 bg-gradient-to-t from-card to-transparent",
            kompakt && "rounded-b-2xl")} />}
        </div>
      )}
      {wartend && (einstellung === null || einstellung === undefined) && (
        <div className={gross ? GROSS_RAND : kompakt ? "mb-3" : tafel ? "px-4 pb-3" : "px-4 pt-4"}>
          <GespraecheEinwilligung kompakt onEntschieden={(merken) => {
            setEinstellung(merken ? 1 : 0);
            const w = wartend;
            setWartend(null);
            void fragen(w.text, w.ausVorschlag, true);
          }} />
        </div>
      )}
      {!gross && !tafel && chips.length > 0 && (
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
      <form ref={formRef} className={gross ? GROSS_FELD : tafel ? TAFEL_FELD : cn("flex gap-2", !kompakt && "p-4")} onSubmit={(e) => { e.preventDefault(); void fragen(frage, false); }}>
        <Feld wert={frage} setzen={setFrage} gross={gross} tafel={tafel} className={kompakt ? "bg-card text-[0.9375rem]" : undefined}
          platzhalter={bezug ? `Deine Frage zu ${bezug.page ? `Seite ${bezug.page}` : "dieser Unterlage"} …`
            : runden.length ? "Nachfragen …" : platzhalter} />
        {laedt ? (
          <button type="button" onClick={stopp} aria-label="Antwort anhalten"
            className={cn("inline-flex flex-none items-center justify-center rounded-xl border border-border text-foreground hover:bg-accent", gross ? "h-[2.625rem] w-[2.625rem] ab-tablet:h-[2.875rem] ab-tablet:w-[2.875rem]" : "h-11 w-11")}>
            <Square className="h-4 w-4" aria-hidden />
          </button>
        ) : <Senden gross={gross} disabled={!gross && !tafel && frage.trim().length < 4} />}
        {neben}
      </form>
      {tafel && (
        <TafelFragen>
          {chips.map((v) => (
            <button key={v.frage} type="button" onClick={() => void fragen(v.frage, true)} disabled={laedt}
              className={cn(TAFEL_FRAGE, "disabled:opacity-60")}>{v.label} <TafelPfeil /></button>
          ))}
        </TafelFragen>
      )}
      {gross && (
        <Pillen fuss={runden.length === 0 ? fuss : undefined} umbruch={runden.length > 0}>
          {chips.map((v) => (
            <button key={v.frage} type="button" onClick={() => void fragen(v.frage, true)} disabled={laedt}
              title={v.label === v.frage ? undefined : v.frage} className={cn(PILLE, "disabled:opacity-60")}>{v.label}</button>
          ))}
        </Pillen>
      )}
      {gross && runden.length > 0 ? (weiterlesen || fuss) && (
        <div className="-mt-1 flex flex-wrap items-center gap-x-6 px-3.5 pb-3 ab-tablet:-mt-3 ab-tablet:px-6">
          {weiterlesen}
          {fuss}
        </div>
      ) : weiterlesen && <p className={cn(!kompakt && "-mt-2 px-4 pb-3", tafel && "mt-0")}>{weiterlesen}</p>}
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
  // The text uncovers a little behind the stream; the list of evidence waits.
  const [schreibt, setSchreibt] = useState(false);
  // Beside the text an entry appears together with its mark, not ahead of it.
  const [belegtBis, setBelegtBis] = useState(0);
  const amText = schreibt || r.schritt ? r.answer.slice(0, belegtBis) : r.answer;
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
  // The list begins with what the answer rests on: at an agenda item that is
  // mostly its own template or motion, not the decisions found beside it.
  if (zitierte.length === 0 && buchstaben.size > 0) belege.sort((a, b) => Number(b.key === "attachments") - Number(a.key === "attachments"));
  const mitBelegen = belege.length > 0 && Boolean(r.answer) && !r.schritt && !schreibt && !r.anderesThema && !r.fehler;
  // With room the evidence stands beside the text in a form of its own
  // (`BelegeSpalte`), below it stays folded, else every answer looks twice as
  // long (Tim, 21.12.2026). The container query decides, this only reads it.
  const rundeRef = useRef<HTMLDivElement | null>(null);
  const [neben, setNeben] = useState(false);
  useLayoutEffect(() => {
    const el = rundeRef.current;
    if (!gross || !el) return;
    const messe = () => setNeben(getComputedStyle(el).display === "grid");
    messe();
    const beobachter = new ResizeObserver(messe);
    beobachter.observe(el);
    return () => beobachter.disconnect();
  }, [gross]);
  const textRef = useBleibtStehen<HTMLDivElement>(neben);
  // The number under the pointer, or the one just tapped: its entry lights up.
  const [zeigt, setZeigt] = useState<string | null>(null);
  const spalte = `frage-${r.key}-beleg`;
  const zumBeleg = (marke: string) => {
    setZeigt(marke);
    document.getElementById(`${spalte}-${marke}`)?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  };
  const marke = (e: React.SyntheticEvent) =>
    neben && setZeigt((e.target as Element).closest<HTMLElement>("[data-beleg]")?.dataset.beleg ?? null);
  return (
    <div ref={rundeRef} className={cn(gross && "@4xl/thema:grid @4xl/thema:grid-cols-[minmax(0,2fr)_minmax(0,1fr)] @4xl/thema:items-start @4xl/thema:gap-x-10")}>
      {/* z-[1]: both columns are sticky, and the later one covered the star's
          card, which reaches out of the text column. */}
      <div ref={textRef} className={cn("min-w-0", gross && "@4xl/thema:sticky @4xl/thema:z-[1]")}
        onMouseOver={marke} onMouseLeave={() => setZeigt(null)} onFocus={marke} onBlur={() => setZeigt(null)}>
        {r.bezug && <p className="mb-1 flex justify-end"><BezugChip r={r.bezug} /></p>}
        <p className={cn("ml-auto w-fit max-w-[92%] text-foreground", gross
          ? "rounded-[18px] rounded-br-[6px] border border-primary/[0.18] bg-primary/[0.07] px-4 py-2.5 text-lese"
          : "rounded-2xl rounded-br-md bg-primary/[0.08] px-3 py-2 text-[14.5px] leading-relaxed")}>
          {r.question}
        </p>
        <div className={cn("relative text-foreground", gross ? "mt-4 text-lese" : "mt-2 text-[14.5px] leading-relaxed")}>
          {r.answer ? (
            <StromText text={r.answer} live laeuft={r.schritt != null} sofort={Boolean(r.abgebrochen || r.fehler)} onSchreibt={setSchreibt} onBelegt={setBelegtBis}>
              {(sichtbar, schreibmarke) => (
                <AntwortText text={schreibmarke ? sichtbar : sichtbar.trimEnd()} idToNum={idToNum} tabellenHilfen={r.tabellenHilfen}
                  ende={schreibmarke ?? (stern && !r.schritt && !r.anderesThema ? STERN_AM_ENDE : null)}
                  anlBuchstaben={buchstaben} onAnlage={neben ? (nr) => zumBeleg(buchstaben.get(nr) ?? "") : zurAnlage}
                  onJump={neben ? (id) => zumBeleg(String(idToNum.get(id))) : undefined} quelleHref={(n) => {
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
                : r.fehler === "stopp" ? "Gestoppt."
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
      {neben ? r.answer && !r.anderesThema && !r.fehler && (
        <BelegeSpalte text={amText} sources={r.sources} attachments={attachments}
          debates={debates} press={press} fertig={mitBelegen} zeigt={zeigt} ankerPrefix={spalte} />
      ) : mitBelegen && (
        <div className="mt-3 min-w-0 motion-safe:animate-in motion-safe:fade-in-0">
          <AnswerBlocks blocks={belege} open={offen} onToggle={klappe} />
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
// The word joiner keeps it on the line of the last word.
const STERN_AM_ENDE = (
  <span className="whitespace-nowrap">{"\u2060"}<KiStern text="Automatische Antwort aus dem Ratsarchiv. Kann unvollständig sein — Quellen prüfen."
    className="static ml-1 [&_[role=tooltip]]:bottom-auto [&_[role=tooltip]]:left-0 [&_[role=tooltip]]:mb-0 [&_[role=tooltip]]:-translate-y-full [&_[role=tooltip]]:translate-x-0 @4xl/thema:[&_[role=tooltip]]:left-auto" /></span>
);
const GROSS_RAND = "px-3.5 pt-3.5 ab-tablet:px-6 ab-tablet:pt-6";
const PILLE = "inline-flex min-h-9 items-center whitespace-nowrap rounded-full bg-primary/[0.09] px-4 text-sm font-medium text-primary transition-colors hover:bg-primary/[0.16]";

/** The field on the tinted surface: white, with the send button inside it in
 *  full colour. 16 px type, or Safari on the iPhone zooms into the page. */
const TAFEL_FELD = "mx-4 mb-3 flex h-[3.375rem] items-center gap-1 rounded-2xl border-[1.5px] border-primary/45 bg-card pl-3.5 pr-1.5 shadow-sm transition-shadow focus-within:border-primary focus-within:ring-2 focus-within:ring-primary/40";
const TAFEL_FRAGE = "flex w-max max-w-[17rem] flex-none items-center gap-3 rounded-2xl bg-primary/[0.1] px-3.5 py-2 text-left text-sm font-medium leading-snug text-primary transition-colors hover:bg-primary/[0.16]"
  + " breit:min-h-11 breit:w-full breit:max-w-none breit:justify-between breit:rounded-lg breit:bg-transparent breit:px-2 breit:font-normal breit:text-foreground breit:hover:bg-primary/[0.08]";

/** The suggestions on the tinted surface: one row to scroll on a phone, so
 *  that the content of the page follows soon; rows between hairlines in the
 *  column beside it. */
function TafelFragen({ children }: { children: React.ReactNode[] }) {
  if (children.length === 0) return null;
  return (
    <ScrollZeile className="flex gap-2 px-4 pb-4 breit:block breit:px-2 breit:pb-2 breit:[&>*+*]:relative breit:[&>*+*]:before:absolute breit:[&>*+*]:before:inset-x-2 breit:[&>*+*]:before:top-0 breit:[&>*+*]:before:h-px breit:[&>*+*]:before:bg-border">
      {children}
    </ScrollZeile>
  );
}

function TafelPfeil() {
  return <ArrowRight className="hidden h-4 w-4 flex-none text-primary breit:block" aria-hidden />;
}

/** „Frag den Rat“ as a surface of its own beside the content (Tim, 23.12.2026:
 *  the core of the whole thing, and it did not stand out). As a white card
 *  with a small headline it looked like every other card of the page; the
 *  field came last, below four framed suggestions. `id` names the headline. */
export function FragTafel({ id, zu, hinweis, className, faltbar = false, ...chat }: {
  id: string;
  /** What the question is about, under the headline: „zu Ö 6.1 und seinen 5 Unterlagen“. */
  zu: string;
  /** Behind the AI star of the headline. */
  hinweis: string;
  className?: string;
  /** Inside `DetailLayout` only: while the page has one column, a single row
   *  that opens on a tap — the suggestions, too, only then. The chat itself is
   *  there all along, so a conversation survives folding and turning the
   *  phone. */
  faltbar?: boolean;
} & Pick<Parameters<typeof FragDenRatChat>[0], "seite" | "vorschlaege" | "fallbackHref" | "zurueck" | "platzhalter" | "ablage">) {
  const [offen, setOffen] = useState(false);
  const zeile = useRef<HTMLButtonElement | null>(null);
  const tafel = useRef<HTMLElement | null>(null);
  // Back from signing in with a question, or a link to the panel itself.
  useLayoutEffect(() => {
    if (!faltbar) return;
    if (new URLSearchParams(window.location.search).has("frage") || window.location.hash === `#${id}`) setOffen(true);
  }, [faltbar, id]);
  const aufklappen = () => {
    setOffen(true);
    requestAnimationFrame(() => tafel.current?.querySelector("input")?.focus());
  };
  const zuklappen = () => {
    setOffen(false);
    requestAnimationFrame(() => zeile.current?.focus());
  };
  const flaeche = (
    <section ref={tafel} aria-labelledby={id}
      className={cn("hh-seitenbuehne min-w-0 overflow-clip rounded-[20px]", className, faltbar && !offen && "hidden @4xl/detail:block")}>
      <div className={cn("flex flex-wrap items-baseline justify-between gap-x-3 px-4 pb-3 pt-3.5 breit:block breit:pt-4",
        faltbar && "pr-14 @4xl/detail:pr-4")}>
        <h2 id={id} className="font-display text-xl font-bold tracking-tight text-foreground breit:text-[1.375rem]">
          Frag den Rat <KiStern className="ml-0.5" text={hinweis} />
        </h2>
        <p className="text-sm text-muted-foreground">{zu}</p>
      </div>
      <FragDenRatChat {...chat} tafel rollen gerufen={faltbar ? () => setOffen(true) : undefined} />
    </section>
  );
  if (!faltbar) return flaeche;
  return (
    <div className="relative">
      {!offen && (
        <button ref={zeile} type="button" onClick={aufklappen} aria-expanded={false}
          className="flex h-11 w-full items-center gap-2.5 rounded-xl border-[1.5px] border-primary/40 bg-card pl-3 pr-1.5 text-left text-[0.9375rem] text-muted-foreground transition-colors hover:border-primary/70 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 @4xl/detail:hidden print:hidden">
          <Sparkles className="h-[18px] w-[18px] flex-none text-primary" aria-hidden />
          <span className="min-w-0 flex-1 truncate">Frag den Rat dazu …</span>
          <span className="flex h-8 w-8 flex-none items-center justify-center rounded-lg bg-primary text-primary-foreground"><ArrowRight className="h-4 w-4" aria-hidden /></span>
        </button>
      )}
      {flaeche}
      {offen && (
        <button type="button" onClick={zuklappen} aria-label="Frag den Rat zuklappen"
          className="absolute right-1 top-1 inline-flex h-11 w-11 items-center justify-center rounded-xl text-muted-foreground hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring @4xl/detail:hidden print:hidden">
          <ChevronUp className="h-5 w-5" aria-hidden />
        </button>
      )}
    </div>
  );
}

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

function Feld({ wert, setzen, platzhalter, gross = false, tafel = false, className }: {
  wert: string; setzen: (s: string) => void; platzhalter: string; gross?: boolean; tafel?: boolean; className?: string;
}) {
  return (
    <>
      <label className="sr-only" htmlFor="seiten-frage">{platzhalter}</label>
      <input id="seiten-frage" value={wert} onChange={(e) => setzen(e.target.value)} placeholder={platzhalter}
        maxLength={FRAGE_MAX} aria-describedby={frageZaehler(wert) ? "seiten-frage-zaehler" : undefined}
        className={gross || tafel
          ? cn("h-full min-w-0 flex-1 text-ellipsis bg-transparent text-base text-foreground outline-none placeholder:text-muted-foreground focus-visible:outline-none", gross && "ab-tablet:text-lg")
          : cn("min-h-11 min-w-0 flex-1 rounded-xl border border-input bg-background px-3 text-sm", className)} />
      <FrageZaehler id="seiten-frage-zaehler" frage={wert} className="self-center" />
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
