"use client";

// The curated topic page (flag `themenseiten`): what `/council/thema` shows
// when the entity is the page of a curated dossier (council/themenakten.py).
//
// EVERYTHING IS BUILT IN THE BACKEND (`themenakten.public_dossier_view`):
// years, answers, order, labels and dates arrive ready — the files under
// components/themenakte/ only lay them out, one file per section. The rules
// of the page are in DESIGNSPRACHE § 5, „Themenseite“.

import { useEffect } from "react";
import Link from "next/link";
import { ArrowRight, FolderOpen } from "lucide-react";
import { ScrollZeile } from "@/components/ui/scroll-zeile";
import { themaHref } from "@/lib/routes";
import { cn } from "@/lib/utils";
import { Auftakt, StehtAn } from "./themenakte/auftakt";
import type { Themenakte } from "./themenakte/bausteine";
import { Haltungen } from "./themenakte/haltungen";
import { Weiterlesen } from "./themenakte/kapitel";
import { Ueberblick } from "./themenakte/ueberblick";
import { Unterlagen } from "./themenakte/unterlagen";
import { Verlauf } from "./themenakte/verlauf";

export type { Themenakte };
export type ThemenakteLink = { key: string; title: string; page_slug: string };

/** One quiet row on a decision or on a neighbouring topic: this belongs to a
 *  larger topic, and here is its page. */
export function ThemenakteVerweis({ akte, className }: { akte: ThemenakteLink; className?: string }) {
  return (
    <Link href={themaHref(akte.page_slug)} prefetch={false}
      className={cn("group/verweis flex min-h-11 items-center gap-2.5 rounded-xl border border-primary/20 bg-primary/5 px-3 py-2 transition-colors hover:bg-primary/10 sm:px-4 print:hidden", className)}>
      <FolderOpen className="h-[18px] w-[18px] shrink-0 text-primary" aria-hidden />
      <span className="min-w-0 flex-1 text-sm leading-snug text-foreground [overflow-wrap:anywhere]">
        <span className="text-muted-foreground">Gehört zum Thema </span>
        <span className="font-semibold">{akte.title}</span>
      </span>
      <ArrowRight className="h-4 w-4 shrink-0 text-primary transition-transform group-hover/verweis:translate-x-0.5" aria-hidden />
    </Link>
  );
}

/** Jumps to the five sections of the page. Plain anchors: the bar does not
 *  follow, so it does not claim to know where the reader is. */
function Sprungmarken({ akte }: { akte: Themenakte }) {
  const ziele = [
    ["ueberblick", "Überblick", true],
    ["verlauf", "Verlauf", (akte.zeitstrahl ?? []).length > 0 || (akte.verschiebungen ?? []).length > 0],
    ["haltungen", "Haltungen", Boolean(akte.fraktionen || akte.debatte)],
    ["kapitel", "Kapitel", (akte.kapitel ?? []).length > 0],
    ["unterlagen", "Unterlagen", akte.teilthemen.length > 0],
  ] as const;
  return (
    <nav aria-label="Auf dieser Seite" className="print:hidden">
      <ScrollZeile className="flex w-fit max-w-full gap-0.5 rounded-full border border-border bg-card p-1 shadow-sm">
        {ziele.filter(([, , da]) => da).map(([id, name]) => (
          <a key={id} href={`#${id}`}
            className="inline-flex min-h-9 shrink-0 items-center rounded-full px-4 text-[0.9375rem] font-medium text-muted-foreground transition-colors hover:bg-primary/[0.09] hover:text-primary focus-visible:-outline-offset-2 @4xl/thema:px-5">
            {name}
          </a>
        ))}
      </ScrollZeile>
    </nav>
  );
}

/** The whole page. What stands side by side is decided per section by the
 *  width of the page itself (container queries), so it reads the same with
 *  and without the sidebar.
 *
 *  Order: the opening with picture, state and „Frag den Rat“ — the whole
 *  dossier answers, and that is what the page is for. Then what is coming up,
 *  and five sections, short to deep: what it is, how it went, who stood for
 *  what, the chapters, the documents. `karte`: the place of the topic;
 *  `children`: what the topic itself still brings (related topics). */
export function ThemenakteSeite({ akte, kopfzeile, karte, children }: {
  akte: Themenakte; kopfzeile: React.ReactNode; karte?: React.ReactNode; children?: React.ReactNode;
}) {
  // With an account the page is built only after its data arrive, and the
  // browser has long given up on the anchor of the address. For guests it is
  // in the document and the browser jumps by itself; a chapter opens and
  // scrolls on its own (themenakte/kapitel.tsx).
  useEffect(() => {
    const ziel = window.location.hash.slice(1);
    if (!ziel || ziel.startsWith("kapitel-") || window.scrollY > 0) return;
    document.getElementById(ziel)?.scrollIntoView();
  }, []);
  return (
    <div className="mx-auto max-w-[1280px] [overflow-wrap:anywhere] winzig:hyphens-auto @container/thema">
      {kopfzeile}
      <Auftakt akte={akte} />
      <div className="mt-5 space-y-6 @4xl/thema:mt-6">
        <StehtAn akte={akte} />
        <Sprungmarken akte={akte} />
      </div>
      <div className="mt-11 space-y-14 @4xl/thema:mt-14 @4xl/thema:space-y-[5.5rem]">
        <Ueberblick akte={akte} karte={karte} />
        <Verlauf akte={akte} />
        <Haltungen akte={akte} />
        <Weiterlesen akte={akte} />
        <Unterlagen akte={akte} />
      </div>
      {children}
    </div>
  );
}
