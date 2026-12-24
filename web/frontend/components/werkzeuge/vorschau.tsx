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

/** The small picture of the session folder: a stack of sheets, on top the
 *  overview with one item marked. No words — it shows what comes out. */
export function MappeVorschau({ className }: { className?: string }) {
  return (
    <div aria-hidden className={cn("relative mx-auto h-[128px]", className)}>
      <div className="absolute left-1/2 top-2 h-[118px] w-[92px] -translate-x-[34%] rotate-6 rounded-md border border-border bg-card" />
      <div className="absolute left-1/2 top-1 h-[118px] w-[92px] -translate-x-[44%] rotate-2 rounded-md border border-border bg-card" />
      <div className="absolute left-1/2 top-0 flex h-[118px] w-[92px] -translate-x-[56%] flex-col gap-[7px] rounded-md border border-border bg-card p-3 shadow-sm">
        <span className="h-2 w-3/5 rounded-sm bg-foreground/80" />
        {[70, 90, 60, 80, 50].map((w, i) => (
          <span key={i} className="flex items-center gap-1.5">
            {i === 1
              ? <Star className="h-2 w-2 shrink-0 fill-signal text-signal" />
              : <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-primary" />}
            <span className="h-1 rounded-full bg-foreground/20" style={{ width: `${w}%` }} />
          </span>
        ))}
      </div>
    </div>
  );
}
