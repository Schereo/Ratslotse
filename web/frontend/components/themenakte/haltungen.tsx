"use client";

// „Wer wofür stand“: the parties and groups across all sessions of council
// and committees — and, folded below, the one curated debate speech by speech.

import { useRef, useState } from "react";
import { ChevronDown } from "lucide-react";
import { KiStern } from "@/components/ki-stern";
import { Segmented } from "@/components/ui/segmented";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import type { ApiAntwort } from "@/lib/vertrag";
import {
  AlleZeigen, ART_FORM, datumKurz, mal, Partei, QuelleLink, STERN, TextMitZitaten, Titel, zahl, type Themenakte,
} from "./bausteine";

type Debatte = NonNullable<Themenakte["debatte"]>;
type Fraktion = Debatte["gruppen"][number];
type Beitrag = Fraktion["beitraege"][number];
type Wortlaute = ApiAntwort<"/council/themenakte/{key}/debatte">;
type Parteien = NonNullable<Themenakte["fraktionen"]>;
type Gruppe = Parteien["gruppen"][number];
type Zeile = Gruppe["zeilen"][number];
type Frage = Parteien["fragen"][number];
type StimmenListen = ApiAntwort<"/council/themenakte/{key}/stimmen">;

const KNOPF_ZEILE = "w-full text-left outline-none transition-colors hover:bg-primary/[0.04] focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary";

/** One position of a party in one debate: when and where on the left, the
 *  sentence of the reading register on the right, with the agenda item and
 *  the page of the minutes. */
function ZeileEintrag({ z }: { z: Zeile }) {
  return (
    <li className="grid min-w-0 gap-x-6 gap-y-1 py-3 @4xl/thema:grid-cols-[13rem_minmax(0,1fr)]">
      <p className="text-meta text-muted-foreground">
        <span className="font-medium tabular-nums text-foreground">{datumKurz(z.date)}</span> · {z.committee}
        {z.als && <span className="block">als {z.als}</span>}
      </p>
      <div className="min-w-0">
        <p className="max-w-[75ch] text-pretty text-[0.9375rem] leading-relaxed text-foreground">{z.satz}</p>
        <p className="flex flex-wrap gap-x-5">
          <QuelleLink label="Tagesordnungspunkt" href={z.href} />
          <QuelleLink label="Protokoll" href={z.protokoll_href} />
        </p>
      </div>
    </li>
  );
}

const ANFANG = 8;

/** Every debate a party spoke in, newest first. */
function Debatten({ g, zeilen }: { g: Gruppe; zeilen: Zeile[] | undefined }) {
  const [alle, setAlle] = useState(false);
  const liste = zeilen ?? g.zeilen;
  return (
    <>
      <ul className="divide-y divide-border/70">
        {(alle ? liste : liste.slice(0, ANFANG)).map((z, i) => <ZeileEintrag key={`${z.date}-${z.href}-${i}`} z={z} />)}
      </ul>
      {!alle && liste.length > ANFANG && <AlleZeigen onClick={() => setAlle(true)}>Alle {liste.length} zeigen</AlleZeigen>}
    </>
  );
}

const jahre = (von: string, bis: string) => (von === bis ? von : `${von}–${bis}`);

/** What a party's row unfolds to: its position over the years with the pages
 *  of the minutes, below it the debates it spoke in. Without a position by
 *  hand the debates stand right there. */
function ParteiDetail({ g, zeilen, laden }: { g: Gruppe; zeilen: Zeile[] | undefined; laden: () => void }) {
  const [offen, setOffen] = useState(false);
  if (!g.haltung) return <Debatten g={g} zeilen={zeilen} />;
  const id = `debatten-${schluessel(g.key)}`;
  return (
    <>
      <p className="max-w-[75ch] text-pretty text-quelle leading-relaxed text-foreground">
        <TextMitZitaten stuecke={g.haltung.stuecke} quellen={g.haltung.quellen} />
      </p>
      <button type="button" onClick={() => { setOffen((o) => !o); laden(); }} aria-expanded={offen} aria-controls={id}
        className="-ml-1.5 inline-flex min-h-11 items-center gap-1.5 rounded-md px-1.5 text-sm font-semibold text-primary outline-none hover:underline focus-visible:ring-2 focus-visible:ring-primary">
        {g.anzahl === 1 ? "Die Debatte" : `Alle ${g.anzahl} Debatten`}
        <ChevronDown className={cn("h-4 w-4 transition-transform", offen && "rotate-180")} aria-hidden />
      </button>
      <div id={id} hidden={!offen}><Debatten g={g} zeilen={zeilen} /></div>
    </>
  );
}

const schluessel = (key: string) => key.toLowerCase().replace(/[^a-z0-9]+/g, "-");
const ART_WORT: Record<string, string> = { yes: "dafür", partly: "teils oder offen", no: "kritisch" };
const RASTER = "@4xl/thema:grid-cols-[var(--spalten)]";

/** One row of the table: the party and its answer to each question. On a
 *  phone one question at a time, chosen above. */
function TabellenZeile({ g, fragen, spalte, offen, onToggle, zeilen, laden }: {
  g: Gruppe; fragen: Frage[]; spalte: number; offen: boolean; onToggle: () => void; zeilen: Zeile[] | undefined; laden: () => void;
}) {
  const id = `partei-${schluessel(g.key)}`;
  const leer = !g.antworten.some(Boolean);
  return (
    <li>
      <button type="button" onClick={onToggle} aria-expanded={offen} aria-controls={id}
        className={cn(KNOPF_ZEILE, RASTER, "group/partei grid min-h-14 grid-cols-[minmax(0,8.25rem)_minmax(0,1fr)_1.25rem] items-center gap-2.5 px-4 py-2 @4xl/thema:px-7")}>
        <Partei name={g.party} className="group-hover/partei:text-primary" />
        {/* No answer to any of the questions: what the row unfolds to instead of an empty stretch. */}
        {leer && (
          <span className="text-meta text-muted-foreground @4xl/thema:px-3" style={{ gridColumn: "2 / -2" }}>
            {mal(g.anzahl, "andere Debatte", "andere Debatten")}, {jahre(g.von, g.bis)}
          </span>
        )}
        {!leer && fragen.map((f, i) => {
          const a = g.antworten[i];
          return (
            <span key={f.frage} className={cn("min-w-0", i === spalte ? "block" : "hidden @4xl/thema:block")}>
              <span className="sr-only">{f.jahr}, {f.frage}: {a ? `${ART_WORT[a.art] ?? ""}, ` : "nichts gefunden"}</span>
              {a && (
                <span className={cn("flex min-h-9 items-center rounded-[10px] px-3 py-1.5 text-pretty hyphens-auto [hyphenate-limit-chars:7_3_3] text-sm @6xl/thema:[hyphenate-limit-chars:14_5_5] font-medium leading-tight text-foreground", ART_FORM[a.art])}>{a.text}</span>
              )}
            </span>
          );
        })}
        <ChevronDown className={cn("h-[1.125rem] w-[1.125rem] text-primary transition-transform", offen && "rotate-180")} aria-hidden />
      </button>
      <div id={id} hidden={!offen} className="px-4 pb-3 pl-[2.125rem] @4xl/thema:pl-[calc(1.75rem+var(--name)+0.625rem+0.75rem)] @4xl/thema:pr-14">
        <ParteiDetail g={g} zeilen={zeilen} laden={laden} />
      </div>
    </li>
  );
}

/** The table: the questions the council had to answer, and what each party
 *  answered. Its rows open to the full position. */
function Tabelle({ parteien, offen, umschalten, zeilen, laden }: {
  parteien: Parteien; offen: Set<string>; umschalten: (key: string) => void; zeilen: Map<string, Zeile[]>; laden: () => void;
}) {
  const fragen = parteien.fragen;
  // On a phone the newest question comes first into view.
  const [spalte, setSpalte] = useState(fragen.length - 1);
  return (
    <div className="overflow-hidden rounded-[20px] border border-border bg-card shadow-sm @4xl/thema:rounded-3xl"
      style={{ "--name": "13rem", "--spalten": `var(--name) repeat(${fragen.length}, minmax(0, 1fr)) 1.25rem` } as React.CSSProperties}>
      <div className="px-4 pt-4 @4xl/thema:hidden">
        <Segmented tone="primary" value={String(spalte)} onChange={(v) => setSpalte(Number(v))}
          options={fragen.map((f, i) => ({ value: String(i), label: f.jahr }))} />
      </div>
      <div className={cn(RASTER, "gap-2.5 px-4 pb-4 pt-3 @4xl/thema:grid @4xl/thema:border-b @4xl/thema:border-border @4xl/thema:bg-primary/[0.05] @4xl/thema:px-7 @4xl/thema:py-5")}>
        <span className="hidden @4xl/thema:block" />
        {fragen.map((f, i) => (
          <div key={f.frage} className={cn("min-w-0", i !== spalte && "hidden @4xl/thema:block")}>
            <h3 className="font-display text-2xl font-bold leading-tight tracking-tight tabular-nums text-primary">{f.jahr}</h3>
            <p className="mt-0.5 text-pretty hyphens-auto [hyphenate-limit-chars:9_4_4] text-[0.9375rem] @6xl/thema:[hyphenate-limit-chars:14_5_5] font-semibold leading-snug text-foreground">{f.frage}</p>
            <p className="text-pretty hyphens-auto [hyphenate-limit-chars:9_4_4] text-meta @6xl/thema:[hyphenate-limit-chars:14_5_5] leading-snug text-muted-foreground">{f.ausgang}</p>
          </div>
        ))}
      </div>
      <ul className="divide-y divide-border/70 border-t border-border/70 @4xl/thema:border-t-0">
        {parteien.gruppen.map((g) => (
          <TabellenZeile key={g.key} g={g} fragen={fragen} spalte={spalte} offen={offen.has(g.key)} onToggle={() => umschalten(g.key)}
            zeilen={zeilen.get(g.key)} laden={laden} />
        ))}
      </ul>
      <p className="flex flex-wrap gap-x-6 gap-y-1.5 border-t border-border px-4 py-3 text-meta text-muted-foreground @4xl/thema:px-7">
        {(["yes", "partly", "no"] as const).map((a) => (
          <span key={a} className="flex items-center gap-2"><span aria-hidden className={cn("h-3.5 w-[1.375rem] rounded", ART_FORM[a])} />{ART_WORT[a]}</span>
        ))}
        <span>leer: nichts gefunden</span>
      </p>
    </div>
  );
}

/** Pages without curated questions: per party its newest line, and unfolded
 *  every debate it spoke in. */
function ParteiListe({ parteien, offen, umschalten, zeilen, laden }: {
  parteien: Parteien; offen: Set<string>; umschalten: (key: string) => void; zeilen: Map<string, Zeile[]>; laden: () => void;
}) {
  return (
    <ul className="divide-y divide-border/70 overflow-hidden rounded-[20px] border border-border bg-card shadow-sm @4xl/thema:rounded-3xl">
      {parteien.gruppen.map((g) => {
        const auf = offen.has(g.key);
        const id = `partei-${schluessel(g.key)}`;
  const leer = !g.antworten.some(Boolean);
        const erste = g.zeilen[0];
        return (
          <li key={g.key}>
            <button type="button" onClick={() => umschalten(g.key)} aria-expanded={auf} aria-controls={id}
              className={cn(KNOPF_ZEILE, "group/partei grid grid-cols-[minmax(0,1fr)_1.25rem] items-start gap-x-4 gap-y-1 px-4 py-3.5 @4xl/thema:grid-cols-[13rem_minmax(0,1fr)_1.25rem] @4xl/thema:px-7")}>
              <span className="min-w-0">
                <Partei name={g.party} className="group-hover/partei:text-primary" />
        {/* No answer to any of the questions: what the row unfolds to instead of an empty stretch. */}
        {leer && (
          <span className="text-meta text-muted-foreground @4xl/thema:px-3" style={{ gridColumn: "2 / -2" }}>
            {mal(g.anzahl, "andere Debatte", "andere Debatten")}, {jahre(g.von, g.bis)}
          </span>
        )}
                <span className="mt-0.5 block pl-[1.125rem] text-meta text-muted-foreground">{mal(g.anzahl, "Debatte", "Debatten")} · {jahre(g.von, g.bis)}</span>
              </span>
              {erste && (
                <span className={cn("col-start-1 row-start-2 min-w-0 pl-[1.125rem] text-pretty text-[0.9375rem] leading-relaxed text-foreground @4xl/thema:col-start-2 @4xl/thema:row-start-1 @4xl/thema:pl-0", auf && "hidden")}>
                  <span className="line-clamp-3 @4xl/thema:line-clamp-2">
                    <span className="text-meta text-muted-foreground">{datumKurz(erste.date)}<span className="hidden @4xl/thema:inline"> · {erste.committee}</span>: </span>{erste.satz}
                  </span>
                </span>
              )}
              <ChevronDown className={cn("col-start-2 row-start-1 mt-0.5 h-[1.125rem] w-[1.125rem] text-primary transition-transform @4xl/thema:col-start-3", auf && "rotate-180")} aria-hidden />
            </button>
            <div id={id} hidden={!auf} className="px-4 pb-3 pl-[2.125rem] @4xl/thema:px-7">
              <ParteiDetail g={g} zeilen={zeilen.get(g.key)} laden={laden} />
            </div>
          </li>
        );
      })}
    </ul>
  );
}

/** One speech: name and a preview of the automatic summary. Opened, it shows
 *  what the minutes say — the whole passage, fetched once for the debate —
 *  and leads to that page of the minutes. Until the passage is there (or
 *  where the minutes could not be matched), the summary stands in full. */
function BeitragZeile({ b, offen, wortlaut, onToggle }: {
  b: Beitrag; offen: boolean; wortlaut: string | undefined; onToggle: () => void;
}) {
  const id = `stimme-${b.nr}`;
  return (
    <li className={cn("min-w-0", offen && "bg-primary/[0.04]")}>
      <button type="button" onClick={onToggle} aria-expanded={offen} aria-controls={id}
        className={cn(KNOPF_ZEILE, "group/beitrag flex min-h-11 items-start gap-3 px-4 py-3 @4xl/thema:px-7")}>
        <span className="min-w-0 flex-1 text-hinweis text-muted-foreground @4xl/thema:grid @4xl/thema:grid-cols-[13rem_minmax(0,1fr)] @4xl/thema:gap-x-6">
          <span className={cn("font-semibold group-hover/beitrag:text-primary", offen ? "text-primary" : "text-foreground")}>
            {b.name}
            {b.amt && <span className="text-meta font-normal text-muted-foreground">{", "}{b.amt}</span>}
          </span>
          {!offen && <span className="line-clamp-2 text-pretty">{b.text}</span>}
        </span>
        <ChevronDown className={cn("mt-1 h-4 w-4 shrink-0 text-primary transition-transform", offen && "rotate-180")} aria-hidden />
      </button>
      <div id={id} hidden={!offen} className="px-4 pb-5 @4xl/thema:px-7">
        {wortlaut ? (
          <>
            <p className="text-meta font-semibold text-primary">Im Protokoll</p>
            {/* A long passage spans the group, with two balanced columns
                instead of an empty sidebar beside the entire transcript. */}
            <p className={cn("mt-1.5 gap-x-10 whitespace-pre-line text-lese text-foreground", wortlaut.length >= 400 && "@4xl/thema:columns-2")}>{wortlaut}</p>
          </>
        ) : (
          <p className="text-lese text-foreground">{b.text}</p>
        )}
        {b.href && <p className="mt-2"><QuelleLink label={b.seite ? `Protokoll, Seite ${b.seite}` : "Protokoll"} href={b.href} /></p>}
      </div>
    </li>
  );
}

const HALTUNG: Record<string, { label: string; art: string }> = {
  "dafür": { label: "dafür", art: "yes" }, "gewandelt": { label: "Haltung gewandelt", art: "partly" }, "dagegen": { label: "dagegen", art: "no" },
};

/** A party and its position introduce the complete list of its speakers. */
function FraktionBlock({ g, offen, wortlaute, onToggle }: {
  g: Fraktion; offen: Set<number>; wortlaute: Map<number, string>; onToggle: (nr: number) => void;
}) {
  const haltung = HALTUNG[g.stance];
  return (
    <li className="min-w-0">
      <div className="grid items-start gap-x-6 gap-y-2 border-b border-border bg-muted/50 px-4 py-4 @4xl/thema:grid-cols-[13rem_minmax(0,1fr)] @4xl/thema:px-7">
        <div>
          <h4><Partei name={g.party} className="text-quelle" /></h4>
          <p className="mt-1.5 flex flex-wrap items-center gap-2 pl-[1.125rem] text-meta text-muted-foreground">
            {haltung && <span className={cn("whitespace-nowrap rounded-md px-2 py-0.5 font-medium text-foreground", ART_FORM[haltung.art])}>{haltung.label}</span>}
            {mal(g.beitraege.length, "Beitrag", "Beiträge")}
          </p>
        </div>
        {g.position && <p className="text-pretty text-quelle leading-relaxed text-foreground">{g.position}</p>}
      </div>
      <ul className="min-w-0 divide-y divide-border/70">
        {g.beitraege.map((b) => (
          <BeitragZeile key={b.nr} b={b} offen={offen.has(b.nr)} wortlaut={wortlaute.get(b.nr)} onToggle={() => onToggle(b.nr)} />
        ))}
      </ul>
    </li>
  );
}

const wechsle = <T,>(alt: Set<T>, x: T) => {
  const neu = new Set(alt);
  if (!neu.delete(x)) neu.add(x);
  return neu;
};

/** The decisive debate, bundled by council group: where each group stood,
 *  and below it every speech. The short texts are the automatic summaries of
 *  the minutes (paraphrases, so no quotation marks); a speech opens to the
 *  passage of the minutes itself. Folded below the parties across all
 *  sessions: one debate alone looks as if the others had said nothing. */
function DebatteBlock({ akte, debatte }: { akte: Themenakte; debatte: Debatte }) {
  const [auf, setAuf] = useState(false);
  const [offen, setOffen] = useState<Set<number>>(new Set());
  const [wortlaute, setWortlaute] = useState<Map<number, string>>(new Map());
  const geholt = useRef(false);
  const umschalten = (nr: number) => {
    setOffen((alt) => wechsle(alt, nr));
    if (geholt.current) return;
    geholt.current = true;
    // One request for the whole debate; if it fails, the summaries stay and
    // the next click tries again.
    api.get<Wortlaute>(`/council/themenakte/${encodeURIComponent(akte.key)}/debatte`)
      .then((d) => setWortlaute(new Map(d.beitraege.map((w) => [w.nr, w.wortlaut]))))
      .catch(() => { geholt.current = false; });
  };
  return (
    <div className="mt-4 overflow-hidden rounded-[20px] border border-border bg-card shadow-sm @4xl/thema:rounded-3xl">
      <h3>
        <button type="button" onClick={() => setAuf((o) => !o)} aria-expanded={auf} aria-controls="themenakte-debatte"
          className={cn(KNOPF_ZEILE, "group/deb flex min-h-14 items-center gap-3 px-4 py-3.5 @4xl/thema:px-7")}>
          <span className="min-w-0 flex-1 @4xl/thema:flex @4xl/thema:items-baseline @4xl/thema:gap-4">
            <span className="block text-quelle font-semibold text-foreground group-hover/deb:text-primary">Die Debatte im Einzelnen</span>
            <span className="block text-meta font-normal text-muted-foreground">{debatte.source_label} · {mal(debatte.anzahl, "Wortbeitrag", "Wortbeiträge")}</span>
          </span>
          <ChevronDown className={cn("h-[1.125rem] w-[1.125rem] shrink-0 text-primary transition-transform", auf && "rotate-180")} aria-hidden />
        </button>
      </h3>
      <div id="themenakte-debatte" hidden={!auf} className="border-t border-border">
        <ul className="divide-y divide-border">
          {debatte.gruppen.map((g) => <FraktionBlock key={g.party} g={g} offen={offen} wortlaute={wortlaute} onToggle={umschalten} />)}
        </ul>
        <p className="flex flex-wrap items-center gap-x-5 gap-y-1 border-t border-border px-4 py-3 @4xl/thema:px-7">
          {debatte.ohne_beitrag.length > 0 && (
            <span className="text-meta text-muted-foreground">Ohne Wortbeitrag: {debatte.ohne_beitrag.join(", ")}</span>
          )}
          <span className="ml-auto flex flex-wrap items-center gap-x-5 gap-y-1">
            <QuelleLink label="Beschluss" href={debatte.href} />
            {debatte.protokoll_href && <QuelleLink label="Protokoll" href={debatte.protokoll_href} />}
          </span>
        </p>
      </div>
    </div>
  );
}

/** The page carries the newest lines of each party; the first unfolding
 *  fetches the rest for all of them at once. */
export function Haltungen({ akte }: { akte: Themenakte }) {
  const parteien = akte.fraktionen;
  const debatte = akte.debatte && akte.debatte.gruppen.length > 0 ? akte.debatte : null;
  const [offen, setOffen] = useState<Set<string>>(new Set());
  const [zeilen, setZeilen] = useState<Map<string, Zeile[]>>(new Map());
  const geholt = useRef(false);
  if (!parteien && !debatte) return null;
  const laden = () => {
    if (geholt.current) return;
    geholt.current = true;
    api.get<StimmenListen>(`/council/themenakte/${encodeURIComponent(akte.key)}/stimmen`)
      .then((d) => setZeilen(new Map(d.gruppen.map((g) => [g.key, g.zeilen]))))
      .catch(() => { geholt.current = false; });
  };
  const umschalten = (key: string) => { setOffen((alt) => wechsle(alt, key)); laden(); };
  const tabelle = (parteien?.fragen ?? []).length > 0;
  const Liste = tabelle ? Tabelle : ParteiListe;
  return (
    <section id="haltungen" aria-labelledby="themenakte-haltungen" className="scroll-mt-20">
      <Titel id="themenakte-haltungen"
        angabe={parteien && `${parteien.debatten === 1 ? "1 Debatte" : `${zahl(parteien.debatten)} Debatten`}, ${jahre(parteien.von, parteien.bis)}`}>
        {tabelle ? "Wer wofür stand" : "Stimmen aus dem Rat"}
        <KiStern className={STERN} text="Die Sätze zu den einzelnen Debatten sind automatische Zusammenfassungen aus dem Protokoll, keine wörtlichen Zitate. Verbindlich ist das Protokoll im Ratsinfo." />
      </Titel>
      {parteien?.vor_neuem_rat && (
        <p className="-mt-1 mb-4 max-w-[75ch] text-pretty text-meta text-muted-foreground">
          Alle Debatten stammen aus der Zeit vor November 2026. Seitdem ist ein neu gewählter Rat im Amt.
        </p>
      )}
      {parteien && <Liste parteien={parteien} offen={offen} umschalten={umschalten} zeilen={zeilen} laden={laden} />}
      {debatte && <DebatteBlock akte={akte} debatte={debatte} />}
    </section>
  );
}
