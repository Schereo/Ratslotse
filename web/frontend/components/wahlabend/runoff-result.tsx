"use client";

// The decided run-off, for the council election page: the council's last vote
// is the mayor's, and until the run-off nobody knew whose that is.

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { KICKER } from "@/components/wahlabend/bausteine";
import { api } from "@/lib/api";
import { abfragePfad, runoffResult, type RunoffResult, type Stichwahl } from "@/lib/stichwahl";
import { cn } from "@/lib/utils";
import { datumLang, prozent } from "@/lib/wahlabend";
import { istAmtlich } from "@/lib/wahlen";

/** The result, or why there is none: the answer is on its way, nobody is
 *  elected yet — or the answer failed, and then the page must not announce a
 *  run-off that may be long over. */
export type RunoffState = RunoffResult | "loading" | "open" | "failed";

/** Same key as on the run-off page. */
export function useRunoffResult(): RunoffState {
  const { data, isPending } = useQuery({
    queryKey: ["stichwahl", null, null],
    queryFn: () => api.get<Stichwahl>(abfragePfad(null, null)),
    staleTime: 5 * 60_000,
  });
  if (isPending) return "loading";
  return data ? (runoffResult(data) ?? "open") : "failed";
}

/** „27. September“ — the year stands above, at the council election. */
const tag = (iso: string) => datumLang(iso).replace(/ \d{4}$/, "");

/** Below the board of the council election: how the mayor's election went on. */
export function RunoffNote({ result }: { result: RunoffState }) {
  const box = "mt-4 flex flex-wrap items-center gap-x-3 gap-y-1.5 rounded-xl border border-border bg-muted/40 px-4 py-2.5 text-[13px]";
  const toRunoff = (
    <Link href="/wahlabend/stichwahl" className="-my-2.5 inline-flex min-h-11 items-center font-medium text-primary hover:underline">
      Zur Stichwahl →
    </Link>
  );
  if (result === "loading") {
    return <div aria-hidden className={cn(box, "min-h-11")}><span className="h-3 w-3/5 animate-pulse rounded bg-skeleton" /></div>;
  }
  if (result === "failed") {
    return (
      <section className={box}>
        <span>Stichwahl um das Oberbürgermeisteramt</span>
        {toRunoff}
      </section>
    );
  }
  if (result === "open") {
    return (
      <section className={box}>
        <span className={cn(KICKER, "text-foreground")}>Am 27. September</span>
        <span>
          Beim Oberbürgermeisteramt hat niemand die absolute Mehrheit erreicht — es gibt eine{" "}
          <Link href="/wahlabend/stichwahl" className="font-medium text-primary">
            Stichwahl
          </Link>
          .
        </span>
      </section>
    );
  }
  const { winner, other, date, status } = result;
  return (
    <section className={box}>
      <span className={cn(KICKER, "text-foreground")}>Stichwahl am {tag(date)}</span>
      <span>
        <strong className="font-semibold">{winner.name}</strong> ist mit {prozent(winner.share_pct)} ins
        Oberbürgermeisteramt gewählt, {other.name} kam auf {prozent(other.share_pct)}
        {istAmtlich(status) ? " (amtliches Ergebnis)" : " (vorläufiges Ergebnis)"}.
      </span>
      {toRunoff}
    </section>
  );
}

/** Under the majorities: whose vote comes on top of the elected seats. */
export function MayorVote({ seats, result, archive }: {
  seats: number; result: RunoffState;
  /** An earlier council election: its mayor was not elected in this run-off. */
  archive: boolean;
}) {
  const link = (label: string) => (
    <Link href="/wahlabend/stichwahl" className="font-medium text-primary">
      {label}
    </Link>
  );
  return (
    <p className="mt-3 text-xs text-muted-foreground">
      Gezählt werden die {seats} gewählten Sitze. Dazu kommt als {seats + 1}. Stimme die Oberbürgermeisterin oder der
      Oberbürgermeister
      {archive || result === "loading" || result === "failed" ? "." : result !== "open" ? (
        <>
          : Gewählt ist {result.winner.name} mit {prozent(result.winner.share_pct)} in der{" "}
          {link(`Stichwahl am ${tag(result.date)}`)}.
        </>
      ) : (
        <>; wer das wird, entscheidet die {link("Stichwahl am 27. September")}.</>
      )}
    </p>
  );
}
