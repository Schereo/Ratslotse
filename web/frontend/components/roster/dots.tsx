import { cn } from "@/lib/utils";
import type { RosterMember } from "@/lib/roster";
import type { Peek } from "./plate";

const vars = (m: { color: string; color_dark: string }) => ({ "--dot": m.color, "--dot-dark": m.color_dark }) as React.CSSProperties;

/** What the dots of a picture share: who is lit up, and who the mouse is on. */
export type Pointing = {
  /** These people stand out, everybody else steps back; `null` = all alike. */
  lit: ReadonlySet<string> | null;
  onPeek: (p: Peek | null) => void;
};

/** One member as a dot in a picture of the council. The mouse gets the name by
 *  pointing at it; everybody else reads it on the plates beside the picture. */
export function MemberDot({ m, x, y, r, reach, line, hollow, chair, lit, onPeek }: Pointing & {
  m: RosterMember;
  x: number;
  y: number;
  r: number;
  /** Radius that answers to the mouse, up to the next dot. */
  reach: number;
  line: number;
  /** Takes part without a vote. */
  hollow?: boolean;
  chair?: boolean;
}) {
  return (
    <g style={vars(m)} className={cn("transition-opacity duration-tipp", lit && !lit.has(m.slug) && "opacity-[0.14]")}
      onPointerEnter={(e) => { if (e.pointerType === "mouse") onPeek({ slug: m.slug, by: "mouse", dot: e.currentTarget }); }}
      onPointerLeave={(e) => { if (e.pointerType === "mouse") onPeek(null); }}>
      <circle cx={x} cy={y} r={reach} fill="transparent" />
      {hollow
        ? <circle cx={x} cy={y} r={r - line} strokeWidth={line * 2} className="fill-background stroke-[var(--dot)] dark:stroke-[var(--dot-dark)]" />
        : <circle cx={x} cy={y} r={r} strokeWidth={line / 2} className="fill-[var(--dot)] stroke-black/15 dark:fill-[var(--dot-dark)]" />}
      {chair && <circle cx={x} cy={y} r={r + line * 2.4} fill="none" strokeWidth={line * 1.4} className="stroke-foreground" />}
    </g>
  );
}

export type Party = { key: string; label: string; color: string; color_dark: string; slugs: string[] };

/** Which colour is whom — and the question "where do the Greens sit?": pointing
 *  at a party (or tapping it) lights up its people in the picture above. */
export function Parties({ parties, lit, onLight, children }: {
  parties: Party[];
  /** Key of the party that is lit up. */
  lit: string | null;
  onLight: (key: string | null) => void;
  /** What else the picture has to explain. */
  children?: React.ReactNode;
}) {
  return (
    <div className="-ml-1.5 flex flex-wrap items-center gap-y-0.5 text-meta text-muted-foreground">
      {parties.map((p) => (
        <button key={p.key} type="button" aria-pressed={lit === p.key} style={vars(p)}
          onPointerEnter={(e) => { if (e.pointerType === "mouse") onLight(p.key); }}
          onPointerLeave={(e) => { if (e.pointerType === "mouse") onLight(null); }}
          onFocus={(e) => { if (e.target.matches(":focus-visible")) onLight(p.key); }}
          onBlur={() => onLight(null)}
          onPointerUp={(e) => { if (e.pointerType !== "mouse") onLight(lit === p.key ? null : p.key); }}
          className={cn("inline-flex min-h-7 items-center gap-1.5 whitespace-nowrap rounded-full px-1.5 transition-colors duration-tipp hover:bg-muted hover:text-foreground",
            lit === p.key && "bg-muted text-foreground")}>
          <span aria-hidden className="h-2 w-2 shrink-0 rounded-full bg-[var(--dot)] ring-1 ring-inset ring-black/10 dark:bg-[var(--dot-dark)]" />
          {p.label}
        </button>
      ))}
      {children}
    </div>
  );
}
