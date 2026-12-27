import { GREY, Line, Shape } from "@/components/skeleton-form";
import { Card } from "@/components/ui";
import { cn } from "@/lib/utils";


/** Analyse → Ziele before the numbers are there: a sentence, then one card per goal. */
export function GoalsSkeleton() {
  return (
    <div className="space-y-3" aria-busy="true" data-skelett="ziele">
      <Shape className="h-[3.6rem] animate-pulse rounded-lg sm:h-11" />
      {[30, 34, 24, 26, 32, 22].map((n, i) => (
        <Card key={i} className="p-4">
          <div className="animate-pulse">
            <div className="flex items-start gap-3">
              <Shape className="h-9 w-9 rounded-xl" />
              <div className="min-w-0 flex-1">
                <div className="flex flex-col gap-1 sm:flex-row sm:items-start sm:justify-between sm:gap-2.5">
                  <p className="font-medium"><Line n={n} /></p>
                  <Shape className="h-5 w-32 rounded-full" />
                </div>
                <p className="mt-1 text-xs"><Line n={90} /></p>
              </div>
            </div>
            <div className="mt-3">
              <div className={cn("mx-auto h-3.5 rounded-full", GREY)} style={{ width: `${40 + ((i * 17) % 30)}%` }} />
              <p className="mt-1.5 flex justify-between text-[11.5px]"><Line n={10} /><Line n={24} /><Line n={16} /></p>
            </div>
          </div>
        </Card>
      ))}
    </div>
  );
}
