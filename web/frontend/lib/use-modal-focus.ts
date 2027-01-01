import { useEffect, useRef, type RefObject } from "react";
import { focusBack } from "@/lib/focus-back";

const FOCUSABLE = "a[href], button:not([disabled]), input:not([disabled]), textarea:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex='-1'])";

/** The keyboard in a sheet we draw ourselves (Radix does this for `Dialog` and
 *  `Sheet`): the focus moves in, Tab stays in, Escape closes, and afterwards
 *  the focus is back where it was. `box` needs `tabIndex={-1}`; the box gets
 *  the focus and not its first field, which would open the phone's keyboard. */
export function useModalFocus(box: RefObject<HTMLElement | null>, onClose: () => void, ready = true) {
  const close = useRef(onClose);
  close.current = onClose;
  useEffect(() => {
    const el = box.current;
    if (!ready || !el) return;
    const before = document.activeElement;
    const page = window.location.pathname;
    el.focus({ preventScroll: true });
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") { close.current(); return; }
      if (e.key !== "Tab") return;
      const all = [...el.querySelectorAll<HTMLElement>(FOCUSABLE)].filter((x) => x.getClientRects().length > 0);
      const at = document.activeElement;
      const outside = !el.contains(at) || at === el;
      const first = all[0];
      const last = all[all.length - 1];
      if (e.shiftKey ? outside || at === first : (!el.contains(at) || at === last)) {
        e.preventDefault();
        (e.shiftKey ? last : first)?.focus();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
      const at = document.activeElement;
      // Not after a link inside the sheet: the next page starts at its top.
      if (window.location.pathname === page && (!at || at === document.body || el.contains(at))) focusBack(before);
    };
  }, [box, ready]);
}
