"use client";

import { useEffect, useState } from "react";
import { berlinNow } from "@/lib/live";

/** Die Uhr in Oldenburg, jede Minute neu — für Seiten, die den Beginn und das
 *  Ende einer Sitzung miterleben. Eine Seite, die um 17:55 offen lag, blieb
 *  sonst den ganzen Abend auf „vorher" stehen. Auch beim Zurückkommen in den
 *  Tab, denn im Hintergrund ruhen Zeitgeber. */
export function useNow(): Date {
  const [now, setNow] = useState(() => berlinNow());
  useEffect(() => {
    const weiter = () => { if (document.visibilityState !== "hidden") setNow(berlinNow()); };
    const t = window.setInterval(weiter, 60_000);
    document.addEventListener("visibilitychange", weiter);
    return () => { window.clearInterval(t); document.removeEventListener("visibilitychange", weiter); };
  }, []);
  return now;
}
