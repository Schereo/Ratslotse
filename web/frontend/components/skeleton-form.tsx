import { cn } from "@/lib/utils";

/** The parts of a skeleton that has the shape of its page: headings and grids
 *  come from the page's own `frame.tsx`, whatever is counted is grey. */

/** Not `bg-skeleton`: that one is lost on a coloured stage. */
export const GREY = "bg-foreground/[0.08]";
export const times = (n: number) => Array.from({ length: n }, (_, i) => i);

/** A line of `n` letters as a grey bar. It breaks and takes up room as text does. */
export function Line({ n, className }: { n: number; className?: string }) {
  return (
    <span aria-hidden className={cn("rounded-[4px] box-decoration-clone", GREY, className)}>
      <span className="invisible">{"xxxxxxx xxxx xxxxxxxxx ".repeat(Math.ceil(n / 23)).slice(0, n).trim()}</span>
    </span>
  );
}

/** A grey shape where a picture, a switch or a button will be. */
export function Shape({ className, w, h }: { className?: string; w?: number | string; h?: number | string }) {
  return <span aria-hidden style={{ width: w, height: h }} className={cn("block shrink-0 rounded-md", GREY, className)} />;
}
