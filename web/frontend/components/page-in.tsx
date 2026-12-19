"use client";

import { useEffect, useState } from "react";

/** Set once the first page has hydrated: from then on a page that mounts
 *  came from a navigation inside the app. */
let navigated = false;

/** RL-1104: sanfter Seiten-Einstieg — die Hülle um den Inhalt einer Seite, die
 *  einmal einblendet und danach ihre Klasse abräumt. Begründung (kein
 *  transform, warum die Klasse fliegt) in app/(app)/template.tsx; dort und in
 *  components/page-frame.tsx (für Seiten, die sich selbst rahmen) benutzt.
 *
 *  Only on a navigation, never on the first load: the server's HTML would
 *  otherwise arrive at opacity 0 and become visible only while the animation
 *  runs — the browser counts the page's largest text as painted that late,
 *  after the scripts. Lighthouse measured 3.7 s instead of 1.1 s for the main
 *  content of a decision on a phone (12/2026). The state is fixed per mount:
 *  hydration renders it as the server did (no class), and a page already on
 *  screen never starts fading in afterwards. */
export function PageIn({ children }: { children: React.ReactNode }) {
  const [animate] = useState(() => navigated);
  useEffect(() => { navigated = true; }, []);
  return (
    <div
      className={animate ? "animate-page-in" : undefined}
      onAnimationEnd={(e) => {
        if (e.animationName === "page-in" && e.target === e.currentTarget) {
          e.currentTarget.classList.remove("animate-page-in");
        }
      }}
    >
      {children}
    </div>
  );
}
