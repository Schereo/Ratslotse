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
import { useZurueck } from "@/lib/zurueck";
import { SchulBlock } from "@/components/schul-block";
import { useAuth } from "@/lib/auth";
import {
  ThemenakteFrage, ThemenakteKopf, ThemenakteMeilensteine, ThemenakteTeilthemen, ThemenakteVerweis,
  type Themenakte,
} from "@/components/themenakte";

// Leaflet needs `window` → load the map client-only.
const EntityMap = dynamic(() => import("@/components/entity-map").then((m) => m.EntityMap), {
  ssr: false,
  loading: () => <div className="h-64 w-full animate-pulse rounded-lg border border-border bg-skeleton/60" />,
});

/** Verwandte Themen als zwei Chip-Zeilen.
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

/** The page of a curated dossier (flag `themenseiten`). Signed in, „Frag den
 *  Rat“ leads — the question is what people come for, and the whole dossier
 *  answers it. For guests and crawlers the stations come first; the server
 *  renders exactly that order (`initialDossier` only exists for guests), so
 *  nothing moves once the account is known. */
function ThemenakteSeite({ data, akte, gast, kopfzeile }: {
  data: EntityDetail; akte: Themenakte; gast: boolean; kopfzeile: React.ReactNode;
}) {
  const { user, loading } = useAuth();
  const frageZuerst = !gast && (loading || Boolean(user));
  const frage = <ThemenakteFrage akte={akte} />;
  return (
    <div className="mx-auto max-w-3xl weit:max-w-[1480px]">
      {kopfzeile}
      <ThemenakteKopf akte={akte} />
      <div className="mt-7 weit:grid weit:grid-cols-[minmax(0,1fr)_minmax(0,560px)] weit:items-start weit:gap-x-10">
        <div className="min-w-0 space-y-8">
          {frageZuerst && frage}
          <ThemenakteMeilensteine akte={akte} />
          {!frageZuerst && frage}
        </div>
        <div className="mt-8 min-w-0 space-y-8 weit:mt-0">
          <ThemenakteTeilthemen akte={akte} />
          {data.geo && <EntityMap geo={data.geo} name={akte.title} />}
          <RelatedThemes related={data.related ?? []} />
        </div>
      </div>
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
    return <ThemenakteSeite data={data} akte={dossier.data} gast={Boolean(initialDossier)} kopfzeile={kopfzeile} />;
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
