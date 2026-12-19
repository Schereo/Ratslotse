"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronDown } from "lucide-react";

import { api } from "@/lib/api";
import type { OrtsbereichCatalog } from "@/lib/districts";
import type { PlaceCandidate } from "@/lib/types";
import { Button, Card, ErrorState, Input, Segmented, Select, Spinner, Textarea, formatDate, toast } from "@/components/ui";
import { cn } from "@/lib/utils";

/**
 * Place candidates: the editorial bridge between automatic extraction and
 * the shared place catalogue.
 *
 * A list with one line per candidate and exactly one line open (12/2026).
 * Before, every candidate was a card with the whole catalogue form unfolded:
 * 76 open candidates made a page of 70,000 px, and working through them meant
 * scrolling past ten empty fields each. Now the line carries what decides
 * (name, kind, how many decisions, how sure), the open line shows the samples
 * and the three ways to settle it, and after saving the next line opens.
 */

type Status = PlaceCandidate["status"];
type Weg = "konkret" | "katalog" | "alias";

const STATUS: { value: Status; label: string }[] = [
  { value: "pending", label: "Offen" }, { value: "concrete", label: "Konkrete Orte" },
  { value: "approved", label: "Freigegeben" }, { value: "alias", label: "Aliase" },
  { value: "rejected", label: "Verworfen" },
];

const KONKRET = [
  ["street", "Straße"], ["square", "Platz"], ["building", "Gebäude"], ["water", "Gewässer"],
  ["facility", "Anlage oder Gelände"], ["structure", "Bauwerk"], ["route", "Verkehrsweg"],
] as const;
type KonkretArt = typeof KONKRET[number][0];
const istKonkret = (k: string | null | undefined): k is KonkretArt => KONKRET.some(([key]) => key === k);

/** What the extraction calls a place; the catalogue kinds come from the API. */
const ART: Record<string, string> = { area: "Gebiet", other: "Sonstiges", ...Object.fromEntries(KONKRET) };

const SEITE = 50;
const SPALTEN = "md:grid-cols-[minmax(0,1fr)_9rem_5.5rem_5.5rem_6.5rem_8rem_1.25rem]";
const kopf = "font-mono text-xs uppercase tracking-wide text-muted-foreground";
const feld = "text-xs font-medium text-muted-foreground";

export function PlaceCandidatesTab() {
  const qc = useQueryClient();
  const [status, setStatus] = useState<Status>("pending");
  const [q, setQ] = useState("");
  const [offen, setOffen] = useState<string | null>(null);
  const [alle, setAlle] = useState(false);
  const { data: catalog } = useQuery({
    queryKey: ["council", "places"],
    queryFn: () => api.get<OrtsbereichCatalog>("/council/places"),
  });
  const query = useQuery({
    queryKey: ["admin", "place-candidates", status],
    queryFn: () => api.get<{ candidates: PlaceCandidate[] }>(`/admin/place-candidates?status=${status}&limit=300`),
  });
  const erneuern = () => {
    qc.invalidateQueries({ queryKey: ["admin", "place-candidates"] });
    qc.invalidateQueries({ queryKey: ["council", "places"] });
    qc.invalidateQueries({ queryKey: ["admin", "content"] });
  };

  const candidates = query.data?.candidates ?? [];
  const suche = q.trim().toLocaleLowerCase("de");
  const gefiltert = suche ? candidates.filter((c) => c.name.toLocaleLowerCase("de").includes(suche)) : candidates;
  const sichtbar = alle ? gefiltert : gefiltert.slice(0, SEITE);
  /** The line after the one just settled: it leaves the list, the next opens. */
  const naechster = (slug: string) => {
    const i = sichtbar.findIndex((c) => c.slug === slug);
    return sichtbar[i + 1]?.slug ?? null;
  };

  const review = useMutation({
    mutationFn: ({ slug, body }: { slug: string; body: Record<string, unknown> }) =>
      api.put(`/admin/place-candidates/${encodeURIComponent(slug)}`, body),
    onSuccess: (_d, { slug }) => { toast.success("Ortsprüfung gespeichert."); setOffen(naechster(slug)); erneuern(); },
    onError: () => toast.error("Ortsprüfung konnte nicht gespeichert werden."),
  });
  const reopen = useMutation({
    mutationFn: (slug: string) => api.del(`/admin/place-candidates/${encodeURIComponent(slug)}`),
    onSuccess: (_d, slug) => { toast.success("Kandidat ist wieder offen."); setOffen(naechster(slug)); erneuern(); },
    onError: () => toast.error("Prüfung konnte nicht geöffnet werden."),
  });
  const busy = review.isPending || reopen.isPending;

  const artVon = (c: PlaceCandidate) => {
    const k = c.status === "pending" ? c.kind : c.review_kind ?? c.kind;
    return ART[k] ?? catalog?.kinds[k] ?? k;
  };

  return (
    <div className="space-y-5">
      <div>
        <p className={kopf}>Ortsnamen aus mindestens drei Beschlüssen</p>
        <h2 className="mt-1 font-display text-2xl font-bold tracking-tight">Ortskandidaten</h2>
      </div>
      <Card className="min-w-0 p-4">
        <div className="flex flex-wrap items-end gap-3">
          <Segmented value={status} onChange={(v) => { setStatus(v); setOffen(null); setAlle(false); }}
            className="w-fit max-w-full" options={STATUS} />
          <label className={cn(feld, "min-w-0 flex-[1_1_12rem]")}>
            Ortsname
            <Input className="mt-1" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Ortsname suchen…"
              aria-label="Ortskandidaten durchsuchen" />
          </label>
        </div>

        {query.isPending || !catalog ? <div className="mt-4"><Spinner /></div> : query.isError ? (
          <div className="mt-4"><ErrorState title="Die Ortskandidaten konnten nicht geladen werden"
            onRetry={() => void query.refetch()} busy={query.isFetching} /></div>
        ) : (
          <>
            <p role="status" aria-live="polite" className="mt-3 text-xs text-muted-foreground">
              {gefiltert.length === candidates.length
                ? `${candidates.length} ${candidates.length === 1 ? "Kandidat" : "Kandidaten"}`
                : `${gefiltert.length} von ${candidates.length} Kandidaten`}
            </p>
            <div className={cn("mt-2 hidden gap-x-3 border-b border-border pb-2 md:grid", SPALTEN, kopf)} aria-hidden>
              <span>Ort</span><span>Art</span><span className="text-right">Beschlüsse</span>
              <span className="text-right">Sicherheit</span><span className="text-right">Zuletzt</span><span>Verortet</span><span />
            </div>
            <ul aria-label="Ortskandidaten" className={cn(query.isFetching && "opacity-60")}>
              {sichtbar.map((c) => {
                const auf = offen === c.slug;
                const sicher = `${Math.round(c.avg_confidence * 100)} %`;
                return (
                  <li key={c.slug} className="border-b border-border last:border-b-0">
                    <button type="button" aria-expanded={auf} onClick={() => setOffen(auf ? null : c.slug)}
                      className={cn("grid w-full grid-cols-[minmax(0,1fr)_1.25rem] items-center gap-x-3 py-2.5 text-left text-sm transition-colors hover:bg-muted/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                        SPALTEN, auf && "bg-muted/40")}>
                      <span className="min-w-0">
                        <span className="block font-semibold text-foreground [overflow-wrap:anywhere]">{c.name}</span>
                        <span className="block text-xs text-muted-foreground md:hidden">
                          {artVon(c)} · {c.decision_count} Beschlüsse · {sicher}
                        </span>
                      </span>
                      <span className="hidden text-muted-foreground md:block">{artVon(c)}</span>
                      <span className="hidden text-right tabular-nums md:block">{c.decision_count}</span>
                      <span className="hidden text-right tabular-nums text-muted-foreground md:block">{sicher}</span>
                      <span className="hidden text-right tabular-nums text-muted-foreground md:block">{c.last_date ? formatDate(c.last_date) : "–"}</span>
                      <span className="hidden text-muted-foreground md:block">{c.lat != null ? c.district ?? "Oldenburg" : "–"}</span>
                      <ChevronDown aria-hidden className={cn("h-4 w-4 text-muted-foreground transition-transform duration-fluss ease-out-strong", auf && "rotate-180")} />
                    </button>
                    {auf && <Pruefung candidate={c} catalog={catalog} busy={busy}
                      onReview={(body) => review.mutate({ slug: c.slug, body })}
                      onReopen={() => reopen.mutate(c.slug)} />}
                  </li>
                );
              })}
            </ul>
            {!gefiltert.length && <p className="px-4 py-6 text-center text-sm text-muted-foreground">
              {candidates.length ? "Kein Kandidat mit diesem Namen." : "In dieser Gruppe gibt es keine Kandidaten."}
            </p>}
            {gefiltert.length > SEITE && !alle && (
              <div className="mt-2 text-right">
                <Button variant="ghost" size="sm" onClick={() => setAlle(true)}>Alle {gefiltert.length} anzeigen</Button>
              </div>
            )}
          </>
        )}
      </Card>
    </div>
  );
}

/** The open line: the samples, then one of three ways to settle the candidate. */
function Pruefung({ candidate: c, catalog, busy, onReview, onReopen }: {
  candidate: PlaceCandidate; catalog: OrtsbereichCatalog; busy: boolean;
  onReview: (body: Record<string, unknown>) => void; onReopen: () => void;
}) {
  const [weg, setWeg] = useState<Weg>(
    c.status === "alias" ? "alias" : c.status === "approved" ? "katalog"
      : c.status === "concrete" || istKonkret(c.kind) ? "konkret" : c.kind === "area" ? "katalog" : "konkret");
  const [konkretArt, setKonkretArt] = useState<KonkretArt>(
    istKonkret(c.review_kind) ? c.review_kind : istKonkret(c.kind) ? c.kind : "street");
  const [name, setName] = useState(c.review_name ?? c.name);
  const [placeId, setPlaceId] = useState(c.review_place_id ?? c.slug);
  const [kind, setKind] = useState(c.status === "approved" ? c.review_kind ?? "neighborhood" : "neighborhood");
  const [parentId, setParentId] = useState(c.parent_id ?? c.local_area_id ?? "");
  const [aliases, setAliases] = useState((c.aliases ?? []).join(", "));
  const [description, setDescription] = useState(c.description ?? "");
  const [sourceUrl, setSourceUrl] = useState(c.source_url ?? "");
  const [canonical, setCanonical] = useState(c.canonical_place_id ?? "");
  const [quizEnabled, setQuizEnabled] = useState(!!c.quiz_enabled);
  const bereiche = catalog.places.filter((p) => p.kind === "local_area");
  const ziele = catalog.places.filter((p) => p.id !== placeId);
  const arten = Object.entries(catalog.kinds).filter(([key]) => key !== "local_area");

  return (
    <div className="space-y-4 border-t border-border bg-muted/20 px-3 py-4 sm:px-4">
      <div>
        <p className={kopf}>Stichproben</p>
        <ul className="mt-1.5 space-y-1.5">
          {c.evidence.map((s) => (
            <li key={s.id} className="text-sm leading-snug">
              <a className="font-medium text-primary hover:underline" href={`/council/decision?id=${s.id}`}>
                {s.title || `Beschluss ${s.id}`}
              </a>
              <span className="text-muted-foreground"> · {formatDate(s.session_date)} · „{s.evidence}“</span>
            </li>
          ))}
        </ul>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <Segmented value={weg} onChange={setWeg} className="w-fit max-w-full" options={[
          { value: "konkret", label: "Konkreter Ort" }, { value: "katalog", label: "Katalogort" }, { value: "alias", label: "Alias" },
        ]} />
        <div className="flex flex-wrap gap-2">
          {c.status !== "pending" && <Button variant="ghost" size="sm" disabled={busy} onClick={onReopen}>Erneut prüfen</Button>}
          {c.status !== "rejected" && <Button variant="danger" size="sm" disabled={busy}
            onClick={() => onReview({ status: "rejected" })}>Verwerfen</Button>}
        </div>
      </div>

      {weg === "konkret" && (
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
          <label className={cn(feld, "min-w-0 sm:w-72")}>Art des Orts
            <Select className="mt-1" value={konkretArt} onChange={(e) => setKonkretArt(e.target.value as KonkretArt)}>
              {KONKRET.map(([key, label]) => <option key={key} value={key}>{label}</option>)}
            </Select>
          </label>
          <Button size="sm" disabled={busy}
            onClick={() => onReview({ status: "concrete", name: c.name, kind: konkretArt })}>Als Kartenpunkt bestätigen</Button>
        </div>
      )}

      {weg === "katalog" && (
        <div className="space-y-3">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <label className={feld}>Anzeigename
              <Input className="mt-1" value={name} onChange={(e) => setName(e.target.value)} />
            </label>
            <label className={feld}>Stabile ID
              <Input className="mt-1" value={placeId} onChange={(e) => setPlaceId(e.target.value)} />
            </label>
            <label className={feld}>Ortstyp
              <Select className="mt-1" value={kind} onChange={(e) => setKind(e.target.value)}>
                {arten.map(([key, label]) => <option key={key} value={key}>{label}</option>)}
              </Select>
            </label>
            <label className={feld}>Übergeordneter Ortsbereich
              <Select className="mt-1" value={parentId} onChange={(e) => setParentId(e.target.value)}>
                <option value="">Noch unklar</option>
                {bereiche.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
              </Select>
            </label>
            <label className={cn(feld, "sm:col-span-2")}>Beleg (Adresse der Quelle, Pflicht)
              <Input className="mt-1" type="url" required value={sourceUrl} onChange={(e) => setSourceUrl(e.target.value)} />
            </label>
            <label className={cn(feld, "sm:col-span-2")}>Weitere Namen, durch Komma getrennt
              <Input className="mt-1" value={aliases} onChange={(e) => setAliases(e.target.value)} />
            </label>
            <label className={cn(feld, "sm:col-span-2 lg:col-span-4")}>Beschreibung
              <Textarea className="mt-1 min-h-16" value={description} onChange={(e) => setDescription(e.target.value)} />
            </label>
          </div>
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
            <Button size="sm" disabled={busy || !sourceUrl.trim()} onClick={() => onReview({
              status: "approved", place_id: placeId, name, kind, parent_id: parentId || null,
              aliases: aliases.split(",").map((v) => v.trim()).filter(Boolean),
              description: description || null, source_url: sourceUrl || null, quiz_enabled: quizEnabled,
            })}>In den Ortskatalog aufnehmen</Button>
            <label className="flex items-center gap-2 text-sm text-foreground">
              <input type="checkbox" className="h-4 w-4 accent-primary" checked={quizEnabled}
                onChange={(e) => setQuizEnabled(e.target.checked)} />
              Für neue Quizfragen zulassen
            </label>
          </div>
        </div>
      )}

      {weg === "alias" && (
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
          <label className={cn(feld, "min-w-0 sm:w-96")}>Gehört zu
            <Select className="mt-1" value={canonical} onChange={(e) => setCanonical(e.target.value)}>
              <option value="">Ort wählen</option>
              {ziele.map((p) => <option key={p.id} value={p.id}>{p.name} · {p.kind_label}</option>)}
            </Select>
          </label>
          <Button size="sm" disabled={busy || !canonical}
            onClick={() => onReview({ status: "alias", canonical_place_id: canonical })}>Als Alias speichern</Button>
        </div>
      )}
    </div>
  );
}
