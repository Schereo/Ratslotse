/** The query key of `/api/app-config` (lib/features.ts). Its own module
 *  because lib/features.ts is a client module, and the server pages seed the
 *  same query (components/server-page.tsx). */
export const APP_CONFIG_KEY = ["app-config"] as const;
