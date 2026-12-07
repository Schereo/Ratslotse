/** Query-cache key prefix of the answers a server page hands to `useFetch`:
 *  `[SSR_SEED, path]` (components/haushalt/server-seite.tsx sets them,
 *  lib/use-fetch.ts reads them). Its own module without React, so server
 *  components can import it. Only ever answers that are the same for everyone. */
export const SSR_SEED = "ssr-seed";
