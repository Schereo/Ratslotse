"use client";

/** RL-1104: sanfter Seiten-Einstieg — die Hülle um den Inhalt einer Seite, die
 *  einmal einblendet und danach ihre Klasse abräumt. Begründung (kein
 *  transform, warum die Klasse fliegt) in app/(app)/template.tsx; dort und in
 *  components/page-frame.tsx (für Seiten, die sich selbst rahmen) benutzt. */
export function PageIn({ children }: { children: React.ReactNode }) {
  return (
    <div
      className="animate-page-in"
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
