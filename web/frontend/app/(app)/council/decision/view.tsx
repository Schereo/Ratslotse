"use client";

import { AusDerVorlage } from "@/components/session/aus-der-vorlage";
import { ErklaerBereich, Erklaert, SeitenBegriffe } from "@/components/session/begriffe";
import { AntragKarte } from "@/components/session/aenderungsantraege";
import { useVorschlagsfragen } from "@/lib/vorschlagsfragen";
import { KiStern } from "@/components/ki-stern";
import { useEffect, useMemo, useState } from "react";
import { useSearchParams, useRouter, notFound } from "next/navigation";
import Link from "next/link";
import { ArrowLeft, ArrowRight, Bell, ChevronDown, ChevronUp, ExternalLink, FileText, FileDown, Leaf, Tag, Euro } from "lucide-react";
import { DecisionDetail, CouncilDecision } from "@/lib/types";
import { Card, DetailSkeleton, formatDate } from "@/components/ui";
import { MeineNotiz } from "@/components/notiz/meine-notiz";
import { useFeature } from "@/lib/features";
import { OutcomeDot, OUTCOME_META, voteLabel, VoteBar, isUnanimous, voteRecorded, FieldBadge, PartyBadge, DecisionLinkCard, ImportanceMeter, formatEuro, normalizeParty, PartyAttendanceBadge } from "@/components/decision-ui";
import { decisionHref, fragenHref, themaHref, sitzungHref } from "@/lib/routes";
import { FragTafel } from "@/components/frag-den-rat-chat";
import { ThemenakteVerweis } from "@/components/themenakte";
import { apiUrl, istNichtGefunden } from "@/lib/api";
import { shortCommittee } from "@/lib/committees";
import { ShareButton } from "@/components/share-button";
import { PrintButton } from "@/components/print-button";
import { FollowButton } from "@/components/follow-button";
import { MatterButton, NotifyButton, NotifyPanel, NotifyScope, topicTarget, type NotifyTargets } from "@/components/bescheid";
import { FollowByMail } from "@/components/follow-by-mail";
import { BookmarkButton } from "@/components/bookmark-button";
import { trackRecentDecision } from "@/lib/recent";
import { useZurueck } from "@/lib/zurueck";
import { kamDirektAusSuche, suchRueckweg } from "@/lib/suchkontext";
import { Mascot } from "@/components/mascot";
import { Elsewhere } from "@/components/elsewhere";
import { cn } from "@/lib/utils";
import { useFetch, type Initial } from "@/lib/use-fetch";
import { AbrufFehler } from "@/components/abruf-fehler";
import { useErklaerAnker } from "@/lib/erklaer-anker";
import { useAuth } from "@/lib/auth";
import { mitRuecksprung } from "@/lib/public-routes";

/** The place, project or institution this decision is about — the backend
 *  names it (`council/follow_topic.py`) and accepts no other. Without one there
 *  is nothing to follow: "Bebauungsplan" would mean every plan in the city. */
function ThemaFolgenGast({ detail }: { detail: DecisionDetail }) {
  const { user, loading, authFehler } = useAuth();
  const byMail = useFeature("folgen-per-mail");
  const bell = useFeature("bescheid");
  const [open, setOpen] = useState(false);
  const thema = detail.follow_topic;
  if (loading || user || authFehler || !thema) return null;
  const { id } = detail.decision;
  const ziel = `/topics?neu=${encodeURIComponent(thema)}`;
  const button = "inline-flex min-h-10 shrink-0 items-center justify-center whitespace-nowrap rounded-full bg-primary px-4 text-sm font-semibold text-primary-foreground transition-colors hover:bg-primary/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2 sm:min-h-9";
  // The same word as the bell above, where there is one.
  const label = bell ? "Bescheid" : (
    <>
      <span className="sm:hidden">Verfolgen</span>
      <span className="hidden sm:inline">Kostenlos verfolgen</span>
    </>
  );
  const spoken = bell ? `Bescheid: Neuigkeiten zu „${thema}“` : `Neuigkeiten zu „${thema}“ kostenlos verfolgen`;
  return (
    <div className="rounded-xl border border-primary/20 bg-primary/5 px-3 py-[7px] sm:px-4 sm:py-2.5 print:hidden">
      <div className="flex items-center justify-between gap-2">
        <div className="flex min-w-0 flex-1 items-center gap-2">
          <Bell className="h-[18px] w-[18px] shrink-0 text-primary" aria-hidden="true" />
          <p className="min-w-0 text-sm font-semibold leading-snug text-foreground [overflow-wrap:anywhere]">
            <span className="hidden sm:inline">Neuigkeiten zu „</span>
            {thema}
            <span className="hidden sm:inline">“</span>
          </p>
        </div>
        {!byMail ? (
          <Link href={mitRuecksprung("/register", ziel)} prefetch={false}
            aria-label={spoken} className={button}>
            {label}
          </Link>
        ) : !open && (
          <button type="button" onClick={() => setOpen(true)}
            aria-label={spoken} className={button}>
            {label}
          </button>
        )}
      </div>
      {byMail && open && <FollowByMail name={thema} target={{ decision_id: id }} className="pb-1.5 pt-2" />}
    </div>
  );
}

function MetaCard({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <Card className="p-4">
      <h2 className="text-sm font-semibold text-muted-foreground">{title}</h2>
      <div className="mt-2">{children}</div>
    </Card>
  );
}

/** Eine Station auf dem Weg der Vorlage oder des Antrags: ein Link zu ihrem
 *  Beschluss, ohne Beschluss (abgesetzt, ohne Protokoll) zur Sitzung. Bis
 *  12/2026 waren die anderen Stationen bloßer Text — weder Leser noch
 *  Suchmaschinen kamen von einer Beratung zur nächsten. */
function Station({ current, decisionId, ksinr, committee }: {
  current: boolean; decisionId?: number | null; ksinr?: number | null; committee: string;
}) {
  const name = shortCommittee(committee);
  const href = current ? null : decisionId ? decisionHref(decisionId) : ksinr ? sitzungHref(ksinr) : null;
  if (!href) {
    return <span className={cn("text-[13px] text-foreground", current && "font-medium")} title={committee}>{name}</span>;
  }
  return (
    <Link href={href} prefetch={false} title={committee}
      className="text-[13px] text-foreground underline decoration-muted-foreground/40 underline-offset-2 hover:decoration-foreground">
      {name}
    </Link>
  );
}

/** Vorlagenart lesbar machen: Das RIS führt die alten Arten als
 *  „Beschlussvorlage (bis 31.12.2022)" — die Gültigkeits-Klammer ist ein
 *  Katalog-Detail und hat in einem erklärenden Satz nichts verloren. */
function vorlageArt(art: string | null | undefined): string {
  return (art || "").replace(/\s*\(bis[^)]*\)\s*$/, "").trim() || "Vorlage";
}

/** `subtitle` trägt den Fachbegriff, während die Überschrift in Alltagssprache
 *  sagt, was man hier liest — Ratsmitglieder finden den amtlichen Namen also
 *  weiterhin, ohne dass Erstbesucher*innen über ihn stolpern. */
function Section({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle?: string;
  children: React.ReactNode;
}) {
  return (
    <div className="mt-6">
      <h2 className="text-sm font-semibold text-muted-foreground">{title}</h2>
      {subtitle && <p className="text-meta text-muted-foreground">{subtitle}</p>}
      <div className={subtitle ? "mt-2" : "mt-2.5"}>{children}</div>
    </div>
  );
}

/** RL-904 / Design 25a: „Lotti erklärt's einfach" ist der **Aufmacher** der
 *  Seite — vorher stand die Amtssprache zuerst und die Kurzfassung darunter.
 *  Der amtliche Wortlaut bleibt verbindlich (siehe OfficialTextCard), rückt
 *  aber eine Position nach unten. */
function SimpleSummaryHero({ text }: { text: string }) {
  // Erklär-Anker: Hier fragt man am ehesten nach — obwohl (oder weil) hier
  // schon die einfache Fassung steht. Lotti bekommt sie als Element-Text und
  // kann daran anknüpfen, statt bei null zu beginnen.
  const anker = useErklaerAnker("kurzfassung", "Lotti erklärt's einfach");
  return (
    <div {...anker} className="rounded-2xl border border-signal/30 bg-gradient-to-br from-signal/[0.07] to-transparent p-4 sm:p-5">
      <div className="flex items-center gap-2.5">
        <Mascot pose="point" decorative className="h-11 w-11 shrink-0" />
        <div className="min-w-0">
          <p className="font-mono text-meta font-medium uppercase tracking-[0.08em] text-orange-800 dark:text-orange-300">
            Lotti erklärt&rsquo;s einfach
          </p>
          <p className="font-display text-base font-bold leading-tight text-foreground">Das Wichtigste in Kürze</p>
        </div>
      </div>
      <ErklaerBereich className="mt-3">
        <p className="text-lese text-foreground"><Erklaert text={text} /></p>
      </ErklaerBereich>
      <p className="mt-2.5 text-hinweis text-muted-foreground">
        Automatische Kurzfassung — verbindlich sind Vorlage und Protokoll.
      </p>
    </div>
  );
}

/** Design 25a: Der amtliche Beschlusstext — verbindlich, aber sperrig. Er steht
 *  jetzt unter der Kurzfassung und lässt sich zuklappen. Bewusst **offen**
 *  voreingestellt: Was rechtlich gilt, versteckt man nicht hinter einem Klick;
 *  wer die Kurzfassung gelesen hat, klappt selbst zu.
 *
 *  „Amtlicher Wortlaut“ heißt er nur, wenn er wörtlich im Protokoll steht
 *  (`official_text_exact`); sonst ist es ein Satz des Modells. */
function OfficialTextCard({ text, exact }: { text: string; exact: boolean | null | undefined }) {
  const [open, setOpen] = useState(true);
  // Erklär-Anker am sperrigsten Text der Seite. Er trägt ausdrücklich FREMDEN
  // Text (den Wortlaut aus der Vorlage) — genau der Fall, für den die Marker
  // im Prompt gebaut sind (council/assistant.py).
  const anker = useErklaerAnker("wortlaut", exact ? "Amtlicher Wortlaut" : "Beschluss");
  return (
    <div {...anker} className="overflow-hidden rounded-2xl border border-border bg-card">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className="flex w-full items-center justify-between gap-2 px-4 py-3 text-left transition-colors hover:bg-muted/50"
      >
        <span className="inline-flex flex-wrap items-center gap-x-1.5 text-[13px] font-semibold text-foreground">
          <FileText className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
          {exact ? "Amtlicher Wortlaut" : "Beschluss"}
          <span className="font-normal text-muted-foreground">
            — {exact === false ? "zusammengefasst " : ""}aus dem Sitzungsprotokoll
          </span>
        </span>
        {open ? (
          <ChevronUp className="h-4 w-4 shrink-0 text-muted-foreground" />
        ) : (
          <ChevronDown className="h-4 w-4 shrink-0 text-muted-foreground" />
        )}
      </button>
      {open && (
        <div className="border-t border-border px-4 pb-4">
          <ErklaerBereich className="mt-3">
            <p className="whitespace-pre-line text-lese text-foreground"><Erklaert text={text} /></p>
          </ErklaerBereich>
        </div>
      )}
    </div>
  );
}

/** Ein Feld innerhalb von „Auf einen Blick" — durch eine Linie vom vorigen
 *  getrennt, damit die gebündelten Werte nicht ineinanderlaufen. */
function GlanceRow({ label, first, children }: { label?: string; first?: boolean; children: React.ReactNode }) {
  return (
    <div className={first ? "" : "mt-3.5 border-t border-border pt-3.5"}>
      {label && (
        <p className="text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">{label}</p>
      )}
      {children}
    </div>
  );
}

/** Design 25a: Betrag, Abstimmung, Antrag von und Wichtigkeit lagen als vier
 *  einzelne Karten in der rechten Spalte — zusammen mit Dokumenten und
 *  Anwesenheit waren das sechs. Gebündelt sind es drei, und die Kennzahlen
 *  stehen dort, wo man sie zusammen liest. Inhaltlich unverändert; „Abstimmung"
 *  und „Betrag" erklären ihr Fehlen weiterhin, statt zu verschwinden. */
function GlanceCard({
  d,
  data,
  present,
  unanimous,
  className,
}: {
  d: CouncilDecision;
  data: DecisionDetail;
  present: number;
  unanimous: boolean;
  className?: string;
}) {
  const hasVote = d.outcome === "accepted" || d.outcome === "rejected" || !!d.vote;
  return (
    <Card className={cn("p-4", className)}>
      <h2 className="font-display text-sm font-bold text-foreground">Auf einen Blick</h2>

      <GlanceRow first label="Betrag">
        {d.amount_eur != null ? (
          <>
            <p className="mt-0.5 font-display text-[26px] font-extrabold leading-none tracking-tight text-signal-ink">
              {formatEuro(d.amount_eur)}
            </p>
            <p className="mt-1 text-[11px] text-muted-foreground">im Beschlusstext genannt (automatisch erkannt)</p>
          </>
        ) : (
          <p className="mt-1 text-sm leading-relaxed text-muted-foreground">
            Im Beschlusstext wird kein Betrag genannt.
          </p>
        )}
      </GlanceRow>

      <GlanceRow label="Abstimmung">
        {hasVote ? (
          <div className="mt-1.5">
            {voteRecorded(d) ? (
              <VoteBar d={d} presentCount={present || undefined} dissentSide={data.dissent_side} />
            ) : (
              <p className="text-sm leading-relaxed text-muted-foreground">
                Das Stimmenverhältnis ist nicht erfasst.
              </p>
            )}
            {unanimous && data.present_parties.length > 0 && (
              <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
                <span className="w-full text-xs text-muted-foreground">Einstimmig — dafür stimmten:</span>
                {data.present_parties.map((p) => <PartyBadge key={p} party={p} />)}
              </div>
            )}
            {d.raw_result && (
              <p className="mt-2 text-xs italic text-muted-foreground">
                „{d.raw_result.replace(/^[-\s]+|[-\s]+$/g, "")}"
              </p>
            )}
          </div>
        ) : (
          <p className="mt-1 text-sm leading-relaxed text-muted-foreground">
            Zu diesem Vorgang ist im Protokoll keine Abstimmung erfasst.
          </p>
        )}
      </GlanceRow>

      {d.parties.length > 0 && (
        <GlanceRow label={d.kind === "subvote" || d.applicants_named ? "Antrag von" : "Anträge im TOP von"}>
          <div className="mt-1.5 flex flex-wrap gap-1.5">
            {d.parties.map((p) => <PartyBadge key={p} party={p} />)}
          </div>
        </GlanceRow>
      )}

      {/* Regex-Ernte, minimiert (Feedback-Runde 3): nur als Zeile mit
          Symbol — die Erklärung öffnet sich erst auf Klick, die Erzählspalte
          links bleibt clean. */}
      {data.template?.climate_impact && (
        <GlanceDisclosure
          icon={<Leaf className={cn("h-3.5 w-3.5", data.template.klima_relevant ? "text-primary" : "text-muted-foreground")} />}
          label="Klima-Check"
          badge={data.template.klima_relevant == null ? undefined : data.template.klima_relevant ? "relevant" : "nicht relevant"}
        >
          {data.template.climate_impact}
        </GlanceDisclosure>
      )}
      {/* „Was kostet das?" (Design H-21): Die Verwaltung schreibt in jede
          Vorlage, welche finanziellen Folgen sie sieht. Amtlicher Wortlaut,
          deshalb unverändert und ausdrücklich als Verwaltungsangabe
          gekennzeichnet — nicht unsere Einschätzung. */}
      {data.template?.financial_impact && (
        <GlanceDisclosure
          icon={<Euro className="h-3.5 w-3.5 text-primary" />}
          label="Was kostet das?"
          badge="Angabe der Verwaltung"
        >
          {/* Wörtliches Zitat: Zitatkante links, Anführungszeichen, kein
              Fettdruck — es ist der amtliche Wortlaut, nicht unsere Zahl. */}
          <span className="block border-l-2 border-border pl-2.5 text-foreground/85">
            „{data.template.financial_impact.trim()}“
          </span>
          <span className="mt-1.5 block text-[11px] text-muted-foreground">
            Aus der Vorlage, Feld „Finanzielle Auswirkungen“ · wie sich das im
            Gesamthaushalt ausnimmt, zeigt der{" "}
            <Link href="/haushalt" className="font-medium text-primary">Haushalt</Link>.
          </span>
        </GlanceDisclosure>
      )}

      {/* Die Anschlussstelle, die etwas SAGT. Der Satz oben steht an jedem
          Beschluss mit Finanz-Feld und ist deshalb für keinen eine Auskunft;
          diese Karte gibt es nur, wo eine echte Verknüpfung sie deckt —
          entweder zeigt `council_nachbewilligungen.decision_id` auf genau
          diesen Beschluss, oder seine Vorlage steht im Bürgschafts-Zeitstrahl.
          Sonst kommt sie gar nicht (`budget_link === null`). */}
      {data.budget_link && (
        <GlanceRow>
          <Link href={data.budget_link.href}
            className="group flex flex-wrap items-baseline gap-x-2 gap-y-1 rounded-xl border border-border bg-card px-3 py-2.5 transition-colors hover:border-primary/40">
            <span className="font-mono text-[9.5px] font-medium uppercase tracking-[0.11em] text-primary">
              Im Haushalt
            </span>
            <span className="min-w-0 flex-1 text-[12.5px] leading-snug text-foreground/90">
              {data.budget_link.art === "nachbewilligung" ? (
                <>
                  Diese Entscheidung zählt zu den Nachbewilligungen
                  {data.budget_link.year ? ` ${data.budget_link.year}` : ""} —
                  Geld, das außerhalb des beschlossenen Haushalts bewilligt wurde.
                </>
              ) : (
                <>
                  Diese Bürgschaft steht im Zeitstrahl der Ratsbeschlüsse zum
                  Bürgschaftsbestand der Stadt.
                </>
              )}
            </span>
            <ArrowRight size={14} strokeWidth={2}
              className="flex-none text-primary transition-transform group-hover:translate-x-0.5" />
          </Link>
        </GlanceRow>
      )}

      {d.kind !== "subvote" && data.importance_breakdown && (
        <GlanceRow>
          {/* ImportanceMeter bringt Kopfzeile, Balken und die aufklappbare
              Signal-Aufschlüsselung schon mit — hier ohne eigenen Rahmen, damit
              die Karte nicht doppelt umrandet wirkt. */}
          <ImportanceMeter
            className="border-0 p-0"
            score={data.importance_breakdown.score}
            signals={data.importance_breakdown.signals}
            contributions={data.importance_breakdown.contributions}
            baseScore={data.importance_breakdown.base_score}
            impact={data.importance_breakdown.impact}
            impactReason={data.importance_breakdown.impact_reason}
          />
        </GlanceRow>
      )}
    </Card>
  );
}

/** Kurze Ergebnis-Zeile aus vote/no_votes/abstentions (z. B.
 *  „mehrheitlich · 18 Gegenstimmen · 2 Enth."). The minutes' own word: on a
 *  rejected motion a "no" label would claim a side they do not always mean. */
function voteSummary(d: CouncilDecision): string {
  const parts: string[] = [];
  if (d.vote) parts.push(voteLabel(d.vote));
  if (d.no_votes) parts.push(d.no_votes === 1 ? "1 Gegenstimme" : `${d.no_votes} Gegenstimmen`);
  if (d.abstentions) parts.push(`${d.abstentions} Enth.`);
  return parts.join(" · ");
}

/** Antragsart für den Kicker — rein am Titel erkannt, ohne den Text
 *  umzuschreiben. Fallback „Teilabstimmung", wenn nichts davon passt. */
const SUBVOTE_KINDS = [
  "Änderungsantrag", "Vertagungsantrag", "Verweisungsantrag", "Geschäftsordnungsantrag",
  "Dringlichkeitsantrag", "Ergänzungsantrag", "Zusatzantrag",
  "Antrag", // zuletzt: die zusammengesetzten Arten sollen zuerst greifen
] as const;

function subvoteKind(title: string | null | undefined): string {
  const t = (title ?? "").toLowerCase();
  return SUBVOTE_KINDS.find((k) => t.includes(k.toLowerCase())) ?? "Teilabstimmung";
}

/** Trägt der Titel eigenen Inhalt — oder sagt er nur, was der Kicker ohnehin
 *  schon zeigt („Änderungsantrag der SPD-Fraktion")? Entscheidet nur über
 *  anzeigen/verbergen; der Titel selbst wird nie beschnitten. In den echten
 *  Daten haben rund drei Viertel der Teilabstimmungen inhaltliche Titel.
 *  Ziffern zählen bewusst nicht als Inhalt, sonst genügte schon ein
 *  angehängtes Antragsdatum („… vom 22.06.2018") für den Kasten. */
function hasOwnContent(title: string | null | undefined, kind: string, factions: string[]): boolean {
  if (!title) return false;
  // Fraktionsnamen kommen im Titel oft leicht abweichend vor („Gruppe
  // Linke./Piraten" vs. „Gruppe Die Linke./Piratenpartei") — daher zusätzlich
  // jedes hinreichend lange Wort aus dem Fraktionsnamen einzeln entfernen.
  const factionWords = factions.flatMap((f) => f.split(/[^\p{L}]+/u).filter((w) => w.length >= 4));
  let rest = title.toLowerCase();
  for (const term of [kind, ...factions, ...factionWords, "fraktion", "gruppe", "geänderter", "antrag"]) {
    rest = rest.split(term.toLowerCase()).join(" ");
  }
  rest = rest
    .replace(/\b(der|des|die|von|vom|dem|den|und|am|ratsherr|ratsfrau|ratsherrn)\b/g, " ")
    .replace(/[^\p{L}]+/gu, ""); // Ziffern und Satzzeichen raus
  // Schwelle 6 (an den echten Daten geprüft): lässt knappe, aber echte Hinweise
  // durch („zu Pkten. 1.10 und 1.11", „(Absatz 3)", „zum Änderungsantrag der
  // CDU") und hält reine Antragsteller-Nennungen samt Datum draußen.
  return rest.length >= 6;
}

/** Abstand zwischen zwei Knoten beim Aufbau — knapp genug, dass die ganze
 *  Zeitachse in unter einer Sekunde steht. */
const TIMELINE_STEP_MS = 130;

/** Die Zeitachse baut sich beim Öffnen der Beschluss-Seite einmal auf: die
 *  Linie wächst nach unten, die Knoten erscheinen der Reihe nach. So sieht man
 *  die Reihenfolge — erst die Anträge, dann der endgültige Beschluss.
 *
 *  Bewusst am Mounten statt am Sichtbereich (IntersectionObserver) gekoppelt:
 *  ein Observer meldet in einem nicht gerenderten Dokument gar nichts, und dann
 *  bliebe echter Inhalt dauerhaft unsichtbar — auch im Ausdruck, den die
 *  Beschluss-Seiten ausdrücklich unterstützen. Der kurze Timeout lässt den
 *  Startzustand einmal malen (sonst fasst React beides zu einem Paint zusammen
 *  und der Übergang entfällt) und läuft auch im Hintergrund-Tab ab. Bei
 *  prefers-reduced-motion sofort im Endzustand — Idiom wie
 *  components/reveal.tsx. */
function useTimelineReveal() {
  const [shown, setShown] = useState(false);
  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) { setShown(true); return; }
    const id = setTimeout(() => setShown(true), 50);
    return () => clearTimeout(id);
  }, []);
  return shown;
}

/** Design 23a: „Anträge & Teilabstimmungen" als Zeitachse Änderung → Ergebnis.
 *  Jeder Änderungsantrag ist ein Knoten (Fraktion, Ergebnis, was beantragt
 *  wurde); den Abschluss bildet der endgültige Beschluss. Bewusst kein
 *  erfundener alt/neu-Diff — gezeigt wird nur, was in den Daten steht.
 *  Der Antragsinhalt steckt bei Teilabstimmungen in `title` (die Extraktion
 *  legt ihn dort ab, `beschluss` bleibt für sie leer). */
function SubvoteTimeline({ d, subVotes }: { d: CouncilDecision; subVotes: CouncilDecision[] }) {
  const shown = useTimelineReveal();
  // Die Linie begleitet alle Knoten (inkl. Endknoten) und läuft kurz nach.
  const lineMs = 240 + (subVotes.length + 1) * TIMELINE_STEP_MS;
  return (
    // border-transparent statt border-border: die sichtbare Linie ist das
    // animierte <span> darunter — die Kastengeometrie bleibt unverändert.
    <ol className="relative space-y-5 border-l-2 border-transparent pl-5">
      <span
        aria-hidden
        style={{ transitionDuration: `${lineMs}ms` }}
        className={cn(
          "absolute -left-0.5 top-0 h-full w-0.5 origin-top bg-border transition-transform ease-out-strong",
          shown ? "scale-y-100" : "scale-y-0",
        )}
      />
      {subVotes.map((s, i) => {
        const factions = Array.isArray(s.factions) ? s.factions : [];
        const kind = subvoteKind(s.title);
        const body = s.official_text || (hasOwnContent(s.title, kind, factions) ? s.title : null);
        return (
          <li
            key={s.id}
            style={{ transitionDelay: `${i * TIMELINE_STEP_MS}ms` }}
            className={cn(
              "relative transition-[opacity,transform] duration-500 ease-out-strong",
              shown ? "translate-y-0 opacity-100" : "translate-y-2 opacity-0",
            )}
          >
            <span
              style={{ transitionDelay: `${i * TIMELINE_STEP_MS + 80}ms` }}
              className={cn(
                "absolute -left-[26px] top-1 h-3.5 w-3.5 rounded-full border-2 border-card bg-signal transition-transform duration-300 ease-back-out",
                shown ? "scale-100" : "scale-0",
              )}
              aria-hidden
            />
            <p className="text-[11px] font-semibold uppercase tracking-wider text-signal-ink">
              {kind}{factions.length > 0 ? ` · ${factions.join(", ")}` : ""}
            </p>
            <p className="mt-0.5 flex items-center gap-1.5 text-xs text-muted-foreground">
              <OutcomeDot outcome={s.outcome} />
              {voteSummary(s) && <span>· {voteSummary(s)}</span>}
            </p>
            {s.amendment?.read ? (
              // Der gelesene Antrag (council/motions.py): Bedeutung, alt/neu im
              // Wortlaut, das PDF — statt nur des Protokolltitels.
              <div className="mt-2 rounded-lg border border-border bg-muted/40 p-3">
                <p className="flex items-center gap-1 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
                  Was beantragt wurde
                  <KiStern text="Automatisch aus dem Antrag gelesen; verbindlich ist der Antrag im Ratsinfo." />
                </p>
                <ul className="mt-1"><AntragKarte a={s.amendment} /></ul>
              </div>
            ) : body && (
              <div className="mt-2 rounded-lg border border-border bg-muted/40 p-3">
                <p className="text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">Was beantragt wurde</p>
                <p className="mt-1 text-sm leading-relaxed text-foreground">{body}</p>
              </div>
            )}
          </li>
        );
      })}
      {/* Abschluss: der endgültige Beschluss (Volltext steht oben im
          Beschlusstext-Block — hier nur Ergebnis + optionale Kurzfassung).
          Rastet als Letzter ein — das Ziel der Zeitachse. */}
      <li
        style={{ transitionDelay: `${subVotes.length * TIMELINE_STEP_MS}ms` }}
        className={cn(
          "relative transition-[opacity,transform] duration-500 ease-out-strong",
          shown ? "translate-y-0 opacity-100" : "translate-y-2 opacity-0",
        )}
      >
        <span
          style={{ transitionDelay: `${subVotes.length * TIMELINE_STEP_MS + 80}ms` }}
          className={cn(
            "absolute -left-[26px] top-1 h-3.5 w-3.5 rounded-full border-2 border-card bg-[#22c55e] transition-transform duration-300 ease-back-out",
            shown ? "scale-100" : "scale-0",
          )}
          aria-hidden
        />
        <p className="text-[11px] font-semibold uppercase tracking-wider text-green-700 dark:text-green-400">Endgültiger Beschluss</p>
        <p className="mt-1 text-sm leading-relaxed text-foreground">
          {(OUTCOME_META[d.outcome ?? "no_decision"]?.label ?? "Beschlossen")}
          {voteSummary(d) ? ` — ${voteSummary(d)}` : ""}
        </p>
        {d.summary && <p className="mt-1 text-sm leading-relaxed text-muted-foreground">{d.summary}</p>}
      </li>
    </ol>
  );
}

function presentMembers(att: DecisionDetail["attendance"]): number {
  return att.filter((a) => a.role === "chair" || a.role === "member" || !a.role).length;
}

/** Design 25a: Nachbarbeschlüsse sind Kontext, keine Hauptsache — standardmäßig
 *  die zwei relevantesten, der Rest auf Klick. */
function SimilarList({ items }: { items: DecisionDetail["similar"] }) {
  const [all, setAll] = useState(false);
  const VISIBLE = 2;
  const shown = all ? items : items.slice(0, VISIBLE);
  const rest = items.length - shown.length;
  return (
    <div className="space-y-2">
      {shown.map((s) => (
        <DecisionLinkCard key={s.id} id={s.id} title={s.title} committee={s.committee}
          session_date={s.session_date} field={s.policy_field} score={s.score} />
      ))}
      {(rest > 0 || all) && (
        <button
          type="button"
          onClick={() => setAll((v) => !v)}
          aria-expanded={all}
          className="flex w-full items-center justify-center gap-1.5 rounded-xl border border-dashed border-border px-3 py-2 text-xs font-medium text-primary transition-colors hover:bg-muted"
        >
          {all ? (
            <><ChevronUp className="h-3.5 w-3.5" />Weniger anzeigen</>
          ) : (
            <><ChevronDown className="h-3.5 w-3.5" />{rest} weitere anzeigen</>
          )}
        </button>
      )}
    </div>
  );
}

/** Kompakte Seitenleisten-Zeile mit Symbol; die Erklärung klappt erst auf
 *  Klick auf (Feedback-Runde 3 — „links clean, Details auf Wunsch"). */
function GlanceDisclosure({ icon, label, badge, children }: {
  icon: React.ReactNode; label: string; badge?: string; children: React.ReactNode;
}) {
  const [open, setOpen] = useState(false);
  return (
    <div className="mt-3 border-t border-border pt-3">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className="flex w-full items-center gap-1.5 text-left text-xs font-medium text-foreground"
      >
        {icon}
        <span className="min-w-0 flex-1 truncate">{label}</span>
        {badge && (
          <span className="rounded-full bg-muted px-1.5 py-0.5 text-[10px] font-medium text-muted-foreground">{badge}</span>
        )}
        <ChevronDown className={cn("h-3.5 w-3.5 shrink-0 text-muted-foreground transition-transform", open && "rotate-180")} />
      </button>
      {open && <p className="mt-2 text-xs leading-relaxed text-muted-foreground">{children}</p>}
    </div>
  );
}

/** Sachverhalt/Begründung aus der eingelesenen Vorlage — eingeklappt auf wenige
 *  Zeilen, weil die Auszüge lang sein können. */
function VorlageExcerpt({ text }: { text: string }) {
  const [open, setOpen] = useState(false);
  const long = text.length > 420;
  // Zeilenweise, damit die Erklärung eines Fachworts unter SEINER Zeile
  // aufklappt — im Auszug ist eine Zeile ein Absatz —, nicht am Ende des
  // ganzen Auszugs. Eine Leerzeile bleibt der Abstand, den
  // `whitespace-pre-line` vorher gezeigt hat (Zeilenhöhe 1,6).
  const zeilen = useMemo(() => {
    const aus: { text: string; abstand: boolean }[] = [];
    let leer = false;
    for (const z of text.split("\n")) {
      if (!z.trim()) { leer = aus.length > 0; continue; }
      aus.push({ text: z, abstand: leer });
      leer = false;
    }
    return aus;
  }, [text]);
  return (
    <div className="rounded-lg border border-border bg-card p-4">
      {open || !long ? (
        <div className="text-lese">
          {zeilen.map((z, i) => (
            <ErklaerBereich key={i} className={z.abstand ? "mt-[1.6em]" : undefined}>
              <p className="text-lese text-foreground"><Erklaert text={z.text} /></p>
            </ErklaerBereich>
          ))}
        </div>
      ) : (
        <ErklaerBereich>
          <p className="line-clamp-5 whitespace-pre-line text-lese text-foreground"><Erklaert text={text} /></p>
        </ErklaerBereich>
      )}
      {long && (
        <button onClick={() => setOpen((o) => !o)} className="mt-2 text-xs font-medium text-primary hover:underline">
          {open ? "Weniger anzeigen" : "Mehr anzeigen"}
        </button>
      )}
    </div>
  );
}

/** Die Einordnung ist auf kleinen Displays nachrangig zur Kurzfassung. */
function DecisionTags({ detail }: { detail: DecisionDetail }) {
  const [open, setOpen] = useState(false);
  const d = detail.decision;
  const count = (d.policy_field ? 1 : 0) + d.policy_tags.length + detail.entities.length;
  if (!count) return null;
  const contentId = `stichwoerter-${d.id}`;
  return (
    <div>
      <button type="button" aria-expanded={open} aria-controls={contentId}
        onClick={() => setOpen((value) => !value)}
        className="mt-1 inline-flex min-h-11 items-center gap-1.5 rounded-md text-meta text-muted-foreground transition-colors hover:text-foreground sm:hidden print:hidden">
        <Tag aria-hidden="true" className="h-3.5 w-3.5" />
        {count} {count === 1 ? "Stichwort" : "Stichwörter"}
        <ChevronDown aria-hidden="true" className={cn("h-3.5 w-3.5", open && "rotate-180")} />
      </button>
      <div id={contentId} className={cn(open ? "block" : "hidden", "sm:block print:block")}>
        {(d.policy_field || d.policy_tags.length > 0) && (
          <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
            <FieldBadge field={d.policy_field} />
            {d.policy_tags.map((tag) => (
              <span key={tag} className="max-w-full break-words rounded-md bg-muted px-2 py-0.5 text-xs text-muted-foreground">{tag}</span>
            ))}
          </div>
        )}
        {detail.entities.length > 0 && (
          <div className="mt-2 flex flex-wrap items-center gap-1.5">
            {detail.entities.map((entity) => (
              <Link key={entity.slug} href={themaHref(entity.slug)}
                className="inline-flex min-h-11 max-w-full items-center gap-1 rounded-md border border-border px-2 py-0.5 text-xs text-foreground transition-colors hover:bg-muted sm:min-h-0"
                title={`Alle Beschlüsse zu „${entity.name}"`}>
                <Tag aria-hidden="true" className="h-3 w-3 shrink-0 text-muted-foreground" /><span className="min-w-0 break-words">{entity.name}</span>
              </Link>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

function DecisionDetailInner({ initial }: { initial?: Initial<DecisionDetail> }) {
  const sp = useSearchParams();
  const id = sp.get("id");
  const suche = suchRueckweg(sp.get("suche"));
  const router = useRouter();
  const { zeigen: zeigeZurueck, zurueck } = useZurueck();
  const mitNotizen = useFeature("notizen");
  const mitChat = useFeature("beschluss-chat");
  const mitBescheid = useFeature("bescheid");
  const { data, loading, error, refetch } = useFetch<DecisionDetail>(id ? `/council/decision/${id}` : null,
    // Still: Die Seite zeigt den Fehler selbst (<AbrufFehler>) — der Toast
    // daneben sagte denselben Satz ein zweites Mal.
    { quiet: true, initial });
  // Für „Zuletzt angesehen" (Dashboard) und die Command-Palette merken.
  useEffect(() => {
    const dec = data?.decision;
    if (dec) trackRecentDecision({ id: dec.id, title: dec.title ?? "Beschluss", committee: dec.committee, session_date: dec.session_date });
  }, [data]);

  if (loading) return <DetailSkeleton />;
  if (!data) {
    if (error && !istNichtGefunden(error)) return <AbrufFehler error={error} onRetry={refetch} was="Dieser Beschluss" />;
    notFound();
  }

  const d = data.decision;
  // Whoever abstained did not vote for it, and the record rarely says who.
  const unanimous = d.outcome === "accepted" && isUnanimous(d) && !d.abstentions;
  const present = presentMembers(data.attendance);
  const byParty: Record<string, number> = {};
  for (const a of data.attendance) {
    if (a.role === "administration" || a.role === "minutes" || a.role === "guest") continue;
    const p = normalizeParty(a.party || "—");
    byParty[p] = (byParty[p] ?? 0) + 1;
  }

  /* Design 28a/S2: Nachbar-TOPs derselben Sitzung, nach TOP-Nummer („4.2" vor
     „4.10"). Sie kommen mit dem Beschluss (`neighbors`); bis 11/2026 lud die
     Seite dafür die ganze Sitzung nach, und die Leiste rutschte eine
     Antwort später ins Bild. */
  const neighbors = data.neighbors ?? null;
  const prev = neighbors?.prev ?? null;
  const next = neighbors?.next ?? null;
  /* „Zurück" führte per router.back() aus der App heraus, wenn die Seite aus
     Push, geteiltem Link oder Kaltstart geöffnet wurde (leere History). Jetzt
     zeigt der Knopf sein Ziel und fällt auf die Sitzung zurück. Gäste sehen ihn
     gar nicht — für sie führt jedes Ziel entweder aus der Seite heraus oder an
     die Anmeldewand (s. lib/zurueck.ts). */
  const backToSession = () => {
    if (!suche) {
      // Die eigene Seite der Sitzung, nicht die Liste: Die zeigt den
      // gemerkten Zeitraum, und eine vergangene Sitzung stand darin nicht.
      zurueck(d.ksinr ? sitzungHref(d.ksinr) : "/council");
      return;
    }
    // Nur der unmittelbar aus DIESER Liste geöffnete Treffer benutzt History.
    // Im neuen Tab, nach Weiterblättern oder ohne Speicher ist die geprüfte
    // Suchadresse der verlässliche Rückweg — nie ein fremder History-Eintrag.
    if (kamDirektAusSuche(window.location.pathname + window.location.search)) {
      router.back();
    } else {
      router.push(suche, { scroll: false });
    }
  };
  const bescheid: NotifyTargets = {
    matter: d.kvonr ? { kvonr: d.kvonr, title: "Dieser Vorgang", note: "jede weitere Beratung der Vorlage" } : null,
    topic: topicTarget({ dossier: data.themenakte, name: data.title_topic, decisionId: d.id }),
    committee: d.committee,
  };
  const nachbarHref = (nr: number) => decisionHref(nr)
    + (suche ? `&suche=${encodeURIComponent(suche)}` : "");

  // Der Weg der Vorlage: rechts unter den Metadaten oder, ab `weit`, oben in
  // der dritten Spalte — sonst stünde die rechte Spalte doppelt so lang wie
  // die neue daneben. (Bis 11/2026 stand darunter „In der Presse“ mit einer
  // NWZonline-Suche; Tim: führte meistens nirgendwohin.)
  const wegDerVorlage = (
    <>
      {(data.deliberation_path && data.deliberation_path.length > 0) || data.template_journey.length > 1 ? (
        <MetaCard title={d.template_number ? `Weg der Vorlage ${d.template_number}` : "Weg des Antrags"}>
          {/* Offizielle Beratungsfolge aus dem Ratsinfo: Ergebnis je Station,
              geplante künftige Beratungen inklusive; sonst der aus unseren
              eigenen Sitzungen rekonstruierte Weg. */}
          <div className="ml-1 flex flex-col gap-2.5 border-l-2 border-border pl-3.5">
            {data.deliberation_path && data.deliberation_path.length > 0
              ? data.deliberation_path.map((b, i) => {
                  const current = b.ksinr != null && b.ksinr === d.ksinr;
                  return (
                    <div key={`${b.ksinr ?? "x"}-${b.date ?? i}-${b.committee}`} className="relative">
                      <span className={cn(
                        "absolute -left-[19px] top-1.5 h-2 w-2 rounded-full",
                        current ? "bg-primary" : b.future ? "border border-primary/60 bg-background" : "bg-border",
                      )} />
                      <div className="flex flex-wrap items-baseline gap-x-1.5 gap-y-0.5">
                        <Station current={current} decisionId={b.decision_id} ksinr={b.future ? null : b.ksinr}
                          committee={b.committee} />
                        <span className="text-[11px] text-muted-foreground">
                          {b.date ? formatDate(b.date) : "Termin offen"}
                          {b.is_public === 0 && " · nichtöffentlich"}
                          {current && " · hier"}
                        </span>
                        {b.future ? (
                          <span className="rounded bg-primary/10 px-1.5 py-0.5 text-[10px] font-medium text-primary">geplant</span>
                        ) : b.result ? (
                          <span className="rounded bg-muted px-1.5 py-0.5 text-[10px] font-medium text-muted-foreground">{b.result}</span>
                        ) : null}
                      </div>
                    </div>
                  );
                })
              : data.template_journey.map((stop) => {
                  const current = stop.ksinr === d.ksinr;
                  return (
                    <div key={`${stop.ksinr}-${stop.item_number}`} className="relative">
                      <span className={cn(
                        "absolute -left-[19px] top-1.5 h-2 w-2 rounded-full",
                        current ? "bg-primary" : "bg-border",
                      )} />
                      <div className="flex flex-wrap items-baseline gap-x-1.5 gap-y-0.5">
                        <Station current={current} decisionId={stop.decision_id} ksinr={stop.ksinr}
                          committee={stop.committee} />
                        <span className="text-[11px] text-muted-foreground">
                          {formatDate(stop.session_date)}{current && " · hier"}
                        </span>
                        {stop.result && (
                          <span className="rounded bg-muted px-1.5 py-0.5 text-[10px] font-medium text-muted-foreground">{stop.result}</span>
                        )}
                      </div>
                    </div>
                  );
                })}
          </div>
          {/* Design 28a/W1: Der Weg der Vorlage ist der Ort, an dem der
              Wunsch entsteht — man sieht, dass es weitergeht, und will
              Bescheid wissen. Der Knopf steht deshalb hier und nicht in
              einer Aktionsleiste. */}
          {data.follow && (mitBescheid
            ? <MatterButton kvonr={data.follow.kvonr} initial={data.follow.following} />
            : <FollowButton kvonr={data.follow.kvonr} initial={data.follow.following} />)}
        </MetaCard>
      ) : null}

    </>
  );

  return (
    // Ab `weit` eine dritte Spalte (docs/plan-breite-schirme.md, PR 4): Die
    // Erzählung behält ihre Breite, „Anderswo" und „Ähnliche Beschlüsse"
    // ziehen von unten daneben — auf 1440p standen links und rechts je 648 px
    // leer, während man für die Nachbarn scrollen musste. Ab `ultra` wachsen
    // nur die beiden Seitenspalten; die Lesespalte bleibt um 900 px.
    <SeitenBegriffe begriffe={data.terms}>
    <NotifyScope targets={bescheid}>
    <div className="mx-auto max-w-5xl weit:max-w-[1480px] ultra:max-w-[1800px]">
      <div className="print-hidden flex flex-wrap items-center justify-between gap-3">
        {zeigeZurueck ? (
          <button onClick={backToSession} className="inline-flex min-w-0 items-center gap-1 text-sm text-muted-foreground hover:text-foreground">
            <ArrowLeft className="h-4 w-4 shrink-0" />
            <span className="truncate">
              {suche ? "Zurück zur Suche" : "Zurück"}
              {!suche && <span className="hidden sm:inline"> zu {shortCommittee(d.committee)} · {formatDate(d.session_date)}</span>}
            </span>
          </button>
        ) : (
          <span />
        )}
        {/* On a phone beside "Zurück": four buttons do not fit one row. */}
        <NotifyButton className="ml-auto" />
        <div className="flex min-w-0 flex-wrap items-center gap-2">
          <BookmarkButton target={{ kind: "decision", decision_id: d.id }} />
          {/* Design 28a/W3: Das Druck-Stylesheet (globals.css) blendet Navigation
              und Beiwerk längst aus — es gab nur keinen Weg, den Druck aus der
              App heraus zu starten. Für Bürgerinitiativen und Ortsräte ist das
              Papier die Arbeitsgrundlage. In der nativen App fehlt window.print(),
              dort bleibt der Knopf weg. */}
          <PrintButton />
          <ShareButton path={decisionHref(d.id)} title={d.title ?? "Beschluss des Oldenburger Stadtrats"} />
        </div>
      </div>
      <NotifyPanel className="mt-3" />

      {/* Stufe 3b: Läuft zu diesem Bauleitplan GERADE eine Beteiligung, ist die
          Stellungnahme-Frist die eine Sache, die Bürger*innen JETZT tun können —
          deshalb prominent über allem anderen. */}
      {data.participation && (
        <a href={data.participation.url} target="_blank" rel="noreferrer"
          className="mt-2 flex items-start gap-2.5 rounded-xl border border-primary/30 bg-primary/5 px-3 py-2.5 text-sm transition-colors hover:bg-primary/10">
          <ExternalLink className="mt-0.5 h-4 w-4 shrink-0 text-primary" />
          <span className="min-w-0">
            <span className="font-medium text-foreground">Bürgerbeteiligung läuft: </span>
            {data.participation.schritt}
            {data.participation.valid_until ? ` — Stellungnahme bis ${formatDate(data.participation.valid_until)}` : ""}
            <span className="text-muted-foreground"> (oldenburg.planungsbeteiligung.de)</span>
          </span>
        </a>
      )}

      {/* Nachbar-TOPs: Wer eine Sitzung durchgeht, musste bisher für jeden TOP
          zurück und neu suchen. */}
      {neighbors && neighbors.total > 1 && (
        <nav className="print-hidden mt-2 flex items-center justify-between gap-2 rounded-xl border border-border bg-card px-2 py-1.5">
          {prev ? (
            <Link href={nachbarHref(prev.id)} title={prev.title ?? ""}
              className="inline-flex min-w-0 items-center gap-1 rounded-lg px-2 py-1 text-xs text-muted-foreground transition-colors hover:bg-muted hover:text-foreground">
              <ArrowLeft className="h-3.5 w-3.5 shrink-0" />
              <span className="truncate">TOP {prev.item_number}</span>
            </Link>
          ) : <span />}
          {/* Position unter den Beschlüssen, NICHT die TOP-Nummer: Eine
              Tagesordnung hat mehr Punkte als Beschlüsse — „TOP 8 von 6" wäre
              das Ergebnis. Die TOP-Nummer selbst steht in der Statuszeile. */}
          <span className="shrink-0 text-[11px] font-medium tabular-nums text-muted-foreground">
            {neighbors.position} von {neighbors.total} Beschlüssen
          </span>
          {next ? (
            <Link href={nachbarHref(next.id)} title={next.title ?? ""}
              className="inline-flex min-w-0 items-center gap-1 rounded-lg px-2 py-1 text-xs text-muted-foreground transition-colors hover:bg-muted hover:text-foreground">
              <span className="truncate">TOP {next.item_number}</span>
              <ArrowRight className="h-3.5 w-3.5 shrink-0" />
            </Link>
          ) : <span />}
        </nav>
      )}

      {/* RL-601: Statuszeile (Punkt+Wort · Gremium·Datum·TOP · Mono-Aktenzeichen
          · Wichtig-Chip), H1 32/700, darunter Dokument-Grid 1fr/300px. */}
      <div className="mt-3">
        <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1 text-meta text-muted-foreground">
          <OutcomeDot outcome={d.outcome} />
          <span title={d.committee}>
            {/* The way to the session, as a real link: guests have no "Zurück"
                (lib/zurueck.ts), and a crawler follows nothing but anchors —
                until 12/2026 the page pointed to its session only in the
                council info system. */}
            {d.ksinr ? (
              <Link href={sitzungHref(d.ksinr)}
                className="inline-flex min-h-6 items-center underline decoration-muted-foreground/40 underline-offset-2 transition-colors hover:text-foreground hover:decoration-foreground">
                {shortCommittee(d.committee)} · {formatDate(d.session_date)}
              </Link>
            ) : (
              <>{shortCommittee(d.committee)} · {formatDate(d.session_date)}</>
            )}
            {d.item_number ? ` · TOP ${d.item_number}` : ""}
          </span>
          {d.template_number && <span className="font-mono text-meta">{d.template_number}</span>}
          {d.kind !== "subvote" && (data.importance_breakdown?.score ?? 0) >= 55 && (
            <span className="rounded-full bg-amber-500/15 px-2 py-0.5 text-[11px] font-semibold text-amber-800 dark:text-amber-300">
              Wichtig · {data.importance_breakdown!.score}/100
            </span>
          )}
        </div>
        <h1 className="mt-1.5 hyphens-auto font-display text-2xl font-bold leading-tight text-foreground sm:text-[32px] sm:leading-10">
          {d.title}
        </h1>
        <DecisionTags key={d.id} detail={data} />
        {data.themenakte && <ThemenakteVerweis akte={data.themenakte} className="mt-3" />}
      </div>

      <div className="mt-5 grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_300px] weit:grid-cols-[minmax(0,1fr)_300px_360px] ultra:grid-cols-[minmax(0,1fr)_340px_520px]">
        {/* Linke Spalte (25a): nur noch die inhaltliche Erzählung —
            Kurzfassung → amtlicher Wortlaut → Verlauf & Begründung → Nachbarn.
            Dokumente, Anwesenheit und Beratungsweg sind Metadaten und sitzen
            rechts. */}
        <div className="min-w-0 space-y-3">
          {d.simple_summary && <SimpleSummaryHero text={d.simple_summary} />}

          {d.simple_summary && d.kind !== "subvote" && <ThemaFolgenGast detail={data} />}

          {d.official_text && <OfficialTextCard text={d.official_text} exact={d.official_text_exact} />}
          {!d.simple_summary && d.kind !== "subvote" && <ThemaFolgenGast detail={data} />}

          {/* P1: Die Planzeichnung aus der Vorlage — ein B-Plan-Beschluss lebt
              vom Bild. Thumb inline, Klick öffnet das volle Blatt. */}
          {data.plan_image && (
            <a href={apiUrl(`/council/plan-bild/${data.plan_image}`)} target="_blank" rel="noreferrer"
              className="block overflow-hidden rounded-xl border border-border bg-card transition-shadow hover:shadow-md">
              {/* Volle Auflösung, nicht das Thumb: Das 480er-Bild wurde auf
                  Spaltenbreite hochskaliert und war matschig (Tims Feedback).
                  loading=lazy hält den Seitenaufbau schlank. */}
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={apiUrl(`/council/plan-bild/${data.plan_image}`)}
                alt="Planzeichnung aus der Vorlage" loading="lazy"
                className="w-full object-cover" />
              <p className="px-3 py-2 text-[11px] text-muted-foreground">
                Planzeichnung aus der Vorlage — antippen für das volle Blatt.
                Kartengrundlage: LGLN (Vermerk auf dem Plan).
              </p>
            </a>
          )}

          {/* Auf Mobil klappt das Grid zu einer Spalte — die Kennzahlen kämen
              dann erst hinter der ganzen Erzählung. Deshalb hier ein zweiter
              Platz, der nur unterhalb von lg sichtbar ist (display:none blendet
              die jeweils andere Instanz auch für Screenreader aus). */}
          <GlanceCard d={d} data={data} present={present} unanimous={unanimous} className="lg:hidden" />

          {/* 25a ③: Teilabstimmungen, Endergebnis und das Warum standen als drei
              getrennte Blöcke untereinander — zusammen erzählen sie den Hergang
              des Vorgangs und stehen deshalb unter einer Überschrift. */}
          {/* „Aus der Vorlage" (Plan Vorlagen § 6.3): wie die Vorlage den
              Vorschlag aufbereitet hat — ausdrücklich der Vorschlag; das
              Ergebnis steht oben. Dazu der Wortdiff Vorschlag ↔ Beschluss. */}
          {(data.proposal_diff || data.template_dossier) && (
            <Section title="Aus der Vorlage">
              <AusDerVorlage diff={data.proposal_diff} vorschlag={data.template?.proposed_decision}
                beschluss={d.official_text} vorlageArt={vorlageArt(data.template?.kind)}
                dossier={data.template_dossier} />
            </Section>
          )}

          {(data.sub_votes.length > 0 || data.template?.excerpt) && (
            <Section title="Verlauf & Begründung">
              <div className="space-y-4">
                {data.sub_votes.length > 0 && <SubvoteTimeline d={d} subVotes={data.sub_votes} />}
                {/* Nicht der Beschlussvorschlag, sondern Sachverhalt/Begründung
                    aus der Verwaltungsvorlage (council/vorlagen.py excerpt) —
                    die Vorgeschichte, die im Beschlusstext nicht vorkommt. */}
                {data.template?.excerpt && (
                  <div>
                    <p className="text-sm font-semibold text-foreground">Warum es dazu kam</p>
                    <p className="mb-2 text-meta text-muted-foreground">
                      Sachverhalt und Begründung aus der {vorlageArt(data.template.kind)} der Verwaltung
                      {data.template.office ? ` — federführend: ${data.template.office}` : ""}
                    </p>
                    <VorlageExcerpt text={data.template.excerpt} />
                  </div>
                )}
              </div>
            </Section>
          )}

          {mitChat && <FragZumBeschluss d={d} hatVorlage={Boolean(data.template?.excerpt)} />}

          <div className="space-y-3 weit:hidden">
            <Zusammenhang decisionId={d.id} similar={data.similar} />
          </div>
        </div>

        {/* Rechte Spalte (25a): drei Karten statt sechs — „Auf einen Blick"
            bündelt Betrag/Abstimmung/Antrag/Wichtigkeit, „Dokumente & Anlagen"
            führt alle Datei-Links zusammen, dazu Anwesenheit. Der Beratungsweg
            ist ebenfalls Metadatum und schließt unten an. */}
        <aside className="space-y-4">
          <GlanceCard d={d} data={data} present={present} unanimous={unanimous} className="hidden lg:block" />

          <MetaCard title="Dokumente & Anlagen">
            <div className="flex flex-col gap-1">
              {data.template_url && (
                <a href={data.template_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 text-sm text-primary hover:underline">
                  <FileText className="h-3.5 w-3.5" /> Vorlage {d.template_number}
                </a>
              )}
              {data.template?.document_url && (
                <a href={data.template.document_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 text-sm text-primary hover:underline">
                  <FileDown className="h-3.5 w-3.5" /> Vorlage (PDF)
                </a>
              )}
              {d.protocol_url && (
                <a href={d.protocol_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 text-sm text-primary hover:underline">
                  <FileDown className="h-3.5 w-3.5" /> Protokoll (PDF)
                </a>
              )}
              <a href={data.ratsinfo_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 text-sm text-primary hover:underline">
                <ExternalLink className="h-3.5 w-3.5" /> Im Ratsinfo öffnen
              </a>
            </div>
            {/* 25a: Die Anlagen standen als eigener Abschnitt links. Datei-Links
                gehören sachlich zusammen — hier per Trennlinie abgesetzt. */}
            {(data.attachments?.length ?? 0) > 0 && (
              <div className="mt-3 border-t border-border pt-3">
                <p className="text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
                  Anlagen zum Beschluss
                </p>
                <div className="mt-1.5 flex flex-col gap-1.5">
                  {data.attachments!.map((an) => (
                    <a key={an.document_id} href={an.url ?? undefined} target="_blank" rel="noreferrer"
                      className="group flex min-h-11 flex-wrap items-center justify-between gap-2 rounded-lg border border-border px-2.5 py-2 text-quelle transition-colors hover:bg-muted">
                      <span className="flex min-w-0 flex-1 items-start gap-2">
                        <FileDown className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
                        <span className="min-w-0 break-words text-foreground">{an.label || "Dokument"}</span>
                      </span>
                      {an.is_motion === 1 && an.applicants.length > 0 && (
                        <span className="flex shrink-0 items-center gap-1">
                          {an.applicants.map((p) => <PartyBadge key={p} party={p} />)}
                        </span>
                      )}
                    </a>
                  ))}
                </div>
              </div>
            )}
          </MetaCard>

          {Object.keys(byParty).length > 0 && (
            <MetaCard title={`Anwesenheit (${data.attendance.length})`}>
              <div className="flex flex-wrap gap-1.5">
                {Object.entries(byParty).sort((a, b) => b[1] - a[1]).map(([p, n]) => (
                  <PartyAttendanceBadge key={p} party={p} n={n} />
                ))}
              </div>
            </MetaCard>
          )}

          {mitNotizen && <MeineNotiz targetKind="decision" targetKey={String(d.id)} wofuer="Beschluss" />}

          {/* Der Weg steht ab `weit` in der dritten Spalte. */}
          <div className="space-y-4 weit:hidden">{wegDerVorlage}</div>
        </aside>

        {/* Die dritte Spalte ab `weit` — dieselben Blöcke wie links unten
            (dort `weit:hidden`). Beide Instanzen teilen die Abfrage über den
            react-query-Schlüssel; display:none nimmt die jeweils andere auch
            aus dem Vorlese-Baum, wie bei der GlanceCard. */}
        <div className="hidden min-w-0 space-y-4 weit:block">
          {wegDerVorlage}
          <Zusammenhang decisionId={d.id} similar={data.similar} />
        </div>
      </div>
    </div>
    </NotifyScope>
    </SeitenBegriffe>
  );
}

/** Was den Beschluss mit anderen verbindet: dieselbe Idee in anderen Städten
 *  und die ähnlichen Oldenburger Beschlüsse. Steht unter der Erzählung oder,
 *  ab `weit`, als eigene Spalte daneben. */
function Zusammenhang({ decisionId, similar }: { decisionId: number; similar: DecisionDetail["similar"] }) {
  return (
    <>
      <Elsewhere decisionId={decisionId} />
      {similar.length > 0 && (
        <Section title={`Ähnliche Beschlüsse (${similar.length})`}>
          <SimilarList items={similar} />
        </Section>
      )}
    </>
  );
}

/** „Frag den Rat" zu diesem Beschluss, direkt hier (Schalter `beschluss-chat`,
 *  Tims Wunsch 11.11.2026). Der Beschluss reist als `refs.decision_id` mit —
 *  der Server schlägt ihn nach (`qa.screen_decision`), „das" wird zu ihm. */
function FragZumBeschluss({ d, hatVorlage }: { d: CouncilDecision; hatVorlage: boolean }) {
  const rueckfall = [
    "Worum geht es dabei in einfachen Worten?",
    d.amount_eur != null ? "Was kostet das?" : null,
    d.vote || d.no_votes ? "Wer hat wie abgestimmt?" : null,
    hatVorlage ? "Wie hat die Verwaltung das begründet?" : null,
  ].filter((x): x is string => !!x);
  const vorschlaege = useVorschlagsfragen(`/council/page-questions?decision_id=${d.id}`, rueckfall, 3);
  return (
    <FragTafel id="frag-zum-beschluss" className="mt-6" zu="zu diesem Beschluss"
      hinweis="Automatische Antwort aus dem Ratsarchiv. Kann unvollständig sein — Quellen prüfen."
      seite={{ route: "/council/decision", refs: { decision_id: d.id } }}
      vorschlaege={vorschlaege} platzhalter="Deine Frage zu diesem Beschluss …"
      fallbackHref={(q) => `${fragenHref({ q })}&chip=1`} zurueck={decisionHref(d.id)} />
  );
}

/** No Suspense boundary around the content (until 12/2026 there was one for
 *  `useSearchParams`): the route is dynamic, nothing is prerendered, and a
 *  boundary would make React stream the content as a hidden block — for a
 *  crawler without JavaScript the page stayed empty (lib/full-page.ts). */
export default function DecisionDetailPage({ initial }: { initial?: Initial<DecisionDetail> }) {
  return <DecisionDetailInner initial={initial} />;
}
