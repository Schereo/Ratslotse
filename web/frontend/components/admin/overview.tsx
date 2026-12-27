"use client";

import { useQuery } from "@tanstack/react-query";
import { ArrowRight, RefreshCw } from "lucide-react";
import { api } from "@/lib/api";
import type { ApiAntwort } from "@/lib/vertrag";
import { Button, Card, ErrorState } from "@/components/ui";
import { deZahl, mitVorzeichen } from "@/components/grafik/format";
import { cn } from "@/lib/utils";
import { seitenName } from "./statistics";

/** The start page of the admin area (since 12/2026).
 *
 *  Tim's finding, 18.12.2026: many numbers of equal weight, and it was hard to
 *  see whether something is wrong. So this page sorts instead of listing —
 *  what a rule flagged, what waits to be worked through, the week against the
 *  weeks before — and names every check that found nothing in ONE small line.
 *  What has no problem is not shown large.
 *
 *  The rules and the numbers come from `GET /admin/overview`
 *  (`web/backend/app/ueberblick.py`); nothing is computed here but the
 *  spelling of a number. */
type Ueberblick = ApiAntwort<"/admin/overview">;
type Zeile = Ueberblick["rows"][number];

const tagKurz = (iso: string) => `${iso.slice(8, 10)}.${iso.slice(5, 7)}.`;
const tagLang = (iso: string) => `${tagKurz(iso)}${iso.slice(0, 4)}`;

function wert(z: Zeile, v: number, nachkomma = 0): string {
  return z.unit === "usd" ? `${deZahl(v, 2)} $` : deZahl(v, nachkomma);
}

/** The change against the week before: absolute, with its sign. A percentage
 *  of 2 → 4 new accounts would read "+100 %". */
function Veraenderung({ z }: { z: Zeile }) {
  if (z.change === 0) return <span className="text-muted-foreground">±0</span>;
  const text = z.unit === "usd" ? `${mitVorzeichen(z.change, 2)} $` : mitVorzeichen(z.change, 0);
  const guenstig = z.good === "none" ? null : (z.change > 0) === (z.good === "up");
  return (
    <span className={cn("font-semibold",
      guenstig == null ? "text-foreground" : guenstig ? "text-green-800 dark:text-green-300" : "text-red-800 dark:text-red-300")}>
      {text}
      {guenstig != null && <span className="sr-only">, {guenstig ? "günstige" : "ungünstige"} Entwicklung</span>}
    </span>
  );
}

/** Eight weeks as bars. A zero gets no decorative height; the values are in
 *  the label, because the bars alone say nothing to a screen reader. */
function Wochenbalken({ z, enden }: { z: Zeile; enden: string[] }) {
  const max = Math.max(...z.values);
  return (
    <span role="img" className="flex h-7 w-28 items-end gap-1"
      aria-label={`${z.label} je Woche: ${z.values.map((v, i) => `bis ${tagKurz(enden[i])} ${wert(z, v)}`).join(", ")}`}>
      {z.values.map((v, i) => (
        <span key={enden[i]} title={`bis ${tagKurz(enden[i])}: ${wert(z, v)}`}
          className={cn("flex-1 rounded-t-[3px]", i === z.values.length - 1 ? "bg-primary" : "bg-primary/40")}
          style={{ height: max > 0 ? `${(v / max) * 100}%` : 0 }} />
      ))}
    </span>
  );
}

export function Liste({ titel, anzahl, children }: { titel: string; anzahl: number; children: React.ReactNode }) {
  return (
    <Card className="px-5 pb-1 pt-5">
      <div className="flex items-baseline justify-between gap-3">
        <h3 className="font-display text-lg font-bold">{titel}</h3>
        <span className="font-mono text-xs text-muted-foreground">{anzahl === 1 ? "1 Eintrag" : `${anzahl} Einträge`}</span>
      </div>
      <ul className="mt-2">{children}</ul>
    </Card>
  );
}

export function Eintrag({ zahl, titel, detail, view }: { zahl: string; titel: string; detail?: string; view: string }) {
  return (
    <li className="border-b border-border last:border-0">
      <a href={`#${view}`} className="group flex min-h-14 items-center gap-4 py-3 hover:text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary">
        <span className="min-w-14 shrink-0 font-display text-xl font-bold tabular-nums">{zahl}</span>
        <span className="min-w-0 flex-1">
          <span className="block text-sm font-semibold">{titel}</span>
          {detail && <span className="mt-0.5 block text-sm leading-snug text-muted-foreground">{detail}</span>}
        </span>
        <ArrowRight className="h-4 w-4 shrink-0 text-muted-foreground transition-transform group-hover:translate-x-1" aria-hidden />
      </a>
    </li>
  );
}

export function AdminOverview() {
  const q = useQuery({ queryKey: ["admin", "overview"], queryFn: () => api.get<Ueberblick>("/admin/overview") });
  const d = q.data;

  if (q.isPending) return <p className="py-10 text-sm text-muted-foreground">Wird geladen…</p>;
  if (q.isError || !d) return <ErrorState title="Der Überblick konnte nicht geladen werden" onRetry={() => void q.refetch()} busy={q.isFetching} />;

  const enden = d.week_ends;
  const th = "px-3 py-2 text-right font-mono text-xs font-medium uppercase tracking-wide text-muted-foreground";
  const td = "px-3 py-3 text-right tabular-nums";

  return (
    <div className="@container space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="font-mono text-xs tracking-wide text-muted-foreground">WOCHE BIS {tagLang(enden[enden.length - 1])}</p>
          <h2 className="mt-1 font-display text-2xl font-bold tracking-tight">Überblick</h2>
        </div>
        <Button variant="secondary" size="sm" disabled={q.isFetching} onClick={() => void q.refetch()}>
          <RefreshCw className={cn("h-4 w-4", q.isFetching && "animate-spin")} aria-hidden />{q.isFetching ? "Lädt…" : "Aktualisieren"}
        </Button>
      </div>

      {(d.findings.length > 0 || d.open_items.length > 0) && (
        <div className="grid items-start gap-5 @4xl:grid-cols-2">
          {d.findings.length > 0 && (
            <Liste titel="Auffälligkeiten" anzahl={d.findings.length}>
              {d.findings.map((f) => (
                <Eintrag key={f.key} zahl={f.value} titel={f.title} view={f.view}
                  detail={f.route && f.route_count != null ? `${f.detail} · ${deZahl(f.route_count)} auf „${seitenName(f.route)}“` : f.detail} />
              ))}
            </Liste>
          )}
          {d.open_items.length > 0 && (
            <Liste titel="Offene Punkte" anzahl={d.open_items.length}>
              {d.open_items.map((o) => <Eintrag key={o.key} zahl={deZahl(o.count)} titel={o.title} view={o.view} />)}
            </Liste>
          )}
        </div>
      )}

      <Card className="p-5">
        <div className="flex items-baseline justify-between gap-3">
          <h3 className="font-display text-lg font-bold">Wochenvergleich</h3>
          <span className="font-mono text-xs text-muted-foreground">{enden.length} Wochen</span>
        </div>
        {/* `relative`: the screen-reader text in the change column is
            positioned absolutely; without a positioned scroll container it
            escapes the clipping and widens the whole page (measured at 390 px:
            432 px wide). */}
        <div tabIndex={0} className="relative mt-3 overflow-x-auto rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary">
          <table className="w-full min-w-[40rem] border-collapse text-sm">
            <thead>
              <tr className="border-b border-border">
                <th scope="col" className={cn(th, "pl-0 text-left")}>Kennzahl</th>
                <th scope="col" className={th}>Diese Woche</th>
                <th scope="col" className={th}>Vorwoche</th>
                <th scope="col" className={th}>Veränderung</th>
                <th scope="col" className={th}>Mittel 4 Vorwochen</th>
                <th scope="col" className={cn(th, "pr-0")}>{tagKurz(enden[0])} bis {tagKurz(enden[enden.length - 1])}</th>
              </tr>
            </thead>
            <tbody>
              {d.rows.map((z) => (
                <tr key={z.key} className="border-b border-border last:border-0 hover:bg-muted/40">
                  <th scope="row" className="py-3 pr-3 text-left font-semibold">
                    {z.label}
                    {z.key === "guest_views" && (
                      <span className="mt-0.5 block text-xs font-normal text-muted-foreground">
                        {d.single_page_direct == null
                          ? "Vermutlich automatische Aufrufe: noch keine Grundlage"
                          : `ohne ${deZahl(d.single_page_direct)} vermutlich automatische (eine Seite, ohne Verweis)`}
                      </span>
                    )}
                  </th>
                  <td className={cn(td, "font-semibold")}>{wert(z, z.current)}</td>
                  <td className={td}>{wert(z, z.previous)}</td>
                  <td className={td}><Veraenderung z={z} /></td>
                  <td className={cn(td, "text-muted-foreground")}>{wert(z, z.mean4, 1)}</td>
                  <td className="py-3 pl-3"><span className="flex justify-end"><Wochenbalken z={z} enden={enden} /></span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <p className="text-sm text-muted-foreground">
        {d.findings.length === 0 && "Keine Auffälligkeiten. "}
        {d.quiet.length > 0 && <>Unauffällig: {d.quiet.join(" · ")}</>}
      </p>
      <p className="text-xs leading-relaxed text-muted-foreground">
        Eine Woche umfasst die sieben Tage bis zum genannten Datum. Kontozahlen ohne Betreiber- und Testkonten.
      </p>
    </div>
  );
}
