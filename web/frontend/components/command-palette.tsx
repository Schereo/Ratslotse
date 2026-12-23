"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import * as DialogPrimitive from "@radix-ui/react-dialog";
import {
  BarChart3, Bookmark, CalendarDays, CornerDownLeft, Gavel, History, Home, Landmark,
  Play, Scale, Search, Settings, Sparkles, SunMoon, Tag, Tags, UserCircle, type LucideIcon,
  Lightbulb, MapPinned, MessageCircleQuestion, Euro, Bell, Trophy, Vote, LifeBuoy, MessageCircle, Wrench, NotebookPen,
  Snowflake,
} from "lucide-react";
import { api, qs } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { darfAdmin, darfWerkzeuge } from "@/lib/rechte";
import { openFeedback } from "@/components/feedback";
import { useFeature } from "@/lib/features";
import { COUNCIL_TOOLS, type CouncilTool } from "@/lib/werkzeuge";
import { openLotti } from "@/components/assistentin";
import { useDebounce } from "@/lib/use-debounce";
import { reportUiEvent } from "@/lib/ui-events";
import { decisionHref } from "@/lib/routes";
import { frageLink } from "@/components/frage-chips";
import { chipMerken } from "@/lib/chip-frage";
import { isQuestion } from "@/lib/frage-erkennung";
import { getRecentDecisions } from "@/lib/recent";
import { applyTheme, isDarkNow } from "@/lib/theme";
import { DEKO_EVENT, dekoAus, setzeDekoAus } from "@/lib/weihnachten";
import { useFesttagszeit } from "@/components/weihnachten";
import { formatDate, toast } from "@/components/ui";
import { Mascot } from "@/components/mascot";
import { startGuidedTour } from "@/components/tour";
import type { CouncilDecision } from "@/lib/types";
import { cn } from "@/lib/utils";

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
  icon: LucideIcon;
  run: () => void;
};


export function CommandPalette() {
  const router = useRouter();
  const { user } = useAuth();
  const lotti = useFeature("lotti-assistentin");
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
  const mappe = useFeature("sitzungsmappe");
  const neuerRat = useFeature("neuer-rat");
  const notizen = useFeature("notizen");
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const [decisions, setDecisions] = useState<CouncilDecision[]>([]);
  const [searching, setSearching] = useState(false);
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
      setDecisions([]);
      setActive(0);
    }
  }, [open]);

  // Live-Suche über die Beschlüsse (ab 3 Zeichen).
  useEffect(() => {
    if (!open || debounced.length < 3) {
      setDecisions([]);
      setSearching(false);
      return;
    }
    let cancelled = false;
    setSearching(true);
    api
      .get<{ total: number; decisions: CouncilDecision[] }>(
        `/council/decisions${qs({ q: debounced, limit: 5, offset: 0, preview: "true" })}`,
      )
      .then((d) => {
        if (!cancelled) setDecisions(d.decisions.filter((x) => x.kind !== "subvote"));
      })
      .catch(() => {
        if (!cancelled) setDecisions([]);
      })
      .finally(() => {
        if (!cancelled) setSearching(false);
      });
    return () => {
      cancelled = true;
    };
  }, [open, debounced]);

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
    const q = query.trim().toLowerCase();
    const match = (label: string) => !q || label.toLowerCase().includes(q);

    const nav: Item[] = [
      // Dieselben Namen wie Seitenleiste und Tab-Leiste (bis 10/2026 hieß
      // „Heute" hier „Übersicht" und die Suche „Beschlüsse").
      { key: "nav-dash", section: "Navigation", label: "Heute", icon: Home, run: () => go("/dashboard") },
      { key: "nav-besch", section: "Navigation", label: "Suche — Beschlüsse & Berichte", icon: Gavel, run: () => go("/council?tab=decisions") },
      { key: "nav-sitz", section: "Navigation", label: "Sitzungen", icon: CalendarDays, run: () => go("/council?tab=sessions") },
      { key: "nav-themen", section: "Navigation", label: "Orte, Projekte & Organisationen", icon: Tag, run: () => go("/council?tab=themen") },
      { key: "nav-karte", section: "Navigation", label: "Mein Viertel — Stadtkarte", icon: MapPinned, run: () => go("/karte") },
      { key: "nav-analyse", section: "Navigation", label: "Analyse", icon: BarChart3, run: () => go("/council?tab=analysis") },
      // Derselbe Name wie Seite, Analyse-Reiter und App — und hinter demselben
      // Schalter wie die Seite: Ein Eintrag, der ins Leere führt, ist schlimmer
      // als keiner (web/frontend/CLAUDE.md, „Ein Gate braucht auch seine Einstiegspunkte").
      ...(ideen
        ? [{ key: "nav-ideen", section: "Navigation", label: "Ideen aus anderen Städten", icon: Lightbulb, run: () => go("/council/ideen") } as Item]
        : []),
      ...(neuerRat
        ? [{ key: "nav-neuer-rat", section: "Navigation", label: "Der neue Rat", icon: Landmark, run: () => go("/council/neuer-rat") } as Item]
        : []),
      { key: "nav-haushalt", section: "Navigation", label: "Haushalt", icon: Euro, run: () => go("/haushalt") } as Item,
      ...(darfWerkzeuge(user)
        ? (COUNCIL_TOOLS as readonly CouncilTool[]).filter((t) => !t.feature || mappe)
            .map((t) => ({ key: `nav-${t.href}`, section: "Navigation", label: `Werkzeuge · ${t.title}`, icon: Wrench, run: () => go(t.href) }) as Item)
        : []),
      { key: "nav-meine", section: "Navigation", label: "Meine Themen", icon: Tags, run: () => go("/topics") },
      { key: "nav-abos", section: "Navigation", label: "Ausschuss-Abos", icon: Bell, run: () => go("/abos") },
      { key: "nav-merkliste", section: "Navigation", label: "Merkliste", icon: Bookmark, run: () => go("/bookmarks") },
      ...(notizen && user
        ? [{ key: "nav-notizen", section: "Navigation", label: "Meine Notizen", icon: NotebookPen, run: () => go("/notizen") } as Item]
        : []),
      { key: "nav-quiz", section: "Navigation", label: "Quiz", icon: Trophy, run: () => go("/quiz") },
      { key: "nav-wahlen", section: "Navigation", label: "Wahlen", icon: Vote, run: () => go("/wahlen") },
      { key: "nav-konto", section: "Navigation", label: "Konto & Einstellungen", icon: UserCircle, run: () => go("/account") },
      { key: "nav-hilfe", section: "Navigation", label: "Hilfe", icon: LifeBuoy, run: () => go("/hilfe") },
      ...(darfAdmin(user)
        ? [{ key: "nav-admin", section: "Navigation", label: "Admin", icon: Settings, run: () => go("/admin") } as Item]
        : []),
    ].filter((i) => match(i.label));

    const actions: Item[] = [
      {
        key: "act-question", section: "Aktionen", label: "Frag den Rat", sub: "Stell deine Frage in eigenen Worten",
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
      {
        key: "act-tour", section: "Aktionen", label: "Lotti-Tour starten", sub: "Einmal durch alles, was Ratslotse kann",
        icon: Play, run: () => { close(); startGuidedTour(); },
      },
      {
        key: "act-feedback", section: "Aktionen", label: "Feedback geben", sub: "Lob, Fehler, Wünsche — direkt an uns",
        icon: MessageCircle, run: () => { close(); openFeedback(); },
      },
      // Der Weg zu Lotti, der auch dann bleibt, wenn der Knopf ausgeblendet
      // ist (Konto → Lotti). Ausblenden heißt wegräumen, nicht abschalten.
      ...(lotti
        ? [{
            key: "act-lotti", section: "Aktionen", label: "Lotti fragen",
            sub: "Sie erklärt, was gerade auf der Seite steht",
            icon: MessageCircleQuestion, run: () => { close(); openLotti(); },
          } as Item]
        : []),
      // Aktionen auch über ihre Unterzeile finden: „schnee“ findet die
      // Festtagsdeko, „dunkel“ den Design-Wechsel.
    ].filter((i) => match(i.label) || (!!i.sub && match(i.sub)));

    // V-02: Die Lupe im Kopf öffnet diese Palette, nicht die Suche — seit dem
    // Split (#455) führte von dort kein Weg mehr in die Beschluss-Suche. Bei
    // leerem Feld steht sie deshalb ganz oben, noch vor dem Zuletzt-Gesehenen.
    const zurSuche: Item[] = q
      ? []
      : [{
          key: "act-suche", section: "Springen", label: "Zur Beschluss-Suche",
          sub: "Volltext mit Filtern nach Ausschuss, Ergebnis und Zeitraum",
          icon: Search, run: () => go("/council"),
        }];

    const recent: Item[] = q
      ? []
      : getRecentDecisions().slice(0, 4).map((r) => ({
          key: `rec-${r.id}`, section: "Zuletzt angesehen", label: r.title,
          sub: `${r.committee} · ${formatDate(r.session_date)}`, icon: History,
          run: () => go(decisionHref(r.id)),
        }));

    const found: Item[] = decisions.map((d) => ({
      key: `dec-${d.id}`, section: "Beschlüsse", label: d.title ?? "Beschluss",
      sub: `${d.committee} · ${formatDate(d.session_date)}`, icon: Scale,
      run: () => go(decisionHref(d.id)),
    }));
    const askRat: Item[] = debounced.length >= 3
      ? [{
          key: "act-ask-rat",
          section: "Frag den Rat",
          label: `„${debounced}“ an „Frag den Rat“ stellen`,
          sub: "Antwort direkt aus Beschlüssen, Vorlagen und Protokollen",
          icon: Sparkles,
          run: () => {
            chipMerken(debounced);
            // Als Übergabe zählt es nur, wenn die Palette die Eingabe als Frage
            // erkannt und den Eintrag nach oben gestellt hat.
            if (isQuestion(debounced)) reportUiEvent("search_question_taken");
            go(frageLink(debounced));
          },
        }]
      : [];
    if (debounced.length >= 3) {
      found.push({
        // Ohne Treffer ist das die Rettungsleine: Die Palette sucht nur in
        // Titeln, die Beschluss-Suche im Volltext.
        key: "dec-all", section: "Beschlüsse",
        label: decisions.length
          ? `Alle Ergebnisse für „${debounced}“`
          : `„${debounced}“ in allen Beschlüssen suchen`,
        icon: Search, run: () => go(`/council?tab=decisions&q=${encodeURIComponent(debounced)}`),
      });
    }

    if (isQuestion(debounced)) {
      return [...zurSuche, ...askRat, ...found, ...nav, ...actions];
    }
    return [...zurSuche, ...recent, ...found, ...askRat, ...nav, ...actions];
  }, [query, debounced, decisions, user, lotti, ideen, neuerRat, notizen, mappe, festtage, deko, go, close]);

  // Aktiven Eintrag im gültigen Bereich halten + sichtbar scrollen.
  useEffect(() => {
    setActive((a) => Math.min(a, Math.max(0, items.length - 1)));
  }, [items.length]);
  useEffect(() => {
    listRef.current?.querySelector(`[data-index="${active}"]`)?.scrollIntoView({ block: "nearest" });
  }, [active]);

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowDown") { e.preventDefault(); setActive((a) => Math.min(a + 1, items.length - 1)); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setActive((a) => Math.max(a - 1, 0)); }
    else if (e.key === "Enter") { e.preventDefault(); items[active]?.run(); }
  };

  // Gruppiert rendern, Index läuft flach über alle Sektionen.
  let index = -1;
  const sections = Array.from(new Set(items.map((i) => i.section)));

  return (
    <DialogPrimitive.Root open={open} onOpenChange={setOpen}>
      <DialogPrimitive.Portal>
        {/* Bewusst KEINE Öffnungs-Animation: ⌘K ist eine Tastatur-Aktion, die
            dutzende Male am Tag feuert — jede Animation macht sie gefühlt
            langsamer (Raycast-Prinzip). */}
        <DialogPrimitive.Overlay className="fixed inset-0 z-50 bg-black/50" />
        <DialogPrimitive.Content
          onOpenAutoFocus={(e) => {
            // Fokus direkt ins Suchfeld statt auf den Dialog-Container.
            e.preventDefault();
            (document.getElementById("cmdk-input") as HTMLInputElement | null)?.focus();
          }}
          className="fixed left-1/2 top-[12vh] z-50 w-[min(94vw,560px)] -translate-x-1/2 overflow-hidden rounded-2xl border border-border bg-card shadow-lifted"
        >
          <DialogPrimitive.Title className="sr-only">Suche und Befehle</DialogPrimitive.Title>
          <div className="flex items-center gap-2 border-b border-border px-4">
            <Search className="h-4 w-4 shrink-0 text-muted-foreground" />
            <input
              id="cmdk-input"
              value={query}
              onChange={(e) => { setQuery(e.target.value); setActive(0); }}
              onKeyDown={onKeyDown}
              placeholder="Suchen oder Befehl eingeben…"
              className="h-12 w-full bg-transparent text-base maus:text-sm text-foreground outline-none placeholder:text-muted-foreground"
              role="combobox"
              aria-expanded="true"
              aria-controls="cmdk-list"
              aria-activedescendant={items[active] ? `cmdk-item-${items[active].key}` : undefined}
            />
            <kbd className="hidden shrink-0 rounded border border-border bg-muted px-1.5 py-0.5 text-[10px] font-medium text-muted-foreground sm:block">
              ESC
            </kbd>
          </div>

          <div ref={listRef} id="cmdk-list" role="listbox" className="max-h-[min(60vh,420px)] overflow-y-auto p-2">
            {searching && decisions.length === 0 && (
              <p className="px-3 py-2 text-xs text-muted-foreground">Suche in Beschlüssen…</p>
            )}
            {items.length === 0 && !searching && (
              <div className="flex flex-col items-center py-8 text-center">
                <Mascot pose="search" className="h-20 w-20" />
                <p className="mt-2 text-sm font-medium text-foreground">Nichts gefunden</p>
                <p className="mt-0.5 text-xs text-muted-foreground">Versuch einen anderen Begriff — oder frag den Rat direkt.</p>
              </div>
            )}
            {sections.map((section) => (
              <div key={section}>
                <p className="px-3 pb-1 pt-3 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
                  {section}
                </p>
                {items.filter((i) => i.section === section).map((item) => {
                  index += 1;
                  const i = index;
                  const Icon = item.icon;
                  const isActive = i === active;
                  return (
                    <button
                      key={item.key}
                      id={`cmdk-item-${item.key}`}
                      data-index={i}
                      role="option"
                      aria-selected={isActive}
                      type="button"
                      onClick={() => item.run()}
                      onMouseMove={() => setActive(i)}
                      className={cn(
                        "flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left text-sm transition-colors",
                        isActive ? "bg-primary/10 text-foreground" : "text-foreground/90",
                      )}
                    >
                      <Icon className={cn("h-4 w-4 shrink-0", isActive ? "text-primary" : "text-muted-foreground")} />
                      <span className="min-w-0 flex-1">
                        <span className="block truncate font-medium">{item.label}</span>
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
