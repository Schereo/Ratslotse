"use client";

import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { History, Search, Sparkles, X } from "lucide-react";
import { Input } from "@/components/ui";
import { api } from "@/lib/api";
import { clearRecentSearches, getRecentSearches, pushRecentSearch } from "@/lib/recent-searches";
import { cn } from "@/lib/utils";

/** Suchfeld mit Lupe, Löschen-Taste (RL-U03) und „Suchen"-Enter auf der
 *  iOS-Tastatur. Das ✕ erscheint ab dem ersten Zeichen, leert und fokussiert
 *  neu — volle Feldhöhe als Touch-Ziel. */
export function SearchBox({
  value, onChange, placeholder, large = false, tour, withHistory = false, action,
}: {
  value: string;
  onChange: (v: string) => void;
  placeholder: string;
  large?: boolean;
  tour?: string;
  /** Design 28a/R6: Verlauf + Vorschläge beim Fokus auf leerem Feld. */
  withHistory?: boolean;
  /** A second key at the right end of the field (the filters): 44 px wide, from
   *  `md` on 6.5 rem with its word. The ✕ moves next to it. */
  action?: React.ReactNode;
}) {
  const ref = useRef<HTMLInputElement>(null);
  const wrapRef = useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState(false);
  const [history, setHistory] = useState<string[]>([]);

  // Der Verlauf liegt in localStorage — erst beim Öffnen lesen, damit ein
  // Eintrag aus derselben Sitzung sofort auftaucht (und der Server-Render
  // nichts vom Gerät weiß).
  const openPanel = () => {
    if (!withHistory) return;
    setHistory(getRecentSearches());
    setOpen(true);
  };

  const suggestions = useQuery({
    queryKey: ["topic-suggestions"],
    queryFn: () =>
      api.get<{ suggestions: { name: string }[] }>("/topics/suggestions").then((d) => d.suggestions),
    // Nur laden, wenn das Panel wirklich offen ist: Der Endpoint prüft
    // Vorschläge notfalls per LLM — er gehört nicht in jeden Seitenaufruf.
    enabled: withHistory && open && !value.trim(),
    staleTime: 30 * 60 * 1000,
  });

  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (!wrapRef.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", onDown);
    return () => document.removeEventListener("mousedown", onDown);
  }, [open]);

  const pick = (v: string) => {
    onChange(v);
    pushRecentSearch(v);
    setOpen(false);
    ref.current?.focus();
  };

  const vorschlaege = (suggestions.data ?? []).map((s) => s.name).slice(0, 5);
  const showPanel = open && !value.trim() && (history.length > 0 || vorschlaege.length > 0);

  return (
    // Verlässt der Fokus das Feld samt Liste (Tab), geht die Liste zu. Sie
    // schloss sonst nur auf Mausklick oder Escape und lag beim Weitertabben
    // über den Filterknöpfen — fokussiert, aber unsichtbar (WCAG 2.4.11).
    <div className="relative" ref={wrapRef}
      onBlur={(e) => { if (!wrapRef.current?.contains(e.relatedTarget as Node | null)) setOpen(false); }}>
      <Search className={cn(
        "pointer-events-none absolute top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground",
        large ? "left-4" : "left-3",
      )} />
      <Input
        ref={ref}
        data-search
        data-tour={tour}
        enterKeyHint="search"
        // Der eigene Verlauf (28a/R6) und die Browser-Autovervollständigung
        // legten sich sonst übereinander — zwei Listen, eine davon mit fremden
        // Einträgen. Rechtschreibprüfung im Suchfeld unterkringelt außerdem
        // jeden Straßennamen.
        autoComplete="off"
        spellCheck={false}
        className={cn(large ? "h-12 rounded-[14px] pl-11 pr-12 text-base" : "pl-9 pr-11", action && "pr-[5.75rem] md:pr-[9.75rem]")}
        placeholder={placeholder}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        onFocus={openPanel}
        onKeyDown={(e) => { if (e.key === "Escape") setOpen(false); }}
      />
      {value && (
        <button
          type="button"
          onClick={() => { onChange(""); ref.current?.focus(); }}
          aria-label="Suche leeren"
          className={cn("absolute inset-y-0 flex w-11 items-center justify-center text-muted-foreground transition-colors hover:text-foreground", action ? "right-12 md:right-[7rem]" : "right-0")}
        >
          <X className="h-4 w-4" />
        </button>
      )}
      {/* The key opens something below the field, so the list there has to go. */}
      {action && <div className="absolute inset-y-0 right-0.5 flex items-center md:right-1.5" onClick={() => setOpen(false)}>{action}</div>}

      {showPanel && (
        // onMouseDown verhindern: sonst verliert das Feld den Fokus, bevor der
        // Klick auf einen Vorschlag ankommt.
        <div
          onMouseDown={(e) => e.preventDefault()}
          className="absolute inset-x-0 top-full z-30 mt-1.5 overflow-hidden rounded-xl border border-border bg-card p-1 shadow-lifted"
        >
          {history.length > 0 && (
            <>
              <p className="flex items-center justify-between gap-2 px-2 pb-1 pt-1.5 text-[11px] font-medium uppercase tracking-wide text-muted-foreground">
                Zuletzt gesucht
                <button
                  type="button"
                  onClick={() => { clearRecentSearches(); setHistory([]); }}
                  className="rounded px-1 py-0.5 text-[11px] normal-case tracking-normal transition-colors hover:text-foreground"
                >
                  Löschen
                </button>
              </p>
              {history.map((h) => (
                <button
                  key={h} type="button" onClick={() => pick(h)}
                  className="flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-left text-sm text-foreground transition-colors hover:bg-accent"
                >
                  <History className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
                  <span className="truncate">{h}</span>
                </button>
              ))}
            </>
          )}
          {vorschlaege.length > 0 && (
            <>
              <p className="px-2 pb-1 pt-2 text-[11px] font-medium uppercase tracking-wide text-muted-foreground">
                Gerade im Rat
              </p>
              {vorschlaege.map((s) => (
                <button
                  key={s} type="button" onClick={() => pick(s)}
                  className="flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-left text-sm text-foreground transition-colors hover:bg-accent"
                >
                  <Sparkles className="h-3.5 w-3.5 shrink-0 text-signal-ink" />
                  <span className="truncate">{s}</span>
                </button>
              ))}
            </>
          )}
        </div>
      )}
    </div>
  );
}
