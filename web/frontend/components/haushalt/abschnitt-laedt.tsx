"use client";

import type { ReactNode } from "react";
import { istNichtGefunden } from "@/lib/api";

/** A section whose numbers are still on their way. It keeps a screen's height
 *  free: the sections below used to stand close together and jumped out of view
 *  as soon as the first one was filled. */
export function AbschnittLaedt({ children = "Wird geladen …" }: { children?: ReactNode }) {
  return <div className="min-h-[90vh] py-16 text-center text-sm text-muted-foreground">{children}</div>;
}

/** Whether a request failed for good. A 404 is an answer: there is nothing. */
export function gescheitert(data: unknown, error: unknown): boolean {
  return data == null && error != null && !istNichtGefunden(error);
}

/** One section of a page did not arrive. Until 12/2026 it went on loading for
 *  ever, or claimed that the report had not been read in yet. A whole page
 *  takes `<AbrufFehler>`; several of those below each other would be too much. */
export function AbschnittFehler({ onRetry }: { onRetry: () => void }) {
  return (
    <div role="alert" className="rounded-2xl border border-border bg-card p-5 text-sm leading-relaxed text-muted-foreground">
      Dieser Abschnitt konnte gerade nicht geladen werden.{" "}
      <button type="button" onClick={onRetry} className="font-semibold text-primary hover:underline">Nochmal versuchen</button>
    </div>
  );
}
