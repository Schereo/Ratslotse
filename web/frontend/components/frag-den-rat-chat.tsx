"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { ArrowRight, ChevronDown, FileText, RotateCcw, Square, X } from "lucide-react";

import { AntwortText } from "@/components/qa-bausteine";
import { useChatBridge } from "@/components/notiz/chat-bridge";
import { docRefHref, docRefName, type DocRefAttrs } from "@/lib/doc-ref";
import { GespraecheEinwilligung } from "@/components/gespraeche-einwilligung";
import { reportBadgeEvent } from "@/components/badges";
import { apiUrl } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { chipMerken } from "@/lib/chip-frage";
import { limitArt } from "@/lib/frage-limit";
import { fmtDatumKurz, zitatNummern } from "@/lib/qa-belege";
import { ASK_SCHRITTE, type AskSchritt } from "@/lib/qa-schritte";
import { decisionHref } from "@/lib/routes";
import { leseSseStrom } from "@/lib/sse";
import type { QaSource } from "@/lib/types";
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

type Runde = {
  key: number;
  question: string;
  /** Die Stelle in einer Unterlage, zu der gefragt wurde (Verweis aus der Notiz). */
  bezug?: DocRefAttrs;
  answer: string;
  sources: QaSource[];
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
export function FragDenRatChat({ seite, vorschlaege, fallbackHref, platzhalter, rollen = false, vorschlaegeKlasse, kompakt = false, neben }: {
  seite: ChatSeite;
  vorschlaege: string[];
  /** Ohne Konto: wohin eine Frage führt. */
  fallbackHref: (frage: string) => string;
  platzhalter: string;
  /** Das Gespräch bekommt eine feste Höchsthöhe und rollt in sich, statt die
   *  Seite mit jeder Antwort länger zu machen (Themenseite, Tim 19.12.2026). */
  rollen?: boolean;
  /** Wie die Vorschläge stehen — ohne Angabe untereinander. Oben auf der
   *  Themenseite stehen sie nebeneinander (Tim, 21.12.2026). */
  vorschlaegeKlasse?: string;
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
        else if (msg.type === "sources") patchLetzte(() => ({ sources: (msg.sources as QaSource[]) ?? [] }));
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
        <Vorschlaege fragen={vorschlaege} href={fallbackHref} klasse={vorschlaegeKlasse} />
        <form className="flex gap-2 px-4 pb-4" onSubmit={(e) => {
          e.preventDefault();
          const q = frage.trim();
          if (q.length < 4) return;
          chipMerken(q);
          window.location.assign(fallbackHref(q));
        }}>
          <Feld wert={frage} setzen={setFrage} platzhalter={platzhalter} />
          <Senden />
        </form>
      </>
    );
  }

  const letzte = runden[runden.length - 1];
  const chips = runden.length === 0 ? vorschlaege : (!laedt && letzte?.followups.length ? letzte.followups : []);
  return (
    <>
      {runden.length > 0 && (
        <div ref={boxRef} {...(rollen
          // Ein rollender Bereich muss auch ohne Maus erreichbar sein.
          ? { role: "log", "aria-label": "Gespräch", tabIndex: 0,
              onWheel: () => { folgen.current = false; }, onTouchMove: () => { folgen.current = false; },
              onKeyDown: () => { folgen.current = false; } }
          : { "aria-live": "polite" as const })}
          className={cn("space-y-4 px-4 pt-4", rollen
            && "max-h-[min(32rem,65svh)] overflow-y-auto overscroll-contain border-b border-border pb-4 outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary",
            kompakt && "mb-3 rounded-2xl border bg-card shadow-sm")}>
          {runden.map((r, i) => (
            <div key={r.key} ref={i === runden.length - 1 ? letzteRef : undefined}>
              <RundeAnsicht r={r} woanders={fallbackHref}
                nochmal={() => { setRunden((rs) => rs.filter((x) => x.key !== r.key)); void fragen(r.question, false); }} />
            </div>
          ))}
          <div ref={endeRef} />
        </div>
      )}
      {wartend && (einstellung === null || einstellung === undefined) && (
        <div className={kompakt ? "mb-3" : "px-4 pt-4"}>
          <GespraecheEinwilligung kompakt onEntschieden={(merken) => {
            setEinstellung(merken ? 1 : 0);
            const w = wartend;
            setWartend(null);
            void fragen(w.text, w.ausVorschlag, true);
          }} />
        </div>
      )}
      {chips.length > 0 && (
        <ul className={cn(vorschlaegeKlasse ?? "space-y-2", kompakt ? "mb-3" : "p-4 pb-0")}>
          {chips.map((q) => (
            <li key={q}>
              <button type="button" onClick={() => void fragen(q, true)} disabled={laedt}
                className="flex min-h-11 w-full items-center justify-between gap-2 rounded-xl border border-primary/30 bg-primary/[0.04] px-3 py-2 text-left text-sm text-foreground hover:bg-primary/[0.08] disabled:opacity-60">
                {q} <ArrowRight className="h-4 w-4 flex-none text-primary" aria-hidden />
              </button>
            </li>
          ))}
        </ul>
      )}
      {bezug && (
        <div className="flex items-center gap-2 px-4 pt-4 text-sm">
          <span className="flex-none text-muted-foreground">Zu</span>
          <span className="flex min-w-0 flex-1"><BezugChip r={bezug} /></span>
          <button type="button" onClick={() => setBezug(null)} aria-label={`Bezug entfernen: ${docRefName(bezug)}`}
            className="ml-auto inline-flex h-11 w-11 flex-none items-center justify-center rounded-lg text-muted-foreground hover:bg-accent hover:text-foreground">
            <X className="h-4 w-4" aria-hidden />
          </button>
        </div>
      )}
      <form ref={formRef} className={cn("flex gap-2", !kompakt && "p-4")} onSubmit={(e) => { e.preventDefault(); void fragen(frage, false); }}>
        <Feld wert={frage} setzen={setFrage} className={kompakt ? "bg-card text-[0.9375rem]" : undefined}
          platzhalter={bezug ? `Deine Frage zu ${bezug.page ? `Seite ${bezug.page}` : "dieser Unterlage"} …`
            : runden.length ? "Nachfragen …" : platzhalter} />
        {laedt ? (
          <button type="button" onClick={stopp} aria-label="Antwort anhalten"
            className="inline-flex h-11 w-11 flex-none items-center justify-center rounded-xl border border-border text-foreground hover:bg-accent">
            <Square className="h-4 w-4" aria-hidden />
          </button>
        ) : <Senden disabled={frage.trim().length < 4} />}
        {neben}
      </form>
      {gespraechId != null && einstellung === 1 && !laedt && (
        <p className={cn("text-sm", !kompakt && "-mt-2 px-4 pb-3")}>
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

function RundeAnsicht({ r, nochmal, woanders }: {
  r: Runde; nochmal: () => void;
  /** Where the same question goes when it is about another topic. */
  woanders: (frage: string) => string;
}) {
  // Folded by default (Tim, 21.12.2026): the numbers in the text already lead
  // to each source, the list below made every answer look twice as long.
  const [quellenOffen, setQuellenOffen] = useState(false);
  // In the rolling conversation the list opens below the fold of its box;
  // the toggle travels along, so a list taller than the box keeps it in view.
  const quellenRef = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    if (quellenOffen) quellenRef.current?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [quellenOffen]);
  const idToNum = useMemo(() => zitatNummern(r.answer, r.sources.map((s) => s.id)), [r.answer, r.sources]);
  const belege = useMemo(() => {
    const byId = new Map(r.sources.map((s) => [s.id, s]));
    return [...idToNum.keys()].map((id) => byId.get(id)).filter((s): s is QaSource => !!s);
  }, [idToNum, r.sources]);
  return (
    <div>
      {r.bezug && <p className="mb-1 flex justify-end"><BezugChip r={r.bezug} /></p>}
      <p className="ml-auto w-fit max-w-[92%] rounded-2xl rounded-br-md bg-primary/[0.08] px-3 py-2 text-sm text-foreground">
        {r.question}
      </p>
      <div className="mt-2 text-[14.5px] leading-relaxed text-foreground">
        {r.answer ? (
          <AntwortText text={r.answer} idToNum={idToNum} tabellenHilfen={r.tabellenHilfen} quelleHref={(n) => {
            const id = [...idToNum.entries()].find(([, nr]) => nr === n)?.[0];
            return id != null ? decisionHref(id) : "#";
          }} />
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
      {belege.length > 0 && !r.schritt && (
        <div ref={quellenRef} className="mt-2 border-t border-border">
          <button type="button" onClick={() => setQuellenOffen((o) => !o)} aria-expanded={quellenOffen}
            aria-controls={`frage-${r.key}-quellen`}
            className="-ml-1.5 inline-flex min-h-11 items-center gap-2 rounded-md px-1.5 text-sm font-medium text-primary outline-none hover:underline focus-visible:ring-2 focus-visible:ring-primary">
            {belege.length === 1 ? "1 Quelle" : `${belege.length} Quellen`}
            <ChevronDown className={cn("h-3.5 w-3.5 transition-transform", quellenOffen && "rotate-180")} aria-hidden />
          </button>
          <ol id={`frage-${r.key}-quellen`} className={cn("space-y-1 pb-1", !quellenOffen && "hidden")}>
            {belege.map((s) => (
              <li key={s.id}>
                <Link href={decisionHref(s.id)} prefetch={false}
                  className="flex min-h-11 items-start gap-2 rounded-lg px-1 py-1 text-sm hover:bg-accent">
                  <span className="mt-0.5 font-mono text-[11px] text-muted-foreground">{idToNum.get(s.id)}</span>
                  <span className="min-w-0 flex-1">
                    <span className="line-clamp-2 text-foreground">{s.title ?? "Beschluss"}</span>
                    <span className="block text-xs text-muted-foreground">{s.committee} · {fmtDatumKurz(s.session_date)}</span>
                  </span>
                </Link>
              </li>
            ))}
          </ol>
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

function Vorschlaege({ fragen, href, klasse }: { fragen: string[]; href: (q: string) => string; klasse?: string }) {
  return (
    <ul className={cn(klasse ?? "space-y-2", "p-4")}>
      {fragen.map((q) => (
        <li key={q}>
          <Link href={href(q)} prefetch={false} onClick={() => chipMerken(q)}
            className="flex min-h-11 items-center justify-between gap-2 rounded-xl border border-primary/30 bg-primary/[0.04] px-3 py-2 text-sm text-foreground hover:bg-primary/[0.08]">
            {q} <ArrowRight className="h-4 w-4 flex-none text-primary" aria-hidden />
          </Link>
        </li>
      ))}
    </ul>
  );
}

function Feld({ wert, setzen, platzhalter, className }: {
  wert: string; setzen: (s: string) => void; platzhalter: string; className?: string;
}) {
  return (
    <>
      <label className="sr-only" htmlFor="seiten-frage">{platzhalter}</label>
      <input id="seiten-frage" value={wert} onChange={(e) => setzen(e.target.value)} placeholder={platzhalter}
        className={cn("min-h-11 min-w-0 flex-1 rounded-xl border border-input bg-background px-3 text-sm", className)} />
    </>
  );
}

function Senden({ disabled = false }: { disabled?: boolean }) {
  return (
    <button type="submit" aria-label="Frage stellen" disabled={disabled}
      className="inline-flex h-11 w-11 flex-none items-center justify-center rounded-xl bg-primary text-primary-foreground hover:bg-primary/90 disabled:opacity-50">
      <ArrowRight className="h-4 w-4" aria-hidden />
    </button>
  );
}
