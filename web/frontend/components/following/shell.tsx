"use client";

/**
 * The frame of "Was du verfolgst" (flag `bescheid`; DESIGNSPRACHE.md, "Was du
 * verfolgst: eine Seite, vier Reiter"): title, how reports arrive, the tab bar
 * with its numbers. It is the layout of the route group `(following)`, so it
 * stays standing while the tabs change below it.
 *
 * Without the flag the three old pages stand here as they were.
 */

import { useState, type ReactNode } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Plus } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { committeesQuery, prefsQuery } from "@/components/bescheid/state";
import { MeldungenNachfrage, useDeliveryAsk } from "@/components/meldungen-nachfrage";
import { PageIn } from "@/components/page-in";
import { Button, CardListSkeleton, Skeleton } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { useKnownFeature } from "@/lib/features";
import { FOLLOWING_SECTIONS, followingSection } from "@/lib/following";
import { cn, pfad } from "@/lib/utils";
import { useFollowingCounts } from "./counts";

export function FollowingShell({ children }: { children: ReactNode }) {
  const enabled = useKnownFeature("bescheid");
  if (enabled === undefined) {
    return (
      <div aria-busy="true">
        <Skeleton className="h-8 w-56 sm:h-9" />
        <Skeleton className="mt-2 h-4 w-64" />
        <div className="mt-6"><CardListSkeleton rows={3} /></div>
      </div>
    );
  }
  return enabled ? <Frame>{children}</Frame> : <OldPages>{children}</OldPages>;
}

/** Three pages of their own, each fading in as after every other navigation —
 *  the template above does not notice a change inside this route group. */
function OldPages({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const [entry] = useState(pathname);
  const [moved, setMoved] = useState(false);
  if (!moved && pathname !== entry) setMoved(true);
  return moved ? <PageIn key={pathname}>{children}</PageIn> : <>{children}</>;
}

function Frame({ children }: { children: ReactNode }) {
  const current = followingSection(pfad(usePathname())) ?? "topics";
  const counts = useFollowingCounts(true);
  // What the tabs need besides: ready before one gets there.
  useQuery(committeesQuery);
  useQuery({ ...prefsQuery, staleTime: 60_000 });
  const label = FOLLOWING_SECTIONS.find((s) => s.key === current)?.label;
  return (
    // On very wide screens `/abos` alone gets the whole width (`lib/vollbreit.ts`):
    // the cap of the other three keeps the head in its place.
    <div className="ultra:mx-auto ultra:max-w-[96rem]">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h1 className="font-display text-2xl font-bold tracking-tight text-foreground sm:text-[30px] sm:leading-9">Was du verfolgst</h1>
          <Arrival />
        </div>
        {/* The same on every tab, so that the head never changes: from the
            other three it leads to the topics with the form open. */}
        <Button asChild variant="signal" className="shrink-0">
          <Link href="/topics?neu=" scroll={false}>
            <Plus aria-hidden /> <span className="sm:hidden">Neu</span><span className="hidden sm:inline">Neues Thema</span>
          </Link>
        </Button>
      </div>

      {/* From `desk` the sidebar shows the same four with their numbers. */}
      <nav aria-label="Was du verfolgst" className="scrollbar-none -mx-4 mt-2 overflow-x-auto px-4 sm:mx-0 sm:px-0 desk:hidden">
        <ul className="flex w-max min-w-full items-stretch justify-between border-b border-border sm:justify-start sm:gap-2">
          {FOLLOWING_SECTIONS.map((s) => {
            const on = s.key === current;
            return (
              <li key={s.key}>
                <Link href={s.href} scroll={false} aria-current={on ? "page" : undefined}
                  className={cn("flex min-h-11 items-center gap-1 whitespace-nowrap border-b-2 px-1 text-[13px] transition-colors winzig:px-0.5 winzig:text-xs sm:px-3 sm:text-sm",
                    on ? "border-primary font-semibold text-primary" : "border-transparent text-foreground/80 hover:text-foreground")}>
                  {s.label}
                  <span className="min-w-[1ch] text-xs font-normal tabular-nums text-muted-foreground">{counts[s.key]}</span>
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>

      <MeldungenNachfrage className="mt-4" />

      <section aria-labelledby="following-section" className="mt-4 desk:mt-7">
        <h2 id="following-section" className="sr-only desk:not-sr-only desk:mb-3 desk:flex desk:items-baseline desk:gap-2 desk:font-display desk:text-xl desk:font-bold desk:tracking-tight desk:text-foreground">
          {label}
          <span className="text-base font-medium tabular-nums text-muted-foreground">{counts[current]}</span>
        </h2>
        {children}
      </section>
    </div>
  );
}

const ARRIVES = { both: "per Mail und Push", email: "per Mail", push: "per Push" } as const;

/** One line for all four tabs: how what one follows gets here. While Lotti
 *  asks the same thing below it (`MeldungenNachfrage`), it is hers to say. */
function Arrival() {
  const { user } = useAuth();
  const asked = useDeliveryAsk();
  if (!user) return null;
  const off = user.delivery_channel === "off";
  return (
    <p className="mt-1 text-sm text-muted-foreground">
      {off ? "Mail und Push sind aus, es kommt nichts an." : `Meldungen kommen ${ARRIVES[(user.delivery_channel ?? "email") as keyof typeof ARRIVES]}.`}
      {!asked && (
        <>{" "}<Link href="/account?zeig=zustellung" prefetch={false} className="font-medium text-primary hover:underline">Ändern</Link></>
      )}
    </p>
  );
}
