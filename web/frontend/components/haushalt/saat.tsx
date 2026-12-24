"use client";

// Puts the answers a budget page renders with into the query cache
// (`[SSR_SEED, path]`, read by `useFetch`) — on the server from the request's
// own store, in the browser from ONE request that the head announces as a
// preload. Why they no longer travel in the RSC payload: lib/haushalt-saat.ts.
//
// In the browser the component waits (`use`) until the answers are there:
// hydrating without them would render the loading states over the server's
// markup. Until then the page shows exactly what the server rendered. If the
// request fails, it renders without them — the components then fetch on
// their own, as they do for a signed-in person.

import { use } from "react";
import { preload } from "react-dom";
import { useQueryClient } from "@tanstack/react-query";
import { SSR_SEED } from "@/lib/ssr-seed";
import { saatAbholen, saatUrl } from "@/lib/haushalt-saat";

type Saat = Record<string, unknown>;

/** One request per address and page view — `use` needs the same promise on
 *  every render, and a second mount must not load again. Kept for the life of
 *  the tab, a failed one too: a render after the seeds left the query cache
 *  must not suspend the page for a new request. */
const laufend = new Map<string, Promise<Saat>>();

/** The page waits for the answers before it hydrates. Longer than this (a
 *  stalled connection), and it hydrates without them — the components then
 *  fetch on their own. */
const WARTEN_MS = 8_000;

function laden(url: string): Promise<Saat> {
  let p = laufend.get(url);
  if (!p) {
    p = fetch(url, { signal: AbortSignal.timeout(WARTEN_MS) })
      .then((r) => (r.ok ? (r.json() as Promise<Saat>) : {}))
      .catch(() => ({}));
    laufend.set(url, p);
  }
  return p;
}

export function HaushaltSaat({ id, pfade, children }: {
  /** Key of the answers in the server's store (`saatAblegen`). */
  id: string;
  /** The addresses the server answered — in the order it loaded them. */
  pfade: string[];
  children: React.ReactNode;
}) {
  const client = useQueryClient();
  const url = saatUrl(pfade);
  // Into the head on the server: the browser starts the request together
  // with the scripts instead of after them. Same address, same credentials
  // mode as the `fetch` below, or it would load twice.
  preload(url, { as: "fetch", crossOrigin: "anonymous" });
  const offen = pfade.filter((p) => client.getQueryData([SSR_SEED, p]) === undefined);
  if (offen.length) {
    const daten = typeof window === "undefined" ? saatAbholen(id) : use(laden(url));
    for (const p of offen) {
      if (daten?.[p] != null) client.setQueryData([SSR_SEED, p], daten[p]);
    }
  }
  return children;
}
