import { useRef } from "react";
import { focusBack } from "@/lib/focus-back";

/** Radix gives the focus back to the dialog's trigger. Most of our dialogs have
 *  none (opened by an event or a state), and the focus was lost: the next Tab
 *  started at the top of the page. This remembers what was focused instead. */
export function useFocusReturn(props: {
  onOpenAutoFocus?: (e: Event) => void;
  onCloseAutoFocus?: (e: Event) => void;
}) {
  const before = useRef<Element | null>(null);
  return {
    onOpenAutoFocus: (e: Event) => {
      before.current = document.activeElement;
      props.onOpenAutoFocus?.(e);
    },
    onCloseAutoFocus: (e: Event) => {
      props.onCloseAutoFocus?.(e);
      if (!e.defaultPrevented && focusBack(before.current)) e.preventDefault();
    },
  };
}
