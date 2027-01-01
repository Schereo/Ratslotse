"use client";

/* A decision with the compact head and tabs; its blocks are in
   `decision-parts.tsx`. */

import { useEffect, useRef, useState, type MouseEvent, type ReactNode } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { ArrowRight, ChevronDown, ExternalLink } from "lucide-react";
import { NotifyScope, MatterButton, topicTarget, type NotifyTargets } from "@/components/bescheid";
import { FollowButton } from "@/components/follow-button";
import { formatEuro, ImportanceDetails, isUnanimous, normalizeParty, OUTCOME_WORD, partyBrand, voteLabel, voteRecorded } from "@/components/decision-ui";
import { KiStern } from "@/components/ki-stern";
import { MeineNotiz } from "@/components/notiz/meine-notiz";
import { AusDerVorlage } from "@/components/session/aus-der-vorlage";
import { ErklaerBereich, Erklaert, SeitenBegriffe } from "@/components/session/begriffe";
import { BeteiligungsHinweis, WoDasIst } from "@/components/session/punkt-umfeld";
import { ThemenakteVerweis } from "@/components/themenakte";
import { apiUrl } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useErklaerAnker } from "@/lib/erklaer-anker";
import { useFeature } from "@/lib/features";
import { istRis } from "@/lib/ris";
import { decisionHref, sitzungHref } from "@/lib/routes";
import { kamDirektAusSuche, suchRueckweg } from "@/lib/suchkontext";
import type { CouncilDecision, DecisionDetail } from "@/lib/types";
import { reportUiEvent } from "@/lib/ui-events";
import { cn, formatDate } from "@/lib/utils";
import { useZurueck } from "@/lib/zurueck";
import {
  FragZumBeschluss, SubvoteTimeline, TagChips, ThemaFolgenGast, VorlageExcerpt, vorlageArt, Zusammenhang,
} from "./decision-parts";
import { DetailHead, ResultLine } from "./detail-head";
import { DetailLayout, useDetailTabs, type DetailTab } from "./detail-layout";
import { Fact, FactMore, FactsCard, SourceLink, Way, Wording, type Stop } from "./facts";
import { SessionNeighbours } from "./neighbours";

const CARD = "rounded-2xl border border-border bg-card p-4 shadow-sm sm:p-5";
const CARD_TITLE = "font-display text-base font-semibold text-foreground";

/** „Ö 6.1“, as the agenda item calls itself. The minutes know the number
 *  alone; what they record as a decision was public. */
const itemName = (nr: string | null | undefined) => (nr ? (/^\p{L}/u.test(nr) ? nr : `Ö ${nr}`) : null);

/** What the minutes counted, in their own word: on a rejected motion „18
 *  dagegen“ would claim a side the number does not always mean
 *  (`council/dissent.py`). „Mehrheitlich“ only without numbers — with them it
 *  says nothing more, and it stands in full under „Verlauf“. */
function voteParts(d: CouncilDecision): ReactNode[] {
  const counted = Boolean(d.no_votes || d.abstentions);
  return [
    isUnanimous(d) ? "einstimmig" : d.vote && !(counted && d.vote === "majority") ? voteLabel(d.vote) : null,
    d.no_votes ? (d.no_votes === 1 ? "1 Gegenstimme" : `${d.no_votes} Gegenstimmen`) : null,
    d.abstentions ? (
      <span key="abstentions">
        {d.abstentions} <span className="winzig:hidden">{d.abstentions === 1 ? "Enthaltung" : "Enthaltungen"}</span>
        <span className="hidden winzig:inline">Enth.</span>
      </span>
    ) : null,
  ];
}

/** A committee votes, the council decides on the same template afterwards. The
 *  way of the template says so too, but at the side, and on a phone far below.
 *  Where the council information system lists the committee itself with
 *  „Entscheidung“, nothing here says otherwise. */
function recommends({ decision: d, deliberation_path: path }: DecisionDetail): boolean {
  return d.kind !== "subvote" && (d.outcome === "accepted" || d.outcome === "rejected")
    && Boolean(path?.some((b) => b.ksinr === d.ksinr && b.result === "Vorberatung"))
    && Boolean(path?.some((b) => b.committee === "Rat" && b.result === "Entscheidung" && (b.date ?? "") >= (d.session_date ?? "")));
}

/** What was decided, on one card: in plain words, and below the hairline in the
 *  words of the minutes. */
function Decided({ detail }: { detail: DecisionDetail }) {
  const d = detail.decision;
  const summary = Boolean(d.simple_summary || d.summary || (d.kind !== "subvote" && detail.importance_breakdown));
  if (!summary && !d.official_text) return null;
  return (
    <div className="divide-y divide-border rounded-2xl border border-border bg-card shadow-sm [&>section]:p-4 sm:[&>section]:p-5">
      {summary && <Summary detail={detail} />}
      {d.official_text && <OfficialText text={d.official_text} exact={d.official_text_exact} />}
    </div>
  );
}

function OfficialText({ text, exact }: { text: string; exact: boolean | null | undefined }) {
  const title = exact ? "Amtlicher Wortlaut" : "Beschluss";
  const anchor = useErklaerAnker("wortlaut", title);
  const [open, setOpen] = useState(true);
  return (
    <section {...anchor} aria-labelledby="wortlaut-titel">
      <h2 id="wortlaut-titel" className={CARD_TITLE}>
        <button type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open} aria-controls="wortlaut-text"
          className="-my-2.5 flex min-h-11 w-full items-center justify-between gap-2 rounded-md text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
          <span>
            {title}{" "}
            <span className="whitespace-nowrap font-sans text-meta font-normal text-muted-foreground">{exact === false ? "zusammengefasst " : ""}aus dem Protokoll</span>
          </span>
          <ChevronDown className={cn("h-4 w-4 flex-none text-muted-foreground transition-transform print:hidden", open && "rotate-180")} aria-hidden />
        </button>
      </h2>
      <div id="wortlaut-text" hidden={!open} className="mt-2 print:block">
        <ErklaerBereich>
          <p className="whitespace-pre-line text-lese text-foreground"><Erklaert text={text} /></p>
        </ErklaerBereich>
      </div>
    </section>
  );
}

/** „Das Wichtigste in Kürze“ — the simple version, else the one sentence every
 *  decision has. Behind „Wichtig · 88/100“ stands how the number comes about;
 *  what is not important says so without a pill. */
function Summary({ detail }: { detail: DecisionDetail }) {
  const anchor = useErklaerAnker("kurzfassung", "Das Wichtigste in Kürze");
  const [open, setOpen] = useState(false);
  const d = detail.decision;
  const text = d.simple_summary || d.summary;
  const rating = d.kind !== "subvote" ? detail.importance_breakdown : null;
  if (!text && !rating) return null;
  const important = (rating?.score ?? 0) >= 55;
  const reason = rating?.impact_reason;
  return (
    <section {...anchor} aria-labelledby="kurz">
      <div className="flex flex-wrap items-center justify-between gap-x-2 gap-y-1">
        <h2 id="kurz" className={CARD_TITLE}>Das Wichtigste in Kürze</h2>
        {rating && (
          <button type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open} aria-controls="wichtigkeit"
            className={cn("relative inline-flex min-h-6 items-center gap-1 rounded-full text-xs tabular-nums after:absolute after:-inset-x-1 after:-inset-y-2.5 after:content-[''] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
              important ? "bg-amber-500/15 px-2 font-semibold text-amber-800 dark:text-amber-300" : "text-muted-foreground hover:text-foreground")}>
            {important ? "Wichtig ·" : "Wichtigkeit"} {rating.score}/100
            <ChevronDown className={cn("h-3.5 w-3.5 transition-transform print:hidden", open && "rotate-180")} aria-hidden />
          </button>
        )}
      </div>
      {text && (
        <ErklaerBereich className="mt-2">
          <p className="text-lese text-foreground">
            <Erklaert text={text} />
            <KiStern className="ml-1" text="Automatische Kurzfassung. Verbindlich sind Vorlage und Protokoll." />
          </p>
        </ErklaerBereich>
      )}
      {reason && (important || open) && (
        <p className="mt-3 text-hinweis text-muted-foreground">
          <strong className="font-semibold text-foreground">Warum wichtig:</strong> {reason}
        </p>
      )}
      {rating && (
        <div id="wichtigkeit" hidden={!open} className="mt-3 max-w-md border-t border-border">
          <ImportanceDetails score={rating.score} signals={rating.signals} contributions={rating.contributions}
            baseScore={rating.base_score} impact={rating.impact} />
        </div>
      )}
    </section>
  );
}

/** A party as the text it is: name with the 8-px dot of its colour, leading to
 *  its decisions. */
function Party({ name, count, linked = false }: { name: string; count?: number; linked?: boolean }) {
  const brand = partyBrand(normalizeParty(name));
  const inner = (
    <>
      <span aria-hidden className={cn("h-2 w-2 flex-none rounded-full", !brand && "bg-muted-foreground/40")} style={brand ? { backgroundColor: brand.bg } : undefined} />
      {name}{count != null && <span className="tabular-nums text-muted-foreground">{count}</span>}
    </>
  );
  const cls = "inline-flex min-h-6 items-center gap-1.5 text-sm text-foreground";
  return linked
    ? <Link href={`/council?tab=decisions&party=${encodeURIComponent(name)}`} prefetch={false} title={`Beschlüsse: ${name}`}
        className={cn(cls, "underline decoration-muted-foreground/40 underline-offset-2 hover:decoration-foreground")}>{inner}</Link>
    : <span className={cls}>{inner}</span>;
}

/** How it was decided: the motions put to the vote one after the other, the
 *  result, and the sentence of the minutes. In words, never as a bar. */
function Vote({ data }: { data: DecisionDetail }) {
  const d = data.decision;
  const hasVote = d.outcome === "accepted" || d.outcome === "rejected" || Boolean(d.vote);
  // Whoever abstained did not vote for it, and the record rarely says who.
  const unanimous = d.outcome === "accepted" && isUnanimous(d) && !d.abstentions;
  const raw = d.raw_result?.replace(/^[-\s]+|[-\s]+$/g, "");
  const words = [
    d.vote ? voteLabel(d.vote) : isUnanimous(d) ? "einstimmig" : null,
    d.no_votes ? (d.no_votes === 1 ? "1 Gegenstimme" : `${d.no_votes} Gegenstimmen`) : null,
    d.abstentions ? `${d.abstentions} ${d.abstentions === 1 ? "Enthaltung" : "Enthaltungen"}` : null,
  ].filter(Boolean).join(" · ");
  // Of a rejected motion the minutes count sometimes those who voted it down,
  // sometimes those who wanted it — said only where the record settles it.
  const side = d.outcome === "rejected" && d.no_votes
    ? data.dissent_side === "against" ? "Die Gegenstimmen kamen von der Mehrheit, die den Antrag ablehnte."
      : data.dissent_side === "for" ? "Die Gegenstimmen kamen von der Minderheit, die für den Antrag war." : null
    : null;
  return (
    <section aria-labelledby="abstimmung" className={CARD}>
      <h2 id="abstimmung" className={CARD_TITLE}>{data.sub_votes.length > 0 ? "Anträge und Abstimmung" : "Abstimmung"}</h2>
      {data.sub_votes.length > 0
        ? <div className="mt-4"><SubvoteTimeline d={d} subVotes={data.sub_votes} /></div>
        : hasVote && (
          <p className="mt-2 text-lese text-foreground">
            <span className="font-semibold">{OUTCOME_WORD[d.outcome ?? "no_decision"]}</span>{words && ` · ${words}`}
          </p>
        )}
      {side && <p className="mt-2 text-hinweis text-muted-foreground">{side}</p>}
      {hasVote && !voteRecorded(d) && <p className="mt-2 text-hinweis text-muted-foreground">Das Stimmenverhältnis ist nicht erfasst.</p>}
      {!hasVote && <p className="mt-2 text-hinweis text-muted-foreground">Zu diesem Vorgang ist im Protokoll keine Abstimmung erfasst.</p>}
      {hasVote && raw && <blockquote className="mt-3 border-l-2 border-border pl-3 text-hinweis text-foreground">„{raw}“</blockquote>}
      {unanimous && data.present_parties.length > 0 && (
        <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1">
          <span className="text-meta text-muted-foreground">Dafür stimmten</span>
          {data.present_parties.map((p) => <Party key={p} name={p} linked />)}
        </div>
      )}
    </section>
  );
}

function Attendance({ attendance }: { attendance: DecisionDetail["attendance"] }) {
  const byParty: Record<string, number> = {};
  for (const a of attendance) {
    if (a.role === "administration" || a.role === "minutes" || a.role === "guest") continue;
    const p = normalizeParty(a.party || "—");
    byParty[p] = (byParty[p] ?? 0) + 1;
  }
  const rows = Object.entries(byParty).sort((a, b) => b[1] - a[1]);
  if (!rows.length) return null;
  return (
    <section aria-labelledby="anwesenheit" className={CARD}>
      <h2 id="anwesenheit" className={CARD_TITLE}>
        Anwesenheit <span className="font-sans text-sm font-normal text-muted-foreground">{rows.reduce((sum, [, n]) => sum + n, 0)}</span>
      </h2>
      <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1">{rows.map(([p, n]) => <Party key={p} name={p} count={n} />)}</div>
    </section>
  );
}

type Doc = { key: string; name: string; kind: string; url: string; applicants?: string[] };

/** The files of the decision and of its template, one row each. */
function Documents({ groups }: { groups: { title: string | null; docs: Doc[] }[] }) {
  return (
    <section aria-labelledby="unterlagen" className={CARD}>
      <h2 id="unterlagen" className="sr-only">Unterlagen</h2>
      {groups.filter((g) => g.docs.length).map((g, i) => (
        <div key={g.title ?? i} className={i > 0 ? "mt-4" : undefined}>
          {g.title && <h3 className="mb-2 text-meta text-muted-foreground">{g.title}</h3>}
          <ul className="divide-y divide-dashed divide-border overflow-hidden rounded-xl border border-dashed border-border">
            {g.docs.map((doc) => (
              <li key={doc.key} className="relative flex min-h-11 items-start gap-3 px-3 py-2.5 hover:bg-accent">
                <span className="flex min-w-0 flex-1 flex-wrap items-baseline gap-x-2 gap-y-0.5">
                  <a href={doc.url} target="_blank" rel="noreferrer"
                    className="text-[15px] font-medium leading-snug text-foreground after:absolute after:inset-0 focus-visible:outline-none focus-visible:after:ring-2 focus-visible:after:ring-inset focus-visible:after:ring-ring">
                    {doc.name}
                  </a>
                  {doc.applicants?.map((p) => <Party key={p} name={p} />)}
                  <span className="text-meta text-muted-foreground">{doc.kind}</span>
                </span>
                <ExternalLink className="mt-1 h-4 w-4 flex-none text-muted-foreground" aria-hidden />
              </li>
            ))}
          </ul>
        </div>
      ))}
    </section>
  );
}

function documents(data: DecisionDetail): { own: Doc[]; attached: Doc[] } {
  const d = data.decision;
  const t = data.template;
  const template = `Vorlage ${d.template_number ?? ""}`.trim();
  const own: Doc[] = [];
  if (t?.document_url) own.push({ key: "template", name: template, kind: t.n_pages ? `PDF, ${t.n_pages} ${t.n_pages === 1 ? "Seite" : "Seiten"}` : "PDF", url: t.document_url });
  if (d.protocol_url) own.push({ key: "minutes", name: "Protokoll der Sitzung", kind: "PDF", url: d.protocol_url });
  if (data.template_url) own.push({ key: "vorlage-ris", name: template, kind: "Seite im Ratsinfo", url: data.template_url });
  if (data.ratsinfo_url) own.push({ key: "sitzung-ris", name: "Sitzung", kind: "Seite im Ratsinfo", url: data.ratsinfo_url });
  const attached = (data.attachments ?? []).filter((a) => a.url).map((a) => ({
    key: String(a.document_id), name: a.label || "Dokument", kind: "PDF", url: a.url as string,
    applicants: a.is_motion === 1 ? a.applicants : undefined,
  }));
  return { own, attached };
}

/** „zu Ö 6.1 und seinen Unterlagen“. Without a number: the answer reads the
 *  papers of the agenda item (`council/item_documents.py`), and this page does
 *  not list all of them. */
const askedAbout = (item: string | null, papers: boolean) =>
  `zu ${item ?? "diesem Beschluss"}${papers ? " und seinen Unterlagen" : ""}`;

/** The way through the committees: from the council information system where
 *  it was read, else from the sessions Ratslotse knows. */
function stopsOf(data: DecisionDetail): Stop[] {
  const here = data.decision.ksinr;
  const href = (decision: number | null | undefined, ksinr: number | null | undefined) =>
    (decision ? decisionHref(decision) : ksinr ? sitzungHref(ksinr) : null);
  // One station alone is this session, and that stands in the head.
  if (data.deliberation_path?.length === 1) return [];
  if (data.deliberation_path?.length) {
    return data.deliberation_path.map((b, i) => {
      const current = b.ksinr != null && b.ksinr === here;
      return {
        key: `${b.ksinr ?? "x"}-${b.date ?? i}-${b.committee}`, committee: b.committee, date: b.date, here: current, ahead: b.future,
        href: current ? null : href(b.decision_id, b.future ? null : b.ksinr),
        notes: [b.is_public === 0 && "nichtöffentlich", b.future ? "geplant" : b.result, current && "diese Sitzung"],
      };
    });
  }
  if (data.template_journey.length < 2) return [];
  return data.template_journey.map((s) => ({
    key: `${s.ksinr}-${s.item_number}`, committee: s.committee, date: s.session_date, here: s.ksinr === here,
    href: s.ksinr === here ? null : href(s.decision_id, s.ksinr),
    notes: [s.result, s.ksinr === here && "diese Sitzung"],
  }));
}

function Glance({ data }: { data: DecisionDetail }) {
  const withNotify = useFeature("bescheid");
  const d = data.decision;
  const t = data.template;
  const stops = stopsOf(data);
  const named = d.kind === "subvote" || d.applicants_named;
  const budget = data.budget_link;
  // „Bescheid“ in the head has the switch for the matter; here it stood twice.
  const follow = withNotify && d.kvonr ? null : data.follow;
  // A row that only says that no amount is named says nothing.
  const cost = d.amount_eur != null || Boolean(t?.financial_impact) || Boolean(budget);
  if (!cost && !d.template_number && (named || !d.parties.length) && !t?.climate_impact && !stops.length && !follow) return null;
  return (
    <FactsCard>
      {cost && <Fact label="Kosten">
        {d.amount_eur != null ? (
          <p>
            <span className="font-semibold tabular-nums">{formatEuro(d.amount_eur)}</span>{" "}
            <span className="text-muted-foreground">im Beschlusstext genannt</span>
            <KiStern className="ml-0.5" text="Automatisch im Beschlusstext erkannt." />
          </p>
        ) : <p className="text-muted-foreground">Im Beschlusstext wird kein Betrag genannt.</p>}
        {t?.financial_impact && (
          <div className="mt-1.5">
            <FactMore summary="Angabe der Verwaltung">
              <Wording>{t.financial_impact}</Wording>
              <p className="mt-1.5 text-meta text-muted-foreground">
                Aus der Vorlage, „Finanzielle Auswirkungen“. Zum <Link href="/haushalt" className="textlink">Haushalt der Stadt</Link>
              </p>
            </FactMore>
          </div>
        )}
        {budget && (
          <Link href={budget.href} className="group mt-2 flex items-start gap-2 rounded-lg bg-primary/[0.07] px-2.5 py-2 text-hinweis text-foreground transition-colors hover:bg-primary/[0.12]">
            <span className="min-w-0 flex-1">
              {budget.art === "nachbewilligung"
                ? <>Zählt zu den Nachbewilligungen{budget.year ? ` ${budget.year}` : ""}: Geld, das außerhalb des beschlossenen Haushalts bewilligt wurde.</>
                : <>Steht im Zeitstrahl der Ratsbeschlüsse zu den Bürgschaften der Stadt.</>}
            </span>
            <ArrowRight className="mt-0.5 h-4 w-4 flex-none text-primary transition-transform group-hover:translate-x-0.5" aria-hidden />
          </Link>
        )}
      </Fact>}
      {d.template_number && (
        <Fact label="Vorlage">
          {data.template_url ? <SourceLink href={data.template_url}>{d.template_number}</SourceLink> : d.template_number}
          {t?.kind && <p className="text-meta text-muted-foreground">{vorlageArt(t.kind)}</p>}
        </Fact>
      )}
      {!named && d.parties.length > 0 && (
        <Fact label="Anträge">
          <span className="flex flex-wrap gap-x-3">{d.parties.map((p) => <Party key={p} name={p} linked />)}</span>
          <p className="text-meta text-muted-foreground">zu diesem Tagesordnungspunkt</p>
        </Fact>
      )}
      {t?.climate_impact && (
        <Fact label="Klima">
          <FactMore summary={t.klima_relevant == null ? "Klima-Check" : t.klima_relevant ? "relevant" : "nicht relevant"}>
            <Wording>{t.climate_impact}</Wording>
          </FactMore>
        </Fact>
      )}
      {stops.length > 0 && (
        <Fact stacked label={d.template_number ? "Weg der Vorlage" : "Weg des Antrags"}>
          <Way stops={stops} />
        </Fact>
      )}
      {follow && (
        <div className="py-1">
          {withNotify
            ? <MatterButton kvonr={follow.kvonr} initial={follow.following} className="mt-0 border-t-0 pt-0" />
            : <FollowButton kvonr={follow.kvonr} initial={follow.following} className="mt-1" />}
        </div>
      )}
    </FactsCard>
  );
}

/** Counted for the measurement `beschluss-kopf`, once per page view each: the
 *  page, going further than the overview, opening a source. */
function useCounted(id: number) {
  const { user } = useAuth();
  const account = Boolean(user);
  const seen = useRef(new Set<string>());
  const report = (kind: "decision_page_shown" | "decision_page_more" | "decision_page_source") => {
    if (!account || seen.current.has(kind)) return;
    seen.current.add(kind);
    reportUiEvent(kind);
  };
  const latest = useRef(report);
  useEffect(() => { latest.current = report; });
  useEffect(() => { if (account) latest.current("decision_page_shown"); }, [account, id]);
  return {
    tab: () => report("decision_page_more"),
    click: (e: MouseEvent) => {
      const href = (e.target as HTMLElement).closest<HTMLAnchorElement>("a[target=_blank]")?.href;
      if (!href || !istRis(href)) return;
      report("decision_page_more");
      report("decision_page_source");
    },
  };
}

/** Where the arrow leads: to the search one came from, else back to where one
 *  was. Guests have no „back“ of ours (lib/zurueck.ts) — for them arrow and
 *  committee are one link to the session. */
function useWayBack(d: CouncilDecision, search: string | null) {
  const router = useRouter();
  const { zeigen, zurueck } = useZurueck();
  if (search && zeigen) {
    return {
      label: "Zurück zur Suche",
      // Only the hit opened from this very list uses the history; after
      // stepping on, or in a new tab, the checked address is the way back.
      onClick: () => (kamDirektAusSuche(window.location.pathname + window.location.search)
        ? router.back() : router.push(search, { scroll: false })),
    };
  }
  if (!zeigen) return null;
  return { label: "Zurück", onClick: () => zurueck(d.ksinr ? sitzungHref(d.ksinr) : "/council") };
}

export function DecisionPage({ data }: { data: DecisionDetail }) {
  const d = data.decision;
  const search = suchRueckweg(useSearchParams().get("suche"));
  const back = useWayBack(d, search);
  const withNotes = useFeature("notizen");
  const withChat = useFeature("beschluss-chat");
  const counted = useCounted(d.id);
  const { own, attached } = documents(data);
  const t = data.template;
  const hasProposal = Boolean(data.proposal_diff?.some(([op]) => op !== "=")) || Boolean(data.template_dossier);

  const tabs = ([
    {
      id: "ueberblick", label: "Überblick",
      content: (
        <div className="space-y-4">
          {data.participation && (
            <div className="[&>a]:mb-0">
              <BeteiligungsHinweis b={{
                ...data.participation, step: data.participation.schritt, ended_at: data.participation.beendet_am ?? null,
                status: data.participation.status ?? "laufend",
              }} />
            </div>
          )}
          <Decided detail={data} />
          {d.kind !== "subvote" && <ThemaFolgenGast detail={data} />}
          {data.plan_image && (
            <a href={apiUrl(`/council/plan-bild/${data.plan_image}`)} target="_blank" rel="noreferrer"
              className="block overflow-hidden rounded-2xl border border-border bg-card transition-shadow hover:shadow-md">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={apiUrl(`/council/plan-bild/${data.plan_image}`)} alt="Planzeichnung aus der Vorlage" loading="lazy" className="w-full object-cover" />
              <p className="px-4 py-2.5 text-meta text-muted-foreground">
                Planzeichnung aus der Vorlage. Antippen zeigt das ganze Blatt. Kartengrundlage: LGLN (Vermerk auf dem Plan).
              </p>
            </a>
          )}
          {(d.policy_field || d.policy_tags.length > 0 || data.entities.length > 0) && (
            <section aria-labelledby="stichwoerter" className="px-1">
              <h2 id="stichwoerter" className="text-meta font-medium text-muted-foreground">Themen und Stichwörter</h2>
              <TagChips detail={data} />
            </section>
          )}
        </div>
      ),
    },
    hasProposal || t?.excerpt ? {
      id: "vorlage", label: "Vorlage",
      content: (
        <div className="space-y-4">
          {hasProposal && (
            <AusDerVorlage diff={data.proposal_diff} vorschlag={t?.proposed_decision} beschluss={d.official_text}
              vorlageArt={vorlageArt(t?.kind)} dossier={data.template_dossier} />
          )}
          {t?.excerpt && (
            <section aria-labelledby="warum">
              <h2 id="warum" className={cn(CARD_TITLE, "px-1")}>Warum es dazu kam</h2>
              <p className="mb-2 mt-0.5 px-1 text-meta text-muted-foreground">
                Sachverhalt und Begründung aus der {vorlageArt(t.kind)} der Verwaltung{t.office ? `, federführend: ${t.office}` : ""}
              </p>
              <VorlageExcerpt text={t.excerpt} />
            </section>
          )}
        </div>
      ),
    } : null,
    {
      id: "verlauf", label: "Verlauf",
      content: (
        <div className="space-y-4">
          <Vote data={data} />
          <Attendance attendance={data.attendance} />
          <Zusammenhang decisionId={d.id} similar={data.similar} />
        </div>
      ),
    },
    own.length + attached.length ? {
      id: "unterlagen", label: "Unterlagen", count: own.length + attached.length,
      content: <Documents groups={[{ title: null, docs: own }, { title: "Anlagen zur Vorlage", docs: attached }]} />,
    } : null,
    withNotes ? {
      id: "notiz", label: "Meine Notiz", late: true,
      content: <MeineNotiz targetKind="decision" targetKey={String(d.id)} wofuer="Beschluss" rows={14} />,
    } : null,
  ] satisfies (DetailTab | null)[]).filter((tab) => tab !== null) as DetailTab[];
  const state = useDetailTabs(tabs.map((tab) => tab.id));

  const notify: NotifyTargets = {
    matter: d.kvonr ? { kvonr: d.kvonr, title: "Dieser Vorgang", note: "jede weitere Beratung der Vorlage" } : null,
    topic: topicTarget({ dossier: data.themenakte, name: data.title_topic, decisionId: d.id }),
    committee: d.committee,
  };
  const n = data.neighbors;
  // Stepping through a session while taking notes stays on the note.
  const neighbour = (x: NonNullable<typeof n>["prev"] | undefined) => (x ? {
    href: `${decisionHref(x.id)}${search ? `&suche=${encodeURIComponent(search)}` : ""}${state.current === "notiz" ? "#notiz" : ""}`,
    itemNumber: itemName(x.item_number), title: x.title,
  } : null);

  return (
    <SeitenBegriffe begriffe={data.terms}>
      <NotifyScope targets={notify}>
        <div onClickCapture={counted.click}>
          <DetailLayout label="Zu diesem Beschluss" tabs={tabs}
            state={{ ...state, choose: (id) => { if (id !== tabs[0].id) counted.tab(); state.choose(id); } }}
            head={(
              <DetailHead committee={d.committee} day={formatDate(d.session_date)} itemNumber={itemName(d.item_number)}
                sessionHref={d.ksinr ? sitzungHref(d.ksinr) : null} back={back} group="Aktionen zum Beschluss"
                bookmark={{ kind: "decision", decision_id: d.id }}
                share={{ path: decisionHref(d.id), title: d.title ?? "Beschluss des Oldenburger Stadtrats" }}
                title={d.title ?? "Beschluss"} applicants={d.kind === "subvote" || d.applicants_named ? d.parties : []}>
                <ResultLine outcome={d.outcome} parts={[...voteParts(d), recommends(data) && "Empfehlung an den Rat"]} />
              </DetailHead>
            )}
            ask={withChat ? <FragZumBeschluss d={d} hatVorlage={Boolean(t?.excerpt)} faltbar className=""
              zu={askedAbout(itemName(d.item_number), Boolean(t?.document_url) || attached.length > 0)} /> : null}
            facts={(
              <>
                {data.themenakte && <ThemenakteVerweis akte={data.themenakte} />}
                <Glance data={data} />
                <WoDasIst orte={data.places ?? []} />
              </>
            )}
            end={n && n.total > 1 ? (
              <SessionNeighbours previous={neighbour(n.prev)} next={neighbour(n.next)}
                position={`Beschluss ${n.position} von ${n.total} dieser Sitzung`} />
            ) : null} />
        </div>
      </NotifyScope>
    </SeitenBegriffe>
  );
}
