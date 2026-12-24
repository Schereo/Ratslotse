"use client";

// „Unterlagen“: everything the page rests on, by kind — decisions, templates
// without minutes, debates, attachments, press releases.

import { useRef, useState } from "react";
import { ArrowUpRight, ChevronDown, ExternalLink } from "lucide-react";
import { OutcomeDot } from "@/components/decision-ui";
import { KiStern } from "@/components/ki-stern";
import { ReiterLeiste, type Reiter } from "@/components/ui/reiter";
import { ScrollZeile } from "@/components/ui/scroll-zeile";
import { api } from "@/lib/api";
import type { DecisionOutcome } from "@/lib/types";
import { cn } from "@/lib/utils";
import type { ApiAntwort } from "@/lib/vertrag";
import { AlleZeigen, datumKurz, mal, Partei, QuelleLink, Titel, Verweis, zahl, type Themenakte } from "./bausteine";

type Eintrag = Themenakte["teilthemen"][number]["eintraege"][number];
type Listen = ApiAntwort<"/council/themenakte/{key}/grundlage">;
type Debatte = Listen["debatten"][number];
type Anlage = Listen["anlagen"][number];
type Fach = "beschluesse" | "vorlagen" | "debatten" | "anlagen" | "presse";

const RAND = "px-4 @4xl/thema:px-7";
const KNOPF = cn(RAND, "group/z flex min-h-11 w-full items-start gap-4 py-3.5 text-left outline-none transition-colors hover:bg-primary/[0.04] focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary");
const DATUM = "text-meta tabular-nums text-muted-foreground";

function EintragZeile({ e }: { e: Eintrag }) {
  const inhalt = (
    <>
      <span className={cn(DATUM, "@2xl/thema:pt-0.5")}>{datumKurz(e.date)}</span>
      <span className="min-w-0">
        <span className="block text-pretty break-words text-[0.9375rem] font-medium leading-snug text-foreground group-hover/z:text-primary">
          {e.title}
          {e.art === "press" && <ExternalLink className="ml-1 inline h-3 w-3 -translate-y-px text-muted-foreground" aria-hidden />}
        </span>
        {e.committee && <span className="mt-0.5 block text-meta text-muted-foreground">{e.committee}</span>}
      </span>
      {e.art !== "press" && (
        <span className="text-meta text-muted-foreground @2xl/thema:pt-0.5">
          {e.outcome ? <OutcomeDot outcome={e.outcome as DecisionOutcome} /> : e.outcome_label}
        </span>
      )}
    </>
  );
  const cls = cn(RAND, "grid min-h-11 gap-x-5 gap-y-0.5 py-3.5 @2xl/thema:grid-cols-[5.5rem_minmax(0,1fr)_auto]");
  return e.href
    ? <Verweis href={e.href} className={cn(cls, "group/z transition-colors hover:bg-primary/[0.04] focus-visible:-outline-offset-2")}>{inhalt}</Verweis>
    : <div className={cls}>{inhalt}</div>;
}

/** So many rows stand open; the rest stays in the document (a crawler reads
 *  it) and opens on request. */
const ANFANG = 6;
/** From this many rows on the subtopics help to find one. */
const LANG = 12;

/** Decisions, templates or press releases, newest first, with the subtopics
 *  of the dossier as a filter above a long list. */
function EintragListe({ akte, art, viele }: { akte: Themenakte; art: Eintrag["art"]; viele: string }) {
  const [alle, setAlle] = useState(false);
  const [thema, setThema] = useState<string | null>(null);
  const zeilen = akte.teilthemen
    .flatMap((t) => t.eintraege.filter((e) => e.art === art).map((e) => ({ e, thema: t.key })))
    .sort((a, b) => (b.e.date ?? "").localeCompare(a.e.date ?? "") || b.e.id - a.e.id);
  const teile = akte.teilthemen
    .map((t) => ({ key: t.key as string | null, label: t.label, n: zeilen.filter((z) => z.thema === t.key).length }))
    .filter((t) => t.n > 0);
  const passend = zeilen.filter((z) => !thema || z.thema === thema);
  const sichtbar = new Set(alle ? passend : passend.slice(0, ANFANG));
  return (
    <>
      {zeilen.length > LANG && teile.length > 1 && (
        <ScrollZeile role="group" aria-label="Nach Teilthema" className={cn(RAND, "flex gap-2 pb-1 pt-4 @4xl/thema:flex-wrap [&>*]:shrink-0")}>
          {[{ key: null, label: "Alle", n: zeilen.length }, ...teile].map((t) => (
            <button key={t.key ?? ""} type="button" onClick={() => { setThema(t.key); setAlle(false); }} aria-pressed={thema === t.key}
              className={cn("inline-flex min-h-8 items-center gap-1.5 whitespace-nowrap rounded-full px-3.5 text-sm font-medium transition-colors",
                thema === t.key ? "bg-primary text-primary-foreground" : "bg-primary/[0.09] text-primary hover:bg-primary/[0.16]")}>
              {t.label} <span className="text-xs tabular-nums">{t.n}</span>
            </button>
          ))}
        </ScrollZeile>
      )}
      <ul className="divide-y divide-border/70">
        {zeilen.map((z) => <li key={`${z.e.art}-${z.e.id}`} className={cn(!sichtbar.has(z) && "hidden")}><EintragZeile e={z.e} /></li>)}
      </ul>
      {passend.length > sichtbar.size && (
        <p className={cn(RAND, "border-t border-border/70 py-1.5")}>
          <AlleZeigen onClick={() => setAlle(true)}>Alle {passend.length} {viele}</AlleZeigen>
        </p>
      )}
    </>
  );
}

/** One debate of the register: the point of a session, and — opened — what
 *  it was about, who said what and how it ended. */
function DebatteZeile({ d }: { d: Debatte }) {
  const [offen, setOffen] = useState(false);
  const id = `grundlage-debatte-${d.id}`;
  return (
    <li className="min-w-0">
      <button type="button" onClick={() => setOffen((o) => !o)} aria-expanded={offen} aria-controls={id} className={KNOPF}>
        <span className="grid min-w-0 flex-1 gap-x-5 gap-y-0.5 @2xl/thema:grid-cols-[5.5rem_minmax(0,1fr)]">
          <span className={cn(DATUM, "@2xl/thema:pt-0.5")}>{datumKurz(d.date)}</span>
          <span className="min-w-0">
            <span className={cn("block text-pretty text-[0.9375rem] font-medium leading-snug group-hover/z:text-primary", offen ? "text-primary" : "text-foreground")}>{d.title}</span>
            <span className="mt-0.5 block text-meta text-muted-foreground">{d.committee} · {mal(d.beitraege, "Wortbeitrag", "Wortbeiträge")}</span>
          </span>
        </span>
        <ChevronDown className={cn("mt-0.5 h-4 w-4 shrink-0 text-primary transition-transform", offen && "rotate-180")} aria-hidden />
      </button>
      {offen && (
        <div id={id} className={cn(RAND, "pb-5 @2xl/thema:pl-[calc(1rem+6.75rem)] @4xl/thema:pl-[calc(1.75rem+6.75rem)]")}>
          <p className="max-w-[72ch] text-pretty text-quelle text-foreground">{d.worum}</p>
          <dl className="mt-3 max-w-[72ch] space-y-2.5">
            {d.positionen.map((p, i) => (
              <div key={i}>
                <dt><Partei name={p.fraktion} className="text-sm" /></dt>
                <dd className="pl-[1.125rem] text-pretty text-sm leading-relaxed text-foreground">{p.satz}</dd>
              </div>
            ))}
          </dl>
          {d.ergebnis && <p className="mt-3 max-w-[72ch] text-pretty text-sm text-foreground"><span className="font-semibold">Ergebnis: </span>{d.ergebnis}</p>}
          <p className="mt-2 flex flex-wrap gap-x-5 gap-y-1">
            <QuelleLink label="Tagesordnungspunkt" href={d.href} />
            <QuelleLink label={d.seite ? `Protokoll, Seite ${d.seite}` : "Protokoll"} href={d.protokoll_href} />
          </p>
        </div>
      )}
    </li>
  );
}

/** How many pages of an attachment could be read: „121 Seiten, davon 21
 *  lesbar“ — a scanned page has no text and counts as not read. */
function seitenAngabe(a: Anlage): string {
  const seiten = mal(a.seiten, "Seite", "Seiten");
  if (a.gelesen >= a.seiten) return seiten;
  return a.gelesen === 0 ? `${seiten}, Scan ohne Text` : `${seiten}, davon ${zahl(a.gelesen)} lesbar`;
}

/** One attachment of the register: what it is, and — opened — what stands on
 *  which pages. Every page range opens the attachment at that page. */
function AnlageZeile({ a }: { a: Anlage }) {
  const [offen, setOffen] = useState(false);
  const id = `grundlage-anlage-${a.id}`;
  return (
    <li className="min-w-0">
      <button type="button" onClick={() => setOffen((o) => !o)} aria-expanded={offen} aria-controls={id} className={KNOPF}>
        <span className="min-w-0 flex-1">
          <span className={cn("block text-pretty text-[0.9375rem] font-medium leading-snug group-hover/z:text-primary", offen ? "text-primary" : "text-foreground")}>{a.title}</span>
          <span className="mt-0.5 block text-meta text-muted-foreground">
            {[a.vorlage && `Vorlage ${a.vorlage}`, a.art, seitenAngabe(a)].filter(Boolean).join(" · ")}
          </span>
        </span>
        <ChevronDown className={cn("mt-0.5 h-4 w-4 shrink-0 text-primary transition-transform", offen && "rotate-180")} aria-hidden />
      </button>
      {offen && (
        <div id={id} className={cn(RAND, "pb-5")}>
          <p className="max-w-[72ch] text-pretty text-quelle text-foreground">{a.worum}</p>
          {a.abschnitte.length > 0 && (
            <ol className="mt-3 divide-y divide-border/70 border-y border-border/70">
              {a.abschnitte.map((g) => (
                <li key={g.von} className="grid gap-x-4 gap-y-0.5 py-2.5 @2xl/thema:grid-cols-[7rem_minmax(0,1fr)]">
                  <a href={g.href} target="_blank" rel="noopener noreferrer"
                    className="inline-block min-h-6 whitespace-nowrap text-meta font-medium leading-6 tabular-nums text-primary hover:underline">
                    S. {g.von === g.bis ? g.von : `${g.von}–${g.bis}`}
                    <ArrowUpRight className="ml-0.5 inline h-3 w-3 -translate-y-px" aria-hidden />
                    <span className="sr-only"> (öffnet in neuem Tab)</span>
                  </a>
                  <span className="min-w-0 max-w-[72ch]">
                    <span className="block text-sm font-semibold text-foreground">{g.thema}</span>
                    <span className="block text-pretty text-sm leading-relaxed text-foreground">{g.inhalt}</span>
                  </span>
                </li>
              ))}
            </ol>
          )}
          <p className="mt-2"><QuelleLink label="Anlage im Ratsinfo" href={a.href} /></p>
        </div>
      )}
    </li>
  );
}

/** Debates or attachments of the reading register
 *  (council/themenakten_grundlage.py). The line above says how much was read;
 *  the summaries are generated, hence the mark. */
function RegisterListe({ art, akte, listen, fehler }: { art: "debatten" | "anlagen"; akte: Themenakte; listen: Listen | null; fehler: boolean }) {
  const [alle, setAlle] = useState(false);
  const g = akte.grundlage;
  if (!g) return null;
  const n = (listen?.[art] ?? []).length;
  const bis = alle ? n : ANFANG;
  return (
    <>
      <p className={cn(RAND, "pb-1 pt-4 text-pretty text-meta text-muted-foreground")}>
        {art === "debatten"
          ? `Aus ${mal(g.sitzungen, "Sitzung", "Sitzungen")} von ${mal(g.gremien, "Gremium", "Gremien")}, zusammen ${mal(g.wortbeitraege, "Wortbeitrag", "Wortbeiträge")}`
          // A scanned page has no text and counts as not read.
          : `${mal(g.seiten_gelesen, "Seite", "Seiten")} gelesen${g.seiten_ohne_text > 0 ? `, ${zahl(g.seiten_ohne_text)} weitere sind Scans ohne Text` : ""}`}
        <KiStern className="static ml-1 [&_[role=tooltip]]:bottom-auto [&_[role=tooltip]]:left-4 [&_[role=tooltip]]:mt-5 [&_[role=tooltip]]:translate-x-0"
          text="Die Zusammenfassungen der Debatten und Anlagen sind automatisch erstellt. Verbindlich sind die Protokolle und Unterlagen im Ratsinfo." />
      </p>
      {!listen ? (
        <p role="status" className={cn(RAND, "py-4 text-sm text-muted-foreground")}>{fehler ? "Die Liste lädt gerade nicht." : "Lädt …"}</p>
      ) : (
        <ul className="divide-y divide-border/70">
          {art === "debatten"
            ? listen.debatten.slice(0, bis).map((d) => <DebatteZeile key={d.id} d={d} />)
            : listen.anlagen.slice(0, bis).map((a) => <AnlageZeile key={a.id} a={a} />)}
        </ul>
      )}
      {n > bis && (
        <p className={cn(RAND, "border-t border-border/70 py-1.5")}>
          <AlleZeigen onClick={() => setAlle(true)}>Alle {zahl(n)} {art === "debatten" ? "Debatten" : "Anlagen"}</AlleZeigen>
        </p>
      )}
    </>
  );
}

/** The lists of decisions, templates and press releases are in the document
 *  whichever tab is open; debates and attachments load on first opening. */
export function Unterlagen({ akte }: { akte: Themenakte }) {
  const anzahl = (art: Eintrag["art"]) => akte.teilthemen.reduce((s, t) => s + t.eintraege.filter((e) => e.art === art).length, 0);
  const reiter: Reiter<Fach>[] = ([
    { id: "beschluesse", label: "Beschlüsse", count: anzahl("decision") },
    { id: "vorlagen", label: "Noch ohne Protokoll", count: anzahl("template") },
    { id: "debatten", label: "Debatten", count: akte.grundlage?.debatten ?? 0 },
    { id: "anlagen", label: "Anlagen", count: akte.grundlage?.anlagen ?? 0 },
    { id: "presse", label: "Pressemitteilungen", count: anzahl("press") },
  ] satisfies Reiter<Fach>[]).filter((r) => r.count > 0);
  const [aktiv, setAktiv] = useState<Fach>(reiter[0]?.id ?? "beschluesse");
  const [listen, setListen] = useState<Listen | null>(null);
  const [fehler, setFehler] = useState(false);
  const holt = useRef(false);
  if (reiter.length === 0) return null;
  const waehle = (fach: Fach) => {
    setAktiv(fach);
    if ((fach !== "debatten" && fach !== "anlagen") || listen || holt.current) return;
    holt.current = true;
    setFehler(false);
    api.get<Listen>(`/council/themenakte/${encodeURIComponent(akte.key)}/grundlage`)
      .then(setListen)
      .catch(() => setFehler(true))
      .finally(() => { holt.current = false; });
  };
  const inhalt: Record<Fach, React.ReactNode> = {
    beschluesse: <EintragListe akte={akte} art="decision" viele="Beschlüsse" />,
    vorlagen: <EintragListe akte={akte} art="template" viele="Vorlagen" />,
    debatten: <RegisterListe art="debatten" akte={akte} listen={listen} fehler={fehler} />,
    anlagen: <RegisterListe art="anlagen" akte={akte} listen={listen} fehler={fehler} />,
    presse: <EintragListe akte={akte} art="press" viele="Pressemitteilungen" />,
  };
  return (
    <section id="unterlagen" aria-labelledby="themenakte-unterlagen" className="scroll-mt-20">
      <Titel id="themenakte-unterlagen">Unterlagen</Titel>
      <div className="overflow-hidden rounded-[20px] border border-border bg-card shadow-sm @4xl/thema:rounded-3xl">
        <ReiterLeiste reiter={reiter} aktiv={aktiv} onChange={waehle} label="Unterlagen nach Art"
          className="mx-0 px-0 pt-1.5 [&_[role=tablist]]:px-1.5 [&_[role=tab]]:text-[0.9375rem] @4xl/thema:[&_[role=tablist]]:px-4" />
        {reiter.map((r) => (
          <div key={r.id} role="tabpanel" id={`tafel-${r.id}`} aria-labelledby={`reiter-${r.id}`} hidden={r.id !== aktiv}>
            {inhalt[r.id]}
          </div>
        ))}
      </div>
    </section>
  );
}
