"use client";

import { useEffect, useState } from "react";
import dynamic from "next/dynamic";
import { useSearchParams, notFound } from "next/navigation";
import { ArrowLeft, ChevronDown } from "lucide-react";
import Link from "next/link";
import { EntityDetail, RelatedEntity } from "@/lib/types";
import { DetailSkeleton } from "@/components/ui";
import { reportBadgeEvent } from "@/components/badges";
import { DecisionLinkCard, PartyBadge, FieldBadge, formatEuro } from "@/components/decision-ui";
import { ENTITY_KIND } from "@/components/council-entities";
import { useFetch, type Initial } from "@/lib/use-fetch";
import { istNichtGefunden } from "@/lib/api";
import { AbrufFehler } from "@/components/abruf-fehler";
import { themaHref } from "@/lib/routes";
import { ShareButton } from "@/components/share-button";
import { cn } from "@/lib/utils";
import { useZurueck } from "@/lib/zurueck";
import { SchulBlock } from "@/components/schul-block";
import { ThemenakteSeite, ThemenakteVerweis, type Themenakte } from "@/components/themenakte";

// Leaflet needs `window` → load the map client-only.
const EntityMap = dynamic(() => import("@/components/entity-map").then((m) => m.EntityMap), {
  ssr: false,
  loading: () => <div className="h-64 w-full animate-pulse rounded-lg border border-border bg-skeleton/60" />,
});

/** On a curated topic page the map is the head of the fact sheet. */
const KARTE_STECKBRIEF = "h-44 w-full border-b border-border @4xl/thema:h-52";

/** Verwandte Themen als zwei Chip-Zeilen.
 *
 *  Die Trennung ist keine Kosmetik: Belegte Nachbarn (gemeinsame Beschlüsse)
 *  liegen messbar näher am Thema als die semantischen Auffüller — beides gleich
 *  aussehen zu lassen, würde die schwächeren Treffer als gleichwertig ausgeben.
 *  Deshalb eigene Überschrift, und die Belegzahl steht dabei. `zeile`: am
 *  Fuß einer kuratierten Themenseite stehen Überschrift und Chips in einer
 *  Zeile, der Halbsatz entfällt. */
function RelatedThemes({ related, zeile = false }: { related: RelatedEntity[]; zeile?: boolean }) {
  const proven = related.filter((r) => r.rel_type === "documented");
  const similar = related.filter((r) => r.rel_type !== "documented");
  if (proven.length === 0 && similar.length === 0) return null;

  const row = (items: RelatedEntity[], heading: string, hint: string, showEvidence: boolean) =>
    items.length === 0 ? null : (
      <div className={zeile ? "flex flex-col gap-x-4 gap-y-2 @4xl/thema:flex-row @4xl/thema:items-baseline" : "mt-4"}>
        <h2 className={cn("text-sm text-muted-foreground", zeile ? "shrink-0 font-normal @4xl/thema:w-36" : "font-semibold")}>
          {heading} {!zeile && <span className="font-normal">· {hint}</span>}
        </h2>
        <div className={cn("flex flex-wrap gap-1.5", !zeile && "mt-2")}>
          {items.map((r) => {
            const k = ENTITY_KIND[r.kind] ?? ENTITY_KIND.project;
            return (
              <Link
                key={r.slug}
                href={themaHref(r.slug)}
                // Dieselbe Route wie diese Seite: ihr Code ist da, ein
                // Vorladen je Chip wäre nur ein weiteres RSC-Rendering.
                prefetch={false}
                className="inline-flex items-center gap-1.5 rounded-full border border-border bg-card px-3 py-1.5 text-sm text-foreground transition-colors hover:border-primary/40 hover:bg-muted"
              >
                <k.Icon className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
                {r.name}
                {showEvidence && (
                  <span
                    className="text-xs tabular-nums text-muted-foreground"
                    title={`${r.evidence} gemeinsame ${r.evidence === 1 ? "Beschluss" : "Beschlüsse"}`}
                  >
                    {r.evidence}
                  </span>
                )}
              </Link>
            );
          })}
        </div>
      </div>
    );

  return (
    <div className={zeile ? "mt-7 space-y-3" : "mt-6"}>
      {row(proven, "Hängt zusammen mit", "gemeinsam behandelt", true)}
      {row(similar, "Thematisch ähnlich", "inhaltlich verwandt", false)}
    </div>
  );
}

function EntityInner({ initial, initialDossier }: {
  initial?: Initial<EntityDetail>; initialDossier?: Initial<Themenakte>;
}) {
  const slug = useSearchParams().get("slug");
  const { zeigen: zeigeZurueck, zurueck } = useZurueck();
  // RL-U12: Kartograf — 3 verschiedene Orte geöffnet (Server zählt distinct).
  useEffect(() => {
    if (slug) reportBadgeEvent("map_place", slug);
  }, [slug]);
  const { data, loading, error, refetch } = useFetch<EntityDetail>(slug ? `/council/entity/${slug}` : null,
    // Still: Die Seite zeigt den Fehler selbst (<AbrufFehler>) — der Toast
    // daneben sagte denselben Satz ein zweites Mal.
    { quiet: true, initial });
  // The curated dossier, if this entity is its page — the link comes with the
  // entity, so a topic without one asks nothing.
  const link = data?.themenakte && data.themenakte.page_slug === slug ? data.themenakte : null;
  const dossier = useFetch<Themenakte>(link ? `/council/themenakte/${link.key}` : null,
    { quiet: true, initial: initialDossier });

  if (loading || (link && dossier.loading)) return <DetailSkeleton />;
  if (!data) {
    if (error && !istNichtGefunden(error)) return <AbrufFehler error={error} onRetry={refetch} was="Dieses Thema" />;
    notFound();
  }
  const k = ENTITY_KIND[data.entity.kind] ?? ENTITY_KIND.project;
  const kopfzeile = (
    <div className="print-hidden flex items-center justify-between gap-3">
      {zeigeZurueck ? (
        <button onClick={() => zurueck("/council?tab=themen")} className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground">
          <ArrowLeft className="h-4 w-4" /> Zurück
        </button>
      ) : (
        <span />
      )}
      <ShareButton path={themaHref(data.entity.slug)} title={`${data.entity.name} — Ratslotse`} />
    </div>
  );
  // If the dossier did not load, the plain topic page below still stands.
  if (link && dossier.data) {
    // The place drawn by hand for the page goes before the geocoder's hit,
    // which for a bridge is the nearest house of that name. Drawn places are
    // small, so the map goes closer.
    const lage = dossier.data.lage;
    const geo = lage ?? data.geo;
    return (
      <ThemenakteSeite akte={dossier.data} kopfzeile={kopfzeile}
        karte={geo ? <EntityMap geo={geo} name={dossier.data.title} maxZoom={lage ? 17 : undefined} className={KARTE_STECKBRIEF} /> : undefined}>
        {(data.related ?? []).length > 0 ? <RelatedThemes related={data.related ?? []} zeile /> : undefined}
      </ThemenakteSeite>
    );
  }
  return (
    <div className="mx-auto max-w-3xl weit:max-w-[1480px]">
      {kopfzeile}

      <div className="mt-3 flex items-center gap-2.5">
        <k.Icon className="h-6 w-6 shrink-0 text-muted-foreground" />
        <h1 className="text-xl font-semibold text-foreground">{data.entity.name}</h1>
      </div>
      <p className="mt-1 text-sm text-muted-foreground">
        {k.label} · {data.decisions.length} {data.decisions.length === 1 ? "Beschluss" : "Beschlüsse"}
        {data.money > 0 && <> · <span className="font-medium text-emerald-700 dark:text-emerald-400">{formatEuro(data.money)}</span> erkannt</>}
      </p>
      {data.themenakte && data.themenakte.page_slug !== slug && <ThemenakteVerweis akte={data.themenakte} className="mt-4" />}

      {/* Ab `weit` zwei Spalten (docs/plan-breite-schirme.md, PR 6): links
          das, was den Gegenstand beschreibt; rechts die Beschlussliste, die
          einspaltig erst nach allem anderen kam. Die DOM-Reihenfolge bleibt,
          darunter ändert sich nichts. */}
      <div className="weit:mt-6 weit:grid weit:grid-cols-[minmax(0,560px)_minmax(0,1fr)] weit:items-start weit:gap-x-10">
      <div className="min-w-0 weit:[&>*:first-child]:mt-0">
      {data.description && (
        <p className="mt-4 rounded-lg border border-border bg-muted/40 p-3.5 text-sm leading-relaxed text-foreground/90">
          {data.description}
        </p>
      )}

      {data.geo && (
        <div className="mt-4">
          <EntityMap geo={data.geo} name={data.entity.name} />
        </div>
      )}

      {data.school && <SchulBlock profil={data.school} />}

      {data.fields.length > 0 && (
        <div className="mt-4 flex flex-wrap items-center gap-1.5">
          {data.fields.map((f) => (
            <span key={f.field} className="inline-flex items-center gap-1">
              <FieldBadge field={f.field} />
              <span className="text-xs text-muted-foreground">{f.n}</span>
            </span>
          ))}
        </div>
      )}

      {data.parties.length > 0 && (
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <span className="text-sm text-muted-foreground">Beteiligte Fraktionen:</span>
          {data.parties.map((p) => <PartyBadge key={p} party={p} />)}
        </div>
      )}

      <RelatedThemes related={data.related ?? []} />

      </div>
      <div className="min-w-0 weit:[&>*:first-child]:mt-0">
      <h2 className="mt-7 text-sm font-semibold text-muted-foreground">Beschlüsse zu diesem Thema</h2>
      <ThemaBeschluesse decisions={data.decisions} />
      </div>
      </div>
    </div>
  );
}

/** Zwanzig auf einmal, dann auf Wunsch die nächsten zwanzig. Bis 10/2026
 *  standen alle da — beim Fliegerhorst 173 Karten, 24.757 px am Schreibtisch
 *  und fast 40.000 px auf dem Telefon, ohne dass man je ans Ende kam. */
const SCHRITT = 20;
function ThemaBeschluesse({ decisions }: { decisions: EntityDetail["decisions"] }) {
  const [anzahl, setAnzahl] = useState(SCHRITT);
  const rest = decisions.length - anzahl;
  return (
    <div className="mt-3 space-y-2">
      {decisions.slice(0, anzahl).map((d) => (
        <DecisionLinkCard key={d.id} id={d.id} title={d.title} committee={d.committee}
          session_date={d.session_date} field={d.policy_field} amount={d.amount_eur} sub={d.summary} />
      ))}
      {rest > 0 && (
        <button
          type="button"
          onClick={() => setAnzahl((n) => n + SCHRITT)}
          className="flex w-full items-center justify-center gap-1.5 rounded-xl border border-dashed border-border px-3 py-2.5 text-xs font-medium text-primary transition-colors hover:bg-muted"
        >
          <ChevronDown className="h-3.5 w-3.5" />
          {Math.min(rest, SCHRITT)} weitere anzeigen <span className="text-muted-foreground">· noch {rest}</span>
        </button>
      )}
    </div>
  );
}

// Keine Suspense-Grenze um den Inhalt — Begründung an DecisionDetailPage
// (council/decision/view.tsx).
export default function EntityPage({ initial, initialDossier }: {
  initial?: Initial<EntityDetail>; initialDossier?: Initial<Themenakte>;
}) {
  return <EntityInner initial={initial} initialDossier={initialDossier} />;
}
