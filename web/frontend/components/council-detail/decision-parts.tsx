"use client";

/* Blocks of a decision that stand on both of its pages: the one as it was
   (`app/(app)/council/decision/view.tsx`) and the one with the compact head
   and tabs (`decision-page.tsx`, flag `beschluss-kopf`). */

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { Bell, ChevronDown, ChevronUp, FileText, Tag } from "lucide-react";
import { DecisionLinkCard, FieldBadge, OUTCOME_DOT_CLS, OUTCOME_META, OutcomeDot, voteLabel } from "@/components/decision-ui";
import { Elsewhere } from "@/components/elsewhere";
import { FollowByMail } from "@/components/follow-by-mail";
import { FragTafel } from "@/components/frag-den-rat-chat";
import { KiStern } from "@/components/ki-stern";
import { AntragKarte } from "@/components/session/aenderungsantraege";
import { ErklaerBereich, Erklaert } from "@/components/session/begriffe";
import { useAuth } from "@/lib/auth";
import { useErklaerAnker } from "@/lib/erklaer-anker";
import { useFeature } from "@/lib/features";
import { mitRuecksprung } from "@/lib/public-routes";
import { decisionHref, fragenHref, themaHref } from "@/lib/routes";
import type { CouncilDecision, DecisionDetail } from "@/lib/types";
import { cn } from "@/lib/utils";
import { useVorschlagsfragen } from "@/lib/vorschlagsfragen";

/** The place, project or institution this decision is about — the backend
 *  names it (`council/follow_topic.py`) and accepts no other. Without one there
 *  is nothing to follow: "Bebauungsplan" would mean every plan in the city. */
export function ThemaFolgenGast({ detail }: { detail: DecisionDetail }) {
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

/** Vorlagenart lesbar machen: Das RIS führt die alten Arten als
 *  „Beschlussvorlage (bis 31.12.2022)" — die Gültigkeits-Klammer ist ein
 *  Katalog-Detail und hat in einem erklärenden Satz nichts verloren. */
export function vorlageArt(art: string | null | undefined): string {
  return (art || "").replace(/\s*\(bis[^)]*\)\s*$/, "").trim() || "Vorlage";
}

/** `subtitle` trägt den Fachbegriff, während die Überschrift in Alltagssprache
 *  sagt, was man hier liest — Ratsmitglieder finden den amtlichen Namen also
 *  weiterhin, ohne dass Erstbesucher*innen über ihn stolpern. */
export function Section({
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

/** Design 25a: Der amtliche Beschlusstext — verbindlich, aber sperrig. Er steht
 *  jetzt unter der Kurzfassung und lässt sich zuklappen. Bewusst **offen**
 *  voreingestellt: Was rechtlich gilt, versteckt man nicht hinter einem Klick;
 *  wer die Kurzfassung gelesen hat, klappt selbst zu.
 *
 *  „Amtlicher Wortlaut“ heißt er nur, wenn er wörtlich im Protokoll steht
 *  (`official_text_exact`); sonst ist es ein Satz des Modells. */
export function OfficialTextCard({ text, exact }: { text: string; exact: boolean | null | undefined }) {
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

/** Kurze Ergebnis-Zeile aus vote/no_votes/abstentions (z. B.
 *  „mehrheitlich · 18 Gegenstimmen · 2 Enth."). The minutes' own word: on a
 *  rejected motion a "no" label would claim a side they do not always mean. */
export function voteSummary(d: CouncilDecision): string {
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
export function SubvoteTimeline({ d, subVotes, coloured = false }: {
  d: CouncilDecision; subVotes: CouncilDecision[];
  /** The last node in the colour of the result. Without it, it is green
   *  whatever came out — also under "Abgelehnt". */
  coloured?: boolean;
}) {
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
            coloured && OUTCOME_DOT_CLS[d.outcome ?? "no_decision"],
            shown ? "scale-100" : "scale-0",
          )}
          aria-hidden
        />
        <p className={cn("text-[11px] font-semibold uppercase tracking-wider text-green-700 dark:text-green-400",
          coloured && "text-foreground dark:text-foreground")}>Endgültiger Beschluss</p>
        <p className="mt-1 text-sm leading-relaxed text-foreground">
          {(OUTCOME_META[d.outcome ?? "no_decision"]?.label ?? "Beschlossen")}
          {voteSummary(d) ? ` — ${voteSummary(d)}` : ""}
        </p>
        {d.summary && <p className="mt-1 text-sm leading-relaxed text-muted-foreground">{d.summary}</p>}
      </li>
    </ol>
  );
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

/** Sachverhalt/Begründung aus der eingelesenen Vorlage — eingeklappt auf wenige
 *  Zeilen, weil die Auszüge lang sein können. */
export function VorlageExcerpt({ text }: { text: string }) {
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

/** Field, keywords and topics of a decision; the topics lead to their page. */
export function TagChips({ detail }: { detail: DecisionDetail }) {
  const d = detail.decision;
  return (
    <>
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
    </>
  );
}

/** Die Einordnung ist auf kleinen Displays nachrangig zur Kurzfassung. */
export function DecisionTags({ detail }: { detail: DecisionDetail }) {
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
        <TagChips detail={detail} />
      </div>
    </div>
  );
}

/** Was den Beschluss mit anderen verbindet: dieselbe Idee in anderen Städten
 *  und die ähnlichen Oldenburger Beschlüsse. Steht unter der Erzählung oder,
 *  ab `weit`, als eigene Spalte daneben. */
export function Zusammenhang({ decisionId, similar }: { decisionId: number; similar: DecisionDetail["similar"] }) {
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
export function FragZumBeschluss({ d, hatVorlage, faltbar, className = "mt-6" }: {
  d: CouncilDecision; hatVorlage: boolean; faltbar?: boolean; className?: string;
}) {
  const rueckfall = [
    "Worum geht es dabei in einfachen Worten?",
    d.amount_eur != null ? "Was kostet das?" : null,
    d.vote || d.no_votes ? "Wer hat wie abgestimmt?" : null,
    hatVorlage ? "Wie hat die Verwaltung das begründet?" : null,
  ].filter((x): x is string => !!x);
  const vorschlaege = useVorschlagsfragen(`/council/page-questions?decision_id=${d.id}`, rueckfall, 3);
  return (
    <FragTafel id="frag-zum-beschluss" className={className} faltbar={faltbar} zu="zu diesem Beschluss"
      hinweis="Automatische Antwort aus dem Ratsarchiv. Kann unvollständig sein — Quellen prüfen."
      seite={{ route: "/council/decision", refs: { decision_id: d.id } }}
      vorschlaege={vorschlaege} platzhalter="Deine Frage zu diesem Beschluss …"
      fallbackHref={(q) => `${fragenHref({ q })}&chip=1`} zurueck={decisionHref(d.id)} />
  );
}
