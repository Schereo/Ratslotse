"use client";

import Link from "next/link";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ScrollZeile } from "@/components/ui/scroll-zeile";
import { useFeature } from "@/lib/features";
import { themaHref } from "@/lib/routes";
import { cn } from "@/lib/utils";
import { vertrag, type ApiAntwort } from "@/lib/vertrag";

type Seite = ApiAntwort<"/council/topic-pages">["pages"][number];

const KACHEL = "w-[10.5rem] flex-none snap-start sm:w-[11.75rem]";

/** Die gestalteten Themenseiten als Bilderreihe: in der leeren Suche (mit und
 *  ohne Konto) und über der Themenliste. Bis 4.0.0 fand sie nur, wer den Namen schon kannte
 *  (Schalter `themenseiten`). Den Bildnachweis nennt die Seite dahinter. */
export function GrosseThemen({ className }: { className?: string }) {
  const an = useFeature("themenseiten");
  const { data, isPending } = useQuery({
    queryKey: ["topic-pages"],
    queryFn: () => vertrag.get("/council/topic-pages"),
    enabled: an,
    staleTime: 60 * 60 * 1000,
  });
  if (!an || (!isPending && !data?.pages.length)) return null;
  return (
    <section aria-labelledby="grosse-themen" className={className}>
      <h2 id="grosse-themen" className="font-display text-base font-semibold text-foreground">Große Themen</h2>
      <ScrollZeile className="-mx-1 mt-2.5 flex snap-x scroll-px-1 gap-3 px-1 pb-2 pt-0.5" role="list" tabIndex={-1}>
        {isPending
          ? Array.from({ length: 6 }, (_, i) => <div key={i} aria-hidden className={cn(KACHEL, "h-[10.25rem] rounded-xl bg-muted/60")} />)
          : data?.pages.map((s) => <Kachel key={s.slug} seite={s} />)}
      </ScrollZeile>
    </section>
  );
}

function Kachel({ seite }: { seite: Seite }) {
  const [kaputt, setKaputt] = useState(false);
  return (
    <div role="listitem" className={KACHEL}>
      <Link href={themaHref(seite.slug)} prefetch={false}
        className="card-interactive flex h-[10.25rem] flex-col overflow-hidden rounded-xl border border-border bg-card shadow-sm">
        <span className="block h-[6.5rem] flex-none bg-muted">
          {seite.image && !kaputt && (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={seite.image.url} alt="" loading="lazy" onError={() => setKaputt(true)} className="h-full w-full object-cover" />
          )}
        </span>
        <span className="line-clamp-2 px-3 py-2 text-sm font-semibold leading-snug text-foreground [hyphens:auto]" lang="de">{seite.name}</span>
      </Link>
    </div>
  );
}
