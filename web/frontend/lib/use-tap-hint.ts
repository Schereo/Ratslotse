import { useEffect, useRef, useState, type KeyboardEvent, type FocusEvent } from "react";

/** A small sign that explains itself on tap (AI spark, note lock). On a
 *  pointer device CSS opens it on hover; tap and keyboard need state:
 *  Safari gives a tapped button no focus, so `focus-within` alone never
 *  opened it on an iPhone (measured in WebKit, 28.12.2026). */
export function useTapHint<T extends HTMLElement>() {
  const [open, setOpen] = useState(false);
  const root = useRef<T>(null);
  useEffect(() => {
    if (!open) return;
    const outside = (e: PointerEvent) => { if (!root.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("pointerdown", outside);
    return () => document.removeEventListener("pointerdown", outside);
  }, [open]);
  return {
    open, root,
    toggle: () => setOpen((o) => !o),
    keys: {
      onFocus: (e: FocusEvent<HTMLElement>) => { if (e.currentTarget.matches(":focus-visible")) setOpen(true); },
      onBlur: () => setOpen(false),
      onKeyDown: (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); },
    },
  };
}
