"use client";

import * as React from "react";
import { useEffect, useState } from "react";
import { MascotFamily } from "@/components/mascot";
import { useSeasonSource } from "@/components/lotti";
import { cn } from "@/lib/utils";
import { getMascotTheme, type MascotTheme } from "@/lib/mascot-theme";

/**
 * Bestimmt Lottis Outfit nach dem aktuellen Datum — aber erst nach dem Mount,
 * damit das statisch exportierte HTML (Build-Datum) keine falsche Jahreszeit
 * einbrennt und keine Hydration-Warnung entsteht. Vor dem Mount: neutral.
 *
 * Die Sprite-Lotti (<Mascot/>) kleidet sich selbst: Sie wählt ihren
 * Bündel-Ordner nach Jahreszeit (components/lotti.tsx) — ein früheres
 * `SeasonalMascot` braucht es deshalb nicht mehr. Dieser Hook versorgt nur
 * noch die gezeichnete Familie und die Küken.
 */
export function useMascotTheme(): MascotTheme | null {
  const [theme, setTheme] = useState<MascotTheme | null>(null);
  useEffect(() => {
    setTheme(getMascotTheme());
    // Über Mitternacht hinweg aktuell halten (lange Sessions/Kiosk-Displays).
    const id = setInterval(() => setTheme(getMascotTheme()), 60 * 60 * 1000);
    return () => clearInterval(id);
  }, []);
  return theme;
}

/** Lotti mit den Küken, der Jahreszeit entsprechend gekleidet: ein Bild aus
 *  dem Lotti-Studio je Outfit (`familie.webp` im Bündel-Ordner), dieselben
 *  Figuren wie in der bewegten Szene der Startseite. Gezeichnet ist die
 *  Familie nur noch an Ostern, zum CSD und an Halloween, für deren Kostüme es
 *  kein Bild gibt. Die Höhe kommt von außen, sie steht also schon, bevor
 *  Datum und Bild da sind. */
export function SeasonalFamily({ className }: { className?: string }) {
  const theme = useMascotTheme();
  const source = useSeasonSource();
  if (theme?.holiday && theme.holiday !== "christmas") {
    return (
      <div className={cn("flex items-center justify-center overflow-hidden", className)}>
        <MascotFamily theme={theme} className="shrink-0 scale-[0.62] sm:scale-90 lg:scale-100" />
      </div>
    );
  }
  return (
    <div className={cn("aspect-[960/708]", className)}>
      {source && (
        // eslint-disable-next-line @next/next/no-img-element -- fertig verkleinert, eigener Zwischenspeicher
        <img loading="lazy"
          src={`${source}familie.webp`}
          width={960}
          height={708}
          alt="Lotti, die Lotsenmöwe, mit drei Küken"
          className="h-full w-full object-contain"
          draggable={false}
        />
      )}
    </div>
  );
}
