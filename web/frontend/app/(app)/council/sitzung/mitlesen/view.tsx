"use client";

/* Mitlesen während der Sitzung (Schalter `mitlesen`, Plan
   `docs/plan-sitzungsseite-kurs.md` § 4.5, Schritt 5).

   Oben die Tafel mit dem Kurs, die aktive Boje orange umrandet; darunter der
   Punkt, der gerade dran ist, mit den Abschnitten der Punkt-Seite
   untereinander. Im Rat folgt die Seite der Übertragung, in Ausschüssen gibt
   man den Takt selbst vor — was gilt, rechnet `lib/mitlesen.ts`. */

import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { notFound, useSearchParams } from "next/navigation";
import Link from "next/link";
import { ArrowLeft, ArrowRight, ChevronDown, ExternalLink, List, Radio } from "lucide-react";
import { DetailSkeleton } from "@/components/ui";
import { AbrufFehler } from "@/components/abruf-fehler";
import { Course } from "@/components/session/course";
import { LottiErklaert } from "@/components/haushalt/lotti-erklaert";
import { FragDenRat, GenannteVorlagen, Unterlagen, Vorgeschichte, type Punkt } from "@/components/session/item-sections";
import { JetztZurAbstimmung } from "@/components/session/aus-den-unterlagen";
import { Mitschrieb } from "@/components/notiz/mitschrieb";
import { ChatBridgeProvider } from "@/components/notiz/chat-bridge";
import { noteDocuments } from "@/lib/doc-ref";
import { istRis } from "@/lib/ris";
import { useAuth } from "@/lib/auth";
import { onKeyChange, rememberedKey, sessionKey, sessionTranscripts } from "@/lib/notizen";
import { ergebnisseJeTop, kurzfassung, sessionUrl } from "@/components/tagesordnung";
import { normalizeParty, partyBrand } from "@/components/decision-ui";
import type { ChatAblage } from "@/components/frag-den-rat-chat";
import { useFetch } from "@/lib/use-fetch";
import { useNow } from "@/lib/use-now";
import { istNichtGefunden } from "@/lib/api";
import { useFeature } from "@/lib/features";
import { shortCommittee } from "@/lib/committees";
import { LIVE_REFRESH_MS, isStadtrat, type LiveState } from "@/lib/live";
import { followed, loadStored, mitlesenState, move, saveStored, steps, type Stored } from "@/lib/mitlesen";
import { sessionKicker, splitNumber } from "@/lib/session-page";
import { punktHref, sitzungHref } from "@/lib/routes";
import type { SessionWithCourse } from "@/components/session/agenda-context";
import type { DecisionOutcome, VideoResult } from "@/lib/types";
import { cn } from "@/lib/utils";

const KICKER = "font-mono text-meta uppercase tracking-[0.06em] text-muted-foreground";
const NICHTOEFFENTLICH = "Nichtöffentlich wird beraten, wenn das öffentliche Wohl oder berechtigte Interessen Einzelner es verlangen, zum Beispiel bei Grundstücken, Personal oder Verträgen.";

/** Tippt hier gerade jemand? Dann bleibt der Punkt stehen, auch wenn die
 *  Übertragung weiterzieht: Der Wechsel nahm sonst Feld und Cursor mit. */
function schreibtGerade(): boolean {
  const el = document.activeElement as HTMLElement | null;
  return !!el && (el.isContentEditable || el.matches("textarea, input, select"));
}

function speicher(): Storage | null {
  try { return typeof window !== "undefined" ? window.localStorage : null; } catch { return null; }
}

export default function MitlesenPage() {
  return (
    <Suspense fallback={<DetailSkeleton />}>
      <MitlesenInner />
    </Suspense>
  );
}

function MitlesenInner() {
  const sp = useSearchParams();
  const ksinr = Number(sp.get("ksinr") || 0);
  const an = useFeature("mitlesen");
  const { data, loading, error, refetch } = useFetch<SessionWithCourse>(ksinr > 0 ? `/council/session/${ksinr}` : null, { quiet: true });
  // Im Rat kommt der Stand der Übertragung alle 20 Sekunden neu.
  const rat = !!data && isStadtrat(data.committee);
  useEffect(() => {
    if (!rat) return;
    const t = window.setInterval(() => refetch(), LIVE_REFRESH_MS);
    return () => window.clearInterval(t);
  }, [rat, refetch]);

  if (ksinr <= 0) notFound();
  if (loading && !data) return <DetailSkeleton />;
  if (!data) {
    if (error && !istNichtGefunden(error)) return <AbrufFehler error={error} onRetry={refetch} was="Diese Sitzung" />;
    notFound();
  }
  if (!an || !data.course) {
    return (
      <div className="mx-auto max-w-2xl py-10 text-center">
        <h1 className="text-foreground">Mitlesen gibt es für diese Sitzung nicht.</h1>
        <Link href={sitzungHref(ksinr)} className="mt-3 inline-flex min-h-11 items-center gap-1.5 font-medium text-primary hover:underline">
          Zur Tagesordnung <ArrowRight className="h-4 w-4" aria-hidden /></Link>
      </div>
    );
  }
  return <Mitlesen data={data} ksinr={ksinr} />;
}

function Mitlesen({ data, ksinr }: { data: SessionWithCourse; ksinr: number }) {
  const course = data.course;
  const alle = useMemo(() => steps(course), [course]);
  const [stored, setStored] = useState<Stored>({ active: null, follow: true });
  // Erst lesen, dann schreiben: Der Stand der Übertragung ist beim ersten
  // Zeichnen schon da und überschrieb sonst beim Neuladen die eigene Stelle.
  const [geladen, setGeladen] = useState(false);
  useEffect(() => { setStored(loadStored(speicher(), ksinr)); setGeladen(true); }, [ksinr]);
  const merke = useCallback((neu: Stored) => { setStored(neu); saveStored(speicher(), ksinr, neu); }, [ksinr]);
  // Die Gespräche von „Frag den Rat“ je Punkt: Der Chat verschwindet mit dem
  // Wechsel, sein Gespräch wartet hier, bis man zurückblättert.
  const [gespraeche] = useState<ChatAblage>(() => new Map());
  useNow(); // „Stand vor 3 Min.“ altert auch ohne neue Daten.
  // Der Stand der Übertragung, wie die Seite ihn zeigt. Ein neuer kommt erst
  // über den Effekt an: Wer gerade tippt oder auf eine Antwort wartet, bleibt
  // beim Punkt, und der Knopf „Zur Übertragung“ holt ihn später zurück.
  const neuerStand = (data as unknown as { live_state?: LiveState }).live_state ?? null;
  const [live, setLive] = useState(neuerStand);
  const state = mitlesenState(alle, stored, live);
  useEffect(() => {
    if (neuerStand === live) return;
    const dann = mitlesenState(alle, stored, neuerStand);
    const hier = alle[state.index].key;
    if (dann.index !== state.index && (schreibtGerade() || gespraeche.get(hier)?.laedt)) merke({ active: hier, follow: false });
    setLive(neuerStand);
  }, [neuerStand, live, alle, stored, state.index, gespraeche, merke]);
  const gefolgt = followed(alle, state)?.active ?? null;
  useEffect(() => {
    if (geladen && gefolgt && (stored.active !== gefolgt || !stored.follow)) merke({ active: gefolgt, follow: true });
  }, [geladen, gefolgt, stored, merke]);
  const schritt = alle[state.index];
  const titelRef = useRef<HTMLHeadingElement>(null);
  const vonHand = useRef(false);
  const ersterLauf = useRef(true);
  // Mein Mitschrieb (Schalter `mitschrieb`): die eigenen Ergebnisse färben die
  // Bojen im EIGENEN Kurs — geladen, sobald der Notiz-Schlüssel offen ist.
  const mitNotizen = useFeature("notizen");
  const mitMitschrieb = useFeature("mitschrieb") && mitNotizen;
  const { user } = useAuth();
  const owner = user?.id ?? null;
  const [eigen, setEigen] = useState<Record<string, DecisionOutcome | null>>({});
  useEffect(() => {
    if (!mitMitschrieb || owner == null) return;
    let weg = false;
    const laden = async () => {
      const dk = sessionKey(owner) ?? await rememberedKey(owner);
      const m = dk ? await sessionTranscripts(dk, ksinr) : {};
      if (!weg) setEigen(Object.fromEntries(Object.entries(m).map(([nr, d]) => [splitNumber(nr).rest, d.outcome])));
    };
    void laden().catch(() => {});
    const ab = onKeyChange(() => { void laden().catch(() => {}); });
    return () => { weg = true; ab(); };
  }, [mitMitschrieb, owner, ksinr]);
  const leiste = useRef<HTMLDivElement>(null);

  // Die Leiste unten deckte Lottis schwebenden Knopf zu (und er sie). Wie der
  // Composer auf /fragen meldet sie ihre Höhe als `--rl-composer`, solange
  // sie wirklich unten steht; ab `breit` ist sie weg.
  useEffect(() => {
    const el = leiste.current;
    if (!el) return;
    const melden = () => {
      if (getComputedStyle(el).display !== "none") {
        document.documentElement.style.setProperty("--rl-composer", `${el.offsetHeight}px`);
      } else {
        document.documentElement.style.removeProperty("--rl-composer");
      }
    };
    const ro = typeof ResizeObserver !== "undefined" ? new ResizeObserver(melden) : null;
    ro?.observe(el);
    window.addEventListener("resize", melden);
    melden();
    return () => {
      ro?.disconnect();
      window.removeEventListener("resize", melden);
      document.documentElement.style.removeProperty("--rl-composer");
    };
  }, []);

  const gehe = useCallback((i: number) => {
    vonHand.current = i !== state.index;
    merke(move(alle, state, i));
  }, [alle, state, merke]);

  // Beim Wechsel an den Anfang der Karte — ohne Gleiten bei reduzierter
  // Bewegung, und nicht beim ersten Aufruf: Da steht man oben. Den Fokus nimmt
  // nur ein eigener Schritt mit; zieht die Übertragung weiter, bleibt er, wo
  // er ist (Vorleseprogramme erfahren es aus der Zeile `role="status"`).
  useEffect(() => {
    const selbst = vonHand.current;
    vonHand.current = false;
    if (ersterLauf.current) { ersterLauf.current = false; return; }
    const el = titelRef.current;
    const karte = el?.closest("article");
    if (!el || !karte) return;
    const ruhig = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    if (selbst || karte.getBoundingClientRect().top < 0) {
      karte.scrollIntoView({ behavior: ruhig ? "auto" : "smooth", block: "start" });
    }
    if (selbst) el.focus({ preventScroll: true });
  }, [state.index]);

  const { outcomeByItem, videoByItem } = useMemo(() => ergebnisseJeTop(data), [data]);
  const provisional = useMemo(
    (): Record<string, VideoResult["outcome"] | null> =>
      Object.fromEntries(Object.entries(videoByItem).map(([k, v]) => [k, v.outcome])),
    [videoByItem]);
  const results = useMemo(() => ({ outcomeByItem, provisionalByItem: provisional, ownByItem: eigen }),
    [outcomeByItem, provisional, eigen]);
  const waehle = useCallback((nr: string) => {
    const i = alle.findIndex((s) => s.key === nr || s.items.includes(nr));
    if (i >= 0) gehe(i);
  }, [alle, gehe]);

  const vorher = state.index > 0 ? alle[state.index - 1] : null;
  const nachher = state.index < alle.length - 1 ? alle[state.index + 1] : null;
  const [kursOffen, setKursOffen] = useState(false);
  const punktSeite = useFeature("punkt-seite");

  return (
    <div className="mx-auto max-w-[1240px] pb-24 breit:pb-0">
      <header aria-labelledby="mitlesen-titel" className="hh-tafel mt-3 rounded-[18px] p-4 sm:p-8">
        <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1">
          <div className="min-w-0">
            <p className={KICKER}>{sessionKicker(data)}</p>
            <div className="mt-1.5 flex flex-wrap items-center gap-3">
              <h1 id="mitlesen-titel" className="font-display text-[28px] font-bold leading-tight text-foreground sm:text-[32px]">
                {shortCommittee(data.committee)}
              </h1>
              <span className="inline-flex items-center gap-1.5 rounded-full border border-border bg-card px-2.5 py-1 text-sm font-medium text-foreground">
                <span className="h-2 w-2 rounded-full bg-signal" aria-hidden /> Mitlesen
              </span>
            </div>
          </div>
          <Link href={sitzungHref(ksinr)} className="inline-flex min-h-11 items-center gap-2 text-sm font-medium text-primary hover:underline">
            <List className="h-4 w-4" aria-hidden /> Ganze Tagesordnung
          </Link>
        </div>

        <div className="mt-3 border-t border-border pt-3 breit:mt-4 breit:pt-4">
          <div className="flex items-center justify-between gap-4 breit:mb-2 breit:items-baseline">
            <h2 className={KICKER}>
              {/* Auf dem Telefon schob der Kurs den laufenden Punkt unter den
                  Bildrand; dort klappt er auf Wunsch auf. */}
              <button type="button" onClick={() => setKursOffen((o) => !o)} aria-expanded={kursOffen} aria-controls="kurs"
                className="-ml-2 inline-flex min-h-11 items-center gap-1.5 rounded-lg px-2 uppercase hover:bg-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring breit:hidden">
                Kurs der Sitzung
                <ChevronDown className={cn("h-4 w-4 transition-transform duration-fluss", kursOffen && "rotate-180")} aria-hidden />
              </button>
              <span className="hidden breit:inline">Kurs der Sitzung</span>
            </h2>
            <p className={KICKER}>Boje {state.index + 1} von {alle.length}</p>
          </div>
          <div id="kurs" className={cn(!kursOffen && "hidden breit:block")}>
          <Course course={course} results={results} active={schritt.closed ? null : schritt.key} onSelect={waehle} />
          </div>
        </div>

        <div className="mt-2 flex flex-wrap items-center gap-3 breit:mt-4">
          <div className="hidden breit:block">
            <Steuerung vorher={vorher} nachher={nachher} onZurueck={() => gehe(state.index - 1)} onWeiter={() => gehe(state.index + 1)} />
          </div>
          <p className="text-hinweis text-muted-foreground">{state.note}</p>
          {state.source === "paused" && state.broadcastIndex >= 0 && (
            <button type="button" onClick={() => gehe(state.broadcastIndex)}
              className="inline-flex min-h-11 items-center gap-2 rounded-xl border border-primary/40 bg-card px-3 text-sm font-medium text-primary hover:bg-accent">
              <Radio className="h-4 w-4" aria-hidden /> Zur Übertragung: {alle[state.broadcastIndex].label}
            </button>
          )}
          <p role="status" className="sr-only">
            {state.source === "broadcast" ? `Jetzt dran: ${schritt.label}, ${schritt.title}` : ""}
          </p>
        </div>
      </header>

      <div className="mt-6 grid grid-cols-[minmax(0,1fr)] items-start gap-6 breit:grid-cols-[minmax(0,1fr)_360px]">
        <JetztDran key={schritt.key} ksinr={ksinr} schritt={schritt} course={course} titelRef={titelRef}
          punktSeite={punktSeite}
          fuss={<Steuerung vorher={vorher} nachher={nachher} onZurueck={() => gehe(state.index - 1)} onWeiter={() => gehe(state.index + 1)} />} />
        {/* Mitschrieb und „Frag den Rat“ reden über diese Brücke: „Im Chat
            fragen“ an einem Verweis auf eine Unterlage. */}
        <ChatBridgeProvider>
        <aside className="flex flex-col gap-4" aria-label="Neben der Sitzung">
          {mitMitschrieb && !schritt.closed && !course.items[schritt.key]?.formality && (
            <MitschriebMitUnterlagen ksinr={ksinr} itemNumber={schritt.key} label={schritt.label}
              title={data.agenda_items.find((i) => i.item_number === schritt.key)?.title}
              onOutcome={(nr, o) => setEigen((alt) => ({ ...alt, [splitNumber(nr).rest]: o }))} />
          )}
          {!schritt.closed && !course.items[schritt.key]?.formality && (
            <FragDenRatKurz key={schritt.key} ksinr={ksinr} nr={schritt.key} ablage={gespraeche} />
          )}
          <AlsNaechstes alle={alle} ab={state.index + 1} onWaehle={gehe} />
          <a href={sessionUrl(ksinr)} target="_blank" rel="noreferrer"
            className="block rounded-xl border border-dashed border-border p-3 hover:bg-accent">
            <span className="flex items-center justify-between gap-2 text-quelle font-medium text-foreground">Sitzung im Ratsinfo <ExternalLink className="h-4 w-4 text-muted-foreground" aria-hidden /></span>
            <span className="text-meta text-muted-foreground">Tagesordnung, Vorlagen und Anlagen</span>
          </a>
        </aside>
        </ChatBridgeProvider>
      </div>

      {/* Handy: Zurück und Weiter kleben am unteren Rand — die kleinen Punkte
          im Kurs sind dort nicht antippbar. */}
      <div ref={leiste} className="fixed inset-x-0 bottom-[var(--rl-unten,0px)] z-[var(--ebene-schwebend)] border-t border-border bg-card/95 p-3 backdrop-blur breit:hidden">
        <Steuerung vorher={vorher} nachher={nachher} onZurueck={() => gehe(state.index - 1)} onWeiter={() => gehe(state.index + 1)} />
      </div>
    </div>
  );
}

function Steuerung({ vorher, nachher, onZurueck, onWeiter }: {
  vorher: { label: string; title: string } | null; nachher: { label: string; title: string } | null;
  onZurueck: () => void; onWeiter: () => void;
}) {
  return (
    <div className="flex w-full items-stretch gap-2 breit:w-auto">
      {vorher && (
        <button type="button" onClick={onZurueck} aria-label={`Zurück zu ${vorher.label} · ${vorher.title}`}
          className="inline-flex h-[52px] w-[52px] flex-none items-center justify-center rounded-xl border border-border bg-card text-foreground hover:bg-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
          <ArrowLeft className="h-5 w-5" aria-hidden />
        </button>
      )}
      {nachher && (
        <button type="button" onClick={onWeiter}
          className="inline-flex min-h-[52px] min-w-0 flex-1 items-center justify-between gap-3 rounded-xl bg-primary px-4 text-left text-primary-foreground hover:bg-primary/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring breit:w-[360px] breit:flex-none">
          <span className="min-w-0">
            <span className="block text-xs">Weiter</span>
            <span className="block truncate font-semibold">{nachher.label} · {nachher.title}</span>
          </span>
          <ArrowRight className="h-5 w-5 flex-none" aria-hidden />
        </button>
      )}
    </div>
  );
}

function JetztDran({ ksinr, schritt, course, titelRef, fuss, punktSeite }: {
  ksinr: number; schritt: ReturnType<typeof steps>[number]; course: SessionWithCourse["course"];
  titelRef: React.RefObject<HTMLHeadingElement | null>; fuss: React.ReactNode; punktSeite: boolean;
}) {
  const nr = schritt.closed || schritt.items.length > 1 ? null : schritt.key;
  const { data: p } = useFetch<Punkt>(nr ? `/council/session/${ksinr}/item?nr=${encodeURIComponent(nr)}` : null, { quiet: true });
  const item = nr ? course.items[nr] : null;
  const etappe = course.stages[schritt.stage];
  const { prefix, rest } = splitNumber(schritt.label);
  const partei = item?.applicant ? normalizeParty(item.applicant) : null;
  const brand = partei ? partyBrand(partei) : null;
  const mitAntraegen = useFeature("aenderungsantraege");
  const ausDenUnterlagen = useFeature("aus-den-unterlagen");
  const zurAbstimmung = p && (mitAntraegen || ausDenUnterlagen) ? (
    <JetztZurAbstimmung f={ausDenUnterlagen ? p.template_fields ?? null : null}
      antraege={mitAntraegen ? p.amendments : undefined} dossier={ausDenUnterlagen ? p.dossier : null} />
  ) : null;
  return (
    <article className="min-w-0 scroll-mt-24 rounded-2xl border border-primary/40 bg-card shadow-sm">
      <div className="p-5 sm:p-6">
        <p className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <span className={cn(KICKER, "inline-flex items-center gap-1.5 text-foreground")}>
            <span className="h-2 w-2 rounded-full bg-signal" aria-hidden /> Jetzt dran
          </span>
          <span className="text-sm text-muted-foreground">Etappe {schritt.stage + 1} von {course.stages.length} · {etappe.name}</span>
        </p>
        <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1">
          <p className="font-display text-[40px] font-bold leading-none tabular-nums" aria-hidden>
            {prefix && <span className="text-muted-foreground">{prefix} </span>}<span className="text-foreground">{rest}</span>
          </p>
          {item?.type_label && <span className="rounded-md border border-border px-2 py-0.5 text-xs font-medium text-foreground">{item.type_label}</span>}
          {item?.important && <span className="rounded-md bg-primary/10 px-2 py-0.5 text-xs font-medium text-foreground">Wichtig</span>}
          {p?.item.template_number && <span className={KICKER}>Vorlage {p.item.template_number}</span>}
        </div>
        <h2 id="jetzt-titel" ref={titelRef} tabIndex={-1} className="mt-3 font-display text-2xl font-bold leading-tight text-foreground outline-none [overflow-wrap:anywhere]" lang="de">
          {schritt.closed ? "Nichtöffentlicher Teil" : schritt.title}
        </h2>
        {item?.applicant && (
          <p className="mt-2 flex items-center gap-1.5 text-sm text-muted-foreground">
            {brand && <span className="h-2 w-2 rounded-full" style={{ backgroundColor: brand.bg }} aria-hidden />}
            <span className="font-semibold text-foreground">{item.applicant}</span>
          </p>
        )}
        {item?.important && item.important_reason && (
          <p className="mt-2 text-hinweis text-foreground"><strong className="font-semibold">Wichtig:</strong> {item.important_reason}</p>
        )}
        {p && kurzfassung(p.item) && <p className="mt-3 text-lese text-foreground">{kurzfassung(p.item)}</p>}
        {schritt.items.length > 1 && (
          <ul className="mt-3 space-y-1 text-sm text-foreground">
            {schritt.items.map((n) => (
              <li key={n} className="flex gap-3">
                <span className="w-12 flex-none font-mono text-muted-foreground">{n}</span>
                <span className="min-w-0 [overflow-wrap:anywhere]">{course.items[n]?.short_title}</span>
              </li>
            ))}
          </ul>
        )}
        {schritt.closed && (
          <>
            <p className="mt-3 text-hinweis text-foreground">
              {schritt.label} · Das Ratsinfo sperrt hier auch die Überschriften. Mehr als die Zahl der Punkte ist nicht öffentlich.
            </p>
            <LottiErklaert className="mt-3" title="Lotti erklärt's einfach" text={NICHTOEFFENTLICH} />
          </>
        )}
      </div>
      {zurAbstimmung && <div className="border-t border-border p-5 empty:hidden sm:p-6">{zurAbstimmung}</div>}
      {p && (p.history.length > 0 || !!p.cited_templates?.length) && (
        <div className="border-t border-border p-5 sm:p-6">
          {p.history.length > 0 && <Vorgeschichte p={p} titel="Vorgeschichte" bare />}
          <GenannteVorlagen p={p} bare />
        </div>
      )}
      {p && p.documents.length > 0 && <div className="border-t border-border p-5 sm:p-6"><Unterlagen p={p} titel="Unterlagen" bare /></div>}
      {nr && punktSeite && (
        <p className="border-t border-border px-5 py-3 sm:px-6">
          <Link href={punktHref(ksinr, nr)} className="inline-flex min-h-11 items-center gap-1.5 text-sm font-medium text-primary hover:underline">
            Eigene Seite zu diesem Punkt <ArrowRight className="h-4 w-4" aria-hidden /></Link>
        </p>
      )}
      {/* Kurze Karten brauchen den Knopf nicht: Oben am Kurs steht er schon. */}
      {nr && <div className="hidden justify-end border-t border-border bg-muted/30 p-4 breit:flex">{fuss}</div>}
    </article>
  );
}

/** Der Mitschrieb mit den Unterlagen des Punkts, auf deren Seiten er
 *  verweisen kann — derselbe geteilte Abruf wie „Frag den Rat“ daneben. */
function MitschriebMitUnterlagen(props: Omit<React.ComponentProps<typeof Mitschrieb>, "documents">) {
  const { data: p } = useFetch<Punkt>(`/council/session/${props.ksinr}/item?nr=${encodeURIComponent(props.itemNumber)}`,
    { quiet: true, shared: true });
  return <Mitschrieb {...props} documents={p ? noteDocuments(p.documents, istRis) : undefined} />;
}

function FragDenRatKurz({ ksinr, nr, ablage }: { ksinr: number; nr: string; ablage: ChatAblage }) {
  const { data: p } = useFetch<Punkt>(`/council/session/${ksinr}/item?nr=${encodeURIComponent(nr)}`, { quiet: true, shared: true });
  if (!p) return null;
  return <FragDenRat p={p} ablage={ablage} />;
}

function AlsNaechstes({ alle, ab, onWaehle }: {
  alle: ReturnType<typeof steps>; ab: number; onWaehle: (i: number) => void;
}) {
  const naechste = alle.slice(ab, ab + 3);
  if (!naechste.length) return null;
  return (
    <section className="rounded-2xl border border-border bg-card p-4 shadow-sm" aria-labelledby="als-naechstes">
      <h2 id="als-naechstes" className={KICKER}>Als Nächstes</h2>
      <ul className="mt-2 divide-y divide-border/60">
        {naechste.map((s, i) => (
          <li key={s.label}>
            <button type="button" onClick={() => onWaehle(ab + i)}
              className="flex min-h-11 w-full items-center gap-3 py-2 text-left hover:bg-accent/50">
              <span className="w-14 flex-none font-display text-lg font-bold text-foreground">{s.label}</span>
              <span className="min-w-0 flex-1 truncate text-sm font-medium text-foreground">{s.title}</span>
              <ArrowRight className="h-4 w-4 flex-none text-muted-foreground" aria-hidden />
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
