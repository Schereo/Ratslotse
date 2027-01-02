"use client";

import { Suspense, useState, useEffect, useRef } from "react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import {
  Home, Tags, Search, Settings, LogOut, UserCircle, ChevronRight,
  CalendarDays, BarChart3, Trophy, Sparkles, Command,
  MoreHorizontal, MessageCircle, Bookmark, Euro, Bell, MapPinned, LifeBuoy, Wrench, NotebookPen,
  Landmark, Route,
} from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { UNREAD_HITS } from "@/lib/unread-hits";
import { vertrag } from "@/lib/vertrag";
import { useAuth } from "@/lib/auth";
import { useFeature } from "@/lib/features";
import { LANDING_HREF } from "@/components/landing-redirect";
import { darfAdmin, darfWerkzeuge } from "@/lib/rechte";
import { Brand, BrandMark } from "@/components/brand";
import { Eiszapfen } from "@/components/weihnachten";
import { MarkerKugeln, RubrikGirlande } from "@/components/festtagsschmuck";
import { FeedbackButton, openFeedback } from "@/components/feedback";
import { LottiThemeSwitch } from "@/components/theme-switch";
import { cn, pfad } from "@/lib/utils";
import { openCommandPalette } from "@/components/command-palette";
import { useGleitMarker, GleitMarker } from "@/components/gleit-marker";
import { karteHref } from "@/lib/routes";
import { abmeldenMerken } from "@/lib/abmelden";
import type { Topic } from "@/lib/types";
import { TABLEISTE_HOEHE } from "@/lib/tableiste";
import { useModalFocus } from "@/lib/use-modal-focus";
import { activeAnalysisSection, analysisSections } from "@/lib/analysis-nav";
import { ANALYSIS_ICONS } from "@/components/analyse-icons";
import { featureAktiv, useAppConfig, useKnownFeature } from "@/lib/features";
import { COUNCIL_TOOLS, type CouncilTool } from "@/lib/werkzeuge";
import type { BudgetStage } from "@/components/haushalt/nav-stages";
import { useFollowingCounts } from "@/components/following/counts";
import { FOLLOWING_SECTIONS, followingSection, type FollowingKey } from "@/lib/following";

/** Wohin „Mein Viertel" führt: auf den eigenen Stadtteil, wenn einer gewählt
 *  ist (Tims Entscheidung 5, STADTKARTE-PLAN.md), sonst auf die Stadt-Stufe.
 *
 *  Welches Thema ein Stadtteil ist, sagt der Server (`place_id` an jedem
 *  Thema). Bis 11/2026 rechnete die Navigation das selbst und holte dafür auf
 *  jeder Seite die ganze Viertel-Übersicht (`/districts/projects`) — als
 *  dritte Stufe im Wasserfall, weil sie erst nach `/app-config` startete.
 *  Bei mehreren Stadtteil-Themen gilt wie bisher der im Alphabet erste. */
function useViertelZiel(an: boolean): string {
  const { user } = useAuth();
  // Bewusst NICHT am Schalter: Die Themenliste startet so gleich mit der
  // Hülle statt erst nach `/app-config`. Derselbe Schlüssel wie „Meine Themen".
  const topics = useQuery({ queryKey: ["topics"], queryFn: () => api.get<Topic[]>("/topics"), enabled: !!user });
  let ort: { name: string; place_id: string } | null = null;
  if (an) {
    for (const t of topics.data ?? []) {
      if (t.place_id && (!ort || t.name.toLowerCase() < ort.name.toLowerCase())) ort = { name: t.name, place_id: t.place_id };
    }
  }
  return karteHref(ort?.place_id ?? null);
}

// `tour` markiert Elemente als Anker für die Lotti-Tour (components/tour.tsx);
// Sidebar und Bottom-Nav tragen denselben Wert — die Tour nimmt das sichtbare.
type Item = { href: string; label: string; icon: typeof Home; tour?: string };

// Höhe von Tab- und Kopfleiste: Die eine Quelle steht in lib/tableiste.ts
// (ohne Abhängigkeiten, damit ein Import der Zahl nicht die ganze Navigation
// mitbringt). Hier weitergereicht für die bestehenden Importe.
export { TABLEISTE_HOEHE, KOPFLEISTE_HOEHE } from "@/lib/tableiste";

/** RL-903: Zahl ungesehener Themen-Treffer — der Orange-Zähler an
 *  „Meine Themen". Ruhig gepollt (60 s), 0 blendet aus. */
function useUnreadTopicHits(): number {
  const { data } = useQuery(UNREAD_HITS);
  return data?.total ?? 0;
}

/** Zahl offener Feedback-Einträge — dasselbe Zeichen wie bei „Meine Themen",
 *  nur an „Admin". Läuft ausschließlich für Admins: Der Endpunkt verlangt die
 *  Rolle, für alle anderen wäre die Abfrage ein garantierter 403.
 *
 *  Das Admin-Panel liest dieselbe Abfrage für seine Reiter „Menschen" und
 *  „Feedback". Bis 09/2026 stand die Zahl NUR in der Seitenleiste: Der Klick
 *  darauf führte zur Übersicht, und dort trug kein Reiter sie weiter — wer
 *  nicht wusste, dass sie offenes Feedback zählt, fand nicht heraus, woher
 *  sie kam (Tim, 29.09.2026). */
export function useUnreadFeedback(enabled: boolean): number {
  const { data } = useQuery({
    queryKey: ["admin-feedback-unread"],
    queryFn: () => vertrag.get("/admin/feedback/unread-count"),
    enabled,
    refetchInterval: 60_000,
    staleTime: 30_000,
  });
  return data?.total ?? 0;
}

/** Offene Rückmeldungen als ganzer Satz — für den Hinweis beim Überfahren
 *  und für Screenreader, die sonst nur „Admin 3" vorläsen. */
export const feedbackLabel = (n: number) => `${n} ${n === 1 ? "offene Rückmeldung" : "offene Rückmeldungen"}`;

/** Wohin „Admin" führt: Ist Feedback offen, gleich in dessen Reiter — dorthin,
 *  wo die Zahl sich abarbeiten lässt. Sonst in die Übersicht.
 *
 *  Nicht, wenn man schon im Panel steht: Next löst beim Sprung auf einen Anker
 *  derselben Seite kein `hashchange` aus, das Panel bliebe also stehen, und
 *  der Klick sähe kaputt aus. Dort trägt der Reiter „Menschen" die Zahl. */
const adminHref = (openFeedback: number, pathname: string) =>
  openFeedback > 0 && pathname !== "/admin" ? "/admin#feedback" : "/admin";

export function UnreadBadge({ n, label, className }: { n: number; label?: string; className?: string }) {
  if (n <= 0) return null;
  return (
    // `key` auf der Zahl: Der Zähler wird alle 60 s neu geholt: Springt er von
    // 2 auf 3, montiert React denselben Knoten neu und die Pop-Animation läuft
    // wieder — ohne den Schlüssel liefe sie nur beim allerersten Erscheinen,
    // und genau der Sprung ist die Nachricht.
    <span
      key={n}
      title={label}
      // Festtagsschmuck an der Markierung weicht einem Abzeichen aus (weihnachten.css).
      data-abzeichen=""
      className={cn("animate-pop-in ml-auto inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-signal px-1.5 text-[11px] font-bold tabular-nums text-signal-foreground", className)}
    >
      <span aria-hidden={label ? true : undefined}>{n > 99 ? "99+" : n}</span>
      {label && <span className="sr-only">{label}</span>}
    </span>
  );
}

// Sidebar 2a (RL-201): fünf Hauptziele flach, danach Abschnitt PERSÖNLICH.
// „Stadtkarte" = der bisherige Themen-Tab (Unterscheidung von „Meine Themen").
const MAIN_ITEMS: (Item & { tab?: string })[] = [
  { href: "/dashboard", label: "Heute", icon: Home },
  // Split 12.08.: Fragen ist das Headliner-Feature und steht als eigene
  // Seite VOR der Suche; „Suchen & Fragen" gibt es nicht mehr.
  // Anker hieß bis 12.08. „nav-ratsinfo" — aus der Zeit, als hier „Suchen &
  // Fragen" stand und die Tour das Ratsinfo als Ganzes erklärte. Nach dem
  // Split zeigte die Station „Das Ratsinfo" auf „Fragen"; der Anker heißt
  // jetzt, worauf er zeigt.
  { href: "/fragen", label: "Fragen", icon: Sparkles, tour: "nav-fragen" },
  { href: "/council", label: "Suche", icon: Search, tab: "decisions" },
  { href: "/council?tab=sessions", label: "Sitzungen", icon: CalendarDays, tab: "sessions" },
  // „Stadtkarte" (/council?tab=themen) stand hier bis 09/2026. Die Karte ist
  // in „Mein Viertel" aufgegangen (STADTKARTE-PLAN.md, Schritt 5; Tim:
  // „wir dürfen das Nav nicht bloaten") — der Themen-Tab ist nur noch die
  // Liste und hat keinen eigenen Eintrag mehr.
  { href: "/council?tab=analysis", label: "Analyse", icon: BarChart3, tab: "analysis" },
];

// Design-Serie „Haushalt" (H-01): eigener Bereich in der Sidebar; mobil hängt
// er im „Mehr"-Sheet — die Tab-Bar bleibt fünfteilig (H-05).
//
// Steht NEBEN der Liste statt darin, weil er als Untermenü mit Etappen
// gerendert wird. Seit 12/2026 für alle sichtbar, auch ohne Konto (bis dahin
// Recht `budget`).
const HAUSHALT: Item = { href: "/haushalt", label: "Haushalt", icon: Euro };
// Werkzeuge für die Ratsarbeit (Recht `council_tools`, Tims Wunsch
// 22.11.2026): wie der Haushalt neben der Liste, weil es am Konto hängt.
const WERKZEUGE: Item = { href: "/werkzeuge", label: "Werkzeuge", icon: Wrench };
// „Mein Viertel" (Feature-Schalter `mein-viertel`): die vereinte Stadtkarte
// unter /karte — Stadt, Viertel, Vorhaben. Steht neben der Liste, weil der
// Schalter zur Laufzeit kommt — eine Modul-Konstante kennt ihn nicht. Das
// Ziel trägt den eigenen Stadtteil, sobald einer gewählt ist (s. unten).
const VIERTEL: Item = { href: karteHref(), label: "Mein Viertel", icon: MapPinned };
const PERSONAL: Item = { href: "/topics", label: "Meine Themen", icon: Tags, tour: "nav-themen" };
// Split 28.08.2026: Ausschuss-Abos hingen als Block unter „Meine Themen" und
// bekamen dadurch weder Platz noch einen eigenen Weg dorthin — man musste an
// den Themen vorbeiscrollen. Zwei Arten, dem Rat zu folgen (ein Anliegen vs.
// ein ganzes Gremium), sind jetzt zwei Ziele.
// „Ausschuss-Abos" wie die Seite selbst und das Mehr-Blatt: „Abos" allein
// war neben „Meine Themen" nicht zu unterscheiden (beides sind Abos).
const ABOS: Item = { href: "/abos", label: "Ausschuss-Abos", icon: Bell };
const BOOKMARKS: Item = { href: "/bookmarks", label: "Merkliste", icon: Bookmark };
// Schalter `bescheid`: aus den drei Zeilen darüber wird eine, mit den vier
// Reitern von „Was du verfolgst" als Untermenü (`lib/following.ts`).
const FOLLOWING: Item = { href: "/topics", label: "Was ich verfolge", icon: Bell, tour: "nav-themen" };
const FOLLOWING_ICONS: Record<FollowingKey, typeof Home> = {
  topics: Tags, committees: Landmark, matters: Route, saved: Bookmark,
};
// Seit 12/2026: alle Notizen an einem Ort (Schalter `notizen`) — vorher
// standen sie nur an ihrem Punkt oder Beschluss.
const NOTIZEN: Item = { href: "/notizen", label: "Meine Notizen", icon: NotebookPen };
const QUIZ: Item = { href: "/quiz", label: "Quiz", icon: Trophy };

// Mobile Tab-Bar (Design 9a③): fünf gleichwertige Ziele, kein FAB mehr —
// „Fragen" führt direkt in den KI-Frage-Modus, alles Übrige wohnt in „Mehr".
const FRAGEN_HREF = "/fragen";
const TABS: (Item & { aktiv: (pathname: string, tab: string | null) => boolean })[] = [
  // „Heute" wie in der Seitenleiste — bis 10/2026 hieß derselbe Ort hier
  // „Start", in der Palette „Übersicht" und auf der Startseite „Dashboard".
  { href: "/dashboard", label: "Heute", icon: Home,
    aktiv: (p) => p === "/dashboard" || p.startsWith("/dashboard/") },
  { href: FRAGEN_HREF, label: "Fragen", icon: Sparkles, tour: "nav-fragen",
    aktiv: (p) => p === "/fragen" || p.startsWith("/fragen/") },
  { href: "/council?tab=sessions", label: "Sitzungen", icon: CalendarDays,
    aktiv: (p, t) => (p === "/council" && t === "sessions") || istSitzungsseite(p) },
  { href: "/topics", label: "Themen", icon: Tags, tour: "nav-themen",
    aktiv: (p) => p === "/topics" || p.startsWith("/topics/") },
];
/** Mit `bescheid` führt der letzte Reiter zu allem, was man verfolgt. */
const FOLLOWING_TAB: (typeof TABS)[number] = {
  ...FOLLOWING, label: "Verfolgt", aktiv: (p) => followingSection(p) !== null,
};
/** Sitzung, Mitlesen und die Seite eines Tagesordnungspunkts. */
function istSitzungsseite(p: string): boolean {
  return p.startsWith("/council/sitzung") || p.startsWith("/council/punkt");
}
// Ziele hinter „Mehr" (9a④) — der Tab gilt als aktiv, wenn eine davon offen ist.
const MEHR_AKTIV = (pathname: string, tab: string | null) =>
  // Die Suche wohnt seit dem Split (#455) hier drin — samt ihrer Detailseiten
  // (Beschluss, Person, Thema), die ihr Inneres sind.
  (pathname === "/council" && tab !== "sessions")
  || (pathname.startsWith("/council/") && !istSitzungsseite(pathname))
  || ["/wahlen", "/wahlabend", "/karte", "/viertel", "/abos", "/bookmarks", "/notizen", "/quiz", "/account", "/admin", "/werkzeuge"].some((p) => pathname === p || pathname.startsWith(p + "/"));

// RL-U09: In der App-Hülle sitzt der Lotti-Himmel-Schalter (LottiThemeSwitch)
// nur in der Desktop-Sidebar — mobil läuft die Wahl über Konto →
// „Erscheinungsbild", die Topbar bleibt schlank (Tim, 22.07.).

function SectionHeader({ children, schmuck = false }: { children: React.ReactNode; schmuck?: boolean }) {
  return (
    <p className="flex items-center px-3 pb-1 pt-5 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
      {children}
      {/* Dezember: feine Goldlinie mit drei Kugeln (festtagsschmuck.tsx). */}
      {schmuck && <RubrikGirlande />}
    </p>
  );
}

/** `active` heißt: Man ist in diesem Bereich. `marked` heißt: Diese Zeile
 *  trägt die Fläche. Beides fällt zusammen, solange der Bereich kein
 *  Untermenü hat — sonst wandert die Fläche auf die Unterzeile, und der
 *  Hauptpunkt bleibt nur noch in der Farbe stehen (s. `NavSection`). */
function NavItem({ item, active, marked = active, badge = 0, badgeLabel, onNavigate }: { item: Item; active: boolean; marked?: boolean; badge?: number; badgeLabel?: string; onNavigate?: () => void }) {
  const Icon = item.icon;
  return (
    <Link
      href={item.href}
      onClick={onNavigate}
      data-tour={item.tour}
      data-aktiv={marked ? "true" : undefined}
      aria-current={marked ? "page" : undefined}
      className={cn(
        // Aktiv = Pill (RL-102): Fläche + Farbe, kein Akzent-Balken mehr. Die
        // Fläche zeichnet seit 09/2026 die gleitende Markierung (s. o.); die
        // Klasse hier bleibt als Stand ohne JS stehen und wird vom Marker
        // übernommen, sobald er misst.
        "group relative flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors duration-fluss",
        marked ? "bg-primary/10 text-primary"
          // Im Bereich, aber die Fläche liegt auf einer Unterzeile: nur die
          // Farbe. Bewusst OHNE Hover-Fläche — nach dem Klick auf „Analyse"
          // ruht der Zeiger genau hier, und zwei gefüllte Zeilen
          // untereinander läsen sich als zwei Standorte.
          : active ? "text-primary"
          : "text-muted-foreground hover:bg-accent hover:text-foreground",
      )}
    >
      {/* Das Zeichen rückt beim Überfahren einen halben Schritt vor und steht
          am aktiven Punkt etwas größer — die zwei Pixel sagen „hier geht es
          weiter", ohne dass die Zeile ihren Platz ändert. */}
      <Icon
        className={cn(
          "h-4 w-4 shrink-0 transition-transform duration-fluss ease-out-strong",
          active ? "scale-110" : "group-hover:translate-x-0.5",
        )}
      />
      {item.label}
      <UnreadBadge n={badge} label={badgeLabel} />
    </Link>
  );
}

/* ------------------- Untermenüs der Seitenleiste (11/2026) ------------------- */

type SubItem = {
  key: string; label: string; href: string; icon?: typeof Home;
  /** Wie viele es hier gibt — für Bereiche, deren Reiterleiste am Schreibtisch
   *  entfällt und die ihre Zahlen sonst verlöre. */
  count?: number;
};

/** Ein Navigationspunkt samt seinem Untermenü.
 *
 *  Tims Wunsch 22.11.2026: Wer „Analyse" anklickt, sieht darunter Trends,
 *  Parteien, Personen … — und nur dann. Vier Dinge gehören zu dieser Form:
 *
 *  * **Offen ist es genau so lange, wie man im Bereich ist.** Kein Pfeil zum
 *    Auf- und Zuklappen, kein gemerkter Zustand: Im Ruhezustand ist die
 *    Leiste so kurz wie vorher („wir dürfen das Nav nicht bloaten"), und es
 *    gibt nichts, was man aus Versehen offen stehen lassen könnte.
 *  * **Die Fläche markiert die Unterzeile** — eingerückt, mit einem kleinen
 *    Zeichen davor. Sie ist der Ort, an dem man steht; der Hauptpunkt darüber
 *    behält nur die Farbe. Ohne passende
 *    Unterzeile (die Übersicht des Haushalts, ein Bereichs-Steckbrief) trägt
 *    der Hauptpunkt die Fläche wie jeder andere.
 *  * **Es steht sofort da, ohne Auffahren.** Die naheliegende Bewegung —
 *    die Höhe fährt auf (`Aufklapp`) — verträgt sich nicht mit der gleitenden
 *    Markierung, und beides gemessen am 22.11.2026: Die Unterzeilen hängen
 *    beim Auffahren einen Frame später im Baum als der Rest, die Markierung
 *    fand also kein Ziel, verschwand und sprang dann OHNE Weg auf die Stelle,
 *    an der in dem Moment noch „Mein Viertel" stand. Beim Zufahren bleibt der
 *    alte Inhalt 300 ms stehen — samt seiner aktiven Zeile, die im Baum VOR
 *    dem neuen Ziel liegt; die Markierung blieb auf ihr sitzen und danach an
 *    einer Stelle, an der längst ein anderer Punkt stand. Ohne Auffahren sind
 *    Ziel und Liste im selben Bild fertig, und die Fläche fährt den ganzen
 *    Weg — sie ist die Bewegung, die den Wechsel führt.
 *  * **Nur am Schreibtisch.** Die Seitenleiste gibt es erst ab `desk`; auf
 *    Telefon und iPad führen weiter die Reiterleiste der Analyse und der
 *    Wegweiser des Haushalts.
 */
function NavSection({ item, active, sub, activeKey, badge, onNavigate }: {
  item: Item;
  active: boolean;
  /** Leer = der Bereich hat (noch) kein Untermenü. */
  sub: SubItem[];
  activeKey: string | null;
  badge?: number;
  onNavigate?: () => void;
}) {
  const open = active && sub.length > 0;
  return (
    // Hauptpunkt und Untermenü sind EIN Platz im Stapel der Liste: Die Fuge
    // zwischen beiden ist kleiner als die zwischen zwei Hauptpunkten.
    <div>
      <NavItem item={item} active={active} marked={active && !(open && activeKey)} badge={badge} onNavigate={onNavigate} />
      {open && (
        // Die Führungslinie steht unter der Mitte des Zeichens am Hauptpunkt
        // (12 px Rand + 8 px) und bindet die Unterzeilen sichtbar an ihn —
        // ohne sie hingen sie als lose eingerückte Liste darunter. Sie ist
        // neutral (Rahmenfarbe) und markiert nichts: Den Standort zeigt
        // allein die Fläche (Designsprache: kein Akzent-Balken).
        <div role="group" aria-label={item.label} className="mb-1 ml-2 mt-1 space-y-0.5 border-l border-border pl-[7px]">
          {sub.map((z) => {
            const current = z.key === activeKey;
            const Icon = z.icon;
            return (
              <Link
                key={z.key}
                href={z.href}
                onClick={onNavigate}
                data-aktiv={current ? "true" : undefined}
                aria-current={current ? "page" : undefined}
                className={cn(
                  // Die ZEILE ist eingerückt, nicht nur ihr Text: Die Fläche
                  // beginnt kurz vor dem Zeichen statt am Rand der Leiste. In
                  // der ersten Fassung lief sie über die volle Breite, und
                  // links standen 28 px leeres Blau vor der Schrift (Tim,
                  // 22.11.2026: „relativ viel freier Platz, der trotzdem einen
                  // blauen Hintergrund hat").
                  //
                  // Die Maße sind auf die Namen gerechnet, nicht geschätzt:
                  // Die Liste hat 215 px, „Entscheidung und Mitreden" misst
                  // bei 13 px 169 px. Mit 12,5 px Schrift, 16 px Einzug (die
                  // Führungslinie und ihr Abstand) und schmalem Innenrand
                  // passen alle Namen bis auf einen in EINE Zeile; mit 13 px
                  // und tieferem Einzug brachen drei der vier Etappen um.
                  //
                  // Aktiv wechselt nur die Farbe, nicht das Gewicht: Fettere
                  // Schrift ist breiter, und ein Name, der gerade so passt,
                  // bräche beim Anklicken um — die Liste darunter spränge.
                  //
                  // `items-start`, weil der längste Name weiter umbricht — das
                  // Zeichen gehört dann an die erste Zeile.
                  "group/sub flex items-start gap-1.5 rounded-lg py-1.5 pl-2 pr-1.5 text-[12.5px] leading-snug transition-colors duration-fluss",
                  current ? "bg-primary/10 text-primary" : "text-muted-foreground hover:bg-accent hover:text-foreground",
                )}
              >
                {Icon && (
                  <Icon
                    aria-hidden
                    className={cn(
                      // 1,5 px nach unten: mittig auf der ersten Textzeile
                      // (12,5 px Schrift, Zeilenhöhe ~17 px, Zeichen 14 px).
                      "mt-[1.5px] h-3.5 w-3.5 shrink-0 transition-[color,transform] duration-fluss ease-out-strong",
                      // Das Token ohne Bruch: `text-muted-foreground/NN` nimmt dem
                      // Ton den Kontrast wieder weg (DESIGNSPRACHE § 3,
                      // `tests/test_gedaempfter_text.py` zählt die Stellen).
                      current ? "text-primary" : "text-muted-foreground group-hover/sub:translate-x-0.5 group-hover/sub:text-foreground",
                    )}
                  />
                )}
                {z.label}
                {z.count !== undefined && (
                  <span className={cn("ml-auto text-xs leading-[inherit] tabular-nums", current ? "text-primary" : "text-muted-foreground")}>{z.count}</span>
                )}
              </Link>
            );
          })}
        </div>
      )}
    </div>
  );
}

/** Die Etappen des Haushalts — nachgeladen, sobald jemand den Bereich betritt.
 *
 *  Sie stehen in `wegweiser.tsx`, und der hängt an Schlangenpfad, Lesestand
 *  und siebzehn Symbolen. Die Navigation steht auf JEDER Seite; die Etappen
 *  braucht man erst im Haushalt. Auf den Haushaltsseiten ist der Wegweiser ohnehin geladen.
 *
 *  Der Merkstand liegt außerhalb von React: Next baut die Leiste bei einer
 *  Navigation neu auf (s. `gleit-marker.tsx`), und ohne ihn kämen die Zeilen
 *  bei jedem Schritt im Haushalt einen Wimpernschlag zu spät. */
let budgetStages: BudgetStage[] | null = null;

function useBudgetStages(enabled: boolean): BudgetStage[] | null {
  const [stages, setStages] = useState(budgetStages);
  useEffect(() => {
    if (!enabled || stages) return;
    let alive = true;
    import("@/components/haushalt/nav-stages")
      .then((m) => {
        budgetStages = m.BUDGET_STAGES;
        if (alive) setStages(m.BUDGET_STAGES);
      })
      // Ein Chunk, der nach einem Deploy fehlt: Dann bleibt es beim
      // Hauptpunkt — die Navigation darf daran nicht hängen.
      .catch(() => {});
    return () => { alive = false; };
  }, [enabled, stages]);
  return enabled ? stages : null;
}

/** Das Untermenü der Werkzeuge erscheint erst ab dem ZWEITEN Werkzeug: Eine
 *  einzelne Unterzeile wiederholte nur, was die Übersicht ohnehin zeigt. */
const toolItems = (features: string[] | undefined): SubItem[] => {
  const tools = (COUNCIL_TOOLS as readonly CouncilTool[]).filter((w) => !w.feature || featureAktiv({ features }, w.feature));
  return tools.length >= 2 ? tools.map((w) => ({ key: w.href, label: w.title, href: w.href })) : [];
};

function NavLinksInner({ activeTab, tab, sub, onNavigate }: {
  activeTab: string;
  /** `?tab=` und `?sub=` roh aus der Adresse — für das Untermenü der Analyse. */
  tab: string | null;
  sub: string | null;
  onNavigate?: () => void;
}) {
  const pathname = pfad(usePathname());
  const { user } = useAuth();
  const isActive = (href: string) => pathname === href || pathname.startsWith(href + "/");
  // Die Wahlseiten liegen außerhalb von /council, gehören aber zur Analyse.
  const onCouncil = pathname === "/council" || pathname.startsWith("/council/")
    || WAHL_PFADE.some((p) => pathname === p || pathname.startsWith(p + "/"));
  const unread = useUnreadTopicHits();
  const openFeedback = useUnreadFeedback(darfAdmin(user));
  const viertel = useFeature("mein-viertel");
  const notizen = useFeature("notizen");
  const viertelZiel = useViertelZiel(viertel && !!user);

  // Die Untermenüs: was sie zeigen und welche Zeile der Standort ist.
  const plans = useFeature("plaene");
  const ideas = useFeature("ideen-anderswo");
  const elections = useFeature("wahlabend");
  const analysisItems: SubItem[] = analysisSections({ plans, ideas, elections })
    .map((z) => ({ ...z, icon: ANALYSIS_ICONS[z.key] }));
  const analysisSection = activeAnalysisSection(pathname, tab, sub);
  // Ein Ziel hinter einem abgeschalteten Schalter hat keine Zeile — dann
  // trägt der Hauptpunkt die Fläche.
  const analysisKey = analysisItems.some((z) => z.key === analysisSection) ? analysisSection : null;
  const budgetOpen = isActive("/haushalt");
  const stages = useBudgetStages(budgetOpen);
  const stageKey = stages?.find((e) => e.steps.includes(pathname))?.key ?? null;
  const tools = toolItems(useAppConfig().data?.features);
  const toolKey = tools.find((w) => isActive(w.href))?.key ?? null;
  const following = useKnownFeature("bescheid") ?? false;
  const followingKey = following ? followingSection(pathname) : null;
  const counts = useFollowingCounts(followingKey !== null && !!user);
  const followingItems: SubItem[] = FOLLOWING_SECTIONS.map((z) => ({ ...z, icon: FOLLOWING_ICONS[z.key], count: counts[z.key] }));

  // Der Marker muss neu messen, sobald sich das aktive Ziel ändern KANN — das
  // ist der Pfad plus der ?tab=-Wert (fünf der Punkte zeigen auf /council und
  // unterscheiden sich nur darin) plus alles, was die Liste VERLÄNGERT.
  //
  // Das war bis 09/2026 `user?.role`, weil die Admin-Zeile die einzige
  // rollenabhängige war. Inzwischen kommt die Haushalts-Zeile dazu, und beide
  // hängen an einem RECHT statt an der Rolle (lib/rechte.ts). Die Rolle allein
  // reicht als Schlüssel deshalb nicht mehr: Ein Konto kann mehrere tragen,
  // und `role` nennt nur die stärkste — zwei verschiedene Listenlängen sähen
  // für den Marker gleich aus. Die Rechte nennen genau das, was die Zeilen
  // bestimmt.
  const { gruppeRef, markerRef } = useGleitMarker(
    `${pathname}|${activeTab}|${user?.permissions?.join(",") ?? ""}|${viertel ? "v" : ""}`
    // … und alles, was die Fläche auf eine UNTERZEILE setzt: der Unterreiter
    // der Analyse und die Etappe des Haushalts (die erst nach dem Nachladen
    // feststeht — bis dahin trägt der Hauptpunkt die Fläche).
    + `|${analysisKey ?? ""}|${stageKey ?? ""}|${toolKey ?? ""}|${following ? "b" : ""}${followingKey ?? ""}`, "seitenleiste");

  return (
    <div ref={gruppeRef} className="gleit-gruppe relative flex-1">
      {/* Dezember: zwei Kugeln fahren mit der Markierung (festtagsschmuck.tsx). */}
      <GleitMarker markerRef={markerRef} radius="var(--radius)"><MarkerKugeln /></GleitMarker>
      <nav aria-label="Bereiche" className="space-y-1 px-3">
        {MAIN_ITEMS.map((l) => {
          const active = l.tab ? onCouncil && activeTab === l.tab : isActive(l.href);
          return l.tab === "analysis"
            ? <NavSection key={l.href} item={l} active={active} sub={analysisItems} activeKey={analysisKey} onNavigate={onNavigate} />
            : <NavItem key={l.href} item={l} active={active} onNavigate={onNavigate} />;
        })}
        {viertel && (
          <NavItem item={{ ...VIERTEL, href: viertelZiel }} active={isActive("/karte") || isActive("/viertel")} onNavigate={onNavigate} />
        )}

        {/* Eigene Gruppe seit 11/2026 (Tim, 22.11.): Wer im Rat sitzt, hat
            Haushalt und Werkzeuge als Arbeitsmittel beieinander — vorher
            standen sie als siebter und achter Punkt in einer flachen Reihe mit
            „Heute" und „Fragen".

            Die Überschrift hängt am Recht `council_tools`, NICHT am Haushalt:
            Den sieht seit 12/2026 jede*r, auch ohne Konto. Für alle
            ohne Mandat bliebe „Ratsarbeit" eine Überschrift über einer
            einzigen Zeile, die mit ihrer Arbeit im Rat nichts zu tun hat —
            dort steht der Haushalt wie bisher am Ende der Hauptliste, an
            derselben Stelle, nur ohne Überschrift. */}
        {darfWerkzeuge(user) && <SectionHeader>Ratsarbeit</SectionHeader>}
        <NavSection
          item={HAUSHALT}
          active={isActive("/haushalt")}
          sub={stages ?? []}
          activeKey={stageKey}
          onNavigate={onNavigate}
        />
        {darfWerkzeuge(user) && (
          <NavSection item={WERKZEUGE} active={isActive("/werkzeuge")} sub={tools} activeKey={toolKey} onNavigate={onNavigate} />
        )}

        <SectionHeader schmuck>Persönlich</SectionHeader>
        {following ? (
          <NavSection item={FOLLOWING} active={followingKey !== null} sub={followingItems} activeKey={followingKey} badge={unread} onNavigate={onNavigate} />
        ) : (
          <>
            <NavItem item={PERSONAL} active={isActive("/topics")} badge={unread} onNavigate={onNavigate} />
            <NavItem item={ABOS} active={isActive("/abos")} onNavigate={onNavigate} />
            <NavItem item={BOOKMARKS} active={isActive("/bookmarks")} onNavigate={onNavigate} />
          </>
        )}
        {notizen && user && <NavItem item={NOTIZEN} active={isActive("/notizen")} onNavigate={onNavigate} />}
        <NavItem item={QUIZ} active={isActive("/quiz")} onNavigate={onNavigate} />
        {darfAdmin(user) && (
          <NavItem
            item={{ href: adminHref(openFeedback, pathname), label: "Admin", icon: Settings }}
            active={isActive("/admin")}
            badge={openFeedback}
            badgeLabel={feedbackLabel(openFeedback)}
            onNavigate={onNavigate}
          />
        )}
      </nav>
    </div>
  );
}

/** Welcher der /council-Punkte zu einer Detailseite gehört.
 *
 *  Bis 10/2026 fiel jeder Pfad unter /council/ auf „Suche": Die Seite einer
 *  Sitzung markierte die Suche statt „Sitzungen", ein Personenprofil und „Der
 *  neue Rat" ebenso statt „Analyse" — man sah nicht, wo man war. */
const COUNCIL_DETAIL_BEREICH: [string, string][] = [
  ["/council/sitzung", "sessions"],
  ["/council/punkt", "sessions"],
  // Die Ideen aus anderen Städten sind ein Reiter der Analyse (Tim, 23.09.2026).
  ["/council/ideen", "analysis"],
  ["/council/person", "analysis"],
  ["/council/neuer-rat", "analysis"],
  // Ein Plan der Stadt gehört zum Reiter „Pläne“ der Analyse (Schalter `plaene`).
  ["/council/plan", "analysis"],
  // Die Wahlen erreicht man über die Analyse; seit sie in der App-Hülle
  // liegen, soll die Seitenleiste das auch zeigen (Tims Befund 16.10.2026).
  ["/wahlen", "analysis"],
  ["/wahlabend", "analysis"],
];

const WAHL_PFADE = ["/wahlen", "/wahlabend"];

export function councilBereich(pathname: string, param: string | null): string {
  const treffer = COUNCIL_DETAIL_BEREICH.find(([p]) => pathname === p || pathname.startsWith(p + "/"));
  return treffer ? treffer[1] : param || "decisions";
}

function NavLinksWithParams({ onNavigate }: { onNavigate?: () => void }) {
  const pathname = pfad(usePathname());
  const params = useSearchParams();
  const tab = params.get("tab");
  return <NavLinksInner activeTab={councilBereich(pathname, tab)} tab={tab} sub={params.get("sub")} onNavigate={onNavigate} />;
}

function NavLinks({ onNavigate }: { onNavigate?: () => void }) {
  // useSearchParams must sit under a Suspense boundary; the fallback renders the
  // same nav with the default (decisions) tab so there is no empty flash.
  return (
    <Suspense fallback={<NavLinksInner activeTab="decisions" tab={null} sub={null} onNavigate={onNavigate} />}>
      <NavLinksWithParams onNavigate={onNavigate} />
    </Suspense>
  );
}

function UserFooter({ onNavigate, showTheme = false }: { onNavigate?: () => void; showTheme?: boolean }) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, logout } = useAuth();
  const onLogout = async () => {
    abmeldenMerken();
    await logout();
    router.replace("/login");
  };
  const accountActive = pfad(pathname) === "/account";
  return (
    <div className="border-t border-border p-3">
      <div className="flex items-center justify-between gap-2 pb-2">
        <Link
          href="/account"
          onClick={onNavigate}
          title="Mein Konto"
          className={cn(
            "flex min-w-0 flex-1 items-center gap-2 rounded-md px-2 py-1.5 text-xs transition-colors",
            accountActive ? "bg-primary/10 text-primary" : "text-muted-foreground hover:bg-accent hover:text-foreground",
          )}
        >
          {/* Ein Wort statt nur der Adresse: „Wo bestelle ich die Mails ab?"
              scheiterte bis 10/2026 daran, dass das Konto hier nur als
              abgeschnittene E-Mail-Adresse stand. */}
          <UserCircle className="h-4 w-4 shrink-0" />
          <span className="min-w-0">
            <span className="block truncate text-[13px] font-medium text-foreground">Mein Konto</span>
            <span className="block truncate">{user?.email}</span>
          </span>
        </Link>
        {showTheme && <LottiThemeSwitch />}
      </div>
      <FeedbackButton onNavigate={onNavigate} />
      <button
        onClick={onLogout}
        className="flex w-full items-center gap-3 rounded-md px-3 py-2 text-sm font-medium text-muted-foreground transition-colors duration-fluss hover:bg-accent hover:text-foreground"
      >
        <LogOut className="h-4 w-4" /> Abmelden
      </button>
      <RechtsLinks />
    </div>
  );
}

/** Design 6a③: Die Pflicht-Links wohnen im Sidebar-Fuß (Desktop) bzw. im
 *  „Mehr"-Sheet (mobil, 9a④) — der sticky Seiten-Footer, der auf jeder Seite
 *  mitscrollte, entfällt dafür. */
function RechtsLinks({ zentriert = false }: { zentriert?: boolean }) {
  const link = cn("hover:text-foreground", zentriert && "inline-block py-2");
  return (
    <p className={cn(
      "text-[11px] leading-relaxed text-muted-foreground",
      zentriert ? "border-t border-border/60 pt-2.5 text-center" : "px-3 pb-1 pt-2",
    )}>
      {/* Im Mehr-Blatt maßen die Links 14 px Höhe — `py-2` macht sie
          antippbar, ohne die Zeile optisch dicker zu machen. Hilfe steht dort
          als eigene Zeile darüber. */}
      {!zentriert && <><a href="/hilfe" className={link}>Hilfe</a>{" · "}</>}
      <a href="/impressum" className={link}>Impressum</a>
      {" · "}
      <a href="/datenschutz" className={link}>Datenschutz</a>
      {" · "}
      <a href="/barrierefreiheit" className={link}>Barrierefreiheit</a>
      {" · "}
      <a href="/changelog" className={link}>Changelog</a>
      {" · "}
      {/* Angemeldete werden von „/" aufs Dashboard geschickt — dieser
          Link ist die Fluchttür zur Startseite (Tims Wunsch 12.08.). */}
      <a href={LANDING_HREF} className={link}>Startseite</a>
      {" · "}
      <a href="/docs" className={link}>Technik-Doku</a>
    </p>
  );
}

export function DesktopSidebar() {
  return (
    <aside aria-label="Hauptmenü" className="hidden w-60 shrink-0 flex-col border-r border-border bg-card desk:flex desk:sticky desk:top-0 desk:h-screen desk:self-start desk:overflow-y-auto">
      {/* Design 28a/R5: Hier standen zwei „Suchen" mit derselben Lupe 40 px
          übereinander — die Ghost-Zeile (Befehlspalette) und der Navigations-
          punkt „Suchen & Fragen". Wer die Lupe nahm, landete oft im falschen
          der beiden. Die Palette ist keine Rubrik, sondern ein Werkzeug: sie
          sitzt jetzt als ⌘-Knopf neben dem Logo, die Lupe gehört allein der
          Suche. */}
      <div className="flex items-center gap-2 px-5 pb-2 pt-5">
        <Brand />
        <button
          type="button"
          onClick={() => openCommandPalette("desktop")}
          aria-label="Befehle und Sprünge öffnen (Tastenkürzel ⌘K)"
          title="Befehle & Sprünge — ⌘K"
          className="ml-auto flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-border/70 bg-muted/50 text-muted-foreground transition-[color,background-color,transform] duration-fluss ease-out-strong hover:bg-accent hover:text-foreground active:scale-95"
        >
          <Command className="h-4 w-4" />
        </button>
      </div>
      <NavLinks />
      <UserFooter showTheme />
    </aside>
  );
}

export function MobileTopbar() {
  // Design 9a③: kein Burger mehr — die Hauptziele stehen in der Tab-Bar,
  // Sekundäres im „Mehr"-Sheet. Der Kopf behält nur Logo + Suche.
  return (
    <header className="sticky top-0 z-40 flex items-center gap-3 border-b border-border bg-card/95 px-4 pb-3 pt-[calc(env(safe-area-inset-top)+0.75rem)] backdrop-blur desk:hidden">
      <div className="flex flex-1 items-center gap-2">
        <BrandMark className="h-7 w-7" />
        <span className="font-display text-base font-bold tracking-tight text-foreground">Ratslotse</span>
      </div>
      <button
        type="button"
        onClick={() => openCommandPalette("mobile")}
        aria-label="Suchen und Befehle öffnen"
        className="flex h-9 w-9 items-center justify-center rounded-md text-foreground transition-[color,background-color,transform] duration-fluss ease-out-strong hover:bg-accent active:scale-90"
      >
        <Search className="h-[19px] w-[19px]" />
      </button>
      {/* Die Leiste klebt oben — beim Scrollen läuft Text unter den Zapfen
          durch, deshalb kürzer als an einer festen Kante. */}
      <Eiszapfen laengste={20} />
    </header>
  );
}

export function MobileBottomNav() {
  // useSearchParams (für den ?tab=-Abgleich) verlangt eine Suspense-Grenze;
  // der Fallback rendert dieselbe Leiste ohne Tab-Wissen — kein Leer-Blitz.
  return (
    <Suspense fallback={<BottomNavInner tab={null} />}>
      <BottomNavMitParams />
    </Suspense>
  );
}

function BottomNavMitParams() {
  return <BottomNavInner tab={useSearchParams().get("tab")} />;
}

function BottomNavInner({ tab }: { tab: string | null }) {
  const pathname = pfad(usePathname());
  /** Drei Stände statt eines Schalters: Das Blatt braucht Zeit zum Hinausfahren,
   *  und solange es fährt, muss es noch im Baum stehen. `abgang` ist genau
   *  dieses Fenster — es endet, wenn die Animation meldet, dass sie durch ist. */
  const [mehr, setMehr] = useState<"zu" | "auf" | "abgang">("zu");
  const mehrOffen = mehr !== "zu";
  const schliessen = () => setMehr((v) => (v === "auf" ? "abgang" : v));
  // Seitenwechsel (auch via Tab-Bar unterm Sheet) räumt das Blatt SOFORT weg:
  // Wer navigiert, wartet nicht auf eine Schublade, die er hinter sich lässt.
  useEffect(() => { setMehr("zu"); }, [pathname, tab]);
  // Optik hängt am „auf", nicht am „offen": Sobald geschlossen wird, fährt die
  // Markierung zum echten Tab zurück, während das Blatt hinausgleitet — beides
  // gehört zur selben Handlung und soll gemeinsam laufen.
  const following = useKnownFeature("bescheid") ?? false;
  const tabs = following ? [...TABS.slice(0, -1), FOLLOWING_TAB] : TABS;
  const mehrAktiv = mehr === "auf" || (MEHR_AKTIV(pathname, tab) && !(following && followingSection(pathname)));
  const { gruppeRef, markerRef } = useGleitMarker(`${pathname}|${tab ?? ""}|${mehr}|${following ? "b" : ""}`, "tableiste");
  return (
    <>
      {mehrOffen && (
        <MehrSheet abgang={mehr === "abgang"} onClose={schliessen} onFertig={() => setMehr("zu")} />
      )}
      <nav
        // Echtes Glas statt nur Blur (iOS-Look): halbtransparente Fläche +
        // backdrop-saturate, eine 1-px-Lichtkante innen (simuliert die
        // Kanten-Brechung) und ein weicher Schatten nach oben für Tiefe.
        // Beim offenen „Mehr"-Sheet wird die Fläche deckend (9a④): das Sheet
        // dockt DARUNTER an, Glas würde seine Kante durchscheinen lassen.
        className={cn(
          // Die Safe Area wird GETEILT statt komplett unten angehängt: Sonst
          // sitzt der Inhalt 8 px unter der Oberkante, aber 8 + 20 px über der
          // Unterkante — die Icons wirken nach oben gedrückt (Tims Befund
          // 14.08.). Halb/halb ist optisch mittig, die Leiste bleibt gleich
          // hoch (der Platzhalter in `main` rechnet mit derselben Summe), und
          // der Abstand zum Home-Indikator reicht weiterhin.
          // Die Sicherheitszone gehört UNTEN hin. Sie hälftig auf oben und
          // unten zu verteilen (so kam sie mit der iPad-Runde #475 herein)
          // macht die Leiste auf dem iPhone rund 17 pt höher und schiebt die
          // Symbole in Richtung Home-Indikator — auf dem iPhone ist die Zone
          // 34 pt hoch, auf dem iPad rund 20 (Tims Befund 15.08.). Der
          // hälftige Ausgleich bleibt deshalb den breiten Touch-Geräten.
          // Die Höhe steht fest (TABLEISTE_HOEHE, s. o.) statt sich aus dem
          // Inhalt zu ergeben: Nur so ist die Oberkante der Leiste dieselbe
          // Kante, an der der Composer andockt. Die Ziele darin zentrieren
          // sich in der verbleibenden Fläche (`justify-center`).
          "fixed inset-x-0 bottom-0 flex border-t border-border/50 pb-[env(safe-area-inset-bottom)] desk:hidden",
          "md:pb-[calc(env(safe-area-inset-bottom)/2)] md:pt-[calc(env(safe-area-inset-bottom)/2)]",
          mehrOffen
            ? "z-50 bg-card shadow-[0_-10px_28px_-14px_rgba(2,32,71,0.22)]"
            : "z-40 bg-card/70 backdrop-blur-xl backdrop-saturate-150 shadow-[inset_0_1px_0_0_rgba(255,255,255,0.45),0_-10px_28px_-14px_rgba(2,32,71,0.22)] dark:shadow-[inset_0_1px_0_0_rgba(255,255,255,0.08),0_-10px_28px_-14px_rgba(0,0,0,0.5)]",
        )}
        data-tab-bar
        style={{ height: TABLEISTE_HOEHE }}
        aria-label="Hauptnavigation"
      >
        {/* Auf dem Handy verteilen sich die fünf Ziele über die Gerätebreite —
            78 pt pro Ziel, dicht genug. Auf dem iPad wären es 206 pt: fünf
            kleine Symbole, verloren in einer breiten Leiste (Tims Befund
            14.08.). Ab md rücken sie deshalb zu einer mittigen Gruppe
            zusammen — dieselbe Dichte wie auf dem Handy, und nah an der
            schwebenden Tab-Leiste, die iPadOS selbst zeigt. `md:` heißt hier
            immer „breites Touch-Gerät", weil die ganze Leiste ab `desk`
            ohnehin der Seitenleiste weicht. */}
        <div ref={gruppeRef} className="gleit-gruppe relative flex w-full md:mx-auto md:max-w-2xl">
          {/* Die Markierung fährt quer durch die Leiste mit — auf dem Telefon
              ist das die sichtbarste Bewegung der ganzen App, weil hier jeder
              Wechsel stattfindet. Rund wie die Pillen, hinter denen sie liegt. */}
          <GleitMarker markerRef={markerRef} radius="9999px" />
          {tabs.map((l) => (
            <BottomNavItem key={l.href} item={l} active={mehr !== "auf" && l.aktiv(pathname, tab)} />
          ))}
          {/* „Mehr" ist ein Schalter, kein Link: öffnet/schließt das Sheet. */}
          <button
            type="button"
            onClick={() => (mehr === "auf" ? schliessen() : setMehr("auf"))}
            aria-expanded={mehr === "auf"}
            aria-current={mehrAktiv && mehr !== "auf" ? "page" : undefined}
            className={cn(
              // Größere Symbole/Schrift auf dem iPad, dafür weniger Polsterung:
              // Die Leiste bleibt gleich hoch, das Ziel darin wird größer.
              "flex min-w-0 flex-1 flex-col items-center justify-center gap-0.5 py-2 text-[11px] font-medium transition-[color,transform] duration-150 active:scale-95 md:py-1 md:text-[12.5px]",
              mehrAktiv ? "text-primary" : "text-muted-foreground hover:text-foreground",
            )}
          >
            <span
              data-aktiv={mehrAktiv ? "true" : undefined}
              className={cn("relative rounded-full px-[min(0.875rem,14px)] py-1 transition-colors", mehrAktiv && "bg-primary/10")}
            >
              {/* Die drei Punkte drehen sich beim Öffnen eine Vierteldrehung —
                  aus „hier ist mehr" wird sichtbar „das Blatt ist offen". */}
              <MoreHorizontal
                className={cn(
                  "h-5 w-5 transition-transform duration-weg ease-out-strong md:h-6 md:w-6",
                  mehrAktiv && "scale-110",
                  mehr === "auf" && "rotate-90",
                )}
              />
            </span>
            Mehr
          </button>
        </div>
      </nav>
    </>
  );
}

function BottomNavItem({ item, active }: { item: Item; active: boolean }) {
  const Icon = item.icon;
  // Oranger Punkt am Themen-Tab bei ungesehenen Treffern (RL-903).
  const unread = useUnreadTopicHits();
  const showDot = item.href === "/topics" && unread > 0;
  return (
    <Link
      href={item.href}
      aria-current={active ? "page" : undefined}
      data-tour={item.tour}
      className={cn(
        // active:scale-95 = spürbares Touch-Feedback beim Antippen.
        "flex min-w-0 flex-1 flex-col items-center justify-center gap-0.5 py-2 text-[11px] font-medium transition-[color,transform] duration-150 active:scale-95 md:py-1 md:text-[12.5px]",
        active ? "text-primary" : "text-muted-foreground hover:text-foreground",
      )}
    >
      <span
        data-aktiv={active ? "true" : undefined}
        className={cn("relative rounded-full px-[min(0.875rem,14px)] py-1 transition-colors", active && "bg-primary/10")}
      >
        <Icon className={cn("h-5 w-5 transition-transform duration-weg ease-out-strong md:h-6 md:w-6", active && "scale-110")} />
        {showDot && <span className="absolute right-1.5 top-0 h-2 w-2 rounded-full bg-signal ring-2 ring-card" aria-hidden />}
      </span>
      {item.label}
    </Link>
  );
}

/* --------------------- „Mehr"-Sheet (Design 9a④, mobil) --------------------- */

function MehrZeile({ href, icon: Icon, label, badge = 0, badgeLabel, primaerFarbe = true, onClose }: {
  href: string; icon: typeof Home; label: string; badge?: number; badgeLabel?: string;
  primaerFarbe?: boolean; onClose: () => void;
}) {
  return (
    <Link href={href} onClick={onClose}
      className="group flex min-h-11 items-center gap-3 border-b border-border/60 px-1 py-2.5 text-sm font-medium text-foreground transition-colors active:bg-muted">
      <Icon className={cn("h-[17px] w-[17px] shrink-0", primaerFarbe ? "text-primary" : "text-muted-foreground")} aria-hidden />
      <span className="min-w-0 flex-1">{label}</span>
      <UnreadBadge n={badge} label={badgeLabel} />
      {/* Der Pfeil rückt unter dem Finger einen Schritt vor — die Zeile
          bestätigt damit die Richtung, in die sie führt. */}
      <ChevronRight
        className="h-3.5 w-3.5 shrink-0 text-muted-foreground/50 transition-transform duration-tipp ease-out-strong group-active:translate-x-0.5"
        aria-hidden
      />
    </Link>
  );
}

function MehrKicker({ children }: { children: React.ReactNode }) {
  return (
    <p className="px-1 pb-1 pt-3 font-mono text-[10.5px] font-medium uppercase tracking-[0.08em] text-muted-foreground">
      {children}
    </p>
  );
}

/** Bottom Sheet über der Tab-Bar: Konto-Zeile, Ziele ohne Tab-Platz, dann
 *  Einstellungen/Feedback/Abmelden und die Pflicht-Links als Fußzeile — es
 *  ersetzt Burger-Menü UND Seiten-Footer auf Mobil (9a④, 6a③). */
function MehrSheet({ abgang, onClose, onFertig }: { abgang: boolean; onClose: () => void; onFertig: () => void }) {
  const router = useRouter();
  const { user, logout } = useAuth();
  const pathname = pfad(usePathname());
  const openFeedbackUnread = useUnreadFeedback(darfAdmin(user));
  const viertel = useFeature("mein-viertel");
  const notizen = useFeature("notizen");
  const following = useKnownFeature("bescheid") ?? false;
  const viertelZiel = useViertelZiel(viertel && !!user);
  // Hintergrund einfrieren, solange das Sheet offen ist.
  useEffect(() => {
    const alt = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => { document.body.style.overflow = alt; };
  }, []);
  // Wisch nach unten schließt (9a④) — simple Geste, kein Mitzieh-Effekt.
  // Aber nur, wenn das Blatt oben steht: Ist es gescrollt, heißt derselbe
  // Wisch „zurück nach oben", nicht „weg damit".
  const startY = useRef<number | null>(null);
  /** Auffangnetz für den Abgang: Normalerweise räumt `onAnimationEnd` das
   *  Blatt weg. Feuert das Ereignis nicht — der Tab wechselt mitten in der
   *  Animation in den Hintergrund, ein Zoom unterbricht sie —, bliebe sonst
   *  ein unsichtbares Blatt über der Seite liegen und finge jeden Tipper ab.
   *  Der Wecker läuft etwas länger als der Abgang selbst (`--takt-abgang`). */
  useEffect(() => {
    if (!abgang) return;
    const t = setTimeout(onFertig, 400);
    return () => clearTimeout(t);
  }, [abgang, onFertig]);
  const onLogout = async () => {
    onClose();
    abmeldenMerken();
    await logout();
    router.replace("/login");
  };
  const initialen = (user?.email ?? "?").slice(0, 2).toUpperCase();
  const box = useRef<HTMLDivElement>(null);
  useModalFocus(box, onClose);
  return (
    // z-[46]: über dem schwebenden Lotti-Knopf (z-45, components/assistentin/
    // knopf.tsx) — das Blatt ist modal, und der Knopf lag auf seinen Fußlinks.
    <div className="fixed inset-0 z-[46] desk:hidden" role="dialog" aria-modal="true" aria-label="Mehr">
      <button type="button" aria-label="Menü schließen" onClick={onClose}
        className={cn("scrim absolute inset-0", abgang ? "animate-scrim-zu" : "animate-scrim-auf")} />
      <div
        ref={box}
        tabIndex={-1}
        className={cn(
          // Höher als der Schirm wird das Blatt leicht (Admin-Zeile, drei
          // Gruppen, Safaris Werkzeugleiste): Ohne Deckel und eigenen Scroll
          // war oben die Konto-Zeile abgeschnitten, und weil der Hintergrund
          // eingefroren ist, ließ sich gar nichts mehr scrollen (Tims Befund
          // 21.10.2026). `overscroll-contain` hält den Schwung im Blatt.
          "absolute inset-x-0 bottom-0 overflow-y-auto overscroll-contain rounded-t-[20px] bg-card outline-none px-4 pt-2 shadow-[0_-18px_50px_-12px_rgba(2,32,71,0.45)]",
          abgang ? "animate-sheet-zu" : "animate-sheet-auf",
        )}
        onAnimationEnd={(e) => {
          // Nur auf das eigene Hinausfahren hören: Im Blatt laufen weitere
          // Animationen (die Pop-Marke an „Admin"), deren Ende hier ebenfalls
          // ankommt und das Blatt sonst mitten im Auftritt wegräumte.
          if (e.animationName === "sheet-zu" && e.target === e.currentTarget) onFertig();
        }}
        /* Das Sheet dockt UNTER der Leiste an — sein Fuß hält deren Höhe frei,
           plus 0,75 rem Luft. Aus derselben Quelle wie die Leiste selbst. */
        style={{
          paddingBottom: `calc(${TABLEISTE_HOEHE} + 0.75rem)`,
          // Oben bleibt ein Streifen Scrim stehen, damit es als Blatt lesbar
          // bleibt und ein Tipper daneben es schließt.
          maxHeight: "calc(100dvh - env(safe-area-inset-top) - 1.5rem)",
        }}
        onTouchStart={(e) => {
          startY.current = e.currentTarget.scrollTop <= 0 ? (e.touches[0]?.clientY ?? null) : null;
        }}
        onTouchMove={(e) => {
          const y = e.touches[0]?.clientY;
          if (startY.current != null && y != null && y - startY.current > 60) onClose();
        }}
      >
        <span aria-hidden className="mx-auto block h-1 w-[38px] rounded-full bg-border" />
        <Link href="/account" onClick={onClose}
          className="mt-3 flex items-center gap-2.5 border-b border-border/60 px-0.5 pb-2.5 transition-colors active:bg-muted">
          <span aria-hidden className="flex h-[34px] w-[34px] shrink-0 items-center justify-center rounded-full bg-primary/10 text-xs font-bold text-primary">
            {initialen}
          </span>
          <span className="min-w-0 flex-1">
            <span className="block truncate text-[13.5px] font-semibold text-foreground">{user?.display_name || "Mein Konto"}</span>
            <span className="block truncate text-[11px] text-muted-foreground">{user?.email}</span>
          </span>
          <span className="shrink-0 rounded-full border border-border px-2.5 py-1 text-xs font-medium text-muted-foreground">
            Konto
          </span>
        </Link>
        {/* In Gruppen statt einer Reihe (10/2026): Neun Zeilen ohne
            Gliederung mischten Entdecken, Persönliches und Konto-Aktionen —
            dieselben Gruppen wie in der Seitenleiste. */}
        <div className="flex flex-col pt-1">
          <MehrKicker>Entdecken</MehrKicker>
          {/* Tims Befund 12.08.: Seit „Fragen" den Tab-Platz hat (Split #455),
              führte mobil KEIN Weg mehr zur Beschluss-Suche — die Lupe oben
              öffnet die Befehlspalette, nicht die Seite. Sie steht deshalb
              zuoberst im Sheet, vor Stadtkarte und Analyse. */}
          <MehrZeile href="/council" icon={Search} label="Suche" onClose={onClose} />
          {viertel && <MehrZeile href={viertelZiel} icon={MapPinned} label="Mein Viertel" onClose={onClose} />}
          {/* Die Ideen aus anderen Städten stehen seit 23.09.2026 als Reiter
              „Ideen aus anderen Städten" IN der Analyse, nicht mehr als eigene Zeile hier
              (Tim: „ungern noch einen weiteren Punkt in die Navigation"). */}
          <MehrZeile href="/council?tab=analysis" icon={BarChart3} label="Analyse" onClose={onClose} />
          {/* Dieselbe Gruppe wie in der Seitenleiste (11/2026) — und wie dort
              nur für Konten mit Mandat; sonst bleibt der Haushalt eine Zeile
              von „Entdecken". */}
          {darfWerkzeuge(user) && <MehrKicker>Ratsarbeit</MehrKicker>}
          <MehrZeile href="/haushalt" icon={Euro} label="Haushalt" onClose={onClose} />
          {darfWerkzeuge(user) && <MehrZeile href="/werkzeuge" icon={Wrench} label="Werkzeuge" onClose={onClose} />}
          <MehrKicker>Für dich</MehrKicker>
          {/* Direkt hinter „Themen" in der Tab-Leiste gedacht: Die Abos sind
              die zweite Art, dem Rat zu folgen, und hatten seit dem Split vom
              28.08.2026 keinen eigenen Weg mehr auf dem Telefon. Mit
              `bescheid` sind beide Reiter hinter „Verfolgt" in der Leiste. */}
          {!following && (
            <>
              <MehrZeile href="/abos" icon={Bell} label="Ausschuss-Abos" onClose={onClose} />
              <MehrZeile href="/bookmarks" icon={Bookmark} label="Merkliste" onClose={onClose} />
            </>
          )}
          {notizen && user && <MehrZeile href="/notizen" icon={NotebookPen} label="Meine Notizen" onClose={onClose} />}
          <MehrZeile href="/quiz" icon={Trophy} label="Quiz" onClose={onClose} />
          {darfAdmin(user) && (
            <MehrZeile href={adminHref(openFeedbackUnread, pathname)} icon={Settings} label="Admin" badge={openFeedbackUnread} badgeLabel={feedbackLabel(openFeedbackUnread)} primaerFarbe={false} onClose={onClose} />
          )}
          <MehrKicker>Hilfe &amp; Konto</MehrKicker>
          <MehrZeile href="/hilfe" icon={LifeBuoy} label="Hilfe" primaerFarbe={false} onClose={onClose} />
          <button type="button" onClick={() => { onClose(); openFeedback(); }}
            className="flex min-h-11 items-center gap-3 border-b border-border/60 px-1 py-2.5 text-left text-sm font-medium text-foreground transition-colors active:bg-muted">
            <MessageCircle className="h-[17px] w-[17px] shrink-0 text-muted-foreground" aria-hidden />
            <span className="min-w-0 flex-1">Feedback geben</span>
            <ChevronRight className="h-3.5 w-3.5 shrink-0 text-muted-foreground/50" aria-hidden />
          </button>
          <button type="button" onClick={() => void onLogout()}
            className="flex min-h-11 items-center gap-3 px-1 py-2.5 text-left text-sm font-medium text-foreground transition-colors active:bg-muted">
            <LogOut className="h-[17px] w-[17px] shrink-0 text-muted-foreground" aria-hidden />
            <span className="min-w-0 flex-1">Abmelden</span>
          </button>
        </div>
        {/* 6a③/9a④: ersetzt mobil den Seiten-Footer — Pflicht-Links bleiben
            damit von jeder Seite aus zwei Tipper entfernt. */}
        <RechtsLinks zentriert />
      </div>
    </div>
  );
}
