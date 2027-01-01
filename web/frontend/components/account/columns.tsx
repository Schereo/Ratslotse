import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

/** Two columns that stack on their own instead of a grid of cards: a grid makes
 *  every row as high as its tallest card and leaves a hole beside it. The
 *  threshold measures the content, not the window — the sidebar takes its share
 *  (DESIGNSPRACHE § 4). Without a right column the left one takes the width.
 *  `stickyLeft` keeps a short left column in view beside a long right one. */
export function Columns({ left, right, stickyLeft }: {
  left: ReactNode;
  right?: ReactNode;
  stickyLeft?: boolean;
}) {
  return (
    <div className="@container/konto">
      <div className={right
        ? "grid grid-cols-[minmax(0,1fr)] items-start gap-6 @3xl/konto:grid-cols-2"
        : "grid grid-cols-[minmax(0,1fr)]"}>
        <div className={cn("flex min-w-0 flex-col gap-6", stickyLeft && "@3xl/konto:sticky @3xl/konto:top-24")}>{left}</div>
        {right && <div className="flex min-w-0 flex-col gap-6">{right}</div>}
      </div>
    </div>
  );
}
