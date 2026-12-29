"use client";

/* Passkeys among the suggestions of the e-mail field.

   The browser holds an open request while the sign-in page is visible and
   lists matching passkeys together with saved passwords. Whoever has none
   sees nothing: no button to try, no empty dialog. */

import { useCallback, useEffect, useRef } from "react";
import { useAuth } from "@/lib/auth";
import { canSuggestPasskeys } from "@/lib/passkey-device";
import { PasskeyFehler } from "@/lib/notiz-passkey";

/** The server's challenge lasts five minutes. */
const RENEW_MS = 4 * 60_000;
/** A request that ends sooner than this was not ended by a person. */
const AT_ONCE_MS = 1_000;
/** Chosen, but refused by the server. The page then offers the field again; a
 *  password manager that answers by itself would go round in circles. */
const MAX_REFUSED = 3;

export function usePasskeyAutofill({ active, onPicked, onSignedIn, onError }: {
  /** Off while another sign-in runs: a browser handles one request at a time. */
  active: boolean;
  /** Somebody chose a passkey; from here on the page should say what happens. */
  onPicked: () => void;
  onSignedIn: () => void;
  onError: (err: unknown) => void;
}): { stop: () => void } {
  const { loginWithPasskey } = useAuth();
  const current = useRef({ loginWithPasskey, onPicked, onSignedIn, onError });
  useEffect(() => { current.current = { loginWithPasskey, onPicked, onSignedIn, onError }; });
  const request = useRef<AbortController | null>(null);
  const refused = useRef(0);

  useEffect(() => {
    if (!active || refused.current >= MAX_REFUSED) return;
    let over = false;
    let startedAt = 0;

    const start = async (): Promise<void> => {
      const own = new AbortController();
      request.current = own;
      startedAt = Date.now();
      let picked = false;
      try {
        await current.current.loginWithPasskey({
          mediation: "conditional", signal: own.signal,
          onPicked: () => { picked = true; current.current.onPicked(); },
        });
        current.current.onSignedIn();
      } catch (err) {
        // Once a passkey was chosen the outcome counts, even if the page has
        // switched this request off meanwhile (it does, see `active`).
        if (picked) { refused.current += 1; current.current.onError(err); return; }
        if (over || own.signal.aborted) return;
        // No options from the server: the form below works without suggestions.
        if (!(err instanceof PasskeyFehler) || err.art !== "abgebrochen") return;
        if (Date.now() - startedAt > AT_ONCE_MS) void start();
      }
    };

    // Only in a visible tab: one left open overnight should not ask the server
    // every four minutes.
    const renew = () => {
      if (over || document.visibilityState !== "visible" || Date.now() - startedAt < RENEW_MS) return;
      request.current?.abort();
      void start();
    };

    let timer: ReturnType<typeof setInterval> | undefined;
    void canSuggestPasskeys().then((can) => {
      if (!can || over) return;
      void start();
      timer = setInterval(renew, 15_000);
      document.addEventListener("visibilitychange", renew);
    });
    return () => {
      over = true;
      clearInterval(timer);
      document.removeEventListener("visibilitychange", renew);
      request.current?.abort();
    };
  }, [active]);

  return { stop: useCallback(() => request.current?.abort(), []) };
}
