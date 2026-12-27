"use client";

/* Ein Tagesordnungspunkt auf seiner eigenen Seite (Schalter `punkt-seite`,
   Plan `docs/plan-sitzungsseite-kurs.md`, Schritt 4).

   Für Punkte ohne Protokoll-Beschluss. Hat der Punkt einen, steht oben ein
   Hinweis mit Link zur Beschluss-Seite — der Inhalt bleibt lesbar, niemand
   landet woanders als erwartet (Plan 3.9). */

import { useEffect, useLayoutEffect, useState, type MouseEvent } from "react";
import { notFound, useSearchParams } from "next/navigation";
import Link from "next/link";
import { ArrowLeft, ArrowRight, Printer } from "lucide-react";
import { DetailSkeleton, formatDate } from "@/components/ui";
import { ReiterLeiste, ReiterTafel, type Reiter } from "@/components/ui/reiter";
import { AbrufFehler } from "@/components/abruf-fehler";
import { BookmarkButton } from "@/components/bookmark-button";
import { NotifyButton, NotifyPanel, NotifyScope, topicTarget, type NotifyTargets } from "@/components/bescheid";
import { ShareButton } from "@/components/share-button";
import { normalizeParty, partyBrand } from "@/components/decision-ui";
import {
  bisherigeStationen, FragDenRat, GenannteVorlagen, kommendeStationen, Unterlagen, Vorgeschichte, WieEsWeitergeht, type Punkt,
} from "@/components/session/item-sections";
import { ThemenakteVerweis } from "@/components/themenakte";
import { MeineNotiz } from "@/components/notiz/meine-notiz";
import { ChatBridgeProvider } from "@/components/notiz/chat-bridge";
import { noteDocuments } from "@/lib/doc-ref";
import { istRis } from "@/lib/ris";
import { Argumente, Fraktionen } from "@/components/session/item-arguments";
import { kurzfassung } from "@/components/tagesordnung";
import { KiStern } from "@/components/ki-stern";
import { AusDenUnterlagen } from "@/components/session/aus-den-unterlagen";
import { ImHaushalt } from "@/components/session/im-haushalt";
import { Wahlprogramme } from "@/components/session/wahlprogramme";
import { HaushaltsentwurfBefunde } from "@/components/session/haushaltsentwurf-befunde";
import { AehnlicheBeschluesse, BeteiligungsHinweis, VideoSprung, WoDasIst } from "@/components/session/punkt-umfeld";
import { ErklaerBereich, Erklaert, SeitenBegriffe } from "@/components/session/begriffe";
import { useFetch, type Initial } from "@/lib/use-fetch";
import { istNichtGefunden } from "@/lib/api";
import { useFeature } from "@/lib/features";
import { useNow } from "@/lib/use-now";
import { useAuth } from "@/lib/auth";
import { reportUiEvent } from "@/lib/ui-events";
import { VideoResultChip } from "@/components/video-result";
import { ParteiText } from "@/components/partei-text";
import { dayWord } from "@/lib/session-page";
import { decisionHref, punktHref, sitzungHref } from "@/lib/routes";
import { cn } from "@/lib/utils";

const KICKER = "font-mono text-meta uppercase tracking-[0.06em] text-muted-foreground";

// Keine Suspense-Grenze um den Inhalt — Begründung an DecisionDetailPage
// (council/decision/view.tsx).
export default function PunktPage({ initial }: { initial?: Initial<Punkt> }) {
  return <PunktInner initial={initial} />;
}

function PunktInner({ initial }: { initial?: Initial<Punkt> }) {
  const sp = useSearchParams();
  const ksinr = Number(sp.get("ksinr") || 0);
  const nr = (sp.get("top") || "").trim();
  const an = useFeature("punkt-seite");
  const { data, loading, error, refetch } = useFetch<Punkt>(
    ksinr > 0 && nr ? `/council/session/${ksinr}/item?nr=${encodeURIComponent(nr)}` : null, { quiet: true, initial });

  if (ksinr <= 0 || !nr) notFound();
  if (loading && !data) return <DetailSkeleton />;
  if (!data) {
    if (error && !istNichtGefunden(error)) return <AbrufFehler error={error} onRetry={refetch} was="Dieser Tagesordnungspunkt" />;
    notFound();
  }
  // Ohne Schalter gibt es die Seite nicht — wer einen Link hat, landet beim
  // Punkt in der Sitzung (dort, wo er heute schon steht).
  if (!an) {
    return (
      <div className="mx-auto max-w-2xl py-10 text-center">
        <h1 className="text-foreground">Diesen Punkt findest du in der Tagesordnung der Sitzung.</h1>
        <Link href={sitzungHref(ksinr, [nr])} className="mt-3 inline-flex min-h-11 items-center gap-1.5 font-medium text-primary hover:underline">
          Zur Sitzung <ArrowRight className="h-4 w-4" aria-hidden /></Link>
      </div>
    );
  }
  return <PunktView p={data} />;
}

/** Die linke Spalte in Reitern (Tims Wunsch 23.11.2026): Notiz und Chat
 *  sollen nebeneinander stehen können — „Meine Notiz" ist deshalb ein Reiter
 *  der Lesespalte, der Chat bleibt rechts daneben. Vorher stand die Notiz
 *  ganz unten in der Seitenspalte, unter Chat, Steckbrief und Karte. */
type Tab = "overview" | "arguments" | "factions" | "history" | "documents" | "note";

/** Nur der Notiz-Reiter wird gemerkt: Wer eine Sitzung Punkt für Punkt
 *  mitschreibt, will mit „Weiter" nicht jedes Mal zurück auf den Überblick.
 *  Die übrigen Reiter sind Ansichten — ein neuer Punkt beginnt vorn. Ohne
 *  Speicher (privates Fenster) eben ohne Gedächtnis. */
const NOTE_TAB_KEY = "ratslotse:punkt-reiter";

function rememberedTab(): Tab | null {
  try { return sessionStorage.getItem(NOTE_TAB_KEY) === "note" ? "note" : null; } catch { return null; }
}

function rememberTab(t: Tab) {
  try {
    if (t === "note") sessionStorage.setItem(NOTE_TAB_KEY, "note");
    else sessionStorage.removeItem(NOTE_TAB_KEY);
  } catch { /* privat */ }
}

/** Vor dem ersten Zeichnen im Browser, auf dem Server gar nicht. */
const useBeforePaint = typeof window === "undefined" ? useEffect : useLayoutEffect;

/** Auf Papier fehlt die Reiterleiste, die den Abschnitt sonst benennt. */
function DruckTitel({ children }: { children: string }) {
  return <h2 className="mb-3 hidden font-display text-base font-semibold text-foreground print:block">{children}</h2>;
}

/** Zählt für die Messung `sitzung-vorbereitung`, ob jemand vom Punkt zu einer
 *  anderen Station, einer genannten Vorlage oder der Themenseite weitergeht:
 *  einmal je Seite „gezeigt“ — sobald davon wirklich etwas dasteht —, und je
 *  Tipp auf einen Link „geöffnet“. */
function useWegGezaehlt(p: Punkt, sichtbar: boolean): (e: MouseEvent) => void {
  const { user } = useAuth();
  const an = useFeature("sitzung-vorbereitung") && !!user;
  const seite = `${p.ksinr}|${p.item.item_number}`;
  useEffect(() => { if (an && sichtbar) reportUiEvent("item_path_shown"); }, [an, sichtbar, seite]);
  return (e) => { if (an && (e.target as HTMLElement).closest("a")) reportUiEvent("item_path_opened"); };
}

function PunktView({ p }: { p: Punkt }) {
  const it = p.item;
  const ci = p.course_item;
  const titel = ci.short_title;
  const kurz = kurzfassung(it);
  const now = useNow();
  // Gremium und Datum stehen in der Zeile darüber; hier nur, wenn es bald ist.
  const tag = dayWord(p.session_date, now);
  const kicker = [it.item_number, ci.type_label, it.template_number ? `Vorlage ${it.template_number}` : null,
    tag === "Heute" || tag === "Morgen" ? tag : null].filter(Boolean).join(" · ");
  const mitNotizen = useFeature("notizen");
  const mitArgumenten = useFeature("punkt-argumente");
  const ausDenUnterlagen = useFeature("aus-den-unterlagen");
  const mitAntraegen = useFeature("aenderungsantraege");
  const args = mitArgumenten ? p.arguments ?? null : null;
  const similar = p.surroundings?.similar ?? [];
  const video = p.surroundings?.video;
  const genannt = p.cited_templates?.length ?? 0;
  const stationen = bisherigeStationen(p, now);
  const frueher = stationen.length + genannt;
  const hasOverview = Boolean(kurz) || Boolean(p.report) || Boolean(p.budget_context?.blocks.length) || Boolean(p.program_stances?.parties.length)
    || similar.length > 0 || (ausDenUnterlagen && Boolean(p.template_fields || p.dossier))
    || (mitAntraegen && Boolean(p.amendments?.length));
  const { user } = useAuth();
  const tabs: Reiter<Tab>[] = [
    hasOverview ? { id: "overview" as const, label: "Überblick" } : null,
    args?.show_arguments ? { id: "arguments" as const, label: "Argumente", count: args.pro_count + args.contra_count } : null,
    args?.show_factions && args.factions.length ? { id: "factions" as const, label: "Fraktionen", count: args.factions.length } : null,
    frueher ? { id: "history" as const, label: "Vorgeschichte", count: frueher } : null,
    p.documents.length ? { id: "documents" as const, label: "Unterlagen", count: p.documents.length } : null,
    mitNotizen ? { id: "note" as const, label: "Meine Notiz" } : null,
  ].filter((r): r is NonNullable<typeof r> => r !== null);
  const [chosen, setChosen] = useState<Tab | null>(null);
  // Der gemerkte Reiter und „#notiz“ kommen erst nach dem ersten Abgleich dazu:
  // Der Server kennt beides nicht und zeichnete den Überblick.
  useBeforePaint(() => {
    const anker = window.location.hash;
    if (anker === "#notiz" || (!anker && rememberedTab() === "note")) setChosen("note");
  }, []);
  const current = tabs.find((r) => r.id === chosen)?.id ?? tabs[0]?.id ?? null;
  const gezaehlt = useWegGezaehlt(p, Boolean(p.themenakte) || kommendeStationen(p, now).length > 0
    || (current === "history" && (stationen.length > 1 || genannt > 0)));
  const choose = (t: Tab) => { setChosen(t); rememberTab(t); };
  const mitReitern = tabs.length > 1;
  const panel = (id: Tab, children: React.ReactNode, className?: string) => {
    if (current !== id) return null;
    return mitReitern
      ? <ReiterTafel id={id} aktiv={current} className={cn("mt-4", className)}>{children}</ReiterTafel>
      : <div className={className}>{children}</div>;
  };
  const erstesJahr = p.history[0]?.session_date.slice(0, 4);
  const seit = erstesJahr && erstesJahr < p.session_date.slice(0, 4) ? erstesJahr : null;
  const partei = ci.applicant ? normalizeParty(ci.applicant) : null;
  const brand = partei ? partyBrand(partei) : null;
  // A result still to come: no decision, no minutes without one, and an item
  // that is voted on itself (not the heading above "Ö 6.1", "Ö 6.2" …).
  const offen = p.decision_id == null && !p.has_protocol && ci.own_page
    && !p.next?.item_number.startsWith(`${it.item_number}.`);
  const bescheid: NotifyTargets = {
    item: offen ? { ksinr: p.ksinr, item_number: it.item_number } : null,
    matter: it.kvonr ? { kvonr: it.kvonr, title: "Dieser Vorgang", note: `jede weitere Beratung der Vorlage ${it.template_number ?? ""}`.trim() } : null,
    topic: topicTarget({ dossier: p.themenakte }),
    committee: p.committee,
  };

  return (
    <SeitenBegriffe begriffe={p.terms}>
    <NotifyScope targets={bescheid}>
    {/* Notiz (links) und „Frag den Rat“ (rechts) reden über diese Brücke:
        „Im Chat fragen“ an einem Verweis in der Notiz. */}
    <ChatBridgeProvider>
    <div className="mx-auto max-w-[1240px]">
      <div className="flex items-start justify-between gap-3">
        <Link href={sitzungHref(p.ksinr, [it.item_number])}
          className="inline-flex min-h-11 min-w-0 items-center gap-2 rounded-lg text-sm text-muted-foreground transition-colors hover:text-foreground">
          <ArrowLeft className="h-4 w-4 shrink-0" aria-hidden />
          <span>{p.committee} am {formatDate(p.session_date)}</span>
        </Link>
        <div role="group" aria-label="Aktionen zum Punkt" className="-mr-2 flex flex-none items-center">
          <NotifyButton compact="winzig" className="mr-1" />
          <BookmarkButton target={{ kind: "agenda_item", ksinr: p.ksinr, item_number: it.item_number }} compact className="h-11 w-11" />
          <button type="button" onClick={() => window.print()} aria-label="Drucken" title="Drucken"
            className="hidden h-11 w-11 items-center justify-center rounded-lg text-muted-foreground hover:bg-accent hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring breit:inline-flex">
            <Printer className="h-4 w-4" aria-hidden />
          </button>
          <ShareButton path={punktHref(p.ksinr, it.item_number)} iconOnly title={`${it.item_number} · ${titel}`} className="h-11 w-11 justify-center rounded-lg hover:bg-accent" />
        </div>
      </div>
      <NotifyPanel className="mb-2 mt-1" />

      {p.decision_id != null && (
        <p className="mt-3 rounded-xl border border-primary/25 bg-primary/[0.06] p-3 text-sm text-foreground">
          Zu diesem Punkt gibt es inzwischen einen Beschluss.{" "}
          <Link href={decisionHref(p.decision_id)} className="font-medium textlink">Zum Beschluss</Link>
        </p>
      )}

      <header className="print-keep mt-3 [overflow-wrap:anywhere]">
          <p className={KICKER}>{kicker}</p>
          <h1 className="mt-1.5 font-display text-2xl font-bold leading-tight tracking-tight text-foreground sm:text-[32px]" lang="de">
            {titel}
          </h1>
          <p className="mt-2 flex flex-wrap gap-1.5 empty:hidden">
            {seit && (
              <span className="rounded-full border border-border bg-muted px-2.5 py-0.5 text-xs text-muted-foreground">
                In der Beratung seit {seit}
              </span>
            )}
            {ci.postponed > 0 && (
              <span className="rounded-full border border-amber-300 bg-amber-50 px-2.5 py-0.5 text-xs text-amber-800 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-300">
                {ci.postponed === 1 ? "Schon einmal vertagt" : `${ci.postponed}-mal vertagt`}
              </span>
            )}
          </p>
          {ci.applicant && (
            <p className="mt-2 flex items-center gap-1.5 text-sm text-muted-foreground">
              {brand && <span className="h-2 w-2 rounded-full" style={{ backgroundColor: brand.bg }} aria-hidden />}
              Antrag: <span className="font-semibold text-foreground">{ci.applicant}</span>
            </p>
          )}
          {(p.video_result || video) && (
            <p className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1">
              {/* Neben dem Sprung in die Aufzeichnung trägt der Chip nur das Ergebnis. */}
              {p.video_result && <VideoResultChip layout="block" r={video ? { ...p.video_result, video_id: "", video_seconds: null } : p.video_result} />}
              {video && <VideoSprung video={video} />}
            </p>
          )}
          {p.themenakte && (
            <div className="mt-3 max-w-xl" onClickCapture={gezaehlt}><ThemenakteVerweis akte={p.themenakte} /></div>
          )}
      </header>

      <div className="mt-6 grid grid-cols-[minmax(0,1fr)] items-start gap-6 [overflow-wrap:anywhere] breit:grid-cols-[minmax(0,1fr)_clamp(360px,33%,400px)]">
        {/* Im Notiz-Reiter bleibt die Notiz beim Scrollen neben einem langen
            Chat stehen (`sticky`) — das geht nur, wenn ihre Spalte so hoch ist
            wie die Seitenspalte. In den anderen Reitern nicht: Dort risse das
            Strecken eine Lücke über „Zurück/Weiter". */}
        <div className={cn("min-w-0", current === "note" && "breit:flex breit:flex-col breit:self-stretch")}>
          <BeteiligungsHinweis b={p.surroundings?.participation ?? null} />
          <div id="notiz" className={cn("scroll-mt-20", current === "note" && "breit:flex-1")}>
            {mitReitern && current && (
              <div className="print:hidden">
                <ReiterLeiste reiter={tabs} aktiv={current} onChange={choose} label="Zu diesem Punkt" />
              </div>
            )}

            {panel("overview", (
              <div className="[&>*:first-child]:mt-0">
                {/* Die Kurzfassung darunter kennt nur die Vorlage. Der Rat kann etwas
                    anderes beschlossen haben: am 21.12.2026 fünf Cent mehr fürs
                    Parken, während hier weiter zehn standen. */}
                {p.report && (
                  <section aria-labelledby="ergebnis" className="rounded-2xl border border-border bg-card p-5 shadow-sm">
                    <h2 id="ergebnis" className="font-display text-base font-semibold text-foreground">
                      {p.video_result ? "So ist es ausgegangen" : "Aus der Sitzung"}
                    </h2>
                    <p className="mt-2 text-lese text-foreground">
                      <ParteiText parts={p.report} />
                      <KiStern className="ml-1" text="Automatisch aus der Live-Übertragung der Sitzung geschrieben. Verbindlich ist das Protokoll." />
                    </p>
                  </section>
                )}
                {kurz && (
                  <section aria-labelledby="kurz" className="mt-4 rounded-2xl border border-border bg-card p-5 shadow-sm">
                    {/* Eine Überschrift statt Kicker „Kurzfassung" plus „Das Wichtigste
                        in Kürze" — beides sagte dasselbe (Tim, 12.11.2026). Dass der
                        Text automatisch entstand, sagt der Stern an seinem Ende. */}
                    <h2 id="kurz" className="font-display text-base font-semibold text-foreground">
                      {p.report && ci.type !== "report" ? "Der Vorschlag in Kürze" : "Das Wichtigste in Kürze"}
                    </h2>
                    <ErklaerBereich className="mt-2">
                      <p className="text-lese text-foreground">
                        <Erklaert text={kurz} />
                        <KiStern className="ml-1" text="Automatische Kurzfassung. Verbindlich sind die Unterlagen im Ratsinfo." />
                      </p>
                    </ErklaerBereich>
                    {ci.important && ci.important_reason && (
                      <ErklaerBereich className="mt-3">
                        <p className="rounded-lg border-l-[3px] border-primary bg-primary/[0.07] px-3 py-2 text-hinweis text-foreground">
                          <strong className="font-semibold text-primary">Warum wichtig:</strong> <Erklaert text={ci.important_reason} />
                        </p>
                      </ErklaerBereich>
                    )}
                  </section>
                )}

                {(ausDenUnterlagen || mitAntraegen) && (
                  <AusDenUnterlagen f={ausDenUnterlagen ? p.template_fields : null}
                    antraege={mitAntraegen ? p.amendments : undefined} dossier={ausDenUnterlagen ? p.dossier : null}
                    onUnterlagen={p.documents.length ? () => choose("documents") : undefined} />
                )}

                <HaushaltsentwurfBefunde befunde={p.budget_findings} />
                <ImHaushalt kontext={p.budget_context} />
                <Wahlprogramme bezug={p.program_stances} />
                <AehnlicheBeschluesse liste={similar} />
              </div>
            ))}
            {panel("arguments", args && <Argumente args={args} ksinr={p.ksinr} itemNumber={it.item_number} />)}
            {panel("factions", args && <Fraktionen args={args} />)}
            {panel("history", (
              <div className="space-y-4" onClickCapture={gezaehlt}>
                {mitReitern && !genannt && <DruckTitel>Vorgeschichte</DruckTitel>}
                {stationen.length > 0 && (
                  <Vorgeschichte p={p} stationen={stationen} titel={mitReitern && !genannt ? null : "Vorgeschichte"} />
                )}
                <GenannteVorlagen p={p} />
              </div>
            ))}
            {panel("documents", <>{mitReitern && <DruckTitel>Unterlagen</DruckTitel>}<Unterlagen p={p} titel={mitReitern ? null : "Unterlagen"} /></>)}
            {panel("note", (
              <MeineNotiz targetKind="agenda_item" targetKey={`${p.ksinr}|${it.item_number}`} title={it.title} rows={14}
              documents={noteDocuments(p.documents, istRis)} />
            ), "breit:sticky breit:top-[calc(env(safe-area-inset-top)+4.75rem)] desk:top-6")}
            {!current && (
              <p className="rounded-xl border border-dashed border-border p-4 text-hinweis text-muted-foreground">
                Zu diesem Punkt liegen noch keine früheren Stationen und keine Unterlagen vor.
              </p>
            )}
          </div>

          <nav aria-label="Weitere Punkte der Sitzung" className="mt-8 grid grid-cols-2 gap-3 border-t border-border pt-4">
            {p.previous && (
              <Link href={punktHref(p.ksinr, p.previous.item_number)}
                className="col-start-1 flex min-h-11 min-w-0 items-center gap-2 rounded-xl border border-border bg-card px-3 py-2 text-sm hover:bg-accent sm:px-4">
                <ArrowLeft className="h-4 w-4 flex-none" aria-hidden />
                <span className="min-w-0 flex-1">
                  <span className="block text-xs text-muted-foreground">Zurück</span>
                  <span className="block truncate">{p.previous.item_number} · {p.previous.short_title}</span>
                </span>
              </Link>
            )}
            {p.next && (
              <Link href={punktHref(p.ksinr, p.next.item_number)}
                className="col-start-2 flex min-h-11 min-w-0 items-center gap-2 rounded-xl border border-primary bg-primary px-3 py-2 text-sm text-primary-foreground hover:bg-primary/90 sm:px-4">
                <span className="min-w-0 flex-1">
                  <span className="block text-xs">Weiter</span>
                  <span className="block truncate">{p.next.item_number} · {p.next.short_title}</span>
                </span>
                <ArrowRight className="h-4 w-4 flex-none" aria-hidden />
              </Link>
            )}
          </nav>
        </div>

        {/* On a phone „Frag den Rat“ follows the title — below the content it
            started 3,000 px down (Tim, 23.12.2026) — and the rest of the
            column stays below. Beside the content the column stays in view
            while one reads the documents. */}
        <aside className={cn("contents breit:sticky breit:top-[calc(env(safe-area-inset-top)+4.75rem)] breit:flex breit:flex-col breit:gap-4",
          // Guests keep the bar at the top, with an account it is the sidebar.
          user && "desk:top-6")} aria-label="Zu diesem Punkt">
          <FragDenRat p={p} className="order-first breit:order-none" />
          <div className="empty:hidden" onClickCapture={gezaehlt}><WieEsWeitergeht p={p} now={now} /></div>
          <WoDasIst orte={p.surroundings?.places ?? []} />
        </aside>
      </div>
    </div>
    </ChatBridgeProvider>
    </NotifyScope>
    </SeitenBegriffe>
  );
}

