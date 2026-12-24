import { cn } from "@/lib/utils";

export const KICKER = "font-mono text-meta uppercase tracking-[0.06em] text-muted-foreground";
/** Same button as on the session page: 44 px, wraps with its row. */
export const AKTION = "inline-flex min-h-11 items-center gap-2 rounded-[10px] border px-4 text-sm font-medium transition-colors [&_svg]:h-4 [&_svg]:w-4 [&_svg]:shrink-0";
export const AKTION_SEKUNDAER = cn(AKTION, "border-border bg-card text-foreground hover:bg-accent");

/** A section of the page: heading, an optional quantity beside it, content. */
export function Abschnitt({ id, titel, neben, className, children }: {
  id: string; titel: string; neben?: React.ReactNode; className?: string; children: React.ReactNode;
}) {
  return (
    <section aria-labelledby={id} className={className}>
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-0.5">
        <h2 id={id} className="font-display text-lg font-bold text-foreground">{titel}</h2>
        {neben && <span className="text-meta text-muted-foreground">{neben}</span>}
      </div>
      {children}
    </section>
  );
}
