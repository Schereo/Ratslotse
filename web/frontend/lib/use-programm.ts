import { useState } from "react";
import { useFetch } from "@/lib/use-fetch";
import { passenderJahrgang, programmUrl, type ProgrammDaten } from "@/lib/haushalt-investitionsprogramm";

/** The investment programme for one year — the requested one, or the latest
 *  the programme has if it lacks that year (`passenderJahrgang`).
 *
 *  Every slice carries the full `years` list, so the first answer says
 *  whether the year exists; only if it does not, a second fetch follows.
 *  Shared fetches: the head of the page, the section and the explorer ask
 *  for the same address and get one answer (seeded on the server for the
 *  first year, lib/haushalt-ssr.ts).
 *
 *  While another year loads, the last one stays on screen with its own
 *  `year` — the explorer would otherwise unmount and lose its search. */
export function useProgramm(wunsch: number | null): {
  daten: ProgrammDaten | null;
  year: number | null;
  loading: boolean;
} {
  const erst = useFetch<ProgrammDaten>(wunsch != null ? programmUrl(wunsch) : null, { shared: true });
  const passend = erst.data ? passenderJahrgang(erst.data.years, wunsch) : null;
  const anders = passend != null && passend !== wunsch;
  const zweit = useFetch<ProgrammDaten>(anders ? programmUrl(passend) : null, { shared: true });
  const aktuell = anders ? zweit.data : erst.data;

  const [letzt, setLetzt] = useState<{ daten: ProgrammDaten; year: number } | null>(null);
  if (aktuell && passend != null && (letzt?.daten !== aktuell || letzt.year !== passend)) {
    setLetzt({ daten: aktuell, year: passend });
  }
  const zeige = aktuell && passend != null ? { daten: aktuell, year: passend } : letzt;
  return {
    daten: zeige?.daten ?? null,
    year: zeige?.year ?? null,
    loading: !zeige && (erst.loading || zweit.loading),
  };
}
