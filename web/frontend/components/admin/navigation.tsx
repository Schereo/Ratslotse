"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { Activity, BookOpen, Gauge, LayoutDashboard, Server } from "lucide-react";
import { api } from "@/lib/api";
import { featureAktiv, useAppConfig } from "@/lib/features";
import type { ApiAntwort } from "@/lib/vertrag";
import { cn } from "@/lib/utils";
import { UnreadBadge, feedbackLabel, useUnreadFeedback } from "@/components/nav";

/** Five areas since 12/2026 (Tim's redesign): each starts with an overview
 *  page, the detail tabs follow. `hidden` views belong to the area but have
 *  no tab of their own — they are reached from a link on a page, and the tab
 *  named in `under` stays highlighted. */
const GROUPS = [
  { label: "Überblick", icon: LayoutDashboard, views: [["stats", "Überblick"]], hidden: [] },
  { label: "Nutzung", icon: Activity,
    views: [["nutzung", "Übersicht"], ["users", "Konten"], ["konten", "Neue Konten"], ["emails", "E-Mails"], ["reichweite", "Reichweite"], ["mcp", "Agenten"]],
    hidden: [["aktivitaet", "nutzung"]] },
  { label: "Qualität", icon: Gauge,
    views: [["qualitaet", "Übersicht"], ["antworten", "Antworten"], ["feedback", "Rückmeldungen"], ["wirkung", "Messungen"], ["pipelines", "Benchmarks"]],
    hidden: [["lotti", "qualitaet"], ["laeufe", "pipelines"], ["vergleich", "pipelines"]] },
  { label: "Inhalte", icon: BookOpen,
    views: [["inhalte", "Übersicht"], ["orte", "Ortskandidaten"], ["quiz", "Quiz"], ["viertel", "Mein Viertel"], ["themen", "Zusammengeführte Themen"], ["news", "Neuigkeiten"]],
    hidden: [] },
  { label: "Betrieb", icon: Server,
    views: [["betrieb", "Übersicht"], ["system", "System"], ["jobs", "Cron-Jobs"], ["fehler", "Fehler"], ["llm", "Modellkosten"], ["live", "Live-Probe"]],
    hidden: [] },
] as const;

type Group = typeof GROUPS[number];
export type AdminView = Group["views"][number][0] | Group["hidden"][number][0];

type Pairs = readonly (readonly [string, string])[];
const pairs = (g: Group): Pairs => [...g.views, ...g.hidden];
const ALL_VIEWS = GROUPS.flatMap((g) => pairs(g).map(([k]) => k));
const groupOf = (view: AdminView) => GROUPS.find((g) => pairs(g).some(([k]) => k === view)) ?? GROUPS[0];
/** The tab that stands for a view: itself, or for a hidden one its `under`. */
const tabOf = (view: AdminView): string =>
  GROUPS.flatMap((g): Pairs => g.hidden).find(([k]) => k === view)?.[1] ?? view;

type Inhalte = ApiAntwort<"/admin/content">;

/** Pages with an address of their own that belong to an area. The fact check lies
 *  open next to a running session and needs the whole screen. */
const PAGES = [{ area: "Inhalte", href: "/admin/faktencheck", label: "Faktencheck", feature: "live-faktencheck" }] as const;

/** Open reviews in the content area — the number on its tab. Same query key
 *  as the content page, so both show the same and fetch once. */
export function useOpenReviews(): number {
  const { data } = useQuery({
    queryKey: ["admin", "content"],
    queryFn: () => api.get<Inhalte>("/admin/content"),
    staleTime: 60_000,
  });
  return data ? data.place_candidates + data.quiz_reported + data.district_reports_open : 0;
}

const reviewLabel = (n: number) => `${n} ${n === 1 ? "offene Prüfung" : "offene Prüfungen"}`;

/** Hash links work in the static app export, on reload and with browser Back. */
export function useAdminView() {
  const [view, setView] = useState<AdminView>("stats");
  const [route, setRoute] = useState("");
  useEffect(() => {
    const read = () => {
      const [hash, query = ""] = window.location.hash.slice(1).split("?");
      setRoute(query);
      setView(ALL_VIEWS.includes(hash) ? hash as AdminView : "stats");
    };
    read();
    const navigate = () => { read(); window.scrollTo({ top: 0, behavior: "instant" }); };
    window.addEventListener("hashchange", navigate);
    return () => window.removeEventListener("hashchange", navigate);
  }, []);
  return [view, route] as const;
}

export function AdminNavigation({ view }: { view: AdminView }) {
  const current = groupOf(view);
  const tab = tabOf(view);
  // Dieselbe Zahl wie am „Admin"-Eintrag der Seitenleiste — sie führt hier
  // weiter bis zu dem Reiter, in dem sie sich abarbeiten lässt. Das Panel
  // rendert nur für Admins, die Abfragen dürfen also immer laufen.
  const openFeedback = useUnreadFeedback(true);
  const openReviews = useOpenReviews();
  const config = useAppConfig().data;
  const pages = PAGES.filter((p) => p.area === current.label && featureAktiv(config, p.feature));
  const groupBadge = (label: string): [number, string] =>
    label === "Qualität" ? [openFeedback, feedbackLabel(openFeedback)]
      : label === "Inhalte" ? [openReviews, reviewLabel(openReviews)] : [0, ""];
  return (
    <div className="mt-6">
      <nav aria-label="Admin-Bereiche" className="grid grid-cols-3 gap-1 rounded-2xl border border-border bg-card p-1.5 sm:grid-cols-5">
        {GROUPS.map(({ label, icon: Icon, views }) => {
          const active = label === current.label;
          const [n, nLabel] = groupBadge(label);
          return (
            <a key={label} href={`#${active ? view : views[0][0]}`} aria-current={active ? "true" : undefined}
              className={cn("flex min-h-12 items-center justify-center gap-2 rounded-xl px-2 py-3 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                active ? "bg-primary/10 text-primary" : "text-muted-foreground hover:bg-muted hover:text-foreground")}>
              <Icon className="hidden h-4 w-4 shrink-0 sm:block" aria-hidden />{label}
              <UnreadBadge n={n} label={nLabel} className="ml-0" />
            </a>
          );
        })}
      </nav>
      {current.views.length > 1 && (
        <nav aria-label={`${current.label} im Detail`} className="mt-3 flex flex-wrap gap-x-4 gap-y-1 border-b border-border px-1">
          {current.views.map(([key, label]) => (
            <a key={key} href={`#${key}`} aria-current={tab === key ? "page" : undefined}
              className={cn("flex min-h-11 items-center gap-1.5 border-b-2 py-2 text-sm transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                tab === key ? "border-primary font-semibold text-primary" : "border-transparent text-muted-foreground hover:text-foreground")}>
              {label}
              {key === "feedback" && <UnreadBadge n={openFeedback} label={feedbackLabel(openFeedback)} className="ml-0" />}
            </a>
          ))}
          {pages.map(({ href, label }) => (
            <Link key={href} href={href}
              className="flex min-h-11 items-center border-b-2 border-transparent py-2 text-sm text-muted-foreground transition-colors hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary">
              {label}
            </Link>
          ))}
        </nav>
      )}
    </div>
  );
}
