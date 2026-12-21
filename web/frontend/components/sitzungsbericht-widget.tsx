"use client";

import { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, ChevronDown, Landmark } from "lucide-react";
import { vertrag, type ApiAntwort } from "@/lib/vertrag";
import { useFeature } from "@/lib/features";
import { sitzungHref } from "@/lib/routes";
import { cn, formatDate } from "@/lib/utils";
import { HeuteWidget, type WidgetSize } from "@/components/heute-widget";
import { Aufklapp } from "@/components/aufklapp";
import { KiStern } from "@/components/ki-stern";
import { VideoResultChip } from "@/components/video-result";
import { parteiDot } from "@/components/qa-bausteine";

type Bericht = Extract<ApiAntwort<"/council/session-report">, { found: true }>;
type Eintrag = Bericht["chosen"][number];

/**
 * Der Bericht vom Abend einer Ratssitzung auf „Heute“ (Schalter
 * `sitzungsbericht`, Tims Wunsch 21.12.2026): derselbe geprüfte Text wie in
 * der Mail (`council/session_highlight_mail.py`) — oben das Wichtigste, jeder
 * weitere Punkt hinter „Weitere Punkte“. Was wo steht, legt der Server fest
 * (`council/session_report.py`), auch wo im Text ein Parteiname steht.
 *
 * Die Karte gibt es nur in den fünf Tagen nach der Sitzung; sonst entfällt
 * sie ersatzlos und ohne Skelett — an den meisten Tagen des Monats gäbe es
 * nichts, dem es Platz halten könnte. Beim allerersten Bericht (`first`)
 * stellt sie sich vor (`Vorstellung`).
 *
 * Vorläufig ist hier alles: Die Ergebnisse tragen den gestrichelten Chip der
 * Sitzungsseite (`video-result.tsx`), die Texte den KI-Stern an der
 * Überschrift — keine Hinweiszeile (DESIGNSPRACHE.md, „KI-Stern“).
 */
export function SitzungsberichtWidget({ size }: { size?: WidgetSize }) {
  const an = useFeature("sitzungsbericht");
  const { data } = useQuery({
    queryKey: ["sitzungsbericht"],
    queryFn: () => vertrag.get("/council/session-report"),
    enabled: an,
    staleTime: 60 * 60 * 1000,
  });
  const [offen, setOffen] = useState(false);
  if (!data?.found) return null;
  const weitere = data.more.length + data.off.length;

  return (
    <HeuteWidget id="sitzungsbericht" title={`Aus dem ${data.committee}`} icon={Landmark} size={size}
      meta={<>{formatDate(data.session_date)} · vorläufig</>}
      footer={
        <Link href={sitzungHref(data.ksinr)}
          className="inline-flex min-h-8 items-center gap-1 text-sm font-medium text-primary hover:underline">
          Zur Sitzung <ArrowRight className="h-3.5 w-3.5" aria-hidden />
        </Link>
      }>
      {detail => <div className="inhalt-auf">
        {data.first && <Vorstellung />}
        <p className="font-display text-lg font-bold leading-snug text-foreground">
          {data.headline}{" "}
          <KiStern text="Automatisch aus der Live-Übertragung der Sitzung geschrieben. Verbindlich ist das Protokoll." />
        </p>
        <ul className={cn("mt-3 grid gap-x-8 gap-y-4", detail === "expanded" && "grid-cols-2")}>
          {data.chosen.map((e) => <Zeile key={e.item_number + e.label} ksinr={data.ksinr} e={e} />)}
        </ul>
        {weitere > 0 && <>
          <button type="button" aria-expanded={offen} onClick={() => setOffen((o) => !o)}
            className="mt-2 inline-flex min-h-11 items-center gap-1 text-hinweis font-medium text-primary hover:underline">
            Weitere Punkte ({weitere})
            <ChevronDown className={cn("h-4 w-4 transition-transform", offen && "rotate-180")} aria-hidden />
          </button>
          <Aufklapp offen={offen}>
            <ul className={cn("grid gap-x-8 gap-y-4 pt-1", detail === "expanded" && "grid-cols-2")}>
              {data.more.map((e) => <Zeile key={e.item_number + e.label} ksinr={data.ksinr} e={e} />)}
            </ul>
            {data.off.length > 0 && <>
              <p className="mt-4 text-meta text-muted-foreground">Nicht behandelt</p>
              <ul className="mt-1 space-y-2">
                {data.off.map((o) => (
                  <li key={o.item_number} className="flex flex-wrap items-center gap-x-2 gap-y-1">
                    <VideoResultChip r={o.result} layout="block" />
                    <Link href={sitzungHref(data.ksinr, [o.item_number])} className="min-w-0 text-hinweis text-foreground hover:underline">
                      {o.title}
                    </Link>
                  </li>
                ))}
              </ul>
            </>}
          </Aufklapp>
        </>}
      </div>}
    </HeuteWidget>
  );
}

/** Der allererste Bericht stellt sich vor: ein Kasten in der Farbe, die
 *  „Neu“ in der App schon hat (das neu errungene Abzeichen, `badges.tsx`) —
 *  Marke, Überschrift, ein Satz. Tims Wunsch 21.12.2026: „als neu
 *  kennzeichnen“, und zwar „ein wenig schöner und größer“ als eine kleine
 *  Marke im Kartenkopf. Er geht mit der Karte nach fünf Tagen. */
function Vorstellung() {
  return (
    <div className="mb-5 flex flex-wrap items-start gap-x-4 gap-y-2 rounded-xl border border-signal/40 bg-signal/[0.08] px-4 py-3.5">
      <span className="rounded-full bg-signal px-3.5 py-1.5 font-display text-[15px] font-extrabold uppercase leading-none tracking-wide text-signal-foreground">
        Neu
      </span>
      <div className="min-w-0 flex-1 basis-56">
        <p className="font-display text-lg font-bold leading-snug text-foreground">Der Bericht nach der Ratssitzung</p>
        <p className="mt-1 text-hinweis text-foreground/85">
          Nach jeder Sitzung steht hier fünf Tage lang, was der Rat entschieden hat: oben das Wichtigste, dahinter jeder behandelte Punkt.
        </p>
      </div>
    </div>
  );
}

/** Ein Eintrag: worum es ging als Link zum Punkt in der Sitzung, das
 *  vorläufige Ergebnis als Chip, darunter der Text. */
function Zeile({ ksinr, e }: { ksinr: number; e: Eintrag }) {
  return (
    <li className="min-w-0">
      <p className="text-quelle font-semibold text-foreground">
        <Link href={sitzungHref(ksinr, [e.item_number])} className="hover:underline">{e.label}</Link>
        <span className="ml-2 whitespace-nowrap text-meta font-normal text-muted-foreground">{e.item_number}</span>
      </p>
      {e.result && <VideoResultChip r={e.result} layout="block" />}
      <p className="mt-1.5 text-hinweis text-foreground/85">
        {e.parts.map((t, i) => (t.party ? <Partei key={i} name={t.text} /> : t.text))}
      </p>
    </li>
  );
}

/** Ein Parteiname im Text mit seinem Punkt davor — Farbe nur als Punkt, der
 *  Name bleibt Text (DESIGNSPRACHE.md, „Parteifarben“). Dunkel bekommt der
 *  Punkt einen hellen Rand: Das Schwarz der CDU und das Violett von Volt
 *  gingen auf der dunklen Karte sonst unter. */
function Partei({ name }: { name: string }) {
  const { bg, ring } = parteiDot(name);
  return (
    <span className="whitespace-nowrap">
      <span aria-hidden className="mr-1 inline-block h-2 w-2 rounded-full align-[0.05em] dark:outline dark:outline-1 dark:outline-white/40"
        style={{ background: bg, boxShadow: ring ? "inset 0 0 0 1px rgba(0,0,0,0.15)" : undefined }} />
      {name}
    </span>
  );
}
