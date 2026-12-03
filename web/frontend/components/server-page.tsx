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
export function WithAppConfig({ config, children }: { config: AppConfig | null | undefined; children: React.ReactNode }) {
  if (!config) return <>{children}</>;
  const client = new QueryClient();
  client.setQueryData(APP_CONFIG_KEY, config);
  return <HydrationBoundary state={dehydrate(client)}>{children}</HydrationBoundary>;
}

export function JsonLd({ data }: { data: Record<string, unknown> }) {
  return <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLdText(data) }} />;
}
