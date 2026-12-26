"use client";

import Link from "next/link";
import { ChevronRight } from "lucide-react";
import type { components } from "@/lib/api-schema";
import { ENTITY_KIND } from "@/lib/entity-kind";
import { themaHref } from "@/lib/routes";

export type TopicHit = components["schemas"]["PublicSearchTopic"];

/** A topic page the search words name, above the single decisions: until
 *  12/2026 nothing in the signed-in search led there, and hardly anyone knew
 *  these pages (seven visits with an account in three months). */
export function TopicHitCard({ hit, onOpen }: { hit: TopicHit; onOpen?: () => void }) {
  const kind = ENTITY_KIND[hit.kind ?? ""] ?? ENTITY_KIND.project;
  return (
    <Link href={themaHref(hit.slug)} prefetch={false} onClick={onOpen}
      className="card-interactive group flex min-h-14 items-center gap-3 rounded-xl border border-primary/25 bg-primary/[0.04] px-3.5 py-2.5">
      <kind.Icon className="h-[18px] w-[18px] flex-none text-primary" aria-hidden />
      <span className="min-w-0 flex-1">
        <span className="block break-words text-quelle font-semibold text-foreground">{hit.name}</span>
        <span className="block text-meta text-muted-foreground">
          {kind.label} · {hit.n.toLocaleString("de-DE")} Beschlüsse und Berichte
        </span>
      </span>
      <ChevronRight className="h-4 w-4 flex-none text-muted-foreground group-hover:text-primary" aria-hidden />
    </Link>
  );
}
