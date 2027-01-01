"use client";

/* The frame of a decision and of an agenda item: head,
   „Frag den Rat“, tabs, facts, the neighbouring items.

   One order for reading, two widths — measured at the page, not at the
   window, because the sidebar takes 256 px of it:

   - one column: head · the row „Frag den Rat dazu …“ · tabs · content · facts
     (with the first tab only) · neighbours
   - from 56 rem: head and tabs over the whole width, below them the content on
     the left, question and facts in one column beside it. The column begins at
     the height of the first card: beside the title it looked like a part of the
     head (Tim, 28.12.2026). There is no third column on a wide screen: three blocks side by
     side each asked for attention (Tim, 28.12.2026)

   **Every tab stays in the document**, closed ones with `display: none`:
   search engines read them, links from outside point into them
   (`#antraege`), and on paper all of them stand one below the other. Only the
   private note waits until it is opened for the first time. */

import { useEffect, useLayoutEffect, useRef, useState, type ReactNode, type RefObject } from "react";
import { FileText, History, LayoutList, MessagesSquare, NotebookPen, Paperclip, Users, type LucideIcon } from "lucide-react";
import { ReiterLeiste, ReiterTafel } from "@/components/ui/reiter";
import { useAuth } from "@/lib/auth";
import { cn } from "@/lib/utils";

/** The tabs of both pages. The names are what stands behind the `#` of a link. */
export type DetailTabId = "ueberblick" | "vorlage" | "argumente" | "fraktionen" | "verlauf" | "unterlagen" | "notiz";

export type DetailTab = {
  id: DetailTabId;
  label: string;
  count?: number;
  content: ReactNode;
  /** Mounted when opened for the first time (the note: it is private and
   *  brings its own editor). */
  late?: boolean;
};

/** One sign per tab, the same on both pages and the same as elsewhere for the
 *  same thing: the menu („Meine Notizen“), the agenda (documents), the
 *  analysis (parties). */
const TAB_ICONS: Record<DetailTabId, LucideIcon> = {
  ueberblick: LayoutList,
  vorlage: FileText,
  argumente: MessagesSquare,
  fraktionen: Users,
  verlauf: History,
  unterlagen: Paperclip,
  notiz: NotebookPen,
};

/** Before the first paint in the browser, not at all on the server. */
const useBeforePaint = typeof window === "undefined" ? useEffect : useLayoutEffect;

/** What stands behind the `#`; a mangled link (`#100%`) names nothing. */
function anchorOf(hash: string): string {
  try { return decodeURIComponent(hash.slice(1)); } catch { return ""; }
}

/** Names a link may use for a tab besides its own. */
const ALIAS: Record<string, DetailTabId> = { "meine-notiz": "notiz" };

/** Which tab is open. The address carries it (`#verlauf`), so that coming back
 *  from a decision linked in there leads to the same tab — written with
 *  `replaceState`, because a `router.replace` would throw away the scroll
 *  position. A `#` that names something inside a tab opens that tab. */
export function useDetailTabs(ids: readonly DetailTabId[]) {
  const [chosen, setChosen] = useState<DetailTabId | null>(null);
  const start = useRef<HTMLDivElement | null>(null);
  const known = useRef(ids);
  useEffect(() => { known.current = ids; });

  useBeforePaint(() => {
    const follow = () => {
      const anchor = anchorOf(window.location.hash);
      if (!anchor) return;
      const tab = known.current.find((id) => id === (ALIAS[anchor] ?? anchor));
      if (tab) { setChosen(tab); return; }
      const panel = document.getElementById(anchor)?.closest<HTMLElement>("[role=tabpanel]");
      const holder = known.current.find((id) => panel?.id === `tafel-${id}`);
      if (!holder) return;
      setChosen(holder);
      requestAnimationFrame(() => document.getElementById(anchor)?.scrollIntoView({ block: "start" }));
    };
    follow();
    window.addEventListener("hashchange", follow);
    return () => window.removeEventListener("hashchange", follow);
  }, []);

  const current = ids.find((id) => id === chosen) ?? ids[0] ?? null;
  const choose = (id: DetailTabId) => {
    setChosen(id);
    const { pathname, search } = window.location;
    window.history.replaceState(window.history.state, "", `${pathname}${search}${id === ids[0] ? "" : `#${id}`}`);
    // Far down in a long tab the bar sticks to the top. The next tab begins at
    // its own beginning, not somewhere in the middle.
    const mark = start.current;
    const bar = mark?.nextElementSibling;
    if (mark && bar && mark.getBoundingClientRect().top < bar.getBoundingClientRect().top - 1) mark.scrollIntoView({ block: "start" });
  };
  return { ids, current, choose, start };
}

/** Writes the height of a column into `--col-h`: a column taller than the
 *  window first goes to its own end, then it stays (`STICKY`). */
function useColumnHeight<T extends HTMLElement>(): RefObject<T | null> {
  const ref = useRef<T | null>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const observer = new ResizeObserver(() => el.style.setProperty("--col-h", `${el.offsetHeight}px`));
    observer.observe(el);
    return () => observer.disconnect();
  }, []);
  return ref;
}
const STICKY_TOP = "top-[min(var(--col-top),calc(100svh_-_var(--col-h,0px)_-_var(--col-end)))]";

export function DetailLayout({ label, head, ask, facts, tabs, state, empty, end }: {
  /** What the tabs belong to, for screen readers: „Zu diesem Beschluss“. */
  label: string;
  head: ReactNode;
  ask?: ReactNode;
  facts?: ReactNode;
  tabs: DetailTab[];
  state: ReturnType<typeof useDetailTabs>;
  /** Instead of the content, when there is no tab at all. */
  empty?: ReactNode;
  /** The neighbouring items of the session. */
  end?: ReactNode;
}) {
  const { user } = useAuth();
  const { current, choose, start } = state;
  const [opened, setOpened] = useState<DetailTabId[]>([]);
  useEffect(() => {
    if (current) setOpened((o) => (o.includes(current) ? o : [...o, current]));
  }, [current]);
  const main = useColumnHeight<HTMLDivElement>();
  const column = useColumnHeight<HTMLElement>();
  const withBar = tabs.length > 1;
  // Where the bar of the app ends (with an account it is the sidebar from
  // `desk` on, guests keep it): the same numbers as `StageBar`.
  const barTop = user
    ? "top-[calc(env(safe-area-inset-top)+3.8125rem)] desk:top-0"
    : "top-[calc(env(safe-area-inset-top)+3.5rem)]";
  const markTop = user
    ? "scroll-mt-[calc(env(safe-area-inset-top)+3.8125rem)] desk:scroll-mt-0"
    : "scroll-mt-[calc(env(safe-area-inset-top)+3.5rem)]";

  return (
    <div className="@container/detail">
      <div className={cn(
        "mx-auto flex max-w-[1240px] flex-col [overflow-wrap:anywhere] @4xl/detail:block @[84rem]/detail:max-w-[1360px]",
        "[--col-end:1.5rem] tab:[--col-end:6rem]",
        // Where the columns stay: below the bar of the app and the tabs.
        withBar
          ? cn("[--col-top:calc(env(safe-area-inset-top)+7.5625rem)]", user && "desk:[--col-top:3.8125rem]")
          : cn("[--col-top:calc(env(safe-area-inset-top)+4.75rem)]", user && "desk:[--col-top:1.5rem]"),
      )}>
        <div className="-mt-3 @4xl/detail:mt-0">{head}</div>

        {/* Not inside the grid below: a sticky grid item stays within its row. */}
        {withBar && current && (
          <>
            <div ref={start} aria-hidden className={cn("order-3 mt-1 h-0 @4xl/detail:mt-4", markTop)} />
            <div className={cn("print-hidden sticky z-10 order-3", barTop)}>
              <ReiterLeiste reiter={tabs.map((t) => ({ ...t, icon: TAB_ICONS[t.id] }))} aktiv={current} onChange={choose} label={label} knopf="min-h-11 py-0 text-sm"
                // On a phone they would push a tab out of view („Unterlagen“ on
                // most items); from two columns on all seven fit beside each other.
                zeichen="hidden @4xl/detail:inline-block"
                className="-mx-4 bg-background/95 px-4 backdrop-blur sm:-mx-6 sm:px-6 @4xl/detail:-mx-1 @4xl/detail:px-1" />
            </div>
          </>
        )}

        <div className={cn(
          "contents @4xl/detail:grid @4xl/detail:grid-cols-[minmax(0,1fr)_clamp(340px,32%,420px)] @4xl/detail:items-start @4xl/detail:gap-x-8 @4xl/detail:pt-4",
          "@[84rem]/detail:gap-x-10",
        )}>
          {/* A short tab stays in view beside a long conversation: the note one
              is writing, too. */}
          <div ref={main} className={cn("contents @4xl/detail:sticky @4xl/detail:block @4xl/detail:min-w-0", STICKY_TOP)}>
            <div className="order-4 min-w-0 pt-4 @4xl/detail:pt-0">
              {tabs.map((t) => {
                const content = t.late && current !== t.id && !opened.includes(t.id) ? null : t.content;
                return withBar && current ? (
                  <ReiterTafel key={t.id} id={t.id} aktiv={current} bleibt
                    className="print:mb-8 [&_[id]]:scroll-mt-32">
                    {/* On paper the bar is missing that names the part. */}
                    {content && t.id !== "ueberblick" && (
                      <p aria-hidden className="mb-3 hidden font-display text-xl font-bold text-foreground print:block">{t.label}</p>
                    )}
                    {content}
                  </ReiterTafel>
                ) : <div key={t.id}>{content}</div>;
              })}
              {!tabs.length && empty}
            </div>

            {/* With an account Lotti floats at the bottom right: in one column
                „Weiter“ is the last thing on the page and has to clear her. */}
            {end && <div className={cn("order-6 mt-8", user && "mb-12 @4xl/detail:mb-0")}>{end}</div>}
          </div>

          <aside ref={column} aria-label={label} className={cn(
            "contents @4xl/detail:sticky @4xl/detail:flex @4xl/detail:flex-col @4xl/detail:gap-4", STICKY_TOP)}>
            {ask && (
              <div className="order-2 mt-2.5 @4xl/detail:mt-0">{ask}</div>
            )}
            {facts && (
              <div className={cn("order-5 mt-4 space-y-4 @4xl/detail:mt-0",
                // In one column the facts belong to the first tab; beside the
                // content, and on paper, they stand there all along.
                current !== (tabs[0]?.id ?? null) && "hidden @4xl/detail:block print:block")}>
                {facts}
              </div>
            )}
          </aside>
        </div>
      </div>
    </div>
  );
}
