"use client";

/** Die Tagesordnung — einmal gebaut, an zwei Orten gezeigt.
 *
 *  Sie steht in der aufgeklappten Sitzungskarte der Liste
 *  (`app/(app)/council/view.tsx`) UND auf der eigenständigen, ohne Konto
 *  lesbaren Sitzungs-Seite (`app/(app)/council/sitzung`), die hinter jedem
 *  geteilten Link steht. Beide Male dieselben Zeilen, dieselben Ergebnis-
 *  Punkte, derselbe Sprung zum verlinkten Punkt — deshalb wohnt das hier und
 *  nicht zweimal nebeneinander.
 *
 *  Was hier NICHT hingehört: alles, was ein Konto voraussetzt. Der
 *  Merken-Knopf blendet sich ohne Anmeldung selbst aus (s. BookmarkButton),
 *  die „dein Thema"-Marke kommt als Prop von der Liste — die öffentliche Seite
 *  reicht sie schlicht nicht durch.
 */

import { istVorschauKlick } from "@/components/beschluss-vorschau";
import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { CalendarPlus, ChevronRight, ExternalLink, Flame, Paperclip, Users } from "lucide-react";
import { O1_STREAM_URL } from "@/lib/live";
import { useAuth } from "@/lib/auth";
import { reportUiEvent } from "@/lib/ui-events";
import {
  AgendaAenderung, AgendaRowItem, AgendaItem, CouncilDecision, CouncilSession, DecisionOutcome, SessionDetail,
  VideoResult,
} from "@/lib/types";
import { Badge, toast } from "@/components/ui";
import { offerIcs } from "@/lib/ics";
import { shortCommittee } from "@/lib/committees";
import { OutcomeDot, normalizeParty, PartyAttendanceBadge } from "@/components/decision-ui";
import { VideoResultChip } from "@/components/video-result";
import { BookmarkButton } from "@/components/bookmark-button";
import { ShareButton } from "@/components/share-button";
import { decisionHref, sitzungHref } from "@/lib/routes";
import { cn } from "@/lib/utils";
import { ohneRisErgebnis } from "@/lib/ris-titel";
import { risSitzung } from "@/lib/ris";
import { ergebnisseJeTop, topKey, videoKey } from "@/lib/ergebnisse";

// Hier zu Hause, bis sie nach `lib/ergebnisse.ts` zogen — die Aufrufer
// importieren sie weiter von hier.
export { ergebnisseJeTop, topKey, videoKey };

export const sessionUrl = risSitzung;

export const agendaNumber = (n: string | null | undefined) => n?.match(/\d+(?:\.\d+)*/)?.[0] ?? "";

/** Gliederungs-TOPs wie „Anträge der Fraktionen“ haben kein eigenes Ergebnis.
 *  Öffentlicher und nichtöffentlicher Teil werden getrennt betrachtet. */
export const hasAgendaChildren = (item: AgendaRowItem, items: AgendaItem[]) => {
  const parent = agendaNumber(item.item_number);
  if (!parent) return false;
  return items.some((candidate) =>
    Boolean(candidate.is_public) === Boolean(item.is_public)
    && agendaNumber(candidate.item_number).startsWith(`${parent}.`),
  );
};

/* DOM-Kennung einer Tagesordnungszeile — Ziel des `?top=…`-Sprungs aus einer
   Benachrichtigung. Bewusst die VOLLE Nummer, nicht `topKey`: Der wirft das
   Präfix weg, und „Ö 6" (öffentlich) und „N 6" (nichtöffentlich) fielen dann
   auf dieselbe Zeile. Nicht-alphanumerisches wird ersetzt, damit Leerzeichen
   und Umlaute keine ungültige id ergeben. */
export const topDomId = (ksinr: number, itemNumber: string) =>
  `top-${ksinr}-${(itemNumber || "").trim().replace(/[^\p{L}\p{N}]+/gu, "_")}`;

export function itemMatches(it: AgendaRowItem, query: string): boolean {
  const q = query.trim().toLowerCase();
  if (!q) return false;
  return it.title.toLowerCase().includes(q) || (it.template_number?.toLowerCase().includes(q) ?? false);
}

/* Design 28a/R1: JEDES Wort der Eingabe, an JEDER Fundstelle markieren.
   Vorher wurde nur das erste, wörtliche Vorkommen der GANZEN Eingabe getroffen —
   bei „radwege innenstadt" also nie eines, weil die beiden Wörter nirgends
   zusammenhängend stehen. Die Karte war der Treffer, sah aber aus wie keiner,
   und genau daran entstand der Eindruck, die Suche funktioniere nicht.
   Ein-Zeichen-Wörter bleiben außen vor: Die markierten sonst halbe Sätze. */
function highlightRegex(query: string): RegExp | null {
  const words = query
    .trim()
    .split(/\s+/)
    .filter((w) => w.length >= 2)
    .map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"))
    .sort((a, b) => b.length - a.length); // längere zuerst → keine Teiltreffer
  if (words.length === 0) return null;
  return new RegExp(`(${words.join("|")})`, "gi");
}

export function Highlight({ text, query }: { text: string; query: string }) {
  const re = query.trim() && text ? highlightRegex(query) : null;
  if (!re || !text) return <>{text}</>;
  const parts = text.split(re);
  if (parts.length === 1) return <>{text}</>;
  return (
    <>
      {parts.map((part, i) =>
        // split() mit Capture-Group liefert die Treffer an ungeraden Positionen.
        i % 2 === 1 ? (
          <mark key={i} className="rounded bg-amber-200 px-0.5 text-foreground dark:bg-amber-700/60">
            {part}
          </mark>
        ) : (
          part
        ),
      )}
    </>
  );
}
/* Design 28a/S1: Ein TOP, zu dem es einen Beschluss gibt, führt auf dessen Seite.
   Vorher zeigte die Zeile das Ergebnis an (grüner/roter Punkt) und war trotzdem
   toter Text — man musste zurück in die Suche, um den Beschluss zu finden, der
   direkt dahinter liegt. TOPs ohne Beschluss (Berichte, künftige Sitzungen)
   bleiben bewusst ruhiger Text, damit der Zeiger nichts verspricht, was fehlt. */
/** Der eine Satz unter dem Titel — der bessere zuerst.
 *
 *  `social_text` entsteht aus der ganzen Vorlage samt Anlagen, `summary`
 *  allein aus dem Titel („Du kennst nur den Titel des Punktes" steht wörtlich
 *  in deren Prompt) und kann deshalb nicht mehr als die Überschrift
 *  umformulieren. Beide kommen vom Server; die Reihenfolge steht auch dort
 *  (`store.agenda_items`) — hier nur noch die Auswahl fürs Auge. */
export function kurzfassung(it: AgendaRowItem): string | null {
  return it.social_text || it.summary || null;
}

export function AgendaRow({ it, query, outcome, decisionId, pageHref, myTopic, domId, flash, ksinr, bookmarkable = true, shareable = true, videoResult, live = false, liveSpeaker, onVorschau, gewaehlt = false }: {
  it: AgendaRowItem; query: string; outcome?: DecisionOutcome | null;
  decisionId?: number; myTopic?: string;
  /** Eigene Seite des Punkts (`punktHref`, Schalter `punkt-seite`): Ohne
   *  Beschluss führt die Zeile dorthin, wie sie mit Beschluss zum Beschluss
   *  führt. Ob ein Punkt eine hat, sagt das Backend (`course.items[nr].own_page`). */
  pageHref?: string;
  ksinr?: number;
  bookmarkable?: boolean;
  /** Teilen-Knopf an der Zeile: verschickt die Sitzung MIT diesem Punkt —
   *  wer den Link öffnet, landet bei genau dieser Zeile (s. sitzungHref). Aus
   *  der Trefferliste der Suche heraus abgeschaltet: Dort steht die Zeile
   *  ohne ihre Sitzung, und die Aktionen gehören an den Treffer, nicht an
   *  eine Sitzung, die man gerade gar nicht ansieht. */
  shareable?: boolean;
  /** Vorläufiges Ergebnis aus der Videoaufzeichnung — nur solange der TOP
   *  keinen Protokoll-Beschluss hat (das Protokoll gewinnt immer). */
  videoResult?: VideoResult;
  /* Ziel des `?top=…`-Sprungs aus einer Benachrichtigung (s. topDomId). */
  domId?: string;
  /** Kurz nach dem Sprung hervorgehoben — sonst sieht die Zielzeile aus wie
   *  jede andere und man sucht, was gemeint war. */
  flash?: boolean;
  /** Läuft GERADE — aus der Live-Verfolgung der Übertragung (`lib/live`,
   *  `liveItemKeys`). Rote Marke an der Zeile, weiche rote Tönung. */
  live?: boolean;
  /** Wer an diesem Punkt gerade spricht, fertig formuliert
   *  (`liveSpeakerText`) — steht neben der Marke „Läuft gerade“. */
  liveSpeaker?: string | null;
  /** Breite Schirme: Ein schlichter Klick zeigt den Beschluss in der Vorschau
   *  daneben, statt die Seite zu wechseln (components/beschluss-vorschau.tsx).
   *  Cmd-/Strg-Klick öffnet weiter die volle Seite. */
  onVorschau?: (decisionId: number) => void;
  /** Dieser Punkt steht gerade in der Vorschau. */
  gewaehlt?: boolean;
}) {
  const hit = itemMatches(it, query);
  const ergebnis = outcome ? <OutcomeDot outcome={outcome} />
    : videoResult ? <VideoResultChip r={videoResult} />
    : !it.is_public ? <Badge color="amber">nichtöffentlich</Badge> : null;
  /* Wohin die Zeile führt: zum Beschluss, sonst zur eigenen Seite des Punkts.
     Der Link liegt am Titel und ist über die ganze Zeile GEZOGEN
     (`after:inset-0`), statt die Zeile zu umschließen: In der Zeile stehen
     selbst Links (Anlagen, O1-Stream), und ein Link in einem Link ist kein
     gültiges HTML — React meldete den Hydrierungsfehler, und der Browser
     zerlegt solche Links eigenmächtig. */
  const ziel = decisionId != null ? decisionHref(decisionId) : pageHref;
  const titel = <Highlight text={ergebnis ? ohneRisErgebnis(it.title) : it.title} query={query} />;
  const body = (
    <>
      {/* w-10 statt w-7: „Ö 6.2" brach sonst auf zwei Zeilen um und zog die
          ganze Zeile auseinander. */}
      <span className="w-10 shrink-0 whitespace-nowrap text-xs font-medium text-muted-foreground">{it.item_number}</span>
      <div className="min-w-0 flex-1">
        {/* In der Trefferliste der Suche steht der Antrag ohne den Block über
            der Tagesordnung — die Marke muss deshalb an der Zeile selbst
            hängen, sonst liest er sich wie ein gewöhnlicher Punkt. */}
        {it.dringlich && (
          <span className="mb-0.5 flex items-center gap-1 font-mono text-[9.5px] font-semibold uppercase tracking-[0.11em] text-signal-ink">
            <Flame className="h-3 w-3" aria-hidden /> Dringlichkeitsantrag
          </span>
        )}
        {live && (
          /* Dieselbe Bauform wie der LIVE-Chip an der Sitzung, nur an der
             Zeile: Der Punkt ist gerade dran — nach dem Stand der Übertragung. */
          <span className="mb-0.5 flex flex-wrap items-center gap-x-1.5 gap-y-0.5 font-mono text-[9.5px] font-semibold uppercase tracking-[0.11em] text-red-600 dark:text-red-400">
            <span className="relative flex h-1.5 w-1.5" aria-hidden>
              <span className="absolute inset-0 rounded-full bg-red-500 motion-safe:animate-ping" />
              <span className="relative h-1.5 w-1.5 rounded-full bg-red-500" />
            </span>
            Läuft gerade
            {liveSpeaker && (
              <span className="font-sans text-[11px] font-medium normal-case tracking-normal text-foreground/80">
                <span className="hidden sm:inline">· </span>{liveSpeaker}
              </span>
            )}
            {/* Schnell rüber in die Übertragung — nur der Stadtrat hat eine,
                und nur dort gibt es eine Live-Marke. Die Trennpunkte nur in
                der Breite: Mobil bricht die Zeile um, und ein Punkt am
                Zeilenanfang sieht nach Aufzählung aus. */}
            <a href={O1_STREAM_URL} target="_blank" rel="noreferrer"
              onClick={(e) => e.stopPropagation()}
              className="relative z-[1] inline-flex items-center gap-0.5 font-sans text-[11px] font-medium normal-case tracking-normal text-red-700 hover:underline dark:text-red-400">
              <span className="hidden sm:inline">·&nbsp;</span>Zum O1-Stream <ExternalLink className="h-3 w-3" aria-hidden />
            </a>
          </span>
        )}
        {/* Ohne das angehängte „Beschluss: ungeändert beschlossen", wo das
            Ergebnis ohnehin als Marke daneben steht (lib/ris-titel.ts). */}
        <p className="text-sm text-foreground">
          {ziel ? (
            <Link href={ziel} aria-current={gewaehlt || undefined}
              onClick={onVorschau && decisionId != null ? (e) => {
                if (!istVorschauKlick(e)) return;
                e.preventDefault();
                onVorschau(decisionId);
              } : undefined}
              className="after:absolute after:inset-0 after:rounded-md focus-visible:outline-none focus-visible:after:ring-2 focus-visible:after:ring-ring">
              {titel}
            </Link>
          ) : titel}
        </p>
        {/* Ein Satz, worum es geht (Tims Wunsch 12.08.) — der Hinweis
            „Kurzfassung" sagt, dass hier eine Maschine zusammengefasst hat. */}
        {kurzfassung(it) && (
          <p className="mt-0.5 text-[12.5px] leading-relaxed text-muted-foreground">
            <span className="mr-1 font-mono text-[9.5px] uppercase tracking-[0.1em] text-muted-foreground">
              Kurzfassung
            </span>
            {kurzfassung(it)}
          </p>
        )}
        {it.template_number && <p className="text-xs text-muted-foreground">Vorlage <Highlight text={it.template_number} query={query} /></p>}
        {/* Tims Befund 12.08.: Die TOP-Anhänge (RIS-PDFs) fehlten in der App
            komplett — gerade Fraktions-Anträge ohne Vorlage hängen NUR hier. */}
        {(it.anlagen?.length ?? 0) > 0 && (
          // `min-h-6`: 24 px Fangfläche (WCAG 2.5.8) — die Zeile war 16 px hoch,
          // und mehrere Anlagen untereinander lagen Fingerkuppe an Fingerkuppe.
          <p className="flex flex-wrap gap-x-3">
            {it.anlagen!.map((a) => (
              <a key={a.url} href={a.url} target="_blank" rel="noreferrer"
                onClick={(e) => e.stopPropagation()}
                className="relative z-[1] inline-flex min-h-6 max-w-full items-center gap-1 text-xs text-primary hover:underline">
                <Paperclip className="h-3 w-3 shrink-0" aria-hidden />
                <span className="truncate">{a.label}</span>
              </a>
            ))}
          </p>
        )}
        {myTopic && (
          /* RL-902: TOP passt zu einem eigenen Thema. */
          <span className="mt-1 inline-flex rounded-full bg-signal/10 px-2 py-0.5 text-[11px] font-semibold text-signal-ink">
            dein Thema · {myTopic}
          </span>
        )}
      </div>
      {/* Auf dem Telefon rutscht das Ergebnis in eine eigene Zeile unter den
          Titel (`order-last basis-full`, eingerückt um Nummer + Abstand): Als
          Nachbar in derselben Zeile ließ es (mit Nummer, Pfeil und den
          beiden Knöpfen) dem Titel 32–64 px — ein Wort je Zeile, gemessen an
          jeder vergangenen Sitzung bei 375 px (RI-01, 10/2026). */}
      {ergebnis && (
        <span className="order-last flex basis-full pl-[3.25rem] sm:order-none sm:basis-auto sm:shrink-0 sm:pl-0">
          {ergebnis}
        </span>
      )}
      {/* Auf dem Telefon ohne Pfeil: Die ganze Zeile ist der Link, und die
          28 px fehlten dem Titel. */}
      {(decisionId != null || pageHref) && <ChevronRight className="mt-0.5 hidden h-4 w-4 shrink-0 text-muted-foreground/50 sm:block" aria-hidden />}
    </>
  );
  const tone = gewaehlt ? "bg-primary/[0.07] ring-1 ring-primary/30"
    : hit ? "bg-amber-50 dark:bg-amber-950/40"
    : live ? "bg-red-500/[0.06] ring-1 ring-red-500/20"
    : myTopic ? "bg-signal/5" : "";
  const layout = cn(
    "flex flex-wrap items-start gap-x-3 gap-y-1 rounded-md px-2 py-2",
    // Der Ring verschwindet nach 1,6 s von selbst; die Farbe blendet weich
    // aus, damit die Markierung nicht springt.
    "transition-[box-shadow,background-color] duration-500",
    flash && "bg-primary/[0.07] ring-2 ring-primary",
  );

  const bookmark = bookmarkable && it.is_public && ksinr != null
    ? <BookmarkButton target={{ kind: "agenda_item", ksinr, item_number: it.item_number }} compact className="mt-0.5 shrink-0" />
    : null;

  /* Nichtöffentliche Punkte tragen keinen Teilen-Knopf: Von ihnen steht nur
     die Überschrift da, die geteilte Seite zeigt dem Empfänger also nichts,
     was den Weg lohnt. */
  const teilen = shareable && it.is_public && ksinr != null
    ? (
      <ShareButton
        kompakt
        className="mt-0.5 shrink-0 text-muted-foreground"
        label={`Tagesordnungspunkt ${it.item_number} teilen`}
        path={sitzungHref(ksinr, [it.item_number])}
        title={`${it.item_number} ${it.title}`}
      />
    )
    : null;

  const aktionen = bookmark || teilen
    ? <span className="relative z-[1] flex shrink-0 items-start">{teilen}{bookmark}</span>
    : null;

  return <li id={domId} className={cn(layout, tone, ziel && "relative transition-colors hover:bg-muted/40")}>{body}{aktionen}</li>;
}

/** „Zuletzt geändert" (Tims Wunsch 18.08.): Ziel der Änderungs-Push — die
 *  Push nennt nur den Satz, hier stehen die Einzelheiten. Farbgrammatik wie
 *  in der Mail: Neues grün, Geändertes gelb, Entferntes rot. */
const AENDERUNG_FARBE: Record<string, string> = {
  new: "border-emerald-500",
  changed: "border-amber-500", moved: "border-amber-500",
  template: "border-amber-500", attachments: "border-amber-500",
  removed: "border-rose-400",
};

/** So viele Zeilen zeigt „Zuletzt geändert“, bevor der Rest einklappt. */
const AENDERUNGEN_KURZ = 3;

function fmtAenderungsDatum(iso: string): string {
  return iso.length >= 10 ? `${iso.slice(8, 10)}.${iso.slice(5, 7)}.${iso.slice(0, 4)}` : iso;
}

/** Each line leads to its item (Tim 21.12.2026: „alles verlinkt, damit man
 *  dahin springt"): the backend sets `top` only when the item is still on
 *  today's agenda, so a removed item or a renumbering range stays plain text.
 *  The link is stretched over the whole line, like `AgendaRow`; the new
 *  attachments sit above it as links of their own. `onSprung` keeps the jump
 *  on the session page itself — elsewhere the link opens that page. */
export function AenderungenSection({ aenderungen, ksinr, onSprung }: {
  aenderungen: AgendaAenderung[]; ksinr: number; onSprung?: (top: string) => void;
}) {
  // Wirkungsmessung `aenderungen-verlinkt` (kern/wirkung.py): einmal je
  // Aufruf „gezeigt" als Nenner, dazu jeder Sprung und jede geöffnete Anlage.
  // Nur mit Konto — gezählt wird je Konto, ein Gast hätte nur 401 zur Antwort.
  const { user } = useAuth();
  const gemeldet = useRef(false);
  useEffect(() => {
    if (!user || gemeldet.current) return;
    gemeldet.current = true;
    reportUiEvent("agenda_changes_shown");
  }, [user]);
  const melde = (art: "agenda_change_jump" | "agenda_change_attachment") => { if (user) reportUiEvent(art); };
  // Vor einer Ratssitzung sind es leicht zwanzig Zeilen, und sie stehen über
  // der Tagesordnung: drei davon, der Rest auf Wunsch.
  const [alle, setAlle] = useState(false);
  const anzahl = aenderungen.reduce((n, a) => n + a.zeilen.length, 0);
  const kurz = !alle && anzahl > AENDERUNGEN_KURZ + 1;
  let frei = kurz ? AENDERUNGEN_KURZ : anzahl;
  const gezeigt = aenderungen.map((a) => {
    const zeilen = a.zeilen.slice(0, frei);
    frei -= zeilen.length;
    return { ...a, zeilen };
  }).filter((a) => a.zeilen.length > 0);
  return (
    <div className="mb-3 rounded-lg bg-muted/50 p-3">
      {gezeigt.map((a, i) => (
        <div key={i} className={cn(i > 0 && "mt-3 border-t border-border pt-3")}>
          <p className="font-mono text-[10px] uppercase tracking-[0.11em] text-muted-foreground">
            {i === 0 ? "Zuletzt geändert" : "Davor"} · {fmtAenderungsDatum(a.changed_at)}
          </p>
          <ul className="mt-1.5 space-y-1.5">
            {a.zeilen.map((z, j) => {
              const weg = z.art === "removed";
              const top = z.top ?? null;
              const ziel = top ? sitzungHref(ksinr, [top]) : null;
              const inhalt = (
                <>
                  <span className={cn("font-medium", ziel && "text-primary", weg && "line-through decoration-muted-foreground/50")}>
                    {z.label}
                  </span>
                  <span className={cn("text-muted-foreground", weg && "line-through decoration-muted-foreground/50")}>
                    {" — "}{z.title}
                  </span>
                </>
              );
              return (
                <li key={j} className={cn("border-l-2 pl-2 text-sm leading-snug",
                  AENDERUNG_FARBE[z.art] ?? "border-border",
                  ziel && "relative rounded-r-md py-0.5 pr-1 transition-colors hover:bg-background/70")}>
                  {ziel && top ? (
                    <Link href={ziel}
                      onClick={(e) => {
                        melde("agenda_change_jump");
                        // Cmd-/Strg-Klick opens the page in a new tab as usual.
                        if (!onSprung || !istVorschauKlick(e)) return;
                        e.preventDefault();
                        onSprung(top);
                      }}
                      className="after:absolute after:inset-0 after:rounded-r-md focus-visible:outline-none focus-visible:after:ring-2 focus-visible:after:ring-primary">
                      {inhalt}
                    </Link>
                  ) : inhalt}
                  {z.nichtoeffentlich && (
                    <span className="ml-1 text-[11px] text-muted-foreground">(nichtöffentlich)</span>
                  )}
                  {z.detail && (
                    <span className="block text-[12px] text-muted-foreground">{z.detail}</span>
                  )}
                  {(z.anlagen?.length ?? 0) > 0 && (
                    // `min-h-6`: 24 px Fangfläche (WCAG 2.5.8), wie an der Tagesordnungszeile.
                    <span className="flex flex-wrap gap-x-3">
                      {z.anlagen.map((an) => (
                        <a key={an.url} href={an.url} target="_blank" rel="noreferrer"
                          onClick={() => melde("agenda_change_attachment")}
                          className="relative z-[1] inline-flex min-h-6 max-w-full items-center gap-1 text-xs text-primary hover:underline">
                          <Paperclip className="h-3 w-3 shrink-0" aria-hidden />
                          <span className="truncate">{an.label}</span>
                        </a>
                      ))}
                    </span>
                  )}
                </li>
              );
            })}
          </ul>
        </div>
      ))}
      {kurz && (
        <button type="button" onClick={() => setAlle(true)}
          className="mt-1 inline-flex min-h-11 items-center gap-1 text-sm font-medium text-primary hover:underline">
          Alle {anzahl} Änderungen zeigen
        </button>
      )}
    </div>
  );
}

/** „Dringlichkeitsantrag: festgestellte PAK-Belastung" → „Festgestellte
 *  PAK-Belastung". Die Marke steht schon im Kicker darüber; bleibt nichts
 *  übrig, steht der ganze Titel da. */
function ohneMarke(title: string): string {
  const rest = title.replace(/^\s*Dringlichkeitsantrag\s*[:–-]\s*/i, "").trim();
  if (!rest) return title;
  return rest[0].toUpperCase() + rest.slice(1);
}

/**
 * Dringlichkeitsanträge — der Teil der Sitzung, der nirgends steht.
 *
 * Ein Dringlichkeitsantrag wird kurzfristig auf die Tagesordnung gehoben und
 * hat im Ratsinformationssystem deshalb **keinen eigenen Punkt**: Er hängt
 * als Dokument an „Ö 2 Genehmigung der Tagesordnung", weil dort über seine
 * Aufnahme abgestimmt wird. `council/dringlichkeit.py` macht daraus eine
 * eigene Zeile mit der Kennung `DZT n`.
 *
 * Sie steht hier über der Tagesordnung statt in ihr, und das ist keine
 * Bequemlichkeit: Der Punkt ist abgeleitet, nicht amtlich — er hat keine
 * Ö-Nummer und in der gedruckten Tagesordnung keine Zeile. Zwischen den
 * amtlichen Punkten stünde er wie einer von ihnen; hier sieht man ihm an,
 * dass er dazugekommen ist.
 *
 * Am Bestand gemessen (40 Ratssitzungen, Juli 2022 – August 2026): zwölfmal,
 * also in 30 % der Sitzungen — Resolution Iran, Anwohnerparken, Lachgas,
 * Fliegerhorst, Platanen am Stadtmuseum. Keine Randthemen.
 */
export function DringlichkeitsBlock({ items, ksinr, videoByItem }: {
  items: AgendaItem[]; ksinr?: number;
  /** Vorläufige Ergebnisse je Schlüssel (s. videoKey) — der Antrag wird
   *  später in der Sitzung auch inhaltlich abgestimmt, und dieses Ergebnis
   *  gehört an SEINE Karte, nicht an einen gleichnamigen Ö-Punkt. */
  videoByItem?: Record<string, VideoResult>;
}) {
  if (items.length === 0) return null;
  return (
    <div className="mb-3 space-y-2">
      {items.map((it) => (
        <div key={it.item_number}
          className="rounded-lg border border-signal/25 bg-signal/[0.05] px-3 py-2.5">
          <div className="flex items-start gap-3">
            <div className="min-w-0 flex-1">
              <span className="flex items-center gap-1.5 font-mono text-[9.5px] font-semibold uppercase tracking-[0.11em] text-signal-ink">
                <Flame className="h-3 w-3" aria-hidden /> Dringlichkeitsantrag
              </span>
              <p className="mt-1 text-sm font-semibold leading-snug text-foreground">
                {ohneMarke(it.title)}
              </p>
              {kurzfassung(it) && (
                <p className="mt-1 text-[12.5px] leading-relaxed text-muted-foreground">
                  {kurzfassung(it)}
                </p>
              )}
              {/* Warum der Punkt anders ist als die anderen — ohne diesen Satz
                  sieht die Hervorhebung nach Laune aus. */}
              <p className="mt-1.5 text-[11.5px] leading-relaxed text-muted-foreground">
                Kurzfristig eingebracht: Er steht in keiner Tagesordnung. Zu Beginn
                der Sitzung wird erst darüber abgestimmt, ob er überhaupt behandelt wird.
              </p>
              {videoByItem?.[videoKey(it.item_number)] && (
                <VideoResultChip r={videoByItem[videoKey(it.item_number)]} layout="block" />
              )}
              {(it.anlagen?.length ?? 0) > 0 && (
                <p className="mt-1.5 flex flex-wrap gap-x-3 gap-y-0.5">
                  {it.anlagen!.map((a) => (
                    <a key={a.url} href={a.url} target="_blank" rel="noreferrer"
                      className="inline-flex max-w-full items-center gap-1 text-xs text-primary hover:underline">
                      <Paperclip className="h-3 w-3 shrink-0" aria-hidden />
                      <span className="truncate">Antrag im Ratsinfo</span>
                    </a>
                  ))}
                </p>
              )}
            </div>
            {ksinr != null && (
              <BookmarkButton target={{ kind: "agenda_item", ksinr, item_number: it.item_number }}
                compact className="mt-0.5 shrink-0" />
            )}
          </div>
        </div>
      ))}
    </div>
  );
}

export function AttendanceSection({ detail }: { detail: SessionDetail }) {
  const att = detail.attendance ?? [];
  if (att.length === 0) return null;
  const byParty: Record<string, number> = {};
  for (const a of att) {
    if (a.role === "administration" || a.role === "minutes" || a.role === "guest") continue;
    const p = normalizeParty(a.party || "—");
    byParty[p] = (byParty[p] ?? 0) + 1;
  }
  return (
    <div className="mt-4 border-t border-border pt-3">
      <p className="flex items-center gap-1.5 text-sm font-medium text-muted-foreground">
        <Users className="h-4 w-4" /> Anwesenheit ({att.length})
      </p>
      <div className="mt-2 flex flex-wrap gap-1.5">
        {Object.entries(byParty).sort((a, b) => b[1] - a[1]).map(([p, n]) => (
          <PartyAttendanceBadge key={p} party={p} n={n} />
        ))}
      </div>
    </div>
  );
}

/** Schneidet ein Vorfahr die Zeile gerade ab? Die Tagesordnung in der
 *  Sitzungsliste fährt auf (`Aufklapp`): Ihr Kasten ist erst null Pixel hoch,
 *  die Zeilen darin stehen aber schon im DOM. */
function abgeschnitten(el: Element): boolean {
  const r = el.getBoundingClientRect();
  for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) {
    const o = getComputedStyle(p).overflowY;
    if (o !== "hidden" && o !== "clip") continue;
    const b = p.getBoundingClientRect();
    if (r.top < b.top - 1 || r.bottom > b.bottom + 1) return true;
  }
  return false;
}

/** Steht das Ziel im Bild? Was hineinpasst, ganz; was höher ist als das
 *  Fenster (eine aufgeklappte Sitzungskarte), mit dem Kopf in der oberen
 *  Hälfte. */
function angekommen(el: Element): boolean {
  const r = el.getBoundingClientRect();
  const h = window.innerHeight;
  return r.top >= -4 && (r.height > h ? r.top < h / 2 : r.bottom <= h + 4);
}

/** Zu einem Element rollen, dessen Umgebung sich noch bewegt — das Ziel eines
 *  Links in eine Sitzung. Gibt die Funktion zurück, die alles abbricht.
 *
 *  In den Zeilen unten stecken fünf Fallen, die hier alle schon dazu geführt
 *  haben, dass die Seite nicht beim Ziel ankam:
 *
 *  1. Nachgefasst wird mit `setTimeout`, nicht mit requestAnimationFrame.
 *     Beim Antippen einer Benachrichtigung wacht die App gerade erst auf; ein
 *     Fenster, das noch nicht zeichnet, ruft keine Animationsbilder ab, und
 *     die Suche liefe nie an.
 *  2. Gerollt wird erst, wenn das Ziel STILLSTEHT: zwei Durchgänge
 *     hintereinander an derselben Stelle, bei gleicher Seitenhöhe und von
 *     keinem Vorfahren abgeschnitten. Die Tagesordnung fährt 300 ms lang auf.
 *     Wer in dieser Zeit rollt, zielt auf einen Kasten ohne Höhe — der Browser
 *     schiebt dann den Kasten in die Bildmitte statt der Zeile, und die Seite
 *     blieb am Kopf der Tagesordnung stehen (gemessen 06.12.2026: 220 px
 *     gerollt, die Zeile 1.500 px unter dem Bildrand). Die Browsertests sahen
 *     das nie, weil sie ohne Bewegung laufen.
 *  3. Das sanfte Rollen wird **einmal** angestoßen und dann in Ruhe gelassen.
 *     Es läuft über mehrere hundert Millisekunden; wer es in jedem Durchgang
 *     neu anstößt, setzt es immer wieder an den Anfang zurück.
 *  4. Auf das Ergebnis ist kein Verlass, also wird nachgesehen, sobald die
 *     Seite steht: Ist das Ziel nicht im Bild, springt es hart. Das fängt das
 *     Fenster, das gerade nicht zeichnet (die Animation fällt dort ersatzlos
 *     aus), genauso wie alles, was sich während des Rollens noch verschoben
 *     hat.
 *  5. Wer in dieser Zeit selbst scrollt, wird nicht zurückgeholt.
 */
export function rolleZu(id: string, { block, ersatz, beiStart }: {
  block: "start" | "center";
  /** Wohin, wenn es `id` nicht gibt — der Punkt wurde inzwischen gestrichen
   *  oder umnummeriert: an den Kopf dieses Elements (die Sitzungskarte). */
  ersatz?: string;
  /** Das Rollen beginnt — mit der DOM-Id, die es geworden ist. */
  beiStart?: (id: string) => void;
}): () => void {
  const sanft = !window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
  let timer = 0 as unknown as ReturnType<typeof setTimeout>;
  let versuche = 0;
  let lage = "";
  const horchen = (an: boolean) => {
    for (const art of ["wheel", "touchmove"] as const) {
      if (an) window.addEventListener(art, selbstGescrollt, { passive: true });
      else window.removeEventListener(art, selbstGescrollt);
    }
  };
  function selbstGescrollt() { clearTimeout(timer); horchen(false); }
  const nachsehen = (el: HTMLElement, wie: "start" | "center", zuletzt: number, runden: number) => {
    const y = window.scrollY;
    if (Math.abs(y - zuletzt) >= 1) {
      // Rollt noch. Nach drei Sekunden ohne Stillstand bewegt jemand die
      // Seite selbst — dann ist nichts mehr zu richten.
      if (runden < 20) timer = setTimeout(() => nachsehen(el, wie, y, runden + 1), 150);
      return;
    }
    if (el.isConnected && !angekommen(el)) el.scrollIntoView({ behavior: "auto", block: wie });
    horchen(false);
  };
  const suchen = () => {
    let el = document.getElementById(id);
    let wie = block;
    if (!el && ersatz && versuche >= 6) { el = document.getElementById(ersatz); wie = "start"; }
    // Das Ziel muss da sein UND die Seite überhaupt scrollbar: Ein Aufruf,
    // während das Dokument noch so hoch ist wie das Fenster, verpufft.
    if (el && document.documentElement.scrollHeight > window.innerHeight + 4) {
      // Die Lage im DOKUMENT, nicht im Fenster — sie hängt nicht davon ab,
      // wie weit schon gescrollt ist.
      const oben = Math.round(el.getBoundingClientRect().top + window.scrollY);
      const jetzt = `${el.id}|${oben}|${document.documentElement.scrollHeight}`;
      const ruhig = jetzt === lage && !abgeschnitten(el);
      lage = jetzt;
      // Kommt die Seite zwei Sekunden lang nicht zur Ruhe, geht es trotzdem
      // los; den Rest richtet das Nachsehen.
      if (ruhig || versuche >= 20) {
        beiStart?.(el.id);
        const ziel = el;
        const vorher = window.scrollY;
        // Eine Zeile mitten ins Bild, mit dem Zusammenhang darüber und
        // darunter — nicht an den oberen Rand geklebt.
        ziel.scrollIntoView({ behavior: sanft ? "smooth" : "auto", block: wie });
        horchen(true);
        timer = setTimeout(() => nachsehen(ziel, wie, vorher, 0), sanft ? 300 : 0);
        return;
      }
    }
    if (++versuche < 40) timer = setTimeout(suchen, 100);
  };
  timer = setTimeout(suchen, 60);
  return () => { clearTimeout(timer); horchen(false); };
}

/** `?top=…` — der Tagesordnungspunkt aus einem geteilten Link oder einer
 *  Benachrichtigung: hinrollen und kurz hervorheben. Gibt die DOM-Id der
 *  hervorgehobenen Zeile zurück (oder null).
 *
 *  `bereit` heißt: Die Tagesordnung ist geladen. Dass das allein nicht
 *  reicht, steht an `rolleZu`.
 */
export function useTopSprung(
  ksinr: number | null, tops: string[], bereit: boolean,
  /** Markierung stehen lassen, statt sie nach 2,5 s ausblenden zu lassen.
   *  Auf der geteilten Sitzungs-Seite ist der Punkt der GRUND, warum die Seite
   *  offen ist — wer sie einen Moment später ansieht (Handy aus der Tasche,
   *  Nachricht erst zu Ende gelesen), soll nicht raten müssen, welche Zeile
   *  gemeint war. In der Sitzungsliste bleibt es beim kurzen Aufblitzen: Dort
   *  hat man die Liste danach noch vor sich und arbeitet weiter mit ihr. */
  dauerhaft = false,
  /** DOM-Id, zu der es geht, wenn die Tagesordnung den Punkt nicht (mehr)
   *  führt — in der Sitzungsliste die Karte der Sitzung. */
  ersatz?: string,
): string | null {
  const [flashTop, setFlashTop] = useState<string | null>(null);
  // The target already reached — not a plain „done": a click in „Zuletzt
  // geändert" sets a NEW `?top=` on the same page, and that one is jumped to
  // as well. The same target twice is not (the agenda reloading must not
  // throw the reader back).
  const erreicht = useRef<string | null>(null);
  const ziel = ksinr != null && ksinr > 0 && tops.length > 0 ? topDomId(ksinr, tops[0]) : null;

  useEffect(() => {
    if (!ziel || !bereit || erreicht.current === ziel) return;
    let entwarnung = 0 as unknown as ReturnType<typeof setTimeout>;
    const abbrechen = rolleZu(ziel, {
      block: "center", ersatz,
      beiStart: (id) => {
        erreicht.current = ziel;
        if (id !== ziel) return;
        // Den Zielpunkt kurz markieren: Nach dem Sprung stand die Zeile zwar
        // in der Mitte, sah aber aus wie jede andere — man musste raten,
        // welche gemeint war (Tims Befund 15.08.). Länger als der Ring um die
        // Sitzungskarte: Der springt ins Auge, während man noch scrollt — die
        // Zeile findet man erst, wenn die Bewegung steht.
        setFlashTop(ziel);
        if (!dauerhaft) entwarnung = setTimeout(() => setFlashTop(null), 2500);
      },
    });
    return () => { abbrechen(); clearTimeout(entwarnung); };
  }, [ziel, bereit, dauerhaft, ersatz]);

  return flashTop;
}

/** Die TOP-Nummern aus `?top=` — „Ö 6,Ö 7" wird zur Liste. */
export function useTopsAusLink(roh: string | null): string[] {
  return useMemo(() => (roh || "").split(",").map((t) => t.trim()).filter(Boolean), [roh]);
}

/** Design 28a/W2: Sitzung in den eigenen Kalender. Das Ratsinformationssystem
 *  bietet keinen Export — wer den Termin nicht verpassen will, tippt ihn bisher
 *  ab. Die Tagesordnung wandert mit ins Beschreibungsfeld, samt Ratsinfo-Link,
 *  damit der Eintrag auch in vier Wochen noch etwas sagt. */
export function CalendarButton({ session, agenda, className }: { session: CouncilSession; agenda?: string[]; className?: string }) {
  // Umlaute umschreiben statt wegwerfen — sonst hieße die Datei
  // „ratslotse-stadtgr-n-klima-….ics".
  const slug = shortCommittee(session.committee)
    .toLowerCase()
    .replace(/ä/g, "ae").replace(/ö/g, "oe").replace(/ü/g, "ue").replace(/ß/g, "ss")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "");
  return (
    <button
      type="button"
      onClick={(e) => {
        e.stopPropagation();
        offerIcs(
          {
            uid: session.ksinr ? `sitzung-${session.ksinr}` : `termin-${session.session_date}-${slug}`,
            committee: session.committee,
            session_date: session.session_date,
            session_time: session.session_time,
            location: session.location,
            url: session.ksinr ? sessionUrl(session.ksinr) : null,
            // Nur die ersten TOPs: Eine 60-Punkte-Tagesordnung sprengt jede
            // Kalender-Vorschau, der Link führt ohnehin zur vollen Liste.
            agenda: agenda?.slice(0, 12),
          },
          `ratslotse-${slug}-${session.session_date.slice(0, 10)}.ics`,
        ).catch(() => toast.error("Kalendereintrag konnte nicht erzeugt werden."));
      }}
      className={cn("inline-flex items-center gap-1 text-sm text-muted-foreground transition-colors hover:text-primary", className)}
    >
      <CalendarPlus className="h-3.5 w-3.5" /> Kalender
    </button>
  );
}


/** RL-U10: kleiner LIVE-Chip an der laufenden Sitzung — von der Startzeit bis
 *  zur nächsten Sitzung desselben Tages (s. `lib/live`). An Ratstagen trug ihn
 *  vorher der Ausschuss noch, während längst der Rat tagte. */
export function LiveChip() {
  return (
    <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-red-500/10 px-2 py-0.5 text-[11px] font-bold text-red-600 dark:text-red-400">
      <span className="h-1.5 w-1.5 rounded-full bg-red-500" aria-hidden /> LIVE
    </span>
  );
}


/** Monats/Tages-Kachel 50 px (RL-801, Design 6a-Sitzungen). */
export function DateTile({ iso }: { iso: string }) {
  const d = new Date(iso + "T12:00:00");
  return (
    <span
      // Das Jahr steht am Trenner über der Gruppe, nicht in jeder Kachel —
      // hier bleibt es als Titel erreichbar, ohne die Kachel dreizeilig zu machen.
      title={d.toLocaleDateString("de-DE", { weekday: "long", day: "numeric", month: "long", year: "numeric" })}
      className="w-[50px] shrink-0 rounded-lg border border-border bg-muted/40 py-1 text-center"
    >
      <span className="block font-mono text-[10px] font-medium uppercase tracking-wider text-muted-foreground">
        {d.toLocaleDateString("de-DE", { month: "short" }).replace(".", "")}
      </span>
      <span className="block font-display text-lg font-bold leading-tight text-foreground">{d.getDate()}</span>
    </span>
  );
}
