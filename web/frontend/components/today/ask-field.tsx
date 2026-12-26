"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { ArrowRight, Sparkles } from "lucide-react";
import { frageLink } from "@/components/frage-chips";
import { chipMerken } from "@/lib/chip-frage";
import { FRAGE_MAX } from "@/lib/frage-limit";
import { fragenHref } from "@/lib/routes";
import { reportUiEvent } from "@/lib/ui-events";
import { cn } from "@/lib/utils";

/** From here on „Frag den Rat" takes a question (`council-qa.tsx`). */
const SHORTEST = 4;

/** The question is typed on „Heute" and asked on the other side (flag
 *  `heute-neu`); until 12/2026 a button led to an empty field first. Sent
 *  empty it is that button: it opens „Fragen". */
export function AskField({ className }: { className?: string }) {
  const router = useRouter();
  const [value, setValue] = useState("");

  function ask(e: React.FormEvent) {
    e.preventDefault();
    const question = value.replace(/\s+/g, " ").trim();
    if (question.length < SHORTEST) { router.push(fragenHref(question ? { q: question } : undefined)); return; }
    reportUiEvent("today_question_asked");
    // The mark says the question was really asked here (`lib/chip-frage.ts`).
    chipMerken(question, true);
    router.push(frageLink(question));
  }

  return (
    <form onSubmit={ask} data-tour="frag-den-rat"
      className={cn("flex h-12 items-center rounded-2xl border-[1.5px] border-input bg-card pl-3.5 pr-1 shadow-[0_8px_22px_-16px_rgba(2,32,71,0.45)] transition-[border-color,box-shadow] duration-tipp focus-within:border-primary focus-within:ring-4 focus-within:ring-primary/15", className)}>
      <Sparkles className="h-5 w-5 shrink-0 text-signal-ink" aria-hidden />
      <input data-search type="text" value={value} onChange={(e) => setValue(e.target.value)} maxLength={FRAGE_MAX}
        aria-label="Frag den Rat" placeholder="Frag den Rat …" autoComplete="off" enterKeyHint="send"
        className="h-full min-w-0 flex-1 bg-transparent px-2.5 text-base text-foreground outline-none placeholder:text-muted-foreground" />
      <button type="submit" aria-label={value.trim() ? "Frage stellen" : "Zu Frag den Rat"}
        className="grid h-10 w-11 shrink-0 place-items-center rounded-xl bg-signal text-signal-foreground transition-[opacity,transform] duration-tipp ease-out-strong active:scale-[0.97] maus:hover:opacity-90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-card">
        <ArrowRight className="h-5 w-5" aria-hidden />
      </button>
    </form>
  );
}
