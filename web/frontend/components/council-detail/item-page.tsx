"use client";

/* An agenda item with the compact head and tabs; its blocks are in
   `components/session/`. */

import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { NotifyScope, topicTarget, type NotifyTargets } from "@/components/bescheid";
import { voteLabel } from "@/components/decision-ui";
import { KiStern } from "@/components/ki-stern";
import { ChatBridgeProvider } from "@/components/notiz/chat-bridge";
import { MeineNotiz } from "@/components/notiz/meine-notiz";
import { ParteiText } from "@/components/partei-text";
import { AusDenUnterlagen } from "@/components/session/aus-den-unterlagen";
import { ErklaerBereich, Erklaert, SeitenBegriffe } from "@/components/session/begriffe";
import { HaushaltsentwurfBefunde } from "@/components/session/haushaltsentwurf-befunde";
import { ImHaushalt } from "@/components/session/im-haushalt";
import { Argumente, Fraktionen } from "@/components/session/item-arguments";
import {
  bisherigeStationen, FragDenRat, GenannteVorlagen, kommendeStationen, Unterlagen, Vorgeschichte, type Punkt,
} from "@/components/session/item-sections";
import { AehnlicheBeschluesse, BeteiligungsHinweis, VideoSprung, WoDasIst } from "@/components/session/punkt-umfeld";
import { useWegGezaehlt } from "@/components/session/use-path-counted";
import { Wahlprogramme } from "@/components/session/wahlprogramme";
import { kurzfassung } from "@/components/tagesordnung";
import { ThemenakteVerweis } from "@/components/themenakte";
import { VideoResultChip } from "@/components/video-result";
import { noteDocuments } from "@/lib/doc-ref";
import { useFeature } from "@/lib/features";
import { istRis } from "@/lib/ris";
import { decisionHref, punktHref, sitzungHref } from "@/lib/routes";
import { againOnAgenda, dayWord, sessionPhase } from "@/lib/session-page";
import type { DecisionOutcome } from "@/lib/types";
import { useNow } from "@/lib/use-now";
import { formatDate } from "@/lib/utils";
import { DetailHead, ResultLine } from "./detail-head";
import { DetailLayout, useDetailTabs, type DetailTab } from "./detail-layout";
import { Fact, FactsCard, SourceLink, Way, type Stop } from "./facts";
import { SessionNeighbours } from "./neighbours";

const CARD = "rounded-2xl border border-border bg-card p-4 shadow-sm sm:p-5";
const CARD_TITLE = "font-display text-base font-semibold text-foreground";

/** What is known about the result: the decision, the provisional result from
 *  the recording, or what one is waiting for. */
function Result({ p, now }: { p: Punkt; now: Date }) {
  const ci = p.course_item;
  const video = p.surroundings?.video;
  const postponed = ci.postponed > 0 ? (ci.postponed === 1 ? "hier schon einmal vertagt" : `hier ${ci.postponed}-mal vertagt`) : null;
  if (p.decision_id != null) {
    return (
      <ResultLine outcome={p.decision_outcome as DecisionOutcome | null | undefined} parts={[p.decision_vote ? voteLabel(p.decision_vote) : null, postponed]}>
        <Link href={decisionHref(p.decision_id)}
          className="relative order-last inline-flex items-center gap-1 whitespace-nowrap font-medium text-primary after:absolute after:-inset-x-1 after:-inset-y-3 after:content-[''] hover:underline">
          Zum Beschluss <ArrowRight className="h-4 w-4" aria-hidden />
        </Link>
      </ResultLine>
    );
  }
  if (p.video_result || (video && !p.has_protocol)) {
    return (
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 @4xl/detail:mt-1">
        <ResultLine parts={[p.video_result ? "vorläufig, bis das Protokoll vorliegt" : "Ergebnis folgt mit dem Protokoll", postponed]}>
          {/* Beside the link into the recording the chip names the result only. */}
          {p.video_result && <VideoResultChip layout="inline" r={video ? { ...p.video_result, video_id: "", video_seconds: null } : p.video_result} />}
        </ResultLine>
        {video && <VideoSprung video={video} />}
      </div>
    );
  }
  // No decision row and no recording, but the council info system names the
  // outcome behind the title (budget, "Beschluss: angenommen") — the tab
  // „Verlauf“ shows it, so the head does too.
  const own = p.history.find((s) => s.current)?.outcome;
  if (own) return <ResultLine outcome={own as DecisionOutcome} parts={[postponed]} />;
  const at = p.session_time ? `${p.session_time.slice(0, 5)} Uhr` : null;
  const phase = sessionPhase(p, now);
  const parts = phase === "protocol" ? []
    : phase === "live" ? [`Sitzung läuft${at ? ` seit ${at}` : ""}`, "Ergebnis folgt"]
    : phase === "past" ? ["Ergebnis folgt mit dem Protokoll"]
    : [`Steht an${at ? ` ab ${at}` : ""}`];
  return (
    <>
      <ResultLine parts={[...parts, postponed]} />
      {video && <VideoSprung video={video} />}
    </>
  );
}

/** Every session the matter was or will be in, oldest first. */
function stopsOf(p: Punkt, now: Date): Stop[] {
  const ahead = kommendeStationen(p, now);
  const known = new Set(ahead.map((s) => s.ksinr));
  const past = p.history.filter((s) => s.current || !known.has(s.ksinr)).map((s, i): Stop => ({
    key: `${s.ksinr}-${i}`, committee: s.committee, date: s.session_date, here: s.current,
    href: s.current ? null : s.decision_id != null ? decisionHref(s.decision_id) : sitzungHref(s.ksinr, [s.item_number]),
    notes: [s.current && "diese Sitzung", !s.current && s.outcome && OUTCOME_NOTE[s.outcome as DecisionOutcome]],
  }));
  if (!past.some((s) => s.here)) past.push({ key: "here", committee: p.committee, date: p.session_date, here: true, notes: ["diese Sitzung"] });
  const next = ahead.map((s): Stop => ({
    key: `${s.committee}|${s.session_date}`, committee: s.committee, date: s.session_date, ahead: true,
    href: s.ksinr != null && s.item_number ? punktHref(s.ksinr, s.item_number) : null,
    notes: [s.ksinr == null ? "geplant" : null, !s.public && "nichtöffentlich"],
  }));
  const stops = [...past, ...next];
  return stops.length > 1 ? stops : [];
}
const OUTCOME_NOTE: Record<DecisionOutcome, string | null> = {
  accepted: "angenommen", rejected: "abgelehnt", postponed: "vertagt", noted: "zur Kenntnis genommen", settled: "erledigt", no_decision: null,
};

function Glance({ p, now, counted }: { p: Punkt; now: Date; counted: ReturnType<typeof useWegGezaehlt> }) {
  const ci = p.course_item;
  const f = p.template_fields;
  const withDossier = useFeature("aus-den-unterlagen");
  const template = p.item.template_number;
  const file = f?.document_url ?? p.documents.find((d) => d.kind === "template")?.url;
  const cost = withDossier ? ci.cost_label ?? (f?.cost?.status === "none" ? "laut Vorlage keine" : null) : null;
  const stops = stopsOf(p, now);
  const first = p.history[0]?.session_date.slice(0, 4);
  const since = first && first < p.session_date.slice(0, 4) ? first : null;
  const again = ci.next_on_agenda;
  if (!ci.type_label && !template && !cost && !stops.length && !again) return null;
  return (
    <div onClickCapture={counted}>
      <FactsCard>
        {ci.type_label && <Fact label="Art">{ci.type_label}</Fact>}
        {template && (
          <Fact label="Vorlage">
            {file ? <SourceLink href={file}>{template}</SourceLink> : template}
            {f?.office && <p className="text-meta text-muted-foreground">{f.office}</p>}
          </Fact>
        )}
        {cost && <Fact label="Kosten"><span className="tabular-nums">{cost}</span></Fact>}
        {(stops.length > 0 || again) && (
          <Fact stacked label={since ? `In der Beratung seit ${since}` : "Weg durch die Gremien"}>
            {stops.length > 0 && <Way stops={stops} />}
            {stops.some((s) => s.ahead) && template && (p.course_item.next_stops ?? []).some((s) => s.ksinr == null) && (
              <p className="mt-2 text-meta text-muted-foreground">Geplant laut Vorlage {template}</p>
            )}
            {again && (
              <p className={stops.length > 0 ? "mt-2" : undefined}>
                <Link href={sitzungHref(again.ksinr, [again.item_number])} className="textlink">
                  Der Punkt {againOnAgenda(again, formatDate(again.session_date), now)}
                </Link>.
              </p>
            )}
          </Fact>
        )}
      </FactsCard>
    </div>
  );
}

/** What the evening report says about the item. The summary below knows the
 *  template only; the council may have decided something else. */
function Report({ p }: { p: Punkt }) {
  if (!p.report) return null;
  return (
    <section aria-labelledby="bericht" className={CARD}>
      <h2 id="bericht" className={CARD_TITLE}>{p.video_result ? "So ist es ausgegangen" : "Aus der Sitzung"}</h2>
      <p className="mt-2 text-lese text-foreground">
        <ParteiText parts={p.report} />
        <KiStern className="ml-1" text="Automatisch aus der Live-Übertragung der Sitzung geschrieben. Verbindlich ist das Protokoll." />
      </p>
    </section>
  );
}

function Summary({ p }: { p: Punkt }) {
  const ci = p.course_item;
  const text = kurzfassung(p.item);
  if (!text) return null;
  return (
    <section aria-labelledby="kurz" className={CARD}>
      <h2 id="kurz" className={CARD_TITLE}>
        {p.report && ci.type !== "report" ? "Der Vorschlag in Kürze" : "Das Wichtigste in Kürze"}
      </h2>
      <ErklaerBereich className="mt-2">
        <p className="text-lese text-foreground">
          <Erklaert text={text} />
          <KiStern className="ml-1" text="Automatische Kurzfassung. Verbindlich ist die Vorlage." />
        </p>
      </ErklaerBereich>
      {ci.important && ci.important_reason && (
        <ErklaerBereich className="mt-3">
          <p className="text-hinweis text-muted-foreground">
            <strong className="font-semibold text-foreground">Warum wichtig:</strong> <Erklaert text={ci.important_reason} />
          </p>
        </ErklaerBereich>
      )}
    </section>
  );
}

export function ItemPage({ p }: { p: Punkt }) {
  const it = p.item;
  const ci = p.course_item;
  const now = useNow();
  const withNotes = useFeature("notizen");
  const withArguments = useFeature("punkt-argumente");
  const fromDocuments = useFeature("aus-den-unterlagen");
  const withAmendments = useFeature("aenderungsantraege");
  const args = withArguments ? p.arguments ?? null : null;
  const similar = p.surroundings?.similar ?? [];
  const stations = bisherigeStationen(p, now);
  const cited = p.cited_templates?.length ?? 0;
  const f = fromDocuments ? p.template_fields : null;
  const dossier = fromDocuments ? p.dossier : null;
  const amendments = withAmendments ? p.amendments : undefined;
  const hasTemplate = Boolean(dossier?.sections.length || amendments?.length || p.budget_context?.blocks.length || p.budget_findings
    || (f && (f.proposed_decision || f.motions.length || f.cost || f.climate)));
  const participation = p.surroundings?.participation ?? null;
  const hasOverview = Boolean(participation || p.report || kurzfassung(it) || p.program_stances?.parties.length);

  // The template needs a way to the documents, their tab comes after it.
  const state = useDetailTabs([
    hasOverview && "ueberblick", hasTemplate && "vorlage", args?.show_arguments && "argumente",
    args?.show_factions && args.factions.length > 0 && "fraktionen", stations.length + cited + similar.length > 0 && "verlauf",
    p.documents.length > 0 && "unterlagen", withNotes && "notiz",
  ].filter((id): id is DetailTab["id"] => Boolean(id)));
  const way = stopsOf(p, now);
  const counted = useWegGezaehlt(p, Boolean(p.themenakte) || way.length > 1 || (state.current === "verlauf" && cited > 0));

  const all: Record<DetailTab["id"], Omit<DetailTab, "id">> = {
    ueberblick: {
      label: "Überblick",
      content: (
        <div className="space-y-4">
          {participation && <div className="[&>a]:mb-0"><BeteiligungsHinweis b={participation} /></div>}
          <Report p={p} />
          <Summary p={p} />
          <Wahlprogramme bezug={p.program_stances} />
        </div>
      ),
    },
    vorlage: {
      label: "Vorlage",
      content: (
        <div className="space-y-4 [&>*]:mt-0">
          <AusDenUnterlagen f={f} antraege={amendments} dossier={dossier}
            onUnterlagen={p.documents.length ? () => state.choose("unterlagen") : undefined} />
          <HaushaltsentwurfBefunde befunde={p.budget_findings} />
          <ImHaushalt kontext={p.budget_context} />
        </div>
      ),
    },
    argumente: {
      label: "Argumente", count: args ? args.pro_count + args.contra_count : undefined,
      content: args && <Argumente args={args} ksinr={p.ksinr} itemNumber={it.item_number} />,
    },
    fraktionen: { label: "Fraktionen", count: args?.factions.length, content: args && <Fraktionen args={args} /> },
    verlauf: {
      label: "Verlauf",
      content: (
        <div className="space-y-4 [&>*]:mt-0" onClickCapture={counted}>
          {stations.length > 0 && <Vorgeschichte p={p} stationen={stations} titel="Vorgeschichte" />}
          <GenannteVorlagen p={p} />
          <AehnlicheBeschluesse liste={similar} />
        </div>
      ),
    },
    unterlagen: {
      label: "Unterlagen", count: p.documents.length,
      content: <Unterlagen p={p} titel="Unterlagen" />,
    },
    notiz: {
      label: "Meine Notiz", late: true,
      content: (
        <MeineNotiz targetKind="agenda_item" targetKey={`${p.ksinr}|${it.item_number}`} title={it.title} rows={14}
          documents={noteDocuments(p.documents, istRis)} />
      ),
    },
  };
  const tabs: DetailTab[] = state.ids.map((id) => ({ id, ...all[id] }));

  // A result still to come: no decision, no minutes without one, and an item
  // that is voted on itself (not the heading above "Ö 6.1", "Ö 6.2" …).
  const open = p.decision_id == null && !p.has_protocol && ci.own_page && !p.next?.item_number.startsWith(`${it.item_number}.`);
  const notify: NotifyTargets = {
    item: open ? { ksinr: p.ksinr, item_number: it.item_number } : null,
    matter: it.kvonr ? { kvonr: it.kvonr, title: "Dieser Vorgang", note: `jede weitere Beratung der Vorlage ${it.template_number ?? ""}`.trim() } : null,
    topic: topicTarget({ dossier: p.themenakte }),
    committee: p.committee,
  };
  const day = dayWord(p.session_date, now);
  // Stepping through a session while taking notes stays on the note.
  const neighbour = (n: Punkt["previous"]) => (n ? {
    href: `${punktHref(p.ksinr, n.item_number)}${state.current === "notiz" ? "#notiz" : ""}`, itemNumber: n.item_number, title: n.short_title,
  } : null);

  return (
    <SeitenBegriffe begriffe={p.terms}>
      <NotifyScope targets={notify}>
        {/* The note on the left and „Frag den Rat“ on the right talk over this
            bridge: „Im Chat fragen“ at a reference in the note. */}
        <ChatBridgeProvider>
          <DetailLayout label="Zu diesem Punkt" tabs={tabs} state={state}
            head={(
              <DetailHead committee={p.committee} day={day === "Heute" || day === "Morgen" ? day : formatDate(p.session_date)}
                itemNumber={it.item_number} sessionHref={sitzungHref(p.ksinr, [it.item_number])} group="Aktionen zum Punkt"
                bookmark={{ kind: "agenda_item", ksinr: p.ksinr, item_number: it.item_number }}
                share={{ path: punktHref(p.ksinr, it.item_number), title: `${it.item_number} · ${ci.short_title}` }}
                title={ci.short_title} applicants={ci.applicant ? [ci.applicant] : []}>
                <Result p={p} now={now} />
              </DetailHead>
            )}
            ask={<FragDenRat p={p} faltbar />}
            facts={(
              <>
                {p.themenakte && <div onClickCapture={counted}><ThemenakteVerweis akte={p.themenakte} /></div>}
                <Glance p={p} now={now} counted={counted} />
                <WoDasIst orte={p.surroundings?.places ?? []} />
              </>
            )}
            empty={(
              <p className="rounded-xl border border-dashed border-border p-4 text-hinweis text-muted-foreground">
                Zu diesem Punkt liegen noch keine früheren Stationen und keine Unterlagen vor.
              </p>
            )}
            end={p.previous || p.next ? (
              <SessionNeighbours previous={neighbour(p.previous)} next={neighbour(p.next)} position={`Punkt ${p.position} von ${p.count} dieser Sitzung`} />
            ) : null} />
        </ChatBridgeProvider>
      </NotifyScope>
    </SeitenBegriffe>
  );
}
