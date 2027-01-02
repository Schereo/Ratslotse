// How much room a page keeps below its last element.
//
// The Lotti button floats in the bottom right corner of (almost) every page, the "back
// to top" button beside it. Up to 12/2026 the page ended 36 px above the tab
// bar, the button is 56 px high — the last row of a page could never be
// scrolled out from under it: at the end of the search "Nächste Seite" could
// not be tapped at all. The room is therefore as high as the big button with
// its gap (0.75 + 3.5 rem on phones, 1.5 + 3.5 rem on the desktop) plus half a
// rem of air; the padding of the page itself (`--rl-luft`, lib/vollbreit.ts)
// is already part of it.
//
// One place, read by the app shell and its skeleton. A page does not add
// space of its own for Lotti.

const REST = "pb-[calc(var(--rl-unten)+3.25rem)] desk:pb-14";

/** Pages that end differently because something of their own is docked there.
 *  The composer of /fragen and the bar of /mitlesen reserve their height
 *  themselves and lift Lotti above them (`--rl-composer`); adding the room
 *  again would only leave a hole. On the desktop /fragen and /karte are
 *  exactly one screen high — with extra room they would start to scroll. */
const OWN_END: Record<string, string> = {
  "/fragen": "pb-[calc(var(--rl-unten)+0.75rem)] desk:pb-0",
  "/council/sitzung/mitlesen": "pb-[calc(var(--rl-unten)+0.75rem)] breit:pb-[calc(var(--rl-unten)+3.25rem)] desk:pb-14",
  "/karte": "pb-[calc(var(--rl-unten)+3.25rem)] desk:pb-0",
};

/** The same room inside a column that scrolls on its own: the panel of /karte
 *  ends in Lotti's corner on the desktop, but outside the page's flow. On top
 *  of the padding of about one rem the panel has itself. */
export const COLUMN_END = "desk:pb-[4.5rem]";

export function pageEndClass(path: string | null | undefined): string {
  if (!path) return REST;
  // With and without a trailing slash (see `pfad` in lib/utils.ts).
  const p = path.length > 1 && path.endsWith("/") ? path.slice(0, -1) : path;
  return OWN_END[p] ?? REST;
}
