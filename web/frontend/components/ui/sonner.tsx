"use client";

import { Toaster as Sonner, toast as sonner } from "sonner";
import { SIGNED_OUT } from "@/lib/signed-out";

export function Toaster() {
  return (
    <Sonner
      position="top-right"
      // Höchstens zwei gleichzeitig: Auf dem Handy nimmt jeder Toast die volle
      // Breite ein, ein Stapel verdeckt damit den halben Bildschirm.
      visibleToasts={2}
      // RL-F10: Toasts unterhalb von Uhr/Dynamic Island halten (env()=0 im Web).
      style={{ top: "calc(1rem + env(safe-area-inset-top))" }}
      toastOptions={{
        classNames: {
          toast: "rounded-md border border-border bg-card text-card-foreground shadow-lg",
        },
      }}
    />
  );
}

/** Sonner's toast, minus the second message about an expired session: the
 *  caller's „Nicht angemeldet." covered the one that says what to do. */
export const toast = Object.assign(((...a) => sonner(...a)) as typeof sonner, sonner, {
  error: ((message, data) => (message === SIGNED_OUT ? "sitzung-abgelaufen" : sonner.error(message, data))) as typeof sonner.error,
});
