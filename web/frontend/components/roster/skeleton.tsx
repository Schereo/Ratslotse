import { Line, Shape, times } from "@/components/skeleton-form";
import { cn } from "@/lib/utils";
import { CouncilTitle, FIRST, OTHERS, OthersTitle, PAGE, PEOPLE, PERSON, PLATES, ROW, ROW_NOTE, ROW_TITLE, SWITCH } from "./frame";

/** How wide name plates are, in pixels. */
const WIDTHS = [70, 90, 128, 80, 92, 78, 118, 106, 74, 98, 86];
/** How many stand in each row, by the time in the council. */
const ROWS = [27, 9, 7, 4, 1, 3, 1];

/** Analyse → Personen before the numbers are there, sorted as it opens. */
export function PeopleSkeleton() {
  return (
    <div className={PAGE} aria-busy="true" data-skelett="personen">
      <section className="@container">
        <CouncilTitle count={<Line n={2} className="animate-pulse" />} />
        <p className="mt-0.5 min-h-5 animate-pulse overflow-hidden whitespace-nowrap text-sm"><Line n={96} /></p>
        <Shape className={cn(SWITCH, "h-[4.75rem] animate-pulse @2xl:h-10 @2xl:w-[35.1rem]")} />
        <div className="mt-3 animate-pulse">
          {ROWS.map((n, row) => (
            <div key={row} className={ROW}>
              <p className={ROW_TITLE}><Line n={9} />{" "}<span className={ROW_NOTE}><Line n={row ? 2 : 18} /></span></p>
              <div className={PLATES}>
                {times(n).map((i) => <Shape key={i} w={WIDTHS[(i + row * 3) % WIDTHS.length]} h={36} className="rounded-b-[4px]" />)}
              </div>
            </div>
          ))}
        </div>
        <p className="mt-2 animate-pulse py-0.5 text-sm"><Line n={26} /></p>
      </section>
      <section className={OTHERS}>
        <OthersTitle />
        <Shape className="mt-3 h-10 animate-pulse" />
        <Shape className="mt-3 h-10 w-full animate-pulse sm:w-[19.6rem]" />
        <p className="mt-2 animate-pulse text-sm"><Line n={62} /></p>
        <ul className={cn(PEOPLE, "animate-pulse")}>
          {times(FIRST).map((i) => (
            <li key={i} className="border-b border-border">
              <span className={PERSON}>
                <span>
                  <span className="block text-sm font-medium leading-snug"><Line n={12 + (i * 5) % 9} /></span>
                  <span className="block text-xs leading-snug"><Line n={i % 3 ? 16 : 22} /></span>
                </span>
              </span>
            </li>
          ))}
        </ul>
        <Shape className="mt-3 h-11 animate-pulse rounded-[10px]" />
      </section>
    </div>
  );
}
