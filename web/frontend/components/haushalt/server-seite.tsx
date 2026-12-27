/**
 * The frame of a budget page that renders on the server for guests.
 *
 * The section is public (Tim, 04.12.2026), but its pages fetched everything
 * in the browser: a guest without JavaScript — a search engine, the agent
 * behind an AI search — got "Ratslotse wird geladen …" and nothing else.
 * Now the server loads the first wave of answers of the page
 * (lib/haushalt-ssr.ts) and hands them to `useFetch` through the query cache
 * (`[SSR_SEED, path]`); the client view renders with them on the server and
 * again in the browser. They do not travel in the RSC payload but next to it
 * (`HaushaltSaat`, lib/haushalt-saat.ts) — otherwise the HTML carried every
 * answer twice.
 *
 * With a session cookie nothing changes: the browser fetches as before (the
 * answers are the same for everyone, but the app shell only appears after
 * `/auth/me`, see components/page-frame.tsx).
 *
 * Server component — no "use client".
 */
import { PageFrame } from "@/components/page-frame";
import { WithAppConfig } from "@/components/server-page";
import { HaushaltSaat } from "@/components/haushalt/saat";
import { SAAT_FRISCH, saatAblegen } from "@/lib/haushalt-saat";
import { HAUSHALT_FOLGEN, HAUSHALT_SEEDS } from "@/lib/haushalt-ssr";
import { isAnonymous, loadAppConfig } from "@/lib/page-data";
import { BackendUnavailable, fetchPublic } from "@/lib/server-fetch";

async function laden(pfad: string): Promise<[string, unknown] | null> {
  try {
    const data = await fetchPublic<unknown>(pfad, { revalidate: SAAT_FRISCH, timeoutMs: 5000 });
    return data === null ? null : [pfad, data];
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
  if (!(await isAnonymous())) {
    // The data stays with the browser, the flags come along: otherwise the page
    // would draw the place holder of the new version first and then the old one.
    return (
      <PageFrame anonymous={false}>
        <WithAppConfig config={await loadAppConfig()} onlyUntilLoaded>{children}</WithAppConfig>
      </PageFrame>
    );
  }
  const [config, ...antworten] = await Promise.all([
    loadAppConfig(),
    ...[...(HAUSHALT_SEEDS[route] ?? []), ...extra].map(laden),
  ]);
  const seed = antworten.filter((a): a is [string, unknown] => a !== null);
  const folgen = (HAUSHALT_FOLGEN[route] ?? []).flatMap(({ nach, adresse }) => {
    const erst = seed.find(([pfad]) => pfad === nach);
    const pfad = erst ? adresse(erst[1]) : null;
    return pfad ? [pfad] : [];
  });
  for (const a of await Promise.all(folgen.map(laden))) if (a) seed.push(a);
  return (
    <PageFrame anonymous>
      <WithAppConfig config={config}>
        {seed.length ? (
          <HaushaltSaat id={saatAblegen(Object.fromEntries(seed))} pfade={seed.map(([pfad]) => pfad)}>
            {children}
          </HaushaltSaat>
        ) : children}
      </WithAppConfig>
    </PageFrame>
  );
}
