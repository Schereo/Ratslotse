"use client";

// What the names of the budget areas mean — below the task search on
// /haushalt/produkte (switch `haushalt-kompakt`).
//
// The same material as `section-bereiche.tsx`, which stays the version without
// the switch: the hardest name first, then the reason the names change. The
// table of all areas is closed, because the list of tasks above answers most
// questions — `#bereiche`, the address other pages link to, opens it.

import { useEffect, useRef, useState } from "react";
import { ChevronDown } from "lucide-react";
import { ANKER_KLASSE } from "@/components/haushalt/abschnitte";
import { LottiErklaert } from "@/components/haushalt/lotti-erklaert";
import { NamenKlartext } from "@/components/haushalt/namen-klartext";
import {
  BEREICHE_URL, Finanzkachel, NAMES_CHANGE_TEXT, NO_OWN_CASH_TEXT, type BereicheDaten,
} from "@/components/haushalt/section-bereiche";
import { Beleg } from "@/components/haushalt/source";
import { GlossaryText } from "@/components/glossary-text";
import { bereiche, jahreSortiert } from "@/lib/haushalt";
import { bereichSchluessel } from "@/lib/haushalt-bereiche";
import { useFetch } from "@/lib/use-fetch";
import { cn } from "@/lib/utils";

export function AreaNames() {
  const { data } = useFetch<BereicheDaten>(BEREICHE_URL, { shared: true, quiet: true });
  const [open, setOpen] = useState(false);
  const section = useRef<HTMLElement>(null);
  const ready = data != null;
  useEffect(() => {
    if (!ready) return;
    const byHash = () => {
      if (window.location.hash !== "#bereiche") return;
      setOpen(true);
      requestAnimationFrame(() => section.current?.scrollIntoView({ block: "start" }));
    };
    byHash();
    window.addEventListener("hashchange", byHash);
    return () => window.removeEventListener("hashchange", byHash);
  }, [ready]);

  const years = data ? jahreSortiert(data) : [];
  const year = years[years.length - 1];
  const rows = data && year ? data.years[String(year)] ?? [] : [];
  const areas = bereiche(rows);
  // Without the figures of the areas the search above still works; the
  // explanation of their names has nothing to explain.
  if (!data || !areas.length) return null;
  const finance = areas.find((z) => bereichSchluessel(z.area) === "finanzen");

  return (
    <section id="bereiche" ref={section} aria-labelledby="bereiche-titel"
      className={cn(ANKER_KLASSE, "@container/names flex flex-col gap-4 border-t border-border pt-6")}>
      <div>
        <h2 id="bereiche-titel" className="font-display text-xl font-bold tracking-tight sm:text-[22px]">
          „Soziales“, „Finanzmanagement“: Was heißt das eigentlich?
        </h2>
        <p className="mt-1.5 max-w-[74ch] text-[14px] leading-relaxed text-muted-foreground">
          Die Aufgaben verteilen sich auf {areas.length} Bereiche, die Teilhaushalte. Ihre Namen folgen der
          Verwaltung und zeigen vor allem, wer zuständig ist.
        </p>
      </div>

      <div className="overflow-hidden rounded-2xl border border-border bg-card shadow-sm">
        <button type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open} aria-controls="bereiche-tabelle"
          className="flex min-h-14 w-full items-center justify-between gap-3 px-4 py-2.5 text-left transition-colors hover:bg-accent/60 sm:px-5">
          <span className="min-w-0">
            <span className="block text-[14.5px] font-semibold leading-snug text-primary">Alle {areas.length} Bereiche erklärt</span>
            <span className="mt-0.5 block text-[12.5px] leading-snug text-muted-foreground">
              Was dahintersteckt und was sie kosten, Plan {year}
            </span>
          </span>
          <ChevronDown aria-hidden className={cn("h-5 w-5 flex-none text-muted-foreground transition-transform motion-reduce:transition-none", open && "rotate-180")} />
        </button>
        <div id="bereiche-tabelle" hidden={!open} className="border-t border-border/70 p-2 pt-4 sm:p-5">
          <NamenKlartext zeilen={rows} year={year} />
          <p className="mt-3 border-t border-dashed border-border px-2.5 pt-2.5 text-[12px] leading-relaxed text-muted-foreground">
            Der Zuschussbedarf sind die Aufwendungen minus die eigenen Erträge des
            Bereichs<Beleg q="plan" />. Die Beschreibungen haben wir aus dem Vorbericht des
            Haushaltsplans abgeleitet; sie sind keine amtliche Gliederung.
          </p>
        </div>
      </div>

      <div className="grid items-start gap-4 @5xl/names:grid-cols-[minmax(0,1.7fr)_minmax(0,1fr)]">
        {finance && <Finanzkachel z={finance} daten={data} year={year} />}
        <div className="flex flex-col gap-4">
          <LottiErklaert title="Warum die Namen sich ändern" text={NAMES_CHANGE_TEXT} />
          <p className="max-w-[86ch] px-1 text-[12.5px] leading-relaxed text-muted-foreground">
            <GlossaryText text={NO_OWN_CASH_TEXT} />
          </p>
        </div>
      </div>
    </section>
  );
}
