"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import { api } from "@/lib/api";
import type { ApiAntwort } from "@/lib/vertrag";
import { Button, Card, Segmented } from "@/components/ui";
import { UMGEBUNG, kostenText, modellKurz, wertText, type Benchmark, type BenchmarkUebersicht, type LaufZeile } from "@/lib/benchmarks";
import { cn } from "@/lib/utils";

type Faelle = ApiAntwort<"/admin/benchmarks/{key}/cases">;
type Fall = Faelle["cases"][number];

/** A run in the address: its id, `server:` in front when it only lies on this server. */
const ref = (z: LaufZeile) => (z.origin === "server" ? `server:${z.id}` : z.id);
export const vergleichLink = (b: string, a?: LaufZeile) =>
  `#vergleich?bm=${encodeURIComponent(b)}${a ? `&a=${encodeURIComponent(ref(a))}` : ""}`;

const zeitText = (iso: string) => {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso
    : `${d.toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit", year: "numeric" })}, ${d.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" })}`;
};
const prozent = (s: number | null) => (s == null ? "–" : `${Math.round(s * 100)} %`);
const sekunden = (ms: number) => `${(ms / 1000).toLocaleString("de-DE", { maximumFractionDigits: 1, minimumFractionDigits: 1 })} s`;

function useFaelle(b: Benchmark, z: LaufZeile | undefined) {
  return useQuery({
    queryKey: ["admin", "benchmarks", b.key, "cases", z ? ref(z) : null],
    queryFn: () => api.get<Faelle>(`/admin/benchmarks/${encodeURIComponent(b.key)}/cases?run=${encodeURIComponent(z!.id)}&origin=${z!.origin}`),
    enabled: !!z,
    staleTime: 5 * 60_000,
  });
}

type Urteil = "a" | "b" | "gleich";

/** Which run did better on a case. Without a per-case value both count as
 *  equal unless only one has a hard finding; a case missing on one side is
 *  a difference. */
function urteil(a: Fall | undefined, b: Fall | undefined, hoeherBesser: boolean): Urteil {
  if (!a) return "b";
  if (!b) return "a";
  if (a.hard !== b.hard) return a.hard ? "b" : "a";
  if (a.score == null || b.score == null || Math.abs(a.score - b.score) < 1e-4) return "gleich";
  return (a.score > b.score) === hoeherBesser ? "a" : "b";
}

/** Runs of one benchmark: pick two, read their answers case by case. */
export function LaufVergleich({ data, route }: { data: BenchmarkUebersicht; route: string }) {
  const params = new URLSearchParams(route);
  const b = data.benchmarks.find((x) => x.key === params.get("bm"));
  const laeufe = b ? [...b.runs].sort((x, y) => y.started_at.localeCompare(x.started_at)) : [];
  const finde = (r: string | null | undefined) => laeufe.find((z) => ref(z) === r);
  // The choice is kept as the address of a run, not the object: a refetch
  // brings new objects, and the choice must survive it.
  const [refA, setA] = useState<string | undefined>(() => (finde(params.get("a")) ?? laeufe[0]) && ref(finde(params.get("a")) ?? laeufe[0]));
  const [refV, setV] = useState<string | undefined>(() => {
    const gewaehlt = finde(params.get("b"));
    if (gewaehlt) return ref(gewaehlt);
    const andere = laeufe.find((z) => ref(z) !== refA);
    return andere && ref(andere);
  });
  const a = finde(refA);
  const v = finde(refV);
  const [alleLaeufe, setAlleLaeufe] = useState(false);
  if (!b) return <p className="text-sm text-muted-foreground">Diesen Benchmark gibt es nicht. <a href="#pipelines" className="text-primary">Alle Pipelines</a></p>;
  const pipeline = data.pipelines.find((p) => p.key === b.pipeline);
  const faelle = b.cases.reduce((n, c) => n + (c.cases ?? 0), 0);
  const sichtbar = alleLaeufe ? laeufe : laeufe.slice(0, 8);
  const th = "whitespace-nowrap px-2 py-2 text-left font-mono text-[11px] font-medium uppercase tracking-wide text-muted-foreground";
  const td = "whitespace-nowrap border-t border-border px-2 py-2";

  return (
    <div className="@container space-y-5">
      <a href={`#pipelines?p=${b.pipeline}&b=${b.key}`} className="inline-flex min-h-11 items-center gap-1.5 text-sm font-medium text-primary">
        <ArrowLeft className="h-4 w-4" aria-hidden />{pipeline?.title ?? "Alle Pipelines"}
      </a>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="font-mono text-xs uppercase tracking-wide text-muted-foreground">Benchmarks · {pipeline?.title}</p>
          <h2 className="mt-1 font-display text-2xl font-bold tracking-tight">{b.title}</h2>
        </div>
        <p className="font-mono text-xs text-muted-foreground">{laeufe.length} {laeufe.length === 1 ? "Lauf" : "Läufe"}{faelle ? ` · ${faelle} Fälle` : ""}</p>
      </div>

      <Card className="min-w-0 p-4 sm:p-5">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h3 className="font-display text-lg font-bold">Läufe</h3>
          <p className="text-xs text-muted-foreground">zwei zum Vergleich wählen</p>
        </div>
        <div role="region" aria-label="Läufe zum Vergleich" tabIndex={0} className="mt-2 overflow-x-auto focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary">
          <table className="w-full border-collapse text-sm tabular-nums">
            <thead>
              <tr>
                <th scope="col" className={th}>A</th>
                <th scope="col" className={th}>B</th>
                <th scope="col" className={th}>Lauf</th>
                <th scope="col" className={th}>Modell</th>
                <th scope="col" className={th}>Variante</th>
                <th scope="col" className={cn(th, "text-right")}>{b.metric.label}</th>
                <th scope="col" className={cn(th, "text-right")}>Harte Befunde</th>
                <th scope="col" className={cn(th, "text-right")}>Kosten</th>
              </tr>
            </thead>
            <tbody>
              {sichtbar.map((z) => (
                <tr key={ref(z)} className={cn(z === a || z === v ? "bg-primary/[0.04]" : "", !z.comparable && "text-muted-foreground")}>
                  <td className={td}><input type="radio" name="lauf-a" checked={z === a} onChange={() => setA(ref(z))} aria-label={`Lauf A: ${zeitText(z.started_at)}`} className="h-4 w-4 accent-primary" /></td>
                  <td className={td}><input type="radio" name="lauf-b" checked={z === v} onChange={() => setV(ref(z))} aria-label={`Lauf B: ${zeitText(z.started_at)}`} className="h-4 w-4 accent-primary" /></td>
                  <td className={td}>
                    {zeitText(z.started_at)}
                    {z.environment !== "local" && <span className="ml-1.5 text-xs text-muted-foreground">{UMGEBUNG[z.environment] ?? z.environment}</span>}
                  </td>
                  <td className={cn(td, "font-mono text-xs")} title={z.model ?? undefined}>{modellKurz(z.model)}</td>
                  <td className={td}>{[z.label, z.variant].filter(Boolean).join(" · ") || "–"}</td>
                  <td className={cn(td, "text-right font-semibold")}>{wertText(z.value, b.metric.unit)}</td>
                  <td className={cn(td, "text-right")}>{z.hard ?? "–"}</td>
                  <td className={cn(td, "text-right text-muted-foreground")}>{kostenText(z.cost_usd)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {laeufe.length > sichtbar.length && (
          <div className="mt-2 text-right"><Button variant="ghost" size="sm" onClick={() => setAlleLaeufe(true)}>Alle {laeufe.length} anzeigen</Button></div>
        )}
      </Card>

      {a && <Vergleich b={b} a={a} v={v && v !== a ? v : undefined} />}
    </div>
  );
}

function Vergleich({ b, a, v }: { b: Benchmark; a: LaufZeile; v?: LaufZeile }) {
  const qa = useFaelle(b, a);
  const qv = useFaelle(b, v);
  const [nur, setNur] = useState<"alle" | "abweichend">("alle");
  const [n, setN] = useState(10);
  const fa = qa.data?.available ? qa.data.cases : [];
  const fv = qv.data?.available ? qv.data.cases : [];
  const jeA = new Map(fa.map((c) => [c.id, c]));
  const jeV = new Map(fv.map((c) => [c.id, c]));
  const ids = [...new Set([...fa.map((c) => c.id), ...fv.map((c) => c.id)])];
  const zeilen = ids.map((id) => ({ id, a: jeA.get(id), b: jeV.get(id), u: v ? urteil(jeA.get(id), jeV.get(id), b.metric.higher_is_better) : "gleich" as Urteil }));
  const zahl = { a: zeilen.filter((z) => z.u === "a").length, b: zeilen.filter((z) => z.u === "b").length };
  const abweichend = zeilen.filter((z) => z.u !== "gleich");
  const liste = nur === "abweichend" ? abweichend : zeilen;
  const laedt = qa.isPending || (!!v && qv.isPending);
  const fehlt = [qa.data && !qa.data.available && ["A", qa.data.reason], v && qv.data && !qv.data.available && ["B", qv.data.reason]]
    .filter(Boolean) as [string, string | null][];

  return (
    <Card className="min-w-0 p-4 sm:p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="font-display text-lg font-bold">{v ? "Vergleich" : "Antworten"}</h3>
        {!laedt && ids.length > 0 && (
          <p className="font-mono text-xs text-muted-foreground">
            {ids.length} Fälle{v && ` · A besser ${zahl.a} · gleich ${ids.length - zahl.a - zahl.b} · B besser ${zahl.b}`}
          </p>
        )}
      </div>
      <div className={cn("mt-3 grid gap-3", v && "@3xl:grid-cols-2")}>
        <Kopfzeile buchstabe="A" z={a} b={b} faelle={fa} />
        {v && <Kopfzeile buchstabe="B" z={v} b={b} faelle={fv} />}
      </div>
      {(qa.isError || qv.isError) && <p role="alert" className="mt-3 text-sm text-muted-foreground">Die Fälle konnten nicht geladen werden.</p>}
      {fehlt.map(([x, grund]) => <p key={x} className="mt-3 text-sm text-muted-foreground">Lauf {x}: {grund}</p>)}
      {laedt && <p className="mt-3 text-sm text-muted-foreground">Fälle werden geladen…</p>}

      {!laedt && ids.length > 0 && <>
        {v && (
          <Segmented value={nur} onChange={(x) => { setNur(x); setN(10); }} className="mt-4 w-fit max-w-full"
            options={[{ value: "alle", label: `Alle ${ids.length}` }, { value: "abweichend", label: `Abweichend ${abweichend.length}` }]} />
        )}
        <ol className="mt-3" aria-label="Fälle">
          {liste.slice(0, n).map((z) => {
            const titel = z.a?.title ?? z.b?.title;
            return (
              <li key={z.id} className="border-t border-border py-4 first:border-0">
                <h4 className="text-sm font-semibold">{titel ?? z.id}</h4>
                {titel && titel !== z.id && <p className="font-mono text-[11px] text-muted-foreground">{z.id}</p>}
                <div className={cn("mt-2 grid gap-3", v && "@3xl:grid-cols-2")}>
                  <Antwort buchstabe="A" fall={z.a} besser={z.u === "a" && !!v} />
                  {v && <Antwort buchstabe="B" fall={z.b} besser={z.u === "b"} />}
                </div>
              </li>
            );
          })}
        </ol>
        {liste.length > n && (
          <div className="text-right"><Button variant="ghost" size="sm" onClick={() => setN(liste.length)}>Alle {liste.length} anzeigen</Button></div>
        )}
        {liste.length === 0 && <p className="mt-3 text-sm text-muted-foreground">Keine abweichenden Fälle.</p>}
      </>}
    </Card>
  );
}

function Buchstabe({ x }: { x: string }) {
  return <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-md bg-primary/10 font-mono text-xs font-bold text-primary"><span className="sr-only">Lauf </span>{x}</span>;
}

function Kopfzeile({ buchstabe, z, b, faelle }: { buchstabe: string; z: LaufZeile; b: Benchmark; faelle: Fall[] }) {
  const zeiten = faelle.map((c) => c.ms).filter((x): x is number => x != null && x > 0);
  const mittel = zeiten.length ? zeiten.reduce((s, x) => s + x, 0) / zeiten.length : null;
  return (
    <div className="flex items-start justify-between gap-3 rounded-lg bg-muted/40 p-3">
      <div className="flex min-w-0 gap-2.5">
        <Buchstabe x={buchstabe} />
        <div className="min-w-0">
          <p className="break-words text-sm font-semibold">{[modellKurz(z.model), z.variant].filter(Boolean).join(" · ")}</p>
          <p className="text-xs text-muted-foreground">
            {[zeitText(z.started_at), mittel != null && `im Mittel ${sekunden(mittel)} je Antwort`, z.cost_usd != null && kostenText(z.cost_usd)].filter(Boolean).join(" · ")}
          </p>
        </div>
      </div>
      <strong className="shrink-0 font-display text-2xl font-extrabold tabular-nums">{wertText(z.value, b.metric.unit)}</strong>
    </div>
  );
}

function Antwort({ buchstabe, fall, besser }: { buchstabe: string; fall?: Fall; besser: boolean }) {
  if (!fall) return <div className="flex gap-2.5 text-sm text-muted-foreground"><Buchstabe x={buchstabe} />Fall nicht in diesem Lauf</div>;
  // Bold markers are noise when reading; the answer stays otherwise as the model wrote it.
  const text = fall.text?.replace(/\*\*/g, "") ?? null;
  const lang = (text?.length ?? 0) > 420;
  const meta = [fall.detail, fall.ms ? sekunden(fall.ms) : null, fall.chars != null && fall.text ? `${fall.chars.toLocaleString("de-DE")} Zeichen` : null].filter(Boolean).join(" · ");
  return (
    <div className="flex min-w-0 gap-2.5">
      <Buchstabe x={buchstabe} />
      <div className="min-w-0 flex-1">
        <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted-foreground">
          {fall.score != null && (
            <span className={cn("rounded-full px-2 py-0.5 font-semibold tabular-nums",
              besser ? "bg-green-500/10 text-green-800 dark:text-green-300" : "bg-muted text-foreground")}>{prozent(fall.score)}</span>
          )}
          {fall.hard && <span className="rounded-full bg-amber-500/15 px-2 py-0.5 font-semibold text-amber-800 dark:text-amber-300">harter Befund</span>}
          {meta && <span>{meta}</span>}
        </p>
        {text && (lang ? (
          <details className="group mt-1.5">
            <summary className="cursor-pointer list-none text-sm leading-relaxed">
              <span className="line-clamp-4 whitespace-pre-line group-open:hidden">{text}</span>
              <span className="mt-1 inline-block text-xs font-medium text-primary group-open:hidden">Ganze Antwort</span>
              <span className="hidden text-xs font-medium text-primary group-open:inline">Kürzer</span>
            </summary>
            <p className="mt-1 whitespace-pre-line text-sm leading-relaxed">{text}</p>
          </details>
        ) : <p className="mt-1.5 whitespace-pre-line text-sm leading-relaxed">{text}</p>)}
      </div>
    </div>
  );
}
