import { LOTTI_BASE } from "@/lib/asset-paths";
import { cn } from "@/lib/utils";
import type { MascotPose } from "@/components/mascot";

/**
 * Lotti in einer kleinen Szene statt allein: Sie sucht mit dem Fernglas, dreht
 * die Karte falsch herum, schaut in den leeren Briefkasten. Für Leerzustände
 * und die 404 — dort steht sonst nichts, und die Szene sagt den Zustand mit.
 *
 * Jede Szene liegt zweimal in `public/lotti/momente/`: `<name>.avif` bewegt sich
 * (50 bis 110 KB, alle vier Sekunden von vorn), `<name>-still.webp` steht still.
 * Das Standbild sehen alle, die Bewegung im System abgeschaltet haben, und
 * Browser ohne AVIF. Freigestellt, passt also auf hell und dunkel.
 */
const MOMENTE = {
  briefkasten: { breite: 369, hoehe: 350, text: "Lotti schaut in den leeren Briefkasten" },
  fernglas: { breite: 459, hoehe: 328, text: "Lotti sucht mit dem Fernglas" },
  geschafft: { breite: 399, hoehe: 237, text: "Lotti und die Küken freuen sich" },
  verlaufen: { breite: 428, hoehe: 266, text: "Lotti hält die Karte falsch herum" },
} as const;

export type LottiMomentName = keyof typeof MOMENTE;

/** Welche Pose eines Leerzustands welche Szene bekommt. `wave` und `point`
 *  laden zu etwas ein — da bleibt Lotti allein und zeigt darauf. */
export const POSE_MOMENT: Partial<Record<MascotPose, LottiMomentName>> = {
  search: "fernglas",
  sleep: "briefkasten",
  confused: "verlaufen",
  celebrate: "geschafft",
};

export function LottiMoment({ name, className }: { name: LottiMomentName; className?: string }) {
  const { breite, hoehe, text } = MOMENTE[name];
  return (
    <picture>
      <source type="image/avif" media="(prefers-reduced-motion: no-preference)" srcSet={`${LOTTI_BASE}momente/${name}.avif`} />
      <img
        src={`${LOTTI_BASE}momente/${name}-still.webp`}
        width={breite}
        height={hoehe}
        alt={text}
        className={cn("h-36 w-auto max-w-full select-none object-contain", className)}
      />
    </picture>
  );
}
