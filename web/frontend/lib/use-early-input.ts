"use client";

import { useLayoutEffect, useState } from "react";

/** On a slow connection a form from the server stands there for seconds before
 *  React does. What was typed or filled in by then is only in the page, and the
 *  first render of the empty state wiped it out (12/2026: e-mail and password
 *  gone after four seconds). This hands it over, by the id of the field.
 *
 *  Returns false until then. A form without an `action` keeps its button
 *  disabled that long (it looks as ever, `disabled:opacity-100`): an early tap
 *  or Enter sent it the browser's way and reloaded the page empty. */
export function useEarlyInput(fields: Record<string, (value: string) => void>): boolean {
  const [ready, setReady] = useState(false);
  useLayoutEffect(() => {
    for (const [id, set] of Object.entries(fields)) {
      const typed = (document.getElementById(id) as HTMLInputElement | HTMLTextAreaElement | null)?.value;
      if (typed) set(typed);
    }
    setReady(true);
    // Once, and before any other update: the next render writes the state back.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  return ready;
}
