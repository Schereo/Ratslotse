"use client";

import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { scaleLinear } from "d3-scale";
import { line } from "d3-shape";
import { Download, RefreshCw } from "lucide-react";
import { api } from "@/lib/api";
import type { ApiAntwort } from "@/lib/vertrag";
import { useBreite } from "@/lib/use-breite";
import { Badge, Button, Card, ErrorState, Segmented, Spinner, toast } from "@/components/ui";
import { StatKicker } from "@/components/admin-charts";
import { deZahl } from "@/components/grafik/format";
import {
  AbleseBeschreibung,
  AbleseFlaeche,
  Ableseleiste,
  useAblesen,
  useAbleseId,
  type AbleseStelle,
} from "@/components/grafik/ablesen";
import { cn } from "@/lib/utils";

type SystemData = ApiAntwort<"/admin/system">;
type SystemPoint = SystemData["points"][number];
type SystemRoute = SystemData["routes"][number];
type SystemPeak = SystemData["ram_peaks"][number];

type LineSeries = {
  key: string;
  label: string;
  values: (number | null)[];
  color: string;
  dashed?: boolean;
  unit: string;
};

const HOUR_OPTIONS = [
  { value: "6", label: "6 Std." },
  { value: "24", label: "24 Std." },
  { value: "168", label: "7 Tage" },
  { value: "336", label: "14 Tage" },
];

const th = "py-2 pl-3 text-right font-mono text-[11px] font-medium uppercase tracking-wide text-muted-foreground first:pl-0 first:text-left";
const td = "border-t border-border py-2 pl-3 text-right tabular-nums whitespace-nowrap first:pl-0 first:text-left";
const scrollRegion = "overflow-x-auto rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary";

function parseUtc(ts: string): Date {
  return new Date(/[Z+-]\d{2}:?\d{2}$|Z$/.test(ts) ? ts : `${ts}Z`);
}

function fmtTime(ts: string, multiDay: boolean): string {
  const d = parseUtc(ts);
  if (Number.isNaN(d.getTime())) return ts;
  if (multiDay) {
    return `${d.toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit" })} ${d.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" })}`;
  }
  return d.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" });
}

function fmtMb(val: number | null | undefined, digits = 0): string {
  if (val == null || Number.isNaN(val)) return "–";
  if (val >= 1024) return `${deZahl(val / 1024, val >= 10240 ? 1 : 2)} GB`;
  return `${deZahl(val, digits)} MB`;
}

function fmtMs(val: number | null | undefined): string {
  if (val == null || Number.isNaN(val)) return "–";
  if (val >= 1000) return `${deZahl(val / 1000, 2)} s`;
  return `${deZahl(val, 0)} ms`;
}

function fmtPct(val: number | null | undefined): string {
  if (val == null || Number.isNaN(val)) return "–";
  return `${deZahl(val, 1)} %`;
}

function fmtUptime(sec: number): string {
  if (sec < 60) return `${Math.round(sec)} s`;
  const min = Math.floor(sec / 60);
  if (min < 60) return `${min} min`;
  const h = Math.floor(min / 60);
  if (h < 24) return `${h} h ${min % 60} min`;
  const d = Math.floor(h / 24);
  return `${d} d ${h % 24} h`;
}

function fmtCronDuration(sec: number | null | undefined): string {
  if (sec == null || Number.isNaN(sec)) return "–";
  if (sec < 60) return `${deZahl(sec, sec < 10 ? 1 : 0)} s`;
  const total = Math.round(sec);
  if (total < 3600) {
    const m = Math.floor(total / 60);
    const s = total % 60;
    return s > 0 ? `${m}m ${s}s` : `${m} min`;
  }
  const h = Math.floor(total / 3600);
  const m = Math.round((total % 3600) / 60);
  return m > 0 ? `${h}h ${m}m` : `${h} h`;
}

function fmtBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${deZahl(bytes / 1024, 1)} KB`;
  return `${deZahl(bytes / (1024 * 1024), 2)} MB`;
}

function MultiLineChart({
  title,
  subtitle,
  points,
  series,
  unit,
  multiDay,
  extraValues,
}: {
  title: string;
  subtitle: string;
  points: SystemPoint[];
  series: LineSeries[];
  unit: string;
  multiDay: boolean;
  extraValues?: (p: SystemPoint) => { label: string; value: string }[];
}) {
  const { box, breite } = useBreite(600, 210);
  const id = useAbleseId();
  const steuerung = useAblesen(points.length, Math.max(points.length - 1, 0));

  const maxVal = useMemo(() => {
    let m = 0;
    for (const s of series) {
      for (const v of s.values) {
        if (v != null && v > m) m = v;
      }
    }
    return m > 0 ? m * 1.1 : 10;
  }, [series]);

  const height = 210;
  const links = 52;
  const rechts = Math.max(links + 80, breite - 12);
  const oben = 14;
  const unten = height - 28;
  const x = (i: number) =>
    points.length <= 1 ? (links + rechts) / 2 : links + (i / (points.length - 1)) * (rechts - links);
  const y = scaleLinear().domain([0, maxVal]).nice(4).range([unten, oben]);
  const ticks = y.ticks(4);
  const achse =
    points.length <= 1
      ? points.length === 1
        ? [0]
        : []
      : [...new Set(breite < 380 ? [0, points.length - 1] : [0, Math.floor((points.length - 1) / 2), points.length - 1])];

  const stellen: AbleseStelle[] = points.map((p, i) => {
    const werte = [
      ...series.map((s) => {
        const v = s.values[i];
        return {
          label: s.label,
          value: v == null ? "–" : `${deZahl(v, unit === "%" ? 1 : 0)} ${s.unit}`,
          farbe: s.color,
        };
      }),
      ...(extraValues ? extraValues(p) : []),
    ];
    const tLabel = fmtTime(p.ts, multiDay);
    return {
      title: tLabel,
      werte,
      vorlesen: `${tLabel}: ${werte.map((w) => `${w.label} ${w.value}`).join(", ")}`,
    };
  });

  const hasData = series.some((s) => s.values.some((v) => v != null));

  return (
    <Card className="p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="font-display text-lg font-bold">{title}</h3>
        <span className="font-mono text-xs text-muted-foreground">{subtitle}</span>
      </div>
      <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
        {series.map((s) => (
          <span key={s.key} className="inline-flex items-center gap-1.5">
            <span
              className="inline-block h-0.5 w-3.5 rounded-full"
              style={{
                backgroundColor: s.dashed ? "transparent" : s.color,
                borderTop: s.dashed ? `2px dashed ${s.color}` : undefined,
              }}
              aria-hidden
            />
            {s.label}
          </span>
        ))}
      </div>
      <div ref={box} className="mt-3 min-w-0">
        {points.length === 0 || !hasData ? (
          <p className="py-10 text-sm text-muted-foreground">
            Für diesen Zeitraum liegen noch keine Verlaufs-Messpunkte vor — der Dienst schreibt minütlich.
          </p>
        ) : (
          <>
            <AbleseBeschreibung id={id}>
              {title}. Mit Pfeiltasten, Maus oder Antippen einzelne Zeitpunkte ablesen.
            </AbleseBeschreibung>
            <svg
              width="100%"
              height={height}
              viewBox={`0 0 ${breite} ${height}`}
              role="group"
              aria-label={title}
              aria-describedby={id}
            >
              <g aria-hidden>
                {ticks.map((t) => (
                  <g key={t}>
                    <line
                      x1={links}
                      x2={rechts}
                      y1={y(t)}
                      y2={y(t)}
                      className="stroke-border"
                      strokeDasharray={t === 0 ? undefined : "3 4"}
                    />
                    <text
                      x={links - 8}
                      y={y(t) + 4}
                      textAnchor="end"
                      className="fill-muted-foreground text-[11px] tabular-nums"
                    >
                      {deZahl(t, 0)}
                    </text>
                  </g>
                ))}
                {series.map((s) => {
                  const gen = line<number | null>()
                    .defined((d): d is number => d != null && Number.isFinite(d))
                    .x((_, i) => x(i))
                    .y((d) => y(d as number));
                  const d = gen(s.values) ?? "";
                  return (
                    <path
                      key={s.key}
                      d={d}
                      fill="none"
                      stroke={s.color}
                      strokeWidth={s.dashed ? 1.6 : 2}
                      strokeDasharray={s.dashed ? "4 3" : undefined}
                      strokeLinejoin="round"
                      strokeLinecap="round"
                    />
                  );
                })}
                {achse.map((idx, k) => (
                  <text
                    key={idx}
                    x={k === 0 ? links : k === achse.length - 1 ? rechts : x(idx)}
                    y={height - 6}
                    textAnchor={k === 0 ? "start" : k === achse.length - 1 ? "end" : "middle"}
                    className="fill-muted-foreground text-[11px]"
                  >
                    {fmtTime(points[idx].ts, multiDay)}
                  </text>
                ))}
              </g>
              <AbleseFlaeche
                stellen={stellen}
                steuerung={steuerung}
                x={x}
                xVon={links}
                xBis={rechts}
                yVon={oben}
                hoehe={unten - oben}
                gruppe="Messpunkte"
                marken={(i) =>
                  series
                    .map((s) =>
                      s.values[i] != null ? { y: y(s.values[i] as number), farbe: s.color } : null,
                    )
                    .filter((m): m is { y: number; farbe: string } => m != null)
                }
              />
            </svg>
            <Ableseleiste
              stelle={stellen[steuerung.aktiv]}
              steuerung={steuerung}
              haftet={false}
              note="Antippen oder mit ← → ablesen"
            />
          </>
        )}
      </div>
    </Card>
  );
}

function PeakTable({
  title,
  peaks,
  kind,
}: {
  title: string;
  peaks: SystemPeak[];
  kind: "ram" | "cpu";
}) {
  return (
    <Card className="p-5">
      <h3 className="font-display text-lg font-bold">{title}</h3>
      {peaks.length === 0 ? (
        <p className="mt-3 text-sm text-muted-foreground">Noch keine Spitzen erfasst.</p>
      ) : (
        <div tabIndex={0} className={cn("mt-3", scrollRegion)}>
          <table className="w-full border-collapse text-sm">
            <thead>
              <tr>
                <th scope="col" className={th}>Zeit</th>
                <th scope="col" className={th}>{kind === "ram" ? "RAM" : "CPU / Load"}</th>
                <th scope="col" className={th}>API×</th>
                <th scope="col" className={th}>Parall.</th>
                <th scope="col" className={cn(th, "text-left")}>Aktive Crons / Top-Prozess</th>
              </tr>
            </thead>
            <tbody>
              {peaks.map((p, i) => (
                <tr key={`${p.ts}-${i}`}>
                  <td className={cn(td, "whitespace-nowrap font-mono text-xs")}>{fmtTime(p.ts, true)}</td>
                  <td className={cn(td, "whitespace-nowrap font-semibold")}>
                    {kind === "ram"
                      ? fmtMb(p.value)
                      : p.cpu_pct != null
                        ? fmtPct(p.cpu_pct)
                        : deZahl(p.value, 2)}
                  </td>
                  <td className={td}>{p.api_count ?? "–"}</td>
                  <td className={td}>{p.inflight_peak ?? "–"}</td>
                  <td className={cn(td, "whitespace-normal break-words text-left text-xs text-muted-foreground")}>
                    {p.active_crons.length > 0 && (
                      <span className="block font-medium text-foreground">
                        Crons: {p.active_crons.join(", ")}
                      </span>
                    )}
                    {p.top_process && <span className="block">{p.top_process}</span>}
                    {p.active_crons.length === 0 && !p.top_process && "–"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

export function SystemTab() {
  const [hours, setHours] = useState(24);
  const [routeSort, setRouteSort] = useState<"sum_ms" | "p95_ms" | "count" | "avg_cpu_ms">("sum_ms");

  const q = useQuery({
    queryKey: ["admin", "system", hours],
    queryFn: () => api.get<SystemData>(`/admin/system?hours=${hours}`),
    refetchInterval: 60_000,
  });

  const sortedRoutes = useMemo(() => {
    const list: SystemRoute[] = q.data ? [...q.data.routes] : [];
    list.sort((a, b) => (b[routeSort] ?? -1) - (a[routeSort] ?? -1));
    return list;
  }, [q.data, routeSort]);

  const exportJson = () => {
    if (!q.data) return;
    const blob = new Blob([JSON.stringify(q.data, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `ratslotse-system-${hours}h-${new Date().toISOString().slice(0, 16).replace(":", "")}.json`;
    a.click();
    URL.revokeObjectURL(url);
    toast.success("Messdaten als JSON heruntergeladen");
  };

  if (q.isLoading) return <Spinner />;
  if (q.error || !q.data) {
    return (
      <ErrorState
        title="Systemdaten konnten nicht geladen werden"
        onRetry={() => void q.refetch()}
      />
    );
  }

  const d = q.data;
  const { live, summary, points } = d;
  const multiDay = hours > 24;
  const cgContainer = live.cgroup.scope === "container" && live.cgroup.mem_current_mb != null;
  const mainRamNow = cgContainer ? live.cgroup.mem_current_mb : live.mem.mem_used_mb;
  const mainRamMax = cgContainer ? live.cgroup.mem_max_mb : live.mem.mem_total_mb;
  const dbTotalMb = live.databases.reduce((acc, f) => acc + f.size_mb + f.wal_mb + f.shm_mb, 0);
  const internals = live.api_internals;
  const hasDevSeries = points.some((p) => (p.dev_rss_mb ?? 0) > 0);
  const hasContainerSeries = cgContainer || (points.some((p) => p.cgroup_mem_mb != null) && !points.some((p) => p.mem_used_mb != null));

  const ramSeries: LineSeries[] = [
    ...(hasContainerSeries
      ? [{ key: "cgroup", label: "Cgroup", values: points.map((p) => p.cgroup_mem_mb), color: "hsl(var(--primary))", unit: "MB" }]
      : [{ key: "host", label: "Host-RAM", values: points.map((p) => p.mem_used_mb), color: "hsl(var(--primary))", unit: "MB" }]),
    { key: "api", label: "API-RSS", values: points.map((p) => p.api_rss_mb), color: "hsl(var(--sys-api))", unit: "MB" },
    { key: "fe", label: "Frontend", values: points.map((p) => p.frontend_rss_mb), color: "hsl(var(--sys-fe))", unit: "MB" },
    { key: "cron", label: "Cron-RSS", values: points.map((p) => p.cron_rss_mb), color: "hsl(var(--sys-cron))", unit: "MB" },
    ...(hasDevSeries
      ? [{ key: "dev", label: "Dev-Container", values: points.map((p) => p.dev_rss_mb), color: "hsl(var(--sys-dev))", unit: "MB" }]
      : []),
    { key: "swap", label: "Swap", values: points.map((p) => p.swap_used_mb), color: "hsl(var(--muted-foreground))", dashed: true, unit: "MB" },
  ];

  const cpuSeries: LineSeries[] = [
    { key: "cpu", label: "CPU", values: points.map((p) => p.cpu_pct), color: "hsl(var(--primary))", unit: "%" },
    { key: "iowait", label: "I/O-Wait", values: points.map((p) => p.iowait_pct), color: "hsl(var(--sys-api))", unit: "%" },
    { key: "psi_io", label: "PSI I/O", values: points.map((p) => p.psi_io_some), color: "hsl(var(--sys-cron))", dashed: true, unit: "%" },
    { key: "psi_mem", label: "PSI Mem", values: points.map((p) => p.psi_mem_full), color: "hsl(var(--destructive))", dashed: true, unit: "%" },
  ];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="font-mono text-xs uppercase tracking-wide text-muted-foreground">
            {live.host} · {live.platform} · {live.cpu_count} Kerne · {deZahl(summary.sample_count)} Messpunkte
          </p>
          <h2 className="mt-1 font-display text-2xl font-bold tracking-tight">System &amp; Ressourcen</h2>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Segmented value={String(hours)} onChange={(v) => setHours(Number(v))} options={HOUR_OPTIONS} />
          <Button variant="secondary" size="sm" className="min-h-11 gap-1.5" onClick={() => void q.refetch()}>
            <RefreshCw className={cn("h-4 w-4", q.isFetching && "animate-spin")} aria-hidden />
            Aktualisieren
          </Button>
          <Button variant="secondary" size="sm" className="min-h-11 gap-1.5" onClick={exportJson}>
            <Download className="h-4 w-4" aria-hidden />
            JSON
          </Button>
        </div>
      </div>

      {/* KPI cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card className="p-4">
          <StatKicker>{cgContainer ? "RAM (Cgroup)" : "RAM (Host)"}</StatKicker>
          <p className="mt-1.5 font-display text-[26px] font-extrabold leading-none tracking-tight tabular-nums">
            {fmtMb(mainRamNow ?? live.self.self_rss_mb)}
          </p>
          <p className="mt-2 text-xs text-muted-foreground">
            {mainRamMax ? `von ${fmtMb(mainRamMax)} · ` : ""}
            Peak {fmtMb(cgContainer ? summary.peak_cgroup_mem_mb : summary.peak_mem_used_mb)}
            {" · "}Swap {fmtMb(live.mem.swap_used_mb)}
          </p>
        </Card>

        <Card className="p-4">
          <StatKicker>CPU &amp; Load</StatKicker>
          <p className="mt-1.5 font-display text-[26px] font-extrabold leading-none tracking-tight tabular-nums">
            {live.cpu.cpu_pct != null ? fmtPct(live.cpu.cpu_pct) : live.load_1m != null ? deZahl(live.load_1m, 2) : "–"}
          </p>
          <p className="mt-2 text-xs text-muted-foreground">
            {summary.peak_cpu_pct != null
              ? `Ø ${fmtPct(summary.avg_cpu_pct)} · Peak ${fmtPct(summary.peak_cpu_pct)}`
              : `Load ${live.load_1m != null ? deZahl(live.load_1m, 2) : "–"} / ${live.load_5m != null ? deZahl(live.load_5m, 2) : "–"} / ${live.load_15m != null ? deZahl(live.load_15m, 2) : "–"}`}
            {live.psi.memory.full_avg10 != null ? ` · PSI Mem ${deZahl(live.psi.memory.full_avg10, 1)}` : ""}
          </p>
        </Card>

        <Card className="p-4">
          <StatKicker>API-Prozess ({internals.color})</StatKicker>
          <p className="mt-1.5 font-display text-[26px] font-extrabold leading-none tracking-tight tabular-nums">
            {fmtMb(live.self.self_rss_mb)}
          </p>
          <p className="mt-2 text-xs text-muted-foreground">
            {live.self.self_pss_mb != null ? `PSS ${fmtMb(live.self.self_pss_mb)} · ` : ""}
            Laufzeit {fmtUptime(internals.uptime_s)}
            {summary.max_api_count != null && summary.max_api_count > 1 ? ` · bis ${summary.max_api_count}× parallel` : ""}
            {live.cgroup.scope === "service" && live.cgroup.mem_peak_mb != null
              ? ` · Cgroup-Peak ${fmtMb(live.cgroup.mem_peak_mb)}`
              : ""}
            {live.cgroup.scope === "service" && live.cgroup.cpu_throttled_pct != null
              ? ` · Throttle ${fmtPct(live.cgroup.cpu_throttled_pct)}`
              : ""}
          </p>
        </Card>

        <Card className="p-4">
          <StatKicker>Platte &amp; Datenbanken</StatKicker>
          <p className="mt-1.5 font-display text-[26px] font-extrabold leading-none tracking-tight tabular-nums">
            {live.disk.disk_free_pct != null ? `${deZahl(live.disk.disk_free_pct, 1)} % frei` : "–"}
          </p>
          <p className="mt-2 text-xs text-muted-foreground">
            {live.disk.disk_used_gb != null && live.disk.disk_total_gb != null
              ? `${deZahl(live.disk.disk_used_gb, 1)} / ${deZahl(live.disk.disk_total_gb, 1)} GB · `
              : ""}
            DBs + WAL {fmtMb(dbTotalMb)}
          </p>
        </Card>
      </div>

      {/* Time-series charts */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <MultiLineChart
          title="RAM-Verlauf"
          subtitle="Spitzen je Intervall · MB"
          points={points}
          series={ramSeries}
          unit="MB"
          multiDay={multiDay}
          extraValues={(p) => [
            { label: "API×", value: p.api_count != null ? String(p.api_count) : "–" },
            { label: "Aktive Crons", value: p.active_crons.length > 0 ? p.active_crons.join(", ") : "keine" },
          ]}
        />
        <MultiLineChart
          title="CPU- &amp; Druck-Verlauf"
          subtitle="Spitzen je Intervall · %"
          points={points}
          series={cpuSeries}
          unit="%"
          multiDay={multiDay}
          extraValues={(p) => [
            { label: "Load 1m", value: p.load_1m != null ? deZahl(p.load_1m, 2) : "–" },
            { label: "Anfr.", value: deZahl(p.req_count) },
          ]}
        />
      </div>

      {/* Live API memory breakdown */}
      <Card className="p-5">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h3 className="font-display text-lg font-bold">Speicher-Aufteilung der laufenden API</h3>
          <span className="font-mono text-xs text-muted-foreground">
            {internals.inflight_current} laufend · {internals.sse_current} Streams · {live.self.self_threads ?? "–"} Threads · {live.self.self_open_fds ?? "–"} FDs
          </span>
        </div>

        <div className="mt-3 flex flex-wrap gap-2 text-xs">
          <Badge color={internals.embed_model_loaded ? "green" : "slate"}>
            Embedder: {internals.embed_model_loaded ? "geladen" : "nicht geladen"}
          </Badge>
          <Badge color={internals.rerank_model_loaded ? "green" : "slate"}>
            Reranker: {internals.rerank_model_loaded ? "geladen" : "nicht geladen"}
          </Badge>
          <Badge color="slate">
            Caches: {deZahl(internals.caches_entries)} Einträge ({internals.response_cache_watchers} DB-Wächter)
          </Badge>
          {internals.deep_jobs_running > 0 && (
            <Badge color="blue">Recherchen: {internals.deep_jobs_running} aktiv</Badge>
          )}
        </div>

        <div className="mt-4 grid grid-cols-1 gap-5 lg:grid-cols-2">
          <div tabIndex={0} className={scrollRegion}>
            <h4 className="font-mono text-xs font-medium uppercase tracking-wide text-muted-foreground">
              Suchmatrizen (Vektoren vs. Chunk-Texte)
            </h4>
            {internals.matrices.length === 0 ? (
              <p className="mt-2 text-sm text-muted-foreground">Die Suchmatrizen sind noch nicht geladen.</p>
            ) : (
              <table className="mt-2 w-full border-collapse text-sm">
                <thead>
                  <tr>
                    <th scope="col" className={th}>Matrix</th>
                    <th scope="col" className={th}>Status</th>
                    <th scope="col" className={th}>Zeilen</th>
                    <th scope="col" className={th}>Vektoren</th>
                    <th scope="col" className={th}>Texte</th>
                    <th scope="col" className={th}>IDs</th>
                  </tr>
                </thead>
                <tbody>
                  {internals.matrices.map((m) => (
                    <tr key={m.name}>
                      <td className={cn(td, "font-mono text-xs")}>{m.name}</td>
                      <td className={td}>{m.loaded ? "geladen" : "leer"}</td>
                      <td className={td}>{deZahl(m.rows)}</td>
                      <td className={td}>{fmtMb(m.vectors_mb, 2)}</td>
                      <td className={td}>{fmtMb(m.texts_mb, 2)}</td>
                      <td className={td}>{fmtMb(m.ids_mb, 2)}</td>
                    </tr>
                  ))}
                  <tr className="font-semibold">
                    <td className={td}>Summe Matrizen</td>
                    <td className={td}></td>
                    <td className={td}></td>
                    <td className={td}>{fmtMb(internals.emb_vectors_mb, 2)}</td>
                    <td className={td}>{fmtMb(internals.emb_texts_mb, 2)}</td>
                    <td className={td}>{fmtMb(internals.emb_ids_mb, 2)}</td>
                  </tr>
                  <tr>
                    <td className={cn(td, "whitespace-normal break-words text-muted-foreground")} colSpan={5}>
                      Rest / Native Heap (ONNX-Arena, glibc, Python, Modelle)
                    </td>
                    <td className={cn(td, "font-semibold")}>{fmtMb(internals.unaccounted_native_mb)}</td>
                  </tr>
                </tbody>
              </table>
            )}
          </div>

          <div tabIndex={0} className={scrollRegion}>
            <h4 className="font-mono text-xs font-medium uppercase tracking-wide text-muted-foreground">
              Prozess-Caches &amp; Runtime
            </h4>
            <table className="mt-2 w-full border-collapse text-sm">
              <thead>
                <tr>
                  <th scope="col" className={th}>Cache</th>
                  <th scope="col" className={th}>Einträge</th>
                </tr>
              </thead>
              <tbody>
                {internals.caches.map((c) => (
                  <tr key={c.name}>
                    <td className={cn(td, "font-mono text-xs")}>{c.name}</td>
                    <td className={td}>{deZahl(c.entries)}</td>
                  </tr>
                ))}
                {internals.caches.length === 0 && (
                  <tr>
                    <td className={cn(td, "text-muted-foreground")} colSpan={2}>
                      Keine Caches geladen
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
            <p className="mt-3 font-mono text-xs text-muted-foreground">
              GC-Zähler: {internals.gc_counts.join(" / ")}
              {internals.allocated_blocks != null ? ` · Allokierte Blöcke: ${deZahl(internals.allocated_blocks)}` : ""}
              {live.self.self_private_dirty_mb != null ? ` · Private Dirty: ${fmtMb(live.self.self_private_dirty_mb)}` : ""}
            </p>
          </div>
        </div>
      </Card>

      {/* Peak tables */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <PeakTable title="Top RAM-Spitzen" peaks={d.ram_peaks} kind="ram" />
        <PeakTable title="Top CPU-Spitzen" peaks={d.cpu_peaks} kind="cpu" />
      </div>

      {/* Live processes + DBs */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
        <Card className="p-5 lg:col-span-2">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h3 className="font-display text-lg font-bold">Laufende Prozesse (Live)</h3>
            <span className="font-mono text-xs text-muted-foreground">
              API {live.processes.api_count}× ({fmtMb(live.processes.api_rss_mb)}) · Frontend {live.processes.frontend_count}× ({fmtMb(live.processes.frontend_rss_mb)}) · Crons {live.processes.cron_count}× ({fmtMb(live.processes.cron_rss_mb)})
              {live.processes.dev_count > 0 || live.dev_cgroup?.mem_current_mb != null
                ? ` · Dev ${live.processes.dev_count}× (${fmtMb(live.processes.dev_rss_mb)})`
                : ""}
              {live.dev_cgroup?.mem_current_mb != null
                ? ` · Dev-Cgroup ${fmtMb(live.dev_cgroup.mem_current_mb)} / ${fmtMb(live.dev_cgroup.mem_max_mb)}`
                : ""}
            </span>
          </div>
          <div tabIndex={0} className={cn("mt-3", scrollRegion)}>
            <table className="w-full border-collapse text-sm">
              <thead>
                <tr>
                  <th scope="col" className={th}>PID</th>
                  <th scope="col" className={th}>Gruppe</th>
                  <th scope="col" className={cn(th, "text-left")}>Prozess</th>
                  <th scope="col" className={th}>RSS</th>
                  <th scope="col" className={th}>PSS</th>
                  <th scope="col" className={th}>Swap</th>
                  <th scope="col" className={th}>CPU</th>
                  <th scope="col" className={th}>Thr.</th>
                </tr>
              </thead>
              <tbody>
                {live.processes.top_processes.map((p) => (
                  <tr key={p.pid}>
                    <td className={cn(td, "font-mono text-xs")}>{p.pid}</td>
                    <td className={td}>{p.group}</td>
                    <td className={cn(td, "text-left font-mono text-xs")}>{p.label}</td>
                    <td className={cn(td, "font-semibold")}>{fmtMb(p.rss_mb)}</td>
                    <td className={td}>{fmtMb(p.pss_mb)}</td>
                    <td className={td}>{fmtMb(p.swap_mb)}</td>
                    <td className={td}>{fmtPct(p.cpu_pct)}</td>
                    <td className={td}>{p.threads}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>

        <Card className="p-5">
          <h3 className="font-display text-lg font-bold">Datenbanken &amp; WAL</h3>
          <div tabIndex={0} className={cn("mt-3", scrollRegion)}>
            <table className="w-full border-collapse text-sm">
              <thead>
                <tr>
                  <th scope="col" className={th}>Datei</th>
                  <th scope="col" className={th}>Größe</th>
                  <th scope="col" className={th}>WAL</th>
                </tr>
              </thead>
              <tbody>
                {live.databases.map((db) => (
                  <tr key={db.name}>
                    <td className={cn(td, "font-mono text-xs")}>{db.name}</td>
                    <td className={cn(td, "font-semibold")}>{fmtMb(db.size_mb, 1)}</td>
                    <td className={td}>{db.wal_mb > 0 ? fmtMb(db.wal_mb, 1) : "–"}</td>
                  </tr>
                ))}
                {live.databases.length === 0 && (
                  <tr>
                    <td className={cn(td, "text-muted-foreground")} colSpan={3}>
                      Keine Datenbankdateien gefunden
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </Card>
      </div>

      {/* API routes */}
      <Card className="p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="font-display text-lg font-bold">API-Routen</h3>
            <p className="text-xs text-muted-foreground">
              {deZahl(summary.total_requests)} Anfragen im Zeitraum · Histogramm-Perzentile (p50/p95)
            </p>
          </div>
          <Segmented
            value={routeSort}
            onChange={(v) => setRouteSort(v as typeof routeSort)}
            options={[
              { value: "sum_ms", label: "Gesamtzeit" },
              { value: "p95_ms", label: "p95" },
              { value: "count", label: "Aufrufe" },
              { value: "avg_cpu_ms", label: "CPU (Solo)" },
            ]}
          />
        </div>
        {sortedRoutes.length === 0 ? (
          <p className="mt-3 text-sm text-muted-foreground">Noch keine Routen-Histogramme im Zeitraum.</p>
        ) : (
          <div tabIndex={0} className={cn("mt-3", scrollRegion)}>
            <table className="w-full border-collapse text-sm">
              <thead>
                <tr>
                  <th scope="col" className={th}>Route</th>
                  <th scope="col" className={th}>Aufrufe</th>
                  <th scope="col" className={th}>p50</th>
                  <th scope="col" className={th}>p95</th>
                  <th scope="col" className={th}>Max</th>
                  <th scope="col" className={th}>Gesamt</th>
                  <th scope="col" className={th} title="Prozess-CPU nur für einzeln laufende Nicht-Stream-Anfragen">Ø CPU (Solo)</th>
                  <th scope="col" className={th}>Ø Größe</th>
                  <th scope="col" className={th}>5xx</th>
                </tr>
              </thead>
              <tbody>
                {sortedRoutes.slice(0, 30).map((r) => (
                  <tr key={`${r.method}-${r.route}`}>
                    <td className={cn(td, "whitespace-nowrap font-mono text-xs")}>
                      <span className="mr-1.5 font-semibold text-foreground">{r.method}</span>
                      {r.route}
                    </td>
                    <td className={td}>{deZahl(r.count)}</td>
                    <td className={td}>{fmtMs(r.p50_ms)}</td>
                    <td className={cn(td, "font-semibold")}>{fmtMs(r.p95_ms)}</td>
                    <td className={td}>{fmtMs(r.max_ms)}</td>
                    <td className={td}>{fmtMs(r.sum_ms)}</td>
                    <td className={td}>{fmtMs(r.avg_cpu_ms)}</td>
                    <td className={td}>{fmtBytes(r.avg_bytes_out)}</td>
                    <td className={cn(td, r.status_5xx > 0 && "font-semibold text-destructive")}>
                      {r.status_5xx}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* Slow requests + Cron resources */}
      <div className="grid grid-cols-1 gap-5">
        <Card className="p-5">
          <h3 className="font-display text-lg font-bold">Langsame Einzelanfragen</h3>
          <p className="text-xs text-muted-foreground">Ab 500 ms (Streams: ab 2 s bis zum ersten Byte)</p>
          {d.slow_requests.length === 0 ? (
            <p className="mt-3 text-sm text-muted-foreground">Keine langsamen Anfragen im Zeitraum.</p>
          ) : (
            <div tabIndex={0} className={cn("mt-3", scrollRegion)}>
              <table className="w-full border-collapse text-sm">
                <thead>
                  <tr>
                    <th scope="col" className={th}>Zeit</th>
                    <th scope="col" className={cn(th, "text-left")}>Route</th>
                    <th scope="col" className={th}>Dauer</th>
                    <th scope="col" className={th}>TTFB</th>
                    <th scope="col" className={th} title="Prozess-CPU nur für einzeln laufende Nicht-Stream-Anfragen">CPU (Solo)</th>
                    <th scope="col" className={th} title="Prozess-RSS-Delta nur für einzeln laufende Nicht-Stream-Anfragen">ΔRSS (Solo)</th>
                  </tr>
                </thead>
                <tbody>
                  {d.slow_requests.slice(0, 25).map((sr, i) => (
                    <tr key={`${sr.ts}-${i}`}>
                      <td className={cn(td, "whitespace-nowrap font-mono text-xs")}>{fmtTime(sr.ts, multiDay)}</td>
                      <td className={cn(td, "whitespace-normal break-words text-left font-mono text-xs")}>
                        {sr.method} {sr.route}
                        {sr.is_stream ? " (Stream)" : ""}
                      </td>
                      <td className={cn(td, "font-semibold")}>{fmtMs(sr.duration_ms)}</td>
                      <td className={td}>{fmtMs(sr.ttfb_ms)}</td>
                      <td className={td}>{fmtMs(sr.cpu_ms)}</td>
                      <td className={td}>{sr.rss_delta_mb != null ? `${sr.rss_delta_mb >= 0 ? "+" : ""}${deZahl(sr.rss_delta_mb, 1)} MB` : "–"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <Card className="p-5">
          <h3 className="font-display text-lg font-bold">Cron-Jobs (30 Tage)</h3>
          <p className="text-xs text-muted-foreground">Spitzen-RAM (RSS) und CPU-Zeit je Cron-Lauf</p>
          {d.cron_resources.length === 0 ? (
            <p className="mt-3 text-sm text-muted-foreground">Noch keine Cron-Läufe in den letzten 30 Tagen.</p>
          ) : (
            <div tabIndex={0} className={cn("mt-3", scrollRegion)}>
              <table className="w-full border-collapse text-sm">
                <thead>
                  <tr>
                    <th scope="col" className={th}>Job</th>
                    <th scope="col" className={th}>Läufe</th>
                    <th scope="col" className={th}>Ø / Max</th>
                    <th scope="col" className={th}>CPU</th>
                    <th scope="col" className={th}>RSS</th>
                  </tr>
                </thead>
                <tbody>
                  {d.cron_resources.map((c) => (
                    <tr key={c.job}>
                      <td className={cn(td, "font-mono text-xs")}>{c.job}</td>
                      <td className={td}>
                        {c.runs}
                        {c.errors > 0 ? <span className="ml-1 text-destructive">({c.errors}!)</span> : null}
                      </td>
                      <td className={td}>
                        {fmtCronDuration(c.avg_duration_s)} / {fmtCronDuration(c.max_duration_s)}
                      </td>
                      <td className={td}>{fmtCronDuration(c.max_cpu_s)}</td>
                      <td className={cn(td, "font-semibold")}>{fmtMb(c.max_rss_mb)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
