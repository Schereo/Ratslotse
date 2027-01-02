// Dark-mode helpers. Theme is stored in localStorage and applied to <html>.
// EARLY_THEME_SCRIPT does that before the first paint, initTheme again once
// React is there, and from then on it follows the system.

type Theme = "light" | "dark" | "system";

export function getTheme(): Theme {
  if (typeof window === "undefined") return "system";
  return (localStorage.getItem("theme") as Theme) ?? "system";
}

/** Theme kann von mehreren Stellen wechseln (Lotti-Schalter, Konto-Karte,
 *  ⌘K-Palette) — dieses Event hält alle sichtbaren Regler synchron. */
export const THEME_EVENT = "ratslotse:theme";

export function applyTheme(theme: Theme) {
  const root = document.documentElement;
  const prefersDark = window.matchMedia("(prefers-color-scheme: dark)").matches;
  const isDark = theme === "dark" || (theme === "system" && prefersDark);
  root.classList.toggle("dark", isDark);
  if (theme === "system") {
    localStorage.removeItem("theme");
  } else {
    localStorage.setItem("theme", theme);
  }
  window.dispatchEvent(new Event(THEME_EVENT));
}

/** Ist das Dokument gerade dunkel? Deckt auch den System-Modus ab —
 *  der Lotti-Schalter (RL-U09) zeigt und toggelt den Ist-Zustand. */
export function isDarkNow(): boolean {
  if (typeof document === "undefined") return false;
  return document.documentElement.classList.contains("dark");
}

/** For the <head> (app/layout.tsx): sets the class before anything is painted.
 *  Without it every page starts light and turns dark only after hydration. That
 *  flashes, and a phone browser may keep the first colour for the area around
 *  its toolbar: a white strip below a dark page (Tim, 02.01.2027).
 *  The same rule as applyTheme; blocked storage counts as "system". */
export const EARLY_THEME_SCRIPT =
  `(function(){var t=null;try{t=localStorage.getItem("theme")}catch(e){}`
  + `if(t==="dark"||(t!=="light"&&matchMedia("(prefers-color-scheme: dark)").matches))`
  + `document.documentElement.classList.add("dark")})()`;

export function initTheme() {
  applyTheme(getTheme());
  // Im System-Modus live auf Wechsel des OS-Farbschemas reagieren.
  window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
    if (getTheme() === "system") applyTheme("system");
  });
}

export type { Theme };
