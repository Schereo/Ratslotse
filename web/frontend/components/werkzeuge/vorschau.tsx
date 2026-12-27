import { Star } from "lucide-react";
import { halbkreis } from "@/lib/wahlabend";
import { cn } from "@/lib/utils";

/**
 * Das kleine Bild des Mehrheitsrechners für die Werkzeug-Übersicht: ein
 * Sitzbogen, links der Mittellinie gefüllt. Bewusst ohne Parteifarben und
 * ohne echte Zahlen — es zeigt, WAS das Werkzeug tut, nicht einen Stand.
 */
export function MehrheitenVorschau({ className }: { className?: string }) {
  const plaetze = halbkreis(41, 3);
  const gefuellt = 23;
  return (
    <svg viewBox="-0.06 -0.08 2.12 1.14" className={cn("block", className)} aria-hidden>
      <line x1="1" y1="-0.06" x2="1" y2="0.6" className="stroke-signal" strokeWidth="0.012" strokeDasharray="0.04 0.03" />
      {plaetze.map((q, i) => (
        <circle key={i} cx={q.x} cy={q.y} r={q.r} className={i < gefuellt ? "fill-primary" : "fill-foreground/15"} />
      ))}
    </svg>
  );
}

/** The small picture of the preparation page: two sessions with their day, the
 *  first one open with its items, one of them marked. No words. */
export function VorbereitungVorschau({ className }: { className?: string }) {
  return (
    <div aria-hidden className={cn("mx-auto h-[134px] space-y-2", className)}>
      <div className="rounded-lg border border-border bg-card shadow-sm">
        <Head day="18" />
        <div className="space-y-[7px] border-t border-border/70 px-2.5 py-2">
          {[72, 88, 58].map((w, i) => (
            <span key={i} className="flex items-center gap-2">
              {i === 1
                ? <Star className="h-2.5 w-2.5 shrink-0 fill-signal text-signal" />
                : <span className="mx-0.5 h-1.5 w-1.5 shrink-0 rounded-full bg-primary" />}
              <span className="h-1 rounded-full bg-foreground/20" style={{ width: `${w}%` }} />
            </span>
          ))}
        </div>
      </div>
      <div className="rounded-lg border border-border bg-card/70"><Head day="20" /></div>
    </div>
  );
}

function Head({ day }: { day: string }) {
  return (
    <span className="flex items-center gap-2 px-2.5 py-1.5">
      <span className="rounded bg-primary/10 px-1 font-display text-[11px] font-bold leading-[18px] text-primary">{day}</span>
      <span className="h-1.5 w-2/5 rounded-sm bg-foreground/70" />
    </span>
  );
}
