import Link from "next/link";
import { ArrowLeft, ArrowRight } from "lucide-react";
import { cn } from "@/lib/utils";

export type Neighbour = { href: string; itemNumber: string | null; title: string | null } | null;

/** The neighbouring items of the same session, below the content: whoever goes
 *  through a session item by item does not go back to it in between. */
export function SessionNeighbours({ previous, next, position }: {
  previous: Neighbour; next: Neighbour;
  /** „Beschluss 3 von 32 dieser Sitzung“ */
  position?: string | null;
}) {
  if (!previous && !next) return null;
  const name = (n: NonNullable<Neighbour>) => [n.itemNumber, n.title].filter(Boolean).join(" · ");
  const card = "flex min-h-14 min-w-0 items-center gap-2 rounded-xl border px-3 py-2 text-sm transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 sm:px-4";
  return (
    <nav aria-label="Weitere Punkte der Sitzung" className="print-hidden border-t border-border pt-4">
      {position && <p className="mb-2 text-meta tabular-nums text-muted-foreground">{position}</p>}
      <div className="grid grid-cols-2 gap-3">
        {previous && (
          <Link href={previous.href} title={previous.title ?? undefined} className={cn(card, "col-start-1 border-border bg-card hover:bg-accent")}>
            <ArrowLeft className="h-4 w-4 flex-none" aria-hidden />
            <span className="min-w-0 flex-1">
              <span className="block text-xs text-muted-foreground">Zurück</span>
              <span className="block truncate">{name(previous)}</span>
            </span>
          </Link>
        )}
        {next && (
          <Link href={next.href} title={next.title ?? undefined} className={cn(card, "col-start-2 border-primary bg-primary text-primary-foreground hover:bg-primary/90")}>
            <span className="min-w-0 flex-1">
              <span className="block text-xs">Weiter</span>
              <span className="block truncate">{name(next)}</span>
            </span>
            <ArrowRight className="h-4 w-4 flex-none" aria-hidden />
          </Link>
        )}
      </div>
    </nav>
  );
}
