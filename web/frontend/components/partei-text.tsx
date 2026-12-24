import { parteiDot } from "@/components/qa-bausteine";
import type { ApiAntwort } from "@/lib/vertrag";

type Bericht = Extract<ApiAntwort<"/council/session-report">, { found: true }>;

/** Ein Text aus dem Bericht vom Abend der Sitzung. Wo darin ein Parteiname
 *  steht, sagt der Server (`council/session_report.py::party_parts`). */
export function ParteiText({ parts }: { parts: Bericht["chosen"][number]["parts"] }) {
  return <>{parts.map((t, i) => (t.party ? <Partei key={i} name={t.text} /> : t.text))}</>;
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
