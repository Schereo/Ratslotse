import type { ReactNode } from "react";

/** A section whose numbers are still on their way. It keeps a screen's height
 *  free: the sections below used to stand close together and jumped out of view
 *  as soon as the first one was filled. */
export function AbschnittLaedt({ children = "Wird geladen …" }: { children?: ReactNode }) {
  return <div className="min-h-[90vh] py-16 text-center text-sm text-muted-foreground">{children}</div>;
}
