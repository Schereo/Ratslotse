"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import dynamic from "next/dynamic";
import { useSearchParams, notFound } from "next/navigation";
import { ArrowLeft, Bell, BellRing } from "lucide-react";
import Link from "next/link";
import { EntityDetail, RelatedEntity } from "@/lib/types";
import { Button, DetailSkeleton } from "@/components/ui";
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
import { NotifyButton, NotifyPanel, NotifyScope } from "@/components/bescheid";
import { FollowByMail } from "@/components/follow-by-mail";
import { useAuth } from "@/lib/auth";
import { useFeature } from "@/lib/features";
import { useFollow } from "@/lib/use-follow";
import { cn } from "@/lib/utils";

// Leaflet needs `window` → load the map client-only.
const EntityMap = dynamic(() => import("@/components/entity-map").then((m) => m.EntityMap), {
  ssr: false,
  loading: () => <div className="h-64 w-full animate-pulse rounded-lg border border-border bg-skeleton/60" />,
});

/** On a curated topic page the map is the head of the fact sheet. */
const KARTE_STECKBRIEF = "h-44 w-full border-b border-border @4xl/thema:h-52";
/** Several places all over the city need more of it. */
const KARTE_ORTE = "h-72 w-full border-b border-border @4xl/thema:h-80";

/** Verwandte Themen als zwei Chip-Zeilen am Fuß einer kuratierten Themenseite.
 *
 *  Die Trennung ist keine Kosmetik: Belegte Nachbarn (gemeinsame Beschlüsse)
 *  liegen messbar näher am Thema als die semantischen Auffüller — beides gleich
 *  aussehen zu lassen, würde die schwächeren Treffer als gleichwertig ausgeben.
 *  Deshalb eigene Überschrift, und die Belegzahl steht dabei. */
function RelatedThemes({ related }: { related: RelatedEntity[] }) {
  const proven = related.filter((r) => r.rel_type === "documented");
  const similar = related.filter((r) => r.rel_type !== "documented");
  if (proven.length === 0 && similar.length === 0) return null;

  const row = (items: RelatedEntity[], heading: string, showEvidence: boolean) =>
    items.length === 0 ? null : (
      <div className="flex flex-col gap-x-4 gap-y-2 @4xl/thema:flex-row @4xl/thema:items-baseline">
        <h2 className="shrink-0 text-sm font-normal text-muted-foreground @4xl/thema:w-36">{heading}</h2>
        <div className="flex flex-wrap gap-1.5">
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
    <div className="mt-7 space-y-3">
      {row(proven, "Hängt zusammen mit", true)}
      {row(similar, "Thematisch ähnlich", false)}
    </div>
  );
}

/** Back, follow, share. `folgen` on the curated pages only: the plain topic
 *  page has a button of its own under the title. */
function Kopfzeile({ name, slug, folgen, zurueck }: { name: string; slug: string; folgen: boolean; zurueck?: () => void }) {
  const { signedIn, byMail, followed, href } = useFollow(name);
  const [offen, setOffen] = useState(false);
  const knopf = useRef<HTMLButtonElement>(null);
  const Icon = followed ? BellRing : Bell;
  const label = signedIn ? undefined : `Neuigkeiten zu „${name}“ kostenlos verfolgen`;
  const inhalt = <><Icon className={cn(followed && "text-primary")} aria-hidden /> {followed ? "Wird verfolgt" : "Verfolgen"}</>;
  return (
    <div className="print-hidden relative" onKeyDown={(e) => {
      if (e.key !== "Escape" || !offen) return;
      setOffen(false);
      knopf.current?.focus();
    }}>
      <div className="flex items-center justify-between gap-3">
        {zurueck ? (
          <button onClick={zurueck} className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground">
            <ArrowLeft className="h-4 w-4" /> Zurück
          </button>
        ) : (
          <span />
        )}
        <div className="flex items-center gap-2">
          {folgen && (byMail
            ? <Button ref={knopf} variant="secondary" size="sm" aria-label={label} aria-expanded={offen} onClick={() => setOffen((o) => !o)}>{inhalt}</Button>
            : <Button asChild variant="secondary" size="sm"><Link href={href} prefetch={false} aria-label={label}>{inhalt}</Link></Button>)}
          <ShareButton path={themaHref(slug)} title={`${name} — Ratslotse`} />
        </div>
      </div>
      {folgen && byMail && offen && (
        // Beside the title there is room for it on the picture: in the flow it
        // would push the whole opening down and leave a hole on its left.
        <FollowByMail name={name} target={{ topic_slug: slug }} named
          className="mt-3 rounded-xl border border-primary/20 bg-primary/5 px-4 py-3 sm:absolute sm:right-0 sm:top-full sm:z-20 sm:mt-2 sm:w-[28rem] sm:border-border sm:bg-popover sm:p-4 sm:shadow-lg" />
      )}
    </div>
  );
}

/** Back, the bell, share (flag `bescheid`). `bell` is off where the plain topic
 *  page has the bell as a button under its title: for guests. */
function TopicHead({ name, slug, bell, back }: { name: string; slug: string; bell: boolean; back?: () => void }) {
  return (
    <div className="print-hidden">
      <div className="flex items-center justify-between gap-3">
        {back ? (
          <button onClick={back} className="inline-flex min-h-11 items-center gap-1 text-sm text-muted-foreground hover:text-foreground">
            <ArrowLeft className="h-4 w-4" /> Zurück
          </button>
        ) : <span />}
        <div className="flex items-center gap-2">
          {bell && <NotifyButton compact="winzig" />}
          <ShareButton path={themaHref(slug)} title={`${name} — Ratslotse`} />
        </div>
      </div>
      {bell && <NotifyPanel className="mt-3" />}
    </div>
  );
}

function EntityInner({ initial, initialDossier }: {
  initial?: Initial<EntityDetail>; initialDossier?: Initial<Themenakte>;
}) {
  const slug = useSearchParams().get("slug");
  const { zeigen: zeigeZurueck, zurueck } = useZurueck();
  const { user } = useAuth();
  const mitBescheid = useFeature("bescheid");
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

  // The rows of the fact sheet that are about a place each carry their pin.
  const steckbrief = dossier.data?.steckbrief;
  const pins = useMemo(() => (steckbrief ?? []).flatMap((f) => (f.ort ? [{ ...f.ort, name: f.label }] : [])), [steckbrief]);

  if (loading || (link && dossier.loading)) return <DetailSkeleton />;
  if (!data) {
    if (error && !istNichtGefunden(error)) return <AbrufFehler error={error} onRetry={refetch} was="Dieses Thema" />;
    notFound();
  }
  const zumBestand = zeigeZurueck ? () => zurueck("/council?tab=themen") : undefined;
  const kopfzeile = (kuratiert: boolean) => mitBescheid
    ? <TopicHead name={data.entity.name} slug={data.entity.slug} bell={kuratiert || !!user} back={zumBestand} />
    : <Kopfzeile name={data.entity.name} slug={data.entity.slug} folgen={kuratiert} zurueck={zumBestand} />;
  const bescheid = {
    topic: {
      name: data.entity.name, aliases: data.themenakte?.page_slug === slug ? [data.themenakte.title] : [],
      mail: { topic_slug: data.entity.slug },
    },
  };
  // If the dossier did not load, the plain topic page below still stands.
  if (link && dossier.data) {
    // The place drawn by hand for the page goes before the geocoder's hit,
    // which for a bridge is the nearest house of that name. Drawn places are
    // small, so the map goes closer.
    const lage = dossier.data.lage;
    const geo = lage ?? data.geo;
    return (
      <NotifyScope targets={bescheid}>
      <ThemenakteSeite akte={dossier.data} kopfzeile={kopfzeile(true)}
        karte={pins.length > 0 ? <EntityMap pins={pins} name={dossier.data.title} className={KARTE_ORTE} />
          : geo ? <EntityMap geo={geo} name={dossier.data.title} maxZoom={lage ? 17 : undefined} className={KARTE_STECKBRIEF} /> : undefined}>
        {(data.related ?? []).length > 0 ? <RelatedThemes related={data.related ?? []} /> : undefined}
      </ThemenakteSeite>
      </NotifyScope>
    );
  }
  return (
    <NotifyScope targets={bescheid}>
      <TopicPage key={data.entity.slug} data={data} slug={slug ?? data.entity.slug} header={kopfzeile(false)} />
    </NotifyScope>
  );
}

// Keine Suspense-Grenze um den Inhalt — Begründung an DecisionDetailPage
// (council/decision/view.tsx).
export default function EntityPage({ initial, initialDossier }: {
  initial?: Initial<EntityDetail>; initialDossier?: Initial<Themenakte>;
}) {
  return <EntityInner initial={initial} initialDossier={initialDossier} />;
}
