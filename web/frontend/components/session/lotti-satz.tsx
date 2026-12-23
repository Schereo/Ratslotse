"use client";

/* Lotti mit Sprechblase im Kopf der Sitzungsseite und beim Mitlesen (Plan
   `docs/plan-sitzungsseite-kurs.md` 3.1, Tims Entscheidung 8.1 vom
   10.11.2026). Bild: `docs/entwurf-sitzungsseite/bilder/nach-der-sitzung-desktop-1.png`.

   Der Satz darin ist GERECHNET (`council/course.py::summary_sentence`) oder
   eine feste Erklärung. `quelle` ist optional; der Sitzungskopf lässt sie
   seit 12.11.2026 weg (DESIGNSPRACHE § 1, Ausnahme für diese Stelle). */

import { Mascot } from "@/components/mascot";
import { cn } from "@/lib/utils";

export function LottiSatz({ text, quelle, className }: { text: string; quelle?: string; className?: string }) {
  return (
    <div className={cn("flex items-start gap-2.5 sm:gap-3", className)}>
      <Mascot regung="erklaert" decorative className="mt-1 h-9 w-9 flex-none sm:h-12 sm:w-12" />
      <div className="relative min-w-0 max-w-[48rem] rounded-2xl border border-border bg-card px-3.5 py-2.5 shadow-sm sm:px-4 sm:py-3">
        {/* Der Zipfel der Blase zeigt auf Lotti. */}
        <span aria-hidden className="absolute -left-[7px] top-5 h-3 w-3 rotate-45 border-b border-l border-border bg-card" />
        <p className="text-quelle leading-relaxed text-foreground [overflow-wrap:anywhere] sm:text-lese">{text}</p>
        {quelle && <p className="mt-1 text-hinweis text-muted-foreground">{quelle}</p>}
      </div>
    </div>
  );
}
