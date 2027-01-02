"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import * as DialogPrimitive from "@radix-ui/react-dialog";
import {
  BarChart3, Bookmark, CalendarDays, CornerDownLeft, Gavel, History, Home, Landmark,
  Play, Scale, Search, Settings, Sparkles, SunMoon, Tag, Tags, UserCircle, type LucideIcon,
  Lightbulb, MapPinned, MessageCircleQuestion, Route, Euro, Bell, Trophy, Vote, LifeBuoy, MessageCircle, Wrench, NotebookPen,
  Loader2, Newspaper, Snowflake, User,
} from "lucide-react";
import { api, qs } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { darfAdmin, darfWerkzeuge } from "@/lib/rechte";
import { openFeedback } from "@/components/feedback";
import { useFocusReturn } from "@/components/ui/focus-return";
import { analysisSections, type AnalysisSection } from "@/lib/analysis-nav";
import { falte } from "@/lib/assistentin";
import { useFeature } from "@/lib/features";
import { FOLLOWING_SECTIONS, type FollowingKey } from "@/lib/following";
import { vertrag, type ApiAntwort } from "@/lib/vertrag";
import { COUNCIL_TOOLS, type CouncilTool } from "@/lib/werkzeuge";
import { ANALYSIS_ICONS } from "@/components/analyse-icons";
import { openLotti } from "@/components/assistentin";
import { pageShowsLotti } from "@/lib/lotti-sichtbar";
import { useDebounce } from "@/lib/use-debounce";
import { reportUiEvent } from "@/lib/ui-events";
import { decisionHref, personHref, themaHref } from "@/lib/routes";
import { frageLink } from "@/components/frage-chips";
import { chipMerken } from "@/lib/chip-frage";
import { isQuestion } from "@/lib/frage-erkennung";
import { getRecentDecisions } from "@/lib/recent";
import { applyTheme, isDarkNow } from "@/lib/theme";
import { DEKO_EVENT, dekoAus, setzeDekoAus } from "@/lib/weihnachten";
import { useFesttagszeit } from "@/components/weihnachten";
import { formatDate, toast } from "@/components/ui";
import { startGuidedTour } from "@/components/tour";
import { ACCOUNT_SECTIONS, accountHref, type AccountSection } from "@/lib/account-sections";
import type { CouncilDecision } from "@/lib/types";
import { cn, pfad } from "@/lib/utils";

/**
 * ⌘K-Palette: Schnellnavigation, Aktionen und Live-Beschluss-Suche in einem
 * Overlay. Öffnet per ⌘K/Strg+K, über den Such-Button in der Sidebar oder das
 * Lupen-Icon der mobilen Topbar (`openCommandPalette()`).
 */
const OPEN_EVENT = "ratslotse:open-palette";

/** Über welchen Eingang die Palette aufgeht. Die beiden sagen Verschiedenes:
 *  Am Schreibtisch ist sie die Abkürzung für Geübte (⌘K, Knopf neben dem
 *  Logo), auf dem Telefon öffnet sie die Lupe der Kopfzeile — die tippt an,
 *  wer schlicht suchen will. Gezählt wird deshalb getrennt (lib/ui-events.ts). */
export type PaletteEntrance = "desktop" | "mobile";

export function openCommandPalette(entrance: PaletteEntrance = "desktop") {
  window.dispatchEvent(new CustomEvent<PaletteEntrance>(OPEN_EVENT, { detail: entrance }));
}

type Item = {
  key: string;
  section: string;
  label: string;
  sub?: string;
  /** What people call the page or command besides its label. */
  names?: string[];
  icon: LucideIcon;
  run: () => void;
};

const fold = (text: string) => falte(text).replace(/ +/g, " ").trim();

/** Does the input name this page or command — in full (3) or by its beginning?
 *  The beginning of a name you can read in the row (2) goes before one you
 *  cannot (1): "fra" is "Frag den Rat", not "Parteien" by way of "Fraktionen".
 *  "karte" is "Mein Viertel — Stadtkarte"; "rat" is not "Der neue Rat" —
 *  whoever types that is searching. */
function named(item: Item, input: string): 0 | 1 | 2 | 3 {
  if (!input) return 0;
  const label = fold(item.label);
  const names = [label, ...(item.names ?? []).map(fold)];
  if (names.includes(input)) return 3;
  const begun = names.filter((n) => n.startsWith(input));
  return begun.length === 0 ? 0 : begun.some((n) => label.includes(n)) ? 2 : 1;
}

/** Topic pages whose name contains every word of the input — "stadion" is
 *  "Stadionneubau Maastrichter Straße". Short words ("an der") do not count. */
function findTopicPages<T extends { name: string }>(pages: T[] | undefined, input: string): T[] {
  const words = input.split(" ");
  const long = words.filter((w) => w.length > 3);
  return (pages ?? []).filter((p) => {
    const name = fold(p.name);
    return (long.length ? long : words).every((w) => name.includes(w));
  }).slice(0, 3);
}

/** Second names of the analysis tabs; "Trends" is the analysis itself. */
const ANALYSIS_NAMES: Partial<Record<AnalysisSection, string[]>> = {
  parties: ["Fraktionen"], personen: ["Mitglieder"], ziele: ["Ziele"],
};

type Directory = ApiAntwort<"/council/member-directory">;

/** Whose first or last name begins like this — "rohr", "jascha r". The council
 *  of today first, then the administration, then whoever sat there before. */
function findPeople(directory: Directory | undefined, input: string): { slug: string; name: string; sub: string }[] {
  if (!directory) return [];
  const words = input.split(" ");
  const hit = (name: string) => {
    const parts = fold(name).split(" ");
    return words.every((w) => parts.some((p) => p.startsWith(w)));
  };
  const line = (...parts: (string | null | undefined)[]) => parts.filter(Boolean).join(" · ");
  const found = [
    ...directory.current.map((p) => ({ slug: p.slug, name: p.name, sub: line("Im Rat", p.party) })),
    ...directory.administration.map((p) => ({ slug: p.slug, name: p.name, sub: line(p.role, p.active ? null : p.years) })),
    ...directory.former.map((p) => ({ slug: p.slug, name: p.name, sub: line("Früher im Rat", p.party, p.years) })),
  ].filter((p) => hit(p.name));
  return found.filter((p, i) => found.findIndex((q) => q.slug === p.slug) === i).slice(0, 3);
}

const NOTHING_FOUND = { query: "", decisions: [] };
/** What people type when they look for a tab of "Mein Konto". */
const ACCOUNT_NAMES: Record<AccountSection, string[]> = {
  profil: ["Profil", "Anzeigename", "Erscheinungsbild", "Abzeichen"],
  benachrichtigungen: ["Benachrichtigungen", "Meldungen"],
  anmeldung: ["Anmeldung", "Passwort ändern", "Passkeys", "E-Mail-Adresse ändern"],
  daten: ["Daten", "Konto löschen", "Gespräche löschen"],
};

/** The four tabs of "Was du verfolgst" under the name they had before: whoever
 *  types "Merkliste" still gets there. */
const FOLLOWING_BEFORE: Record<FollowingKey, { names: string[]; icon: LucideIcon }> = {
  topics: { names: ["Meine Themen"], icon: Tags }, committees: { names: ["Ausschuss-Abos", "Abos"], icon: Landmark },
  matters: { names: ["Verfolgte Vorgänge"], icon: Route }, saved: { names: ["Merkliste"], icon: Bookmark },
};

export function CommandPalette() {
  const router = useRouter();
  const { user } = useAuth();
  const lotti = useFeature("lotti-assistentin");
  const lottiHere = pageShowsLotti(pfad(usePathname()));
  const festtage = useFesttagszeit();
  // Der Schalter selbst, unabhängig davon, welche Deko heute dran ist.
  const [deko, setDeko] = useState(true);
  useEffect(() => {
    const sync = () => setDeko(!dekoAus());
    sync();
    window.addEventListener(DEKO_EVENT, sync);
    return () => window.removeEventListener(DEKO_EVENT, sync);
  }, []);
  const ideen = useFeature("ideen-anderswo");
  const ownSessions = useFeature("eigene-sitzungen");
  const neuerRat = useFeature("neuer-rat");
  const notizen = useFeature("notizen");
  const plaene = useFeature("plaene");
  const themenseiten = useFeature("themenseiten");
  const following = useFeature("bescheid");
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  /** The chosen row by its key: results arriving above it do not move the
   *  choice. `null` is the first row — what Enter does without looking. */
  const [chosen, setChosen] = useState<string | null>(null);
  /** The latest hits and the input they answer. */
  const [found, setFound] = useState<{ query: string; decisions: CouncilDecision[] }>(NOTHING_FOUND);
  const listRef = useRef<HTMLDivElement>(null);
  const debounced = useDebounce(query.trim(), 250);
  // Wirkungsmessung `suche-frage-uebergabe`: einmal je Öffnen zählen, dass
  // „… an ‚Frag den Rat‘ stellen“ als Frage erkannt oben stand — der Nenner
  // zu `search_question_taken` unten.
  const frageGemeldet = useRef(false);
  useEffect(() => {
    if (!open) { frageGemeldet.current = false; return; }
    if (frageGemeldet.current || debounced.length < 3 || !isQuestion(debounced)) return;
    frageGemeldet.current = true;
    reportUiEvent("search_question_shown");
  }, [open, debounced]);

  // Der Stand für die Zählung unten. Sie liest ihn aus einer Ref statt im
  // Updater von `setOpen`: Den ruft React im Entwicklungsmodus doppelt auf,
  // und eine Meldung darin ginge zweimal raus.
  const openRef = useRef(false);
  useEffect(() => { openRef.current = open; }, [open]);

  // Öffnen/Schließen: Event + globales ⌘K/Strg+K. Gezählt wird nur das
  // ÖFFNEN — ⌘K schließt auch, und das ist keine Nutzung.
  useEffect(() => {
    const opened = (entrance: PaletteEntrance) => {
      if (openRef.current) return;
      openRef.current = true;
      reportUiEvent(entrance === "mobile" ? "palette_mobile" : "palette_desktop");
    };
    const onOpen = (e: Event) => {
      opened((e as CustomEvent<PaletteEntrance>).detail);
      setOpen(true);
    };
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        opened("desktop");
        setOpen((o) => !o);
      }
    };
    window.addEventListener(OPEN_EVENT, onOpen);
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener(OPEN_EVENT, onOpen);
      window.removeEventListener("keydown", onKey);
    };
  }, []);

  // Zustand beim Öffnen zurücksetzen.
  useEffect(() => {
    if (open) {
      setQuery("");
      setFound(NOTHING_FOUND);
      setChosen(null);
    }
  }, [open]);

  // Live-Suche über die Beschlüsse (ab 3 Zeichen).
  useEffect(() => {
    const answer = (decisions: CouncilDecision[]) => setFound({ query: debounced, decisions });
    if (!open || debounced.length < 3) {
      answer([]);
      return;
    }
    let cancelled = false;
    api
      .get<{ total: number; decisions: CouncilDecision[] }>(
        `/council/decisions${qs({ q: debounced, limit: 5, offset: 0, preview: "true" })}`,
      )
      .then((d) => {
        if (!cancelled) answer(d.decisions.filter((x) => x.kind !== "subvote"));
      })
      .catch(() => {
        if (!cancelled) answer([]);
      });
    return () => {
      cancelled = true;
    };
  }, [open, debounced]);

  // The nine topic pages and the people of the council: two small lists that
  // change once a day, fetched with the first letters and searched here.
  const searchable = open && debounced.length >= 3;
  const { data: topicPages } = useQuery({
    queryKey: ["topic-pages"],
    queryFn: () => vertrag.get("/council/topic-pages"),
    enabled: searchable && themenseiten,
    staleTime: 60 * 60 * 1000,
  });
  const { data: directory } = useQuery({
    queryKey: ["member-directory"],
    queryFn: () => vertrag.get("/council/member-directory"),
    enabled: searchable,
    staleTime: 60 * 60 * 1000,
  });

  const close = useCallback(() => setOpen(false), []);
  const go = useCallback(
    (href: string) => {
      close();
      router.push(href);
    },
    [close, router],
  );

  // Flache Item-Liste (für Tastatur-Navigation), gruppiert per section-Label.
  const items = useMemo<Item[]>(() => {
    // Everything that decides the FIRST row reads the live input: whoever
    // types "stadion" and Enter in one go must not land on an older guess.
    const typed = query.trim();
    const input = fold(typed);
    const contains = (text?: string) => !!input && !!text && fold(text).includes(input);

    const pages: Item[] = [
      // Dieselben Namen wie Seitenleiste und Tab-Leiste (bis 10/2026 hieß
      // „Heute" hier „Übersicht" und die Suche „Beschlüsse").
      { key: "nav-dash", section: "Navigation", label: "Heute", names: ["Übersicht", "Startseite", "Dashboard"], icon: Home, run: () => go("/dashboard") },
      // With an empty field "Zur Beschluss-Suche" already stands on top.
      ...(typed
        ? [{ key: "nav-besch", section: "Navigation", label: "Suche — Beschlüsse & Berichte", names: ["Beschlüsse"], icon: Gavel, run: () => go("/council?tab=decisions") } as Item]
        : []),
      { key: "nav-sitz", section: "Navigation", label: "Sitzungen", icon: CalendarDays, run: () => go("/council?tab=sessions") },
      { key: "nav-themen", section: "Navigation", label: "Orte, Projekte & Organisationen", names: ["Projekte", "Organisationen"], icon: Tag, run: () => go("/council?tab=themen") },
      { key: "nav-karte", section: "Navigation", label: "Mein Viertel — Stadtkarte", names: ["Karte", "Stadtkarte", "Viertel"], icon: MapPinned, run: () => go("/karte") },
      { key: "nav-analyse", section: "Navigation", label: "Analyse", names: ["Trends"], icon: BarChart3, run: () => go("/council?tab=analysis") },
      // The other tabs of the analysis have names people type; the list for an
      // empty field stays as short as the sidebar.
      ...(typed
        ? analysisSections({ plans: plaene, ideas: false, elections: false }).filter((a) => a.key !== "trends")
            .map((a) => ({ key: `nav-analyse-${a.key}`, section: "Navigation", label: `Analyse · ${a.label}`, names: [a.label, ...(ANALYSIS_NAMES[a.key] ?? [])], icon: ANALYSIS_ICONS[a.key], run: () => go(a.href) }) as Item)
        : []),
      // Derselbe Name wie Seite, Analyse-Reiter und App — und hinter demselben
      // Schalter wie die Seite: Ein Eintrag, der ins Leere führt, ist schlimmer
      // als keiner (web/frontend/CLAUDE.md, „Ein Gate braucht auch seine Einstiegspunkte").
      ...(ideen
        ? [{ key: "nav-ideen", section: "Navigation", label: "Ideen aus anderen Städten", names: ["Andere Städte"], icon: Lightbulb, run: () => go("/council/ideen") } as Item]
        : []),
      ...(neuerRat
        ? [{ key: "nav-neuer-rat", section: "Navigation", label: "Der neue Rat", names: ["Neuer Rat"], icon: Landmark, run: () => go("/council/neuer-rat") } as Item]
        : []),
      { key: "nav-haushalt", section: "Navigation", label: "Haushalt", icon: Euro, run: () => go("/haushalt") } as Item,
      ...(darfWerkzeuge(user)
        ? (COUNCIL_TOOLS as readonly CouncilTool[]).filter((t) => !t.feature || ownSessions)
            .map((t) => ({ key: `nav-${t.href}`, section: "Navigation", label: `Werkzeuge · ${t.title}`, names: [t.title], icon: Wrench, run: () => go(t.href) }) as Item)
        : []),
      ...(following
        ? FOLLOWING_SECTIONS.map((s) => ({
            key: `nav-${s.href}`, section: "Navigation", label: `Was ich verfolge · ${s.label}`,
            names: [s.label, ...FOLLOWING_BEFORE[s.key].names, "Was du verfolgst"], icon: FOLLOWING_BEFORE[s.key].icon, run: () => go(s.href),
          }) as Item)
        : [
            { key: "nav-meine", section: "Navigation", label: "Meine Themen", names: ["Themen"], icon: Tags, run: () => go("/topics") } as Item,
            { key: "nav-abos", section: "Navigation", label: "Ausschuss-Abos", names: ["Abos"], icon: Bell, run: () => go("/abos") } as Item,
            { key: "nav-merkliste", section: "Navigation", label: "Merkliste", icon: Bookmark, run: () => go("/bookmarks") } as Item,
          ]),
      ...(notizen && user
        ? [{ key: "nav-notizen", section: "Navigation", label: "Meine Notizen", names: ["Notizen"], icon: NotebookPen, run: () => go("/notizen") } as Item]
        : []),
      { key: "nav-quiz", section: "Navigation", label: "Quiz", icon: Trophy, run: () => go("/quiz") },
      { key: "nav-wahlen", section: "Navigation", label: "Wahlen", icon: Vote, run: () => go("/wahlen") },
      { key: "nav-konto", section: "Navigation", label: "Konto & Einstellungen", names: ["Einstellungen", "Mein Konto"], icon: UserCircle, run: () => go("/account") },
      // Like the analysis tabs above: only once something is typed.
      ...(typed
        ? ACCOUNT_SECTIONS.map((s) => ({
            key: `nav-konto-${s.id}`, section: "Navigation", label: `Mein Konto · ${s.label}`,
            names: ACCOUNT_NAMES[s.id], icon: UserCircle, run: () => go(accountHref(s.id)),
          }) as Item)
        : []),
      { key: "nav-hilfe", section: "Navigation", label: "Hilfe", icon: LifeBuoy, run: () => go("/hilfe") },
      ...(darfAdmin(user)
        ? [{ key: "nav-admin", section: "Navigation", label: "Admin", icon: Settings, run: () => go("/admin") } as Item]
        : []),
    ];

    const actions: Item[] = [
      {
        key: "act-question", section: "Aktionen", label: "Frag den Rat", names: ["Fragen"], sub: "Stell deine Frage in eigenen Worten",
        icon: Sparkles, run: () => go("/fragen"),
      },
      {
        // RL-U09: binär wie der Lotti-Schalter — der System-Zustand entfällt.
        key: "act-theme", section: "Aktionen", label: "Design wechseln", sub: "Hell ↔ Dunkel",
        icon: SunMoon, run: () => {
          const dark = !isDarkNow();
          applyTheme(dark ? "dark" : "light");
          toast.success(`Design: ${dark ? "Dunkel" : "Hell"}`);
        },
      },
      // Nur an Festtagen — derselbe Schalter wie unter Konto → Erscheinungsbild.
      ...(festtage
        ? [{
            key: "act-festtage", section: "Aktionen",
            label: deko ? "Festtagsdeko ausschalten" : "Festtagsdeko einschalten",
            sub: "Schnee, Eiszapfen und Kugeln auf diesem Gerät", icon: Snowflake,
            run: () => { setzeDekoAus(deko); toast.success(deko ? "Festtagsdeko aus" : "Festtagsdeko an"); },
          } as Item]
        : []),
      // Der Weg zu Lotti, der auch dann bleibt, wenn der Knopf ausgeblendet
      // ist (Konto → Lotti). Ausblenden heißt wegräumen, nicht abschalten.
      // On /fragen the page itself is the chat with her (lib/lotti-sichtbar.ts).
      ...(lotti && lottiHere
        ? [{
            key: "act-lotti", section: "Aktionen", label: "Lotti fragen", names: ["Lotti"],
            sub: "Sie erklärt, was gerade auf der Seite steht",
            icon: MessageCircleQuestion, run: () => { close(); openLotti(); },
          } as Item]
        : []),
      {
        key: "act-tour", section: "Aktionen", label: "Lotti-Tour starten", names: ["Tour"], sub: "Einmal durch alles, was Ratslotse kann",
        icon: Play, run: () => { close(); startGuidedTour(); },
      },
      {
        key: "act-feedback", section: "Aktionen", label: "Feedback geben", names: ["Fehler melden"], sub: "Lob, Fehler, Wünsche — direkt an uns",
        icon: MessageCircle, run: () => { close(); openFeedback(); },
      },
    ];

    if (!typed) {
      return [
        // V-02: Die Lupe im Kopf öffnet diese Palette, nicht die Suche — seit dem
        // Split (#455) führte von dort kein Weg mehr in die Beschluss-Suche. Bei
        // leerem Feld steht sie deshalb ganz oben, noch vor dem Zuletzt-Gesehenen.
        {
          key: "act-suche", section: "Springen", label: "Zur Beschluss-Suche",
          sub: "Volltext mit Filtern nach Ausschuss, Ergebnis und Zeitraum",
          icon: Search, run: () => go("/council"),
        },
        ...getRecentDecisions().slice(0, 4).map((r) => ({
          key: `rec-${r.id}`, section: "Zuletzt angesehen", label: r.title,
          sub: `${r.committee} · ${formatDate(r.session_date)}`, icon: History,
          run: () => go(decisionHref(r.id)),
        })),
        ...pages,
        ...actions,
      ];
    }

    const all = [...pages, ...actions];
    const strong = [3, 2, 1].flatMap((rank) => all.filter((i) => named(i, input) === rank))
      .map((i) => (i.section === "Navigation" ? { ...i, section: "Springen" } : i));
    // Aktionen auch über ihre Unterzeile finden: „schnee“ findet die
    // Festtagsdeko, „dunkel“ den Design-Wechsel.
    const weak = all.filter((i) => !named(i, input)
      && (contains(i.label) || (i.section === "Aktionen" && contains(i.sub))));

    const results: Item = {
      key: "dec-all", section: "Suche", label: `Alle Ergebnisse für „${typed}“`,
      icon: Search, run: () => go(`/council?tab=decisions&q=${encodeURIComponent(typed)}`),
    };
    const question = typed.length >= 3 && isQuestion(typed);
    const askRat: Item[] = typed.length >= 3
      ? [{
          key: "act-ask-rat",
          section: "Frag den Rat",
          label: `„${typed}“ an „Frag den Rat“ stellen`,
          sub: "Antwort direkt aus Beschlüssen, Vorlagen und Protokollen",
          icon: Sparkles,
          run: () => {
            chipMerken(typed);
            // Als Übergabe zählt es nur, wenn die Palette die Eingabe als Frage
            // erkannt und den Eintrag nach oben gestellt hat.
            if (question) reportUiEvent("search_question_taken");
            go(frageLink(typed));
          },
        }]
      : [];
    const lists: Item[] = input.length >= 3
      ? [
          ...findTopicPages(topicPages?.pages, input).map((p) => ({
            key: `topic-${p.slug}`, section: "Themenseiten", label: p.name, icon: Newspaper,
            run: () => go(themaHref(p.slug)),
          })),
          ...findPeople(directory, input).map((p) => ({
            key: `person-${p.slug}`, section: "Personen", label: p.name, sub: p.sub, icon: User,
            run: () => go(personHref(p.slug)),
          })),
        ]
      : [];
    const decisions: Item[] = found.decisions.map((d) => ({
      key: `dec-${d.id}`, section: "Beschlüsse", label: d.title ?? "Beschluss",
      sub: `${d.committee} · ${formatDate(d.session_date)}`, icon: Scale,
      run: () => go(decisionHref(d.id)),
    }));

    return question
      ? [...askRat, results, ...lists, ...decisions, ...strong, ...weak]
      : [...strong, results, ...lists, ...decisions, ...askRat, ...weak];
  }, [query, found, topicPages, directory, user, lotti, lottiHere, ideen, neuerRat, notizen, following, ownSessions, plaene, festtage, deko, go, close]);

  const active = Math.max(0, items.findIndex((i) => i.key === chosen));
  useEffect(() => { listRef.current?.scrollTo({ top: 0 }); }, [query]);
  // Also when results push it down: Enter must never run a row out of sight.
  useEffect(() => {
    if (chosen) listRef.current?.querySelector('[aria-selected="true"]')?.scrollIntoView({ block: "nearest" });
  }, [chosen, items]);

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowDown") { e.preventDefault(); setChosen(items[Math.min(active + 1, items.length - 1)].key); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setChosen(items[Math.max(active - 1, 0)].key); }
    else if (e.key === "Enter") { e.preventDefault(); items[active].run(); }
  };

  // Neighbours of one section share a heading; the order is the list's own.
  const groups: { section: string; items: Item[] }[] = [];
  for (const item of items) {
    const last = groups.at(-1);
    if (last?.section === item.section) last.items.push(item);
    else groups.push({ section: item.section, items: [item] });
  }
  const focus = useFocusReturn({
    onOpenAutoFocus: (e) => {
      // Fokus direkt ins Suchfeld statt auf den Dialog-Container.
      e.preventDefault();
      (document.getElementById("cmdk-input") as HTMLInputElement | null)?.focus();
    },
  });

  // Hits of an earlier input stay until the new ones are here, so the list does
  // not jump — but faded, and the row above them says that the search is on.
  const stale = found.query !== query.trim();
  const waiting = stale && query.trim().length >= 3;

  return (
    <DialogPrimitive.Root open={open} onOpenChange={setOpen}>
      <DialogPrimitive.Portal>
        {/* Bewusst KEINE Öffnungs-Animation: ⌘K ist eine Tastatur-Aktion, die
            dutzende Male am Tag feuert — jede Animation macht sie gefühlt
            langsamer (Raycast-Prinzip). */}
        <DialogPrimitive.Overlay className="fixed inset-0 z-50 bg-black/50" />
        <DialogPrimitive.Content
          {...focus}
          className="fixed left-1/2 top-[12vh] z-50 w-[min(94vw,560px)] -translate-x-1/2 overflow-hidden rounded-2xl border border-border bg-card shadow-lifted"
        >
          <DialogPrimitive.Title className="sr-only">Suche und Befehle</DialogPrimitive.Title>
          <div className="flex items-center gap-2 border-b border-border px-4">
            <Search className="h-4 w-4 shrink-0 text-muted-foreground" />
            <input
              id="cmdk-input"
              value={query}
              onChange={(e) => { setQuery(e.target.value); setChosen(null); }}
              onKeyDown={onKeyDown}
              placeholder="Suchen oder Befehl eingeben…"
              className="h-12 w-full bg-transparent text-base maus:text-sm text-foreground outline-none placeholder:text-muted-foreground"
              role="combobox"
              aria-expanded="true"
              aria-controls="cmdk-list"
              aria-activedescendant={`cmdk-item-${items[active].key}`}
            />
            <kbd className="hidden shrink-0 rounded border border-border bg-muted px-1.5 py-0.5 text-[10px] font-medium text-muted-foreground sm:block">
              ESC
            </kbd>
          </div>

          <div ref={listRef} id="cmdk-list" role="listbox" className="max-h-[min(60vh,420px)] overflow-y-auto p-2">
            {groups.map((group) => (
              <div key={group.items[0].key} role="group" aria-label={group.section}>
                <p aria-hidden className="px-3 pb-1 pt-3 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                  {group.section}
                </p>
                {group.items.map((item) => {
                  const isActive = item === items[active];
                  const spinning = waiting && item.key === "dec-all";
                  const Icon = spinning ? Loader2 : item.icon;
                  return (
                    <button
                      key={item.key}
                      id={`cmdk-item-${item.key}`}
                      role="option"
                      aria-selected={isActive}
                      type="button"
                      onClick={() => item.run()}
                      onMouseMove={() => setChosen(item.key)}
                      className={cn(
                        "flex min-h-11 w-full items-center gap-3 rounded-lg px-3 py-2 text-left text-sm transition-colors",
                        isActive ? "bg-primary/10 text-foreground" : "text-foreground/90",
                        stale && item.section === "Beschlüsse" && "opacity-50",
                      )}
                    >
                      <Icon className={cn("h-4 w-4 shrink-0", isActive ? "text-primary" : "text-muted-foreground", spinning && "animate-spin")} />
                      <span className="min-w-0 flex-1">
                        <span className="line-clamp-2 font-medium [overflow-wrap:anywhere]">{item.label}</span>
                        {item.sub && <span className="block truncate text-xs text-muted-foreground">{item.sub}</span>}
                      </span>
                      {isActive && <CornerDownLeft className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />}
                    </button>
                  );
                })}
              </div>
            ))}
          </div>
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  );
}
