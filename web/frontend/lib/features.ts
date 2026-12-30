"use client";

/**
 * Feature-Schalter im Frontend.
 *
 * Die Wahrheit steht im Backend (`kern/features.py`) und kommt über
 * `/api/app-config` — denselben Endpunkt, den die native App vor allem
 * anderen abfragt. **Bewusst nicht über `NEXT_PUBLIC_…`**: Das wird zur
 * Bauzeit einkompiliert, ein Umlegen bräuchte also einen Neubau und einen
 * Deploy — genau das, was der Schalter ersparen soll.
 *
 * Ein Schalter sagt, ob etwas **schon so weit** ist. Wer regeln will, **wer**
 * etwas sehen darf, nimmt ein Recht (`lib/rechte.ts`); das setzt das Backend
 * durch. Ein Schalter ist keine Sperre.
 *
 * ```tsx
 * const labor = useFeature("haushalt-labor");
 * if (!labor) return null;
 * ```
 */
import { useEffect, useSyncExternalStore } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { ApiAntwort } from "./vertrag";
import { APP_CONFIG_URL } from "./analysis-urls";
import { api } from "./api";
import { APP_CONFIG_KEY } from "./app-config-key";

// Aus dem Vertrag statt von Hand: Die Form stand hier bis 09/2026 abgetippt
// daneben, und ein neues Feld (jetzt `election`) fiel deshalb gar nicht auf.
export type AppConfig = ApiAntwort<"/app-config">;
export type AppWahl = NonNullable<AppConfig["election"]>;

/**
 * Der reine Kern — ohne React, damit er prüfbar ist.
 *
 * `undefined` als Konfiguration heißt „noch nicht geladen" und ergibt
 * **aus**. Das ist Absicht und dieselbe Regel wie bei den Rechten: Eine
 * Fläche, die kurz aufblitzt und dann verschwindet, ist schlechter als eine,
 * die eine halbe Sekunde später erscheint.
 */
export function featureAktiv(config: { features?: string[] | null } | undefined | null, name: string): boolean {
  return !!config?.features?.includes(name);
}

/** The last answer this browser got, for a request that fails: a deploy or a
 *  tunnel must not switch half the site off. „Meine Notizen“ told people who
 *  had been writing some a minute before that notes were not there yet. */
const LAST_ANSWER = "ratslotse:app-config";
const ASK_AGAIN_MS = 20_000;
let fromMemory = false;

function lastAnswer(): AppConfig | null {
  try { return JSON.parse(localStorage.getItem(LAST_ANSWER) ?? "null") as AppConfig | null; } catch { return null; }
}

/** Die App-Konfiguration. Öffentlich, also ohne Konto abrufbar; einmal je
 *  Sitzung reicht — Schalter wechseln nicht im Minutentakt. */
export function useAppConfig() {
  const client = useQueryClient();
  return useQuery({
    queryKey: APP_CONFIG_KEY,
    queryFn: async () => {
      try {
        const config = await api.get<AppConfig>(APP_CONFIG_URL);
        fromMemory = false;
        try { localStorage.setItem(LAST_ANSWER, JSON.stringify(config)); } catch { /* private window */ }
        return config;
      } catch (e) {
        const last = client.getQueryData(APP_CONFIG_KEY) ? null : lastAnswer();
        if (!last) throw e;
        fromMemory = true;
        return last;
      }
    },
    staleTime: 5 * 60 * 1000,
    // What stands there is not the current answer: ask again until it is.
    refetchInterval: (q) => fromMemory || q.state.status === "error" ? ASK_AGAIN_MS : false,
    // Ein Fehler hier darf keine Seite umbringen: Ohne Antwort ist jeder
    // Schalter aus, und das ist der sichere Zustand.
    retry: 1,
  });
}

/** Whether the flags are still on their way — over for good once a request has
 *  failed. Not `isPending`: a query without data goes back to it with every new
 *  request, and each part that mounts sends one. A page that then puts its
 *  skeleton back up makes the two of them ask forever (12/2026: the search). */
export function useConfigPending(): boolean {
  const { data, errorUpdateCount } = useAppConfig();
  return !data && errorUpdateCount === 0;
}

/** Ist dieser Schalter an? */
export function useFeature(name: string): boolean {
  const { data } = useAppConfig();
  return featureAktiv(data, name);
}

/* ------------- Before the answer: what this browser knew last ------------- */

const REMEMBERED = "ratslotse:features";

function remembered(): string | null {
  try { return localStorage.getItem(REMEMBERED); } catch { return null; }
}
const never = () => () => {};

/**
 * Like `useFeature`, for the frame of a page and the navigation: they stand
 * there before `/app-config` has answered, and a flag that arrives late would
 * exchange them under the reader's eyes.
 *
 * Until the answer it is the state this browser saw last. `undefined` only on
 * a first visit, and never for good: once a request has failed, the flag counts
 * as off, like everywhere. **Do not wait on `isPending` instead** — a query
 * without data goes back to `pending` with every new request, and each page
 * that mounts sends one. A frame that then takes its page out again makes the
 * two of them ask forever (12/2026).
 */
export function useKnownFeature(name: string): boolean | undefined {
  const { data, failureCount, errorUpdateCount } = useAppConfig();
  const last = useSyncExternalStore(never, remembered, () => null);
  const now = data ? (data.features ?? []).join(" ") : null;
  useEffect(() => {
    if (now === null || now === remembered()) return;
    try { localStorage.setItem(REMEMBERED, now); } catch { /* private window: then a first visit every time */ }
  }, [now]);
  const known = now ?? last;
  if (known !== null) return known.split(" ").includes(name);
  return failureCount > 0 || errorUpdateCount > 0 ? false : undefined;
}
