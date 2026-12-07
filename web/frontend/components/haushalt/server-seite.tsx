/**
 * The frame of a budget page that renders on the server for guests.
 *
 * The section is public (Tim, 04.12.2026), but its pages fetched everything
 * in the browser: a guest without JavaScript — a search engine, the agent
 * behind an AI search — got "Ratslotse wird geladen …" and nothing else.
 * Now the server loads the first wave of answers of the page
 * (lib/haushalt-ssr.ts) and hands them to `useFetch` through the query cache
 * (`[SSR_SEED, path]`); the client view renders with them on the server and
 * again in the browser, without fetching them a second time.
 *
 * With a session cookie nothing changes: the browser fetches as before (the
 * answers are the same for everyone, but the app shell only appears after
 * `/auth/me`, see components/page-frame.tsx).
 *
 * Server component — no "use client".
 */
import { PageFrame } from "@/components/page-frame";
import { WithAppConfig } from "@/components/server-page";
import { HAUSHALT_SEEDS } from "@/lib/haushalt-ssr";
import { isAnonymous, loadAppConfig } from "@/lib/page-data";
import { BackendUnavailable, fetchPublic } from "@/lib/server-fetch";
import { SSR_SEED } from "@/lib/ssr-seed";

/** Budget figures change with a document run, a few times a month. */
const FRISCH = 600;

async function laden(pfad: string): Promise<[readonly unknown[], unknown] | null> {
  try {
    const data = await fetchPublic<unknown>(pfad, { revalidate: FRISCH, timeoutMs: 5000 });
    return data === null ? null : [[SSR_SEED, pfad], data];
  } catch (e) {
    // Without an answer the component fetches in the browser, as before.
    if (e instanceof BackendUnavailable) return null;
    throw e;
  }
}

export async function HaushaltSeite({ route, extra = [], children }: {
  route: string;
  /** Addresses that depend on the query of this request (an area page). */
  extra?: readonly string[];
  children: React.ReactNode;
}) {
  if (!(await isAnonymous())) return <PageFrame anonymous={false}>{children}</PageFrame>;
  const [config, ...antworten] = await Promise.all([
    loadAppConfig(),
    ...[...(HAUSHALT_SEEDS[route] ?? []), ...extra].map(laden),
  ]);
  const seed = antworten.filter((a): a is [readonly unknown[], unknown] => a !== null);
  return (
    <PageFrame anonymous>
      <WithAppConfig config={config} seed={seed}>{children}</WithAppConfig>
    </PageFrame>
  );
}
