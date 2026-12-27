/**
 * Building blocks for the pages that render their content on the server
 * (components/page-frame.tsx). Server components — no "use client".
 */
import { HydrationBoundary, QueryClient, dehydrate } from "@tanstack/react-query";
import { APP_CONFIG_KEY } from "@/lib/app-config-key";
import type { AppConfig } from "@/lib/page-data";
import { jsonLdText } from "@/lib/structured-data";

/** The flags into the query cache before the view renders, so `useFeature`
 *  answers on the server exactly as in the browser — otherwise the server
 *  would render every flagged part switched off (the item page as "find this
 *  item in the agenda") and the browser would swap it after hydration. */
export function WithAppConfig({ config, onlyUntilLoaded = false, seed = [], children }: {
  config: AppConfig | null | undefined;
  /** Bridges the first paint and no more: flags the browser has already loaded
   *  itself stay as they are when someone comes here by a link in the app. */
  onlyUntilLoaded?: boolean;
  /** Further answers the view asks for through react-query, already known on
   *  the server — `[queryKey, data]`. Without them the view would render its
   *  skeleton on the server while it waits (the person page: the elected
   *  council, `useGewaehlt`). */
  seed?: [readonly unknown[], unknown][];
  children: React.ReactNode;
}) {
  if (!config && !seed.length) return <>{children}</>;
  const client = new QueryClient();
  if (config) client.setQueryData(APP_CONFIG_KEY, config, onlyUntilLoaded ? { updatedAt: 1 } : undefined);
  for (const [key, data] of seed) client.setQueryData(key, data);
  return <HydrationBoundary state={dehydrate(client)}>{children}</HydrationBoundary>;
}

export function JsonLd({ data }: { data: Record<string, unknown> }) {
  return <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLdText(data) }} />;
}
