import Link from "next/link";
import { shortCommittee } from "@/lib/committees";
import type { RosterMember, RosterSaying, Row } from "@/lib/roster";
import { decisionHref, personHref, sitzungHref } from "@/lib/routes";
import { cn, formatDate } from "@/lib/utils";
import { PLATES } from "./frame";
import { Plate } from "./plate";

const nothing = () => {};

/** One party on a topic: everybody who spoke, and the words of one of them. All
 *  parties have a field of the same size, and nobody waits behind a button:
 *  pointing at a plate (or tapping it) lets that person speak instead. */
export function PartyVoices({ row, members, speaker, onSpeak }: {
  row: Row;
  members: Map<string, RosterMember>;
  /** Whose words are open; without one, the newest. */
  speaker?: string;
  onSpeak: (slug: string) => void;
}) {
  const sayings = row.sayings ?? [];
  const open = sayings.find((s) => s.slug === speaker) ?? sayings[0];
  const id = (slug: string) => `zitat-${slug}`;
  return (
    <div className="border-t border-border py-4 first:border-t-0 @2xl:[&:nth-child(2)]:border-t-0">
      <h3 className="text-sm font-semibold leading-snug text-foreground">
        {row.label} <span className="font-normal text-muted-foreground">{row.note}</span>
      </h3>
      <div className={cn("mt-2", PLATES)}>
        {sayings.map((s) => {
          const m = members.get(s.slug);
          return m && <Plate key={s.slug} m={m} peek={null} onPeek={nothing}
            voice={{ speaks: s === open, alone: sayings.length === 1, onSpeak: () => onSpeak(s.slug), quote: id(s.slug) }} />;
        })}
      </div>
      {/* Four lines and the source: hardly a quote is longer, so what stands
          below stays where it is while the mouse goes along the plates. */}
      <div className={cn("mt-2.5", sayings.length > 1 && "@2xl:min-h-[9.25rem]")}>
        {sayings.map((s) => (
          <Saying key={s.slug} id={id(s.slug)} s={s} name={members.get(s.slug)?.name ?? ""} open={s === open} />
        ))}
      </div>
    </div>
  );
}

/** What somebody said, as the minutes paraphrase it — hence italic and without
 *  quotation marks —, with the way to the item it was said about. */
function Saying({ id, s, name, open }: { id: string; s: RosterSaying; name: string; open: boolean }) {
  return (
    <div hidden={!open} className="gb-einblenden [animation-duration:var(--takt-fluss)]">
      <p id={id} className="text-[15px] italic leading-relaxed text-foreground">{s.text}</p>
      <p className="mt-1 text-meta text-muted-foreground">
        <Link href={personHref(s.slug)} prefetch={false} className="font-medium text-foreground underline-offset-2 hover:underline">{name}</Link>
        {s.seat_then && `, damals ${s.seat_then}`}{", "}{shortCommittee(s.committee)}, {formatDate(s.date)}
      </p>
      <Link href={s.decision_id ? decisionHref(s.decision_id) : sitzungHref(s.ksinr)} prefetch={false} title={s.title}
        className="block truncate py-0.5 text-meta text-primary underline-offset-2 hover:underline">{s.title}</Link>
    </div>
  );
}
