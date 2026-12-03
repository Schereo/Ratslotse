"use client";

import { createContext, useContext } from "react";
import { PageIn } from "@/components/page-in";
import { PublicShell } from "@/components/public-shell";
import { ShellSkeleton } from "@/components/shell-skeleton";
import { DetailSkeleton } from "@/components/ui";

/**
 * The frame of a page that renders its content on the server
 * (`SELF_FRAMED_PATHS` in lib/self-framed.ts).
 *
 * **Why the page frames itself.** Which frame is right — the app shell or the
 * guest shell (`PublicShell`) — depends on who is there, and the app layout
 * (app/(app)/layout.tsx) only learns that from `/api/auth/me`, in the
 * browser. On the server it knows nothing and drew the shell skeleton; the
 * content came after the JavaScript, so a crawler saw "Ratslotse wird
 * geladen …". Reading the session cookie in the layout would make every page
 * of the app dynamic — /dashboard, /fragen and the rest are prerendered.
 * These pages are dynamic anyway (`?id=`), so THEY read the cookie and pass
 * `anonymous` here:
 *
 * - no session cookie → certainly a guest: the guest shell with the content,
 *   on the server already. When `/auth/me` then answers 401, nothing changes
 *   in the tree — the layout only switches the phase from "loading" to
 *   "guest", this component draws the same `PublicShell`, nothing remounts.
 * - a session cookie → the shell skeleton, exactly as before; after the
 *   check the layout draws the app shell (or the guest shell, if the cookie
 *   was stale) and this component steps aside.
 */
export type ShellPhase = "loading" | "guest" | "app";

/** Set by the app layout for self-framed pages while nobody is signed in;
 *  everywhere else the layout has drawn its frame already ("app"). */
export const ShellPhaseContext = createContext<ShellPhase>("app");

export function PageFrame({ anonymous, children }: { anonymous: boolean; children: React.ReactNode }) {
  const phase = useContext(ShellPhaseContext);
  if (phase === "app") return <>{children}</>;
  // The page fade-in sits INSIDE the guest shell, as it did when the layout
  // drew the shell: the template above steps aside for these pages
  // (app/(app)/template.tsx), otherwise the header would blink on every click.
  if (phase === "guest" || anonymous) return <PublicShell><PageIn>{children}</PageIn></PublicShell>;
  return <ShellSkeleton />;
}

/** `loading.tsx` of a self-framed page: shown while the next page comes from
 *  the server. It sits above the page, so it frames itself like the page —
 *  otherwise a guest going from one decision to the next would see the guest
 *  shell vanish for a moment. `children` is the placeholder of the content. */
export function PageFrameLoading({ children = <DetailSkeleton /> }: { children?: React.ReactNode }) {
  const phase = useContext(ShellPhaseContext);
  if (phase === "loading") return <ShellSkeleton />;
  const skeleton = <div>{children}</div>;
  return phase === "guest" ? <PublicShell><PageIn>{skeleton}</PageIn></PublicShell> : skeleton;
}
