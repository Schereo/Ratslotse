"use client";

import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { useVollbildMelden } from "@/lib/vollbild";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { aufzaehlung } from "@/lib/ideen";
import { karteHref } from "@/lib/routes";
import { gewaehlteOrtsbereiche, useOrtsbereiche } from "@/components/onboarding-flow";
import { Sparkles, X } from "lucide-react";
import { Button } from "@/components/ui";
import { Mascot, type MascotPose } from "@/components/mascot";
import { reportBadgeEvent } from "@/components/badges";
import { useOnboarding, type StepId } from "@/components/onboarding";
import { meldeTour } from "@/lib/tour-einladung";
import { TABLEISTE_HOEHE } from "@/lib/tableiste";
import { TOUR_STEP_KEY } from "@/lib/tour-state";
import { cn } from "@/lib/utils";

/**
 * Geführte Lotti-Tour: Spotlight auf echte UI-Elemente (per data-tour-Anker),
 * Lotti erklärt daneben in einer Sprechblase. Läuft über mehrere Routen
 * (Dashboard → Beschlüsse); nach einem Routenwechsel wird auf den Anker
 * gewartet. Elemente werden über den ersten SICHTBAREN Treffer aufgelöst,
 * sodass Desktop-Sidebar und mobile Bottom-Nav denselben Anker tragen können.
 *
 * Start: `startGuidedTour()` (z. B. Button in der „Erste Schritte“-Karte).
 * Bedienung: Weiter/Zurück, Pfeiltasten, Esc zum Beenden.
 */
type TourStep = {
  id: string;
  /** data-tour-Wert des Zielelements; ohne Anker wird die Karte zentriert. */
  anchor?: string;
  /** Route, auf der der Schritt spielt (Pfad + nötige Query-Params). */
  route?: string;
  pose: MascotPose;
  title: string;
  text: string;
  /** Zeigt die Beispiel-Antwort im Tour-Fenster (nur die Frag-den-Rat-Station). */
  demo?: true;
  /** Kurs-Schritte, die dieser Tour-Schritt abhakt („Erste Schritte"-Leiste).
   *  Ausdrücklich hier hinterlegt statt dem Routen-Tracker überlassen: Der
   *  greift nur, wenn eine Tour-Route zufällig exakt einer Kurs-Seite
   *  entspricht — genau daran hakte die Tour vorher fast nichts ab. */
  marks?: StepId[];
  /** Die Seite selbst ist der Inhalt (Karte, eigene Themen): nur leicht
   *  abgedunkelt, die Sprechblase unten statt mittig darüber. */
  blick?: true;
  /** Nach dem Ankommen dorthin weiterschalten — die Karte fliegt dann von der
   *  Stadt ins eigene Viertel, statt schon gezoomt dazustehen. */
  zoomZu?: string;
};

/** Was die Tour über das Konto weiß: das erste gewählte Viertel und die Namen
 *  aller eigenen Themen, die übrigen zuerst — beides meist aus dem
 *  Einrichtungs-Assistenten. */
type Persoenlich = { viertel: { id: string; name: string } | null; themen: string[] };

/** Die Station auf das Konto zuschneiden (Tims Wunsch 08.11.2026): Wer im
 *  Assistenten ein Viertel und Themen gewählt hat, soll sie in der Tour
 *  wiedersehen — „das ist in DEINEM Viertel los", „hier liegen DEINE Themen" —,
 *  statt nur die ganze Stadt und einen Menüpunkt gezeigt zu bekommen. Ohne
 *  Auswahl bleibt es bei der allgemeinen Station. */
function persoenlich(step: TourStep, p: Persoenlich): TourStep {
  if (step.id === "karte" && p.viertel) {
    return {
      ...step, blick: true, zoomZu: karteHref(p.viertel.id),
      title: `Dein Viertel: ${p.viertel.name}`,
      text: `Das ist gerade in ${p.viertel.name} los: Vorhaben, Pläne und Beschlüsse. Zoom heraus für die anderen Viertel.`,
    };
  }
  if (step.id === "karte") return { ...step, blick: true };
  if (step.id === "themen" && p.themen.length > 0) {
    const names = p.themen.length > 4
      ? `${p.themen.slice(0, 3).join(", ")} und ${p.themen.length - 3} weitere`
      : aufzaehlung(p.themen);
    return {
      ...step, route: "/topics", anchor: undefined, blick: true,
      text: `Hier liegt, was du verfolgst: ${names}. Bei neuen Beschlüssen dazu melde ich mich.`,
    };
  }
  return step;
}

const STEPS: TourStep[] = [
  {
    id: "willkommen", route: "/dashboard", anchor: "erste-schritte", pose: "wave",
    title: "Moin, ich bin Lotti!",
    text: "Ich lotse dich einmal durch Ratslotse — dauert keine Minute. Diese Checkliste hakt nebenbei ab, was du schon entdeckt hast.",
  },
  // Vorher stand hier die Station „Das Ratsinfo" auf dem Anker „nav-ratsinfo".
  // Den Punkt gibt es seit dem Fragen/Suche-Split (#455) nicht mehr — der Anker
  // wanderte mit und ließ Lotti „hier liegen alle Beschlüsse" sagen, während
  // der Spotlight auf „Fragen" stand. Jetzt zeigt die Station auf das, was
  // dort wirklich steht, und das Ratsinfo erklären die Stationen danach.
  {
    id: "fragen", route: "/dashboard", anchor: "nav-fragen", pose: "point",
    title: "Frag den Rat",
    text: "Das Herzstück: Stell deine Frage in eigenen Worten — ich lese die Beschlüsse und antworte mit Quellen.",
  },
  {
    id: "question-beispiel", route: "/fragen", pose: "celebrate",
    marks: ["frag"],
    demo: true,
    title: "So sieht eine Antwort aus",
    // Ankerlos: Die Beispiel-Antwort IST der Inhalt dieser Station — sie steht
    // mittig auf der abgedunkelten Fragen-Seite, ohne auf ein Bedienelement zu
    // zeigen. So bleibt Platz für die Demo, auch auf dem Handy.
    text: "Jede Antwort basiert auf echten Beschlüssen. Die Quellen führen dich zum Original. Du kannst im selben Gespräch nachfragen.",
  },
  {
    id: "suche", route: "/council?tab=decisions", anchor: "beschluss-suche", pose: "search",
    marks: ["beschluesse"],
    title: "Beschlüsse durchsuchen",
    // Ohne Wegbeschreibung: Der frühere Tipp „die Taste / springt hierher" ist
    // auf dem Handy nicht ausführbar — die Tour läuft aber in der App wie im
    // Browser. Ein Nav-Label ginge auch nicht: Am Rechner steht „Suche" in der
    // Sidebar, auf dem Handy wohnt sie hinter „Mehr". Also nur, was überall gilt.
    text: "Volltextsuche über alle Beschlüsse — eingrenzen lässt sich nach Ergebnis, Themenfeld, Ausschuss und Zeitraum.",
  },
  // Analyse und Stadtkarte gehören zur „Erste Schritte"-Liste, kamen in der
  // Tour aber gar nicht vor — wer sie durchlief, blieb trotzdem bei 1/5 stehen.
  // Beide ohne Anker: Sie stehen nur in der Desktop-Sidebar, ein Anker darauf
  // würde mobil ins Leere greifen und den Schritt überspringen. Stattdessen
  // zeigt die Tour die Seite selbst, Lotti erklärt mittig davor.
  {
    id: "analyse", route: "/council?tab=analysis", pose: "point",
    marks: ["analyse"],
    title: "Zahlen zum Rat",
    text: "Die Analyse zeigt, wer Anträge stellt, wie oft der Rat uneinig ist und welche Summen in den Beschlüssen stehen.",
  },
  {
    id: "karte", route: "/karte", pose: "search",
    marks: ["karten"],
    title: "Die Stadtkarte",
    text: "Beschlüsse an ihrem Ort: Von der Stadt ins Viertel bis zum Vorhaben — Pläne, Sperrungen und Themen als Ebenen auf einer Karte. Tipp auf ein Viertel oder zoom hinein, um es genauer anzusehen.",
  },
  {
    // Ohne Route: Der Anker steht in Sidebar bzw. Tab-Bar, also auf jeder
    // Seite der App. Der frühere Sprung nach /council?tab=decisions führte
    // nur zurück auf die Suche, die zwei Stationen vorher schon dran war.
    id: "themen", anchor: "nav-themen", pose: "point",
    title: "Deine Themen",
    text: "Lege Suchbegriffe an, die dich interessieren — bei neuen Beschlüssen dazu melde ich mich per E-Mail.",
  },
  {
    id: "fertig", pose: "celebrate",
    title: "Leinen los!",
    text: "Das war’s schon. Alles Weitere zeigt dir die Karte „Erste Schritte“ auf der Seite „Heute“ — oder du legst direkt mit deiner ersten Frage los.",
  },
];

/* --- Beispiel-Antwort in der Frag-den-Rat-Station ------------------------ */

const DEMO_FRAGE = "Was wurde zum Radverkehr beschlossen?";
const DEMO_ANTWORT =
  "Der Rat hat den Radverkehrsplan fortgeschrieben und mehrere Fahrradstraßen beschlossen.";
const DEMO_QUELLE = "Stadtrat · Radverkehrsplan";

/**
 * Die Frage tippt sich, Lotti sucht, die Antwort steht mit Fußnote und Quelle
 * da — damit man sieht, was herauskommt, bevor man selbst tippt. Bewusst ohne
 * API-Aufruf: Die Tour läuft auch, wenn gerade nichts erreichbar ist, und
 * niemand wartet in einer Erklärung auf ein Modell. Als Demo gekennzeichnet,
 * damit der Beispielsatz nicht als heutiger Beschlussstand gelesen wird.
 * `min-h` reserviert die Endhöhe: Die Station ist ankerlos zentriert, die
 * Karte würde sonst beim Erscheinen der Antwort nachrücken.
 */
function TourQaDemo() {
  const [typed, setTyped] = useState("");
  const [phase, setPhase] = useState<"typing" | "thinking" | "done">("typing");

  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setTyped(DEMO_FRAGE);
      setPhase("done");
    }
  }, []);

  useEffect(() => {
    if (phase !== "typing") return;
    if (typed.length >= DEMO_FRAGE.length) {
      const t = setTimeout(() => setPhase("thinking"), 350);
      return () => clearTimeout(t);
    }
    // 22 ms je Zeichen, 600 ms „sucht": Bis 10/2026 dauerte das Beispiel
    // 3,5 s, und wer schneller weiterklickte, sah nie eine Antwort (OE-09).
    const t = setTimeout(() => setTyped(DEMO_FRAGE.slice(0, typed.length + 1)), 22);
    return () => clearTimeout(t);
  }, [phase, typed]);

  useEffect(() => {
    if (phase !== "thinking") return;
    const t = setTimeout(() => setPhase("done"), 600);
    return () => clearTimeout(t);
  }, [phase]);

  return (
    // min-h = die gemessene Endhöhe: Ohne sie wüchse die Karte, während die
    // Antwort erscheint, und rückte beim Zentrieren sichtbar nach oben.
    <div className="mt-3 min-h-[200px] rounded-xl border border-border bg-muted/40 p-3">
      <p className="font-mono text-[9px] font-semibold uppercase tracking-[0.11em] text-muted-foreground">
        Beispiel
      </p>
      <div className="mt-1.5 flex items-start gap-1.5 rounded-lg border border-input bg-background px-2 py-1.5">
        <Sparkles className="mt-0.5 h-3.5 w-3.5 shrink-0 text-signal-ink" aria-hidden />
        {/* Nicht abschneiden: Im 360-px-Fenster passt die Frage sonst nur bis
            „…zum Radverkehr be…" — ausgerechnet die Frage soll man lesen. */}
        <span className="text-xs leading-snug text-foreground">
          {typed}
          {phase === "typing" && <span className="ml-0.5 inline-block h-3 w-0.5 animate-pulse bg-primary align-middle" />}
        </span>
      </div>
      {phase === "thinking" && (
        <p className="mt-2.5 text-xs text-muted-foreground">Beschlüsse werden durchsucht …</p>
      )}
      {phase === "done" && (
        <>
          <p className="mt-2.5 rounded-lg rounded-tl-sm border border-border bg-background p-2 text-xs leading-relaxed text-foreground">
            {DEMO_ANTWORT}{" "}
            <span className="ml-0.5 inline-flex h-4 w-4 items-center justify-center rounded bg-primary/10 align-text-bottom font-mono text-[10px] font-bold text-primary">
              1
            </span>
          </p>
          <p className="mt-1.5 flex items-center gap-1.5 text-[11px] text-primary">
            <span className="inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-primary/10 font-mono text-[10px] font-bold">
              1
            </span>
            <span className="truncate">{DEMO_QUELLE}</span>
          </p>
        </>
      )}
    </div>
  );
}

const SEEN_KEY = "ratslotse:tour-seen";
/** Hat dieses Gerät die Tour schon einmal beendet? Die Einladung nach der
 *  Einrichtung fragt das, bevor sie ein zweites Mal einlädt. */
export function tourGesehen(): boolean {
  try { return localStorage.getItem(SEEN_KEY) === "1"; } catch { return false; }
}
/** Signal „Tour startet" — auch der Hinweis-Slot hört mit und klappt auf,
 *  damit die Tour ihre Anker (z. B. „Erste Schritte") sichtbar vorfindet. */
export const TOUR_START_EVENT = "ratslotse:start-tour";
const START_EVENT = TOUR_START_EVENT;

/** Tour von außen starten (Button in „Erste Schritte“). */
export function startGuidedTour() {
  window.dispatchEvent(new Event(START_EVENT));
}

type Rect = { top: number; left: number; width: number; height: number };

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

/** Erstes SICHTBARES Element mit diesem data-tour-Wert (Sidebar vs. Bottom-Nav). */
function findAnchor(name: string): HTMLElement | null {
  return (
    Array.from(document.querySelectorAll<HTMLElement>(`[data-tour="${name}"]`)).find(
      (el) => el.offsetParent !== null,
    ) ?? null
  );
}

/** Pfad gleich + alle in der Step-Route geforderten Query-Params gesetzt? */
function routeMatches(route: string): boolean {
  const [path, qs] = route.split("?");
  if (window.location.pathname !== path) return false;
  const cur = new URLSearchParams(window.location.search);
  const want = new URLSearchParams(qs ?? "");
  for (const [k, v] of want.entries()) if (cur.get(k) !== v) return false;
  return true;
}

/** Nach einem Seitenwechsel warten, bis die Zielseite steht: Route angekommen,
 *  keine Skelette mehr (`aria-busy`). Vorher stand Lottis Karte schon da,
 *  während darunter noch Inhalte nachrückten und aufploppten (Tim 08.11.2026).
 *  Gedeckelt — eine langsame Seite hält die Tour nicht auf. */
async function settle(route: string, cancelled: () => boolean) {
  const routeBis = Date.now() + 3000;
  while (!cancelled() && !routeMatches(route) && Date.now() < routeBis) await sleep(60);
  const ladenBis = Date.now() + 1500;
  while (!cancelled() && Date.now() < ladenBis && document.querySelector('[aria-busy="true"]')) await sleep(80);
  await sleep(140);
}

/** Der Menüpunkt der aktuellen Seite, als Kopie über der Abdunkelung. */
type NavLight = {
  /** The frame, and where the item itself lies inside it. */
  frame: { top: number; left: number; width: number; height: number; borderRadius: string };
  item: { top: number; left: number; width: number; height: number };
  html: string; fresh: boolean;
};

/** The frame around a menu item. A tab of the bottom bar has square corners and
 *  reaches the edge of the window: a ring around all of it lost its right and
 *  lower side on "Mehr" (Tim, 02.01.2027). There the frame lies inside the tab. */
function navFrame(el: HTMLElement): Pick<NavLight, "frame" | "item"> {
  const r = el.getBoundingClientRect();
  const radius = getComputedStyle(el).borderRadius;
  const square = !parseFloat(radius);
  const inset = square ? 4 : 0;
  return {
    frame: {
      top: r.top + inset, left: r.left + inset, width: r.width - inset * 2, height: r.height - inset * 2,
      borderRadius: square ? "14px" : radius,
    },
    item: { top: -inset, left: -inset, width: r.width, height: r.height },
  };
}

function toRect(el: HTMLElement): Rect {
  const r = el.getBoundingClientRect();
  const pad = 8;
  return { top: r.top - pad, left: r.left - pad, width: r.width + pad * 2, height: r.height + pad * 2 };
}

export function GuidedTour() {
  const router = useRouter();
  const { state: onboarding, markSteps } = useOnboarding();
  const [stepIndex, setStepIndex] = useState(-1);
  const [rect, setRect] = useState<Rect | null>(null);
  const [ready, setReady] = useState(false);
  const cardRef = useRef<HTMLDivElement>(null);
  const [cardPos, setCardPos] = useState<{ top: number; left: number } | null>(null);
  // Beim Weiterschalten blendet die Karte erst aus, dann wechselt der Inhalt —
  // vorher sprang der neue Text in die alte Karte, bevor sie verschwand.
  const [leaving, setLeaving] = useState(false);
  const leavingRef = useRef(false);
  const [navLight, setNavLight] = useState<NavLight | null>(null);
  const lastNavKey = useRef<string | null>(null);

  const active = stepIndex >= 0;
  // Solange die Tour läuft, gibt es keinen Lotti-Knopf daneben: Sie ist selbst
  // Lottis Führung, und der Knopf läge unter ihrer Abdunkelung (lib/vollbild.ts).
  useVollbildMelden("tour", active);
  // Nur geladen, solange die Tour läuft (sie hängt in der App-Hülle). Fehlt
  // eines davon noch, zeigt die Station die allgemeine Fassung.
  const themenAbfrage = useQuery({
    queryKey: ["topics"],
    queryFn: () => api.get<{ name: string }[]>("/topics"),
    enabled: active,
  });
  const orte = useOrtsbereiche(active);
  const konto = useMemo<Persoenlich>(() => {
    const themen = themenAbfrage.data ?? [];
    const viertel = gewaehlteOrtsbereiche(themen, orte.data ?? []);
    const viertelNamen = new Set(viertel.map((o) => o.name.toLowerCase()));
    return {
      viertel: viertel[0] ? { id: viertel[0].place_id, name: viertel[0].name } : null,
      themen: [...themen.filter((t) => !viertelNamen.has(t.name.toLowerCase())),
        ...themen.filter((t) => viertelNamen.has(t.name.toLowerCase()))].map((t) => t.name),
    };
  }, [themenAbfrage.data, orte.data]);
  const step = active ? persoenlich(STEPS[stepIndex], konto) : null;
  const isLast = stepIndex === STEPS.length - 1;

  // Der Schritt überlebt das Neuladen (sessionStorage, nur dieser Tab): Bis
  // 10/2026 endete die Tour dabei stumm — man stand auf einer Seite der Tour,
  // ohne Tour und ohne Hinweis, wie es weitergeht.
  useEffect(() => {
    try {
      const roh = sessionStorage.getItem(TOUR_STEP_KEY);
      const n = roh === null ? -1 : Number(roh);
      if (Number.isInteger(n) && n >= 0 && n < STEPS.length) setStepIndex(n);
    } catch { /* gesperrter Speicher: dann eben ohne */ }
  }, []);
  useEffect(() => {
    try {
      if (stepIndex >= 0) sessionStorage.setItem(TOUR_STEP_KEY, String(stepIndex));
      else sessionStorage.removeItem(TOUR_STEP_KEY);
    } catch { /* egal */ }
  }, [stepIndex]);

  const end = useCallback(() => {
    setStepIndex(-1);
    setRect(null);
    setReady(false);
    setNavLight(null);
    lastNavKey.current = null;
    try { localStorage.setItem(SEEN_KEY, "1"); } catch { /* ignore */ }
  }, []);

  const go = useCallback((delta: number) => {
    if (leavingRef.current) return;
    leavingRef.current = true;
    setLeaving(true);
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    window.setTimeout(() => {
      setStepIndex((i) => Math.min(Math.max(i + delta, 0), STEPS.length - 1));
    }, reduce ? 0 : 170);
  }, []);
  const next = useCallback(() => go(1), [go]);
  const prev = useCallback(() => go(-1), [go]);

  const finishToQa = useCallback(() => {
    reportBadgeEvent("tour"); // RL-U12: Kompass — nur beim echten Durchlauf
    meldeTour("beendet");     // nur der echte Durchlauf, nicht das Wegklicken
    end();
    router.push("/fragen");
  }, [end, router]);

  // Start-Event von außen.
  useEffect(() => {
    const onStart = () => setStepIndex(0);
    window.addEventListener(START_EVENT, onStart);
    return () => window.removeEventListener(START_EVENT, onStart);
  }, []);

  // Vorgeführte Bereiche in der „Erste Schritte"-Leiste abhaken. Beim Anzeigen
  // des Schritts, nicht erst am Ende: Wer die Tour vorzeitig verlässt, hat das
  // Gesehene trotzdem gesehen. Nur wirklich neue Schritte melden, sonst
  // schickt jeder Tour-Durchlauf dieselben Mutationen erneut los.
  const marked = useRef<Set<string>>(new Set());
  useEffect(() => {
    if (!active || !step?.marks) return;
    const fresh = step.marks.filter((id) => !onboarding.steps.includes(id) && !marked.current.has(id));
    if (!fresh.length) return;
    fresh.forEach((id) => marked.current.add(id));
    markSteps(fresh);
    // markSteps ist eine react-query-Mutation (stabil genug); der Ref verhindert
    // Doppelmeldungen, solange die Server-Antwort noch unterwegs ist.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active, stepIndex, onboarding.steps]);

  // Pro Schritt: ggf. navigieren, Anker abwarten, hinscrollen, vermessen.
  useEffect(() => {
    if (!active || !step) return;
    let cancelled = false;
    setReady(false);
    setCardPos(null); // keine Position vom vorigen Schritt weiterverwenden
    leavingRef.current = false;
    setLeaving(false);
    const navigiert = !!step.route && !routeMatches(step.route);
    // Beim Seitenwechsel schließt sich das Spotlight-Loch erst (die Seite
    // darunter wechselt gerade) und öffnet sich am neuen Ziel. Auf derselben
    // Seite gleitet es direkt von Anker zu Anker.
    if (navigiert) { setRect(null); setNavLight(null); }

    (async () => {
      if (navigiert) {
        router.push(step.route!);
        await settle(step.route!, () => cancelled);
        if (cancelled) return;
      }
      if (!step.anchor) {
        if (!cancelled) { setRect(null); setReady(true); }
        return;
      }
      // Nach einem Routenwechsel braucht die Zielseite einen Moment.
      const deadline = Date.now() + 4000;
      let el: HTMLElement | null = null;
      while (!cancelled && Date.now() < deadline) {
        el = findAnchor(step.anchor);
        if (el) break;
        await sleep(120);
      }
      if (cancelled) return;
      // Anker nicht da (z. B. die „Erste Schritte"-Karte, die nach dem letzten
      // Haken verschwindet — die Tour lässt sich aber weiter über ⌘K starten):
      // Station trotzdem zeigen, mittig wie das Finale. Vorher wurde sie
      // übersprungen, was den Text verschluckte und die Tour nach vier
      // Sekunden Dunkelheit weiterspringen ließ.
      if (!el) { setRect(null); setReady(true); return; }
      const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      el.scrollIntoView({ block: "center", behavior: reduce ? "auto" : "smooth" });
      await sleep(reduce ? 60 : 380);
      if (cancelled) return;
      setRect(toRect(el));
      setReady(true);
    })();

    return () => { cancelled = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stepIndex, active]);

  // Ins eigene Viertel: erst steht die ganze Stadt da, dann fliegt die Karte
  // hinein (`stadt-karte.tsx` fliegt bei jedem Wechsel des Viertels). Direkt
  // mit `?ort=` geöffnet stünde sie schon gezoomt da, und man sähe nicht, WO
  // das Viertel liegt.
  useEffect(() => {
    if (!active || !ready || !step?.zoomZu) return;
    const ziel = step.zoomZu;
    const t = setTimeout(() => {
      if (!routeMatches(ziel)) router.replace(ziel, { scroll: false });
    }, 1200);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active, ready, stepIndex, step?.zoomZu]);

  // Spotlight folgt bei Scroll/Resize.
  useEffect(() => {
    if (!active || !ready || !step?.anchor) return;
    const update = () => {
      const el = findAnchor(step.anchor!);
      if (el) setRect(toRect(el));
    };
    window.addEventListener("scroll", update, true);
    window.addEventListener("resize", update);
    return () => {
      window.removeEventListener("scroll", update, true);
      window.removeEventListener("resize", update);
    };
  }, [active, ready, step]);

  // Wohin die Tour gewechselt ist, steht in der Navigation: Der Menüpunkt der
  // Seite liegt als Kopie über der Abdunkelung und leuchtet beim Wechsel
  // einmal auf (Tim 08.11.2026: „dass man weiß, wo man das später
  // wiederfindet"). Eine Kopie, weil das Original im Stapel der Seitenleiste
  // steckt und nicht über die Tour gehoben werden kann.
  useEffect(() => {
    if (!active || !ready || !step) return;
    // Zeigt der Schritt selbst auf einen Menüpunkt, steht der schon im Licht.
    if (step.anchor?.startsWith("nav-")) { setNavLight(null); return; }
    const el = Array.from(document.querySelectorAll<HTMLElement>('nav [aria-current="page"]'))
      // Not inside the page: a pager marks its current page the same way.
      .find((e) => e.offsetParent !== null && !e.closest("main"));
    if (!el) { setNavLight(null); return; }
    const kopie = el.cloneNode(true) as HTMLElement;
    kopie.removeAttribute("id");
    kopie.querySelectorAll("[id]").forEach((n) => n.removeAttribute("id"));
    const key = el.getAttribute("href") ?? el.textContent ?? "";
    setNavLight({
      ...navFrame(el), html: kopie.outerHTML,
      fresh: key !== lastNavKey.current,
    });
    lastNavKey.current = key;
    // The bottom bar moves when the browser shows or hides its own.
    const follow = () => setNavLight((n) => n && { ...n, ...navFrame(el) });
    window.addEventListener("resize", follow);
    return () => window.removeEventListener("resize", follow);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active, ready, stepIndex]);

  // Karte positionieren: unterm Ziel, sonst darüber; horizontal geklemmt.
  // Der ankerlose Fall (Finale) wird rein per CSS zentriert — kein Messen nötig.
  useLayoutEffect(() => {
    if (!ready || !rect) return;
    const card = cardRef.current;
    if (!card) return;
    const vw = window.innerWidth;
    // Above the bottom bar: it says where one is, the card must not cover it.
    const bar = document.querySelector<HTMLElement>("[data-tab-bar]");
    const vh = bar?.offsetHeight ? bar.getBoundingClientRect().top : window.innerHeight;
    const cw = card.offsetWidth;
    const ch = card.offsetHeight;
    const below = rect.top + rect.height + 12;
    const top = below + ch + 12 <= vh ? below : Math.max(12, rect.top - ch - 12);
    const left = Math.min(Math.max(12, rect.left + rect.width / 2 - cw / 2), Math.max(12, vw - cw - 12));
    setCardPos({ top, left });
  }, [ready, rect, stepIndex]);

  // Fokus auf die Karte, Tastatur-Bedienung.
  useEffect(() => {
    if (!ready) return;
    cardRef.current?.focus();
  }, [ready, stepIndex]);

  useEffect(() => {
    if (!active) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") { e.preventDefault(); end(); }
      else if (e.key === "ArrowRight" && !isLast) { e.preventDefault(); next(); }
      else if (e.key === "ArrowLeft") { e.preventDefault(); prev(); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [active, isLast, end, next, prev]);

  if (!active || !step) return null;

  return (
    <div className="fixed inset-0 z-[70]" role="dialog" aria-modal="true" aria-label={`Tour: ${step.title}`}>
      {/* Abdunkelung mit Spotlight-Loch. EIN Element für alle Schritte: Ohne
          Ziel schrumpft das Loch auf die Mitte, statt dass ein zweites Element
          hart einspringt — so blendet die Tour zwischen Seiten über, statt zu
          schneiden. `blick` (die Seite ist der Inhalt) dunkelt nur leicht ab. */}
      <div
        className="pointer-events-none fixed rounded-xl transition-[top,left,width,height,box-shadow] duration-500 ease-in-out-strong motion-reduce:transition-none"
        style={{
          ...(rect ?? { top: window.innerHeight / 2, left: window.innerWidth / 2, width: 0, height: 0 }),
          boxShadow: `0 0 0 9999px hsl(213 60% 5% / ${!rect && step.blick ? 0.3 : 0.62})`,
        }}
        aria-hidden
      />

      {navLight && (
        <div
          aria-hidden
          className={cn("pointer-events-none fixed overflow-hidden bg-card", navLight.fresh ? "tour-nav-glow" : "tour-nav-ring")}
          style={navLight.frame}
        >
          {/* `w-full`: „Mehr" is a button, and unlike a link it shrinks to its content. */}
          <div className="absolute [&>*]:h-full [&>*]:w-full" style={navLight.item}
            dangerouslySetInnerHTML={{ __html: navLight.html }} />
        </div>
      )}

      <div
        ref={cardRef}
        tabIndex={-1}
        // Ankerlos (Finale): über ein Grid zentriert — bewusst ohne Transform,
        // damit kein Compositing-Versatz entsteht. Mit Anker: gemessene Position.
        // `blick`: unten, damit die Mitte der Seite frei bleibt — am Telefon
        // über der Tab-Leiste, denn dort leuchtet, wo man gerade ist.
        className={cn(
          rect ? "fixed w-[min(92vw,360px)] outline-none"
            : step.blick ? "fixed inset-x-0 bottom-0 grid place-items-center p-4 pb-[calc(var(--tab-bar)+0.75rem)] outline-none desk:pb-4"
              : "fixed inset-0 grid place-items-center p-4 outline-none",
          // Aus- und Einblenden statt Springen: unsichtbar, solange der Schritt
          // noch lädt oder die Karte gerade geht.
          "transition-opacity duration-200 ease-out motion-reduce:transition-none",
          ready && !leaving ? "opacity-100" : "pointer-events-none opacity-0",
        )}
        style={rect ? (cardPos ? { top: cardPos.top, left: cardPos.left } : { visibility: "hidden", top: 0, left: 0 })
          : { "--tab-bar": TABLEISTE_HOEHE } as React.CSSProperties}
      >
        <div className={rect ? "flex items-end gap-2" : "flex w-[min(92vw,360px)] items-end gap-2"}>
          <Mascot pose={step.pose} className="h-16 w-16 shrink-0 drop-shadow-lg" />
          {/* In the dark the card colour is the colour of the page behind it, and
              a shadow does not show (Tim, 02.01.2027): so one step lighter, with
              an edge in the primary colour. */}
          <div className="relative min-w-0 flex-1 rounded-2xl rounded-bl-sm border border-primary/40 bg-card p-4 shadow-[0_16px_48px_-8px_rgb(0_0_0/0.55)] dark:border-primary/60 dark:bg-[hsl(211_38%_22%)]">
            <button
              type="button"
              onClick={end}
              aria-label="Tour beenden"
              className="absolute right-2 top-2 rounded-md p-1 text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
            >
              <X className="h-4 w-4" />
            </button>
            <p className="pr-6 font-display text-base font-bold text-foreground">{step.title}</p>
            <p className="mt-1 text-sm leading-relaxed text-muted-foreground dark:text-foreground/85">{step.text}</p>
            {step.demo && <TourQaDemo key={step.id} />}
            <div className="mt-3.5 flex flex-wrap items-center justify-end gap-x-2 gap-y-2">
              <div className="mr-auto flex items-center gap-1" aria-label={`Schritt ${stepIndex + 1} von ${STEPS.length}`}>
                {STEPS.map((s, i) => (
                  <span
                    key={s.id}
                    className={`h-1.5 rounded-full transition-[width,background-color] duration-200 ease-out-strong ${i === stepIndex ? "w-4 bg-primary" : "w-1.5 bg-muted-foreground/30"}`}
                  />
                ))}
              </div>
              <div className="flex items-center gap-1.5">
                {stepIndex > 0 && (
                  <Button variant="ghost" size="sm" onClick={prev}>
                    Zurück
                  </Button>
                )}
                {isLast ? (
                  <Button size="sm" onClick={finishToQa}>Erste Frage stellen</Button>
                ) : (
                  <Button size="sm" onClick={next}>Weiter</Button>
                )}
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
