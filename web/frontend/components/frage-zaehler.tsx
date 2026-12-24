import { FRAGE_MAX, frageZaehler } from "@/lib/frage-limit";
import { cn } from "@/lib/utils";

/** How much of a question still fits, shown only near the limit: the server
 *  cuts at `FRAGE_MAX`, and the field ends at the same number. */
export function FrageZaehler({ frage, id, className }: { frage: string; id: string; className?: string }) {
  const zaehler = frageZaehler(frage);
  if (!zaehler) return null;
  return (
    <span id={id} aria-live="polite"
      className={cn("flex-none font-mono text-[10.5px] tabular-nums",
        [...frage].length >= FRAGE_MAX ? "text-signal-ink" : "text-muted-foreground", className)}>
      {zaehler}
    </span>
  );
}
