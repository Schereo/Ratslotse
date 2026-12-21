"use client";

import { useEffect } from "react";
import dynamic from "next/dynamic";
import { useSearchParams, notFound } from "next/navigation";
import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import { EntityDetail, RelatedEntity } from "@/lib/types";
import { DetailSkeleton } from "@/components/ui";
import { reportBadgeEvent } from "@/components/badges";
import { ENTITY_KIND } from "@/lib/entity-kind";
import { useFetch, type Initial } from "@/lib/use-fetch";
import { istNichtGefunden } from "@/lib/api";
import { AbrufFehler } from "@/components/abruf-fehler";
import { themaHref } from "@/lib/routes";
import { ShareButton } from "@/components/share-button";
import { useZurueck } from "@/lib/zurueck";
import { ThemenakteSeite, type Themenakte } from "@/components/themenakte";
import { TopicPage } from "@/components/topic-page";

// Leaflet needs `window` → load the map client-only.
const EntityMap = dynamic(() => import("@/components/entity-map").then((m) => m.EntityMap), {
  ssr: false,
  loading: () => <div className="h-64 w-full animate-pulse rounded-lg border border-border bg-skeleton/60" />,
});

/** Verwandte Themen als zwei Chip-Zeilen, auf der Seite einer kuratierten Akte.
 *
 *  Die Trennung ist keine Kosmetik: Belegte Nachbarn (gemeinsame Beschlüsse)
 *  liegen messbar näher am Thema als die semantischen Auffüller — beides gleich
 *  aussehen zu lassen, würde die schwächeren Treffer als gleichwertig ausgeben.
 *  Deshalb eigene Überschrift, und die Belegzahl steht dabei. */
function RelatedThemes({ related }: { related: RelatedEntity[] }) {
  const proven = related.filter((r) => r.rel_type === "documented");
  const similar = related.filter((r) => r.rel_type !== "documented");
  if (proven.length === 0 && similar.length === 0) return null;

  const row = (items: RelatedEntity[], heading: string, hint: string, showEvidence: boolean) =>
    items.length === 0 ? null : (
      <div className="mt-4">
        <h2 className="text-sm font-semibold text-muted-foreground">
          {heading} <span className="font-normal">· {hint}</span>
        </h2>
        <div className="mt-2 flex flex-wrap gap-1.5">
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
    <div className="mt-6">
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
        karte={geo ? <EntityMap geo={geo} name={dossier.data.title} maxZoom={lage ? 17 : undefined} /> : undefined}>
        {(data.related ?? []).length > 0 ? <RelatedThemes related={data.related ?? []} /> : undefined}
      </ThemenakteSeite>
    );
  }
  return <TopicPage key={data.entity.slug} data={data} slug={slug ?? data.entity.slug} header={kopfzeile} />;
}

// Keine Suspense-Grenze um den Inhalt — Begründung an DecisionDetailPage
// (council/decision/view.tsx).
export default function EntityPage({ initial, initialDossier }: {
  initial?: Initial<EntityDetail>; initialDossier?: Initial<Themenakte>;
}) {
  return <EntityInner initial={initial} initialDossier={initialDossier} />;
}
