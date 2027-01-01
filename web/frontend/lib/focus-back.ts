/** Gives the focus back after a dialog. False if there is nothing to go back to
 *  — or if it is a text field on a touch device: Safari does not focus tapped
 *  buttons, so the last field still counts and would open the keyboard. */
export function focusBack(el: Element | null): boolean {
  if (!(el instanceof HTMLElement) || el === document.body || !el.isConnected) return false;
  if (el.matches("input, textarea, [contenteditable]") && window.matchMedia("(pointer: coarse)").matches) return false;
  el.focus({ preventScroll: true });
  return true;
}
