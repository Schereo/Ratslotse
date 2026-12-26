"use client";

import { useEffect, useState } from "react";
import { usePathname } from "next/navigation";
import { ArrowUp } from "lucide-react";
import { useScrollPhase } from "@/lib/scroll-phase";
import { cn, pfad } from "@/lib/utils";

/**
 * Schwebender „Nach oben"-Button — erscheint nach ~2 Bildschirmhöhen Scrollen.
 *
 * **Am Handy steht er NEBEN dem Lotti-Knopf, nicht über ihm**, und er weicht
 * wie sie beim Runterscrollen: Wer weiterliest, will nicht nach oben. Er kommt
 * beim Hochscrollen und am Ende der Seite, dazwischen nicht: Auf den letzten
 * Zeilen läge er auf der Blätterleiste (lib/scroll-phase.ts). Übereinander
 * belegten die beiden zwei Zeilen, und am Seitenende lag immer einer auf dem
 * letzten Bedienelement.
 *
 * **Am Rechner steht er wie bisher über Lotti** und rückt nur am Seitenende
 * neben sie, in den Freiraum aus lib/page-end.ts. Dauernd daneben lag er dort
 * öfter auf Diagrammen und Links als darüber (gemessen 26.12.2026 bei 1024 und
 * 1440 px über 40 Seiten).
 *
 * NICHT im Ratsgespräch (/fragen): Dort klebt der Composer an der
 * Tab-Bar, der Knopf schwebte genau über dem Senden-Pfeil — und gebraucht
 * wird er da nicht, das Gespräch hat seinen eigenen Sprung-Pfeil
 * (Tims TestFlight-Feedback 11.08.).
 */
export function BackToTop() {
  const [gescrollt, setGescrollt] = useState(false);
  // Solange er den Fokus hat, bleibt er da. Sonst blendete er sich aus, während
  // die Tabulatortaste gerade auf ihm stand (die Seite stand oben), und der
  // Fokus saß auf einem unsichtbaren Knopf (WCAG 2.4.11, Wächter 11/2026).
  // Nur der sichtbare Tastatur-Fokus: Nach einem Fingertipp behält der Knopf
  // ihn sonst und bliebe stehen, auch wenn die Seite längst oben ist.
  const [fokussiert, setFokussiert] = useState(false);
  const phase = useScrollPhase();
  const liestWeiter = phase === "down" && !fokussiert;
  // Lottis Fenster deckte ihn früher zu; jetzt stünde er daneben.
  const [lottiOffen, setLottiOffen] = useState(false);
  const show = (gescrollt || fokussiert) && !lottiOffen;
  const imGespraech = pfad(usePathname()) === "/fragen";

  useEffect(() => {
    const onScroll = () => setGescrollt(window.scrollY > window.innerHeight * 1.5);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  useEffect(() => {
    const auf = (e: Event) => setLottiOffen(!!(e as CustomEvent).detail?.offen);
    window.addEventListener("ratslotse:lotti-offen", auf);
    return () => window.removeEventListener("ratslotse:lotti-offen", auf);
  }, []);

  if (imGespraech) return null;

  const toTop = () => {
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    window.scrollTo({ top: 0, behavior: reduce ? "auto" : "smooth" });
  };

  return (
    <button
      type="button"
      onClick={toTop}
      onFocus={(e) => setFokussiert(e.currentTarget.matches(":focus-visible"))}
      onBlur={() => setFokussiert(false)}
      aria-label="Nach oben scrollen"
      // Unsichtbar heißt auch: nicht per Tab erreichbar und nicht vorgelesen.
      // Bis 10/2026 war er nur durchsichtig — die Tabulatortaste landete auf
      // einem Knopf, den niemand sah (BITV).
      tabIndex={show ? undefined : -1}
      aria-hidden={show ? undefined : true}
      className={cn(
        "fixed right-4 z-40 flex h-10 w-10 items-center justify-center rounded-full border border-border bg-card text-muted-foreground shadow-lifted transition-[opacity,transform,color,visibility] duration-weg ease-out-strong hover:text-foreground active:scale-95 desk:right-6 print:hidden",
        "bottom-[calc(var(--rl-unten,0px)+var(--rl-composer,0px)+1.25rem)] desk:bottom-[calc(var(--rl-composer,0px)+5.5rem)]",
        // Zu sehen sind 40 px, zu treffen 44.
        "before:absolute before:-inset-[3px] before:rounded-full",
        // `--rl-lotti-x`/`-y` (globals.css) sagen, wie viel Platz Lotti gerade
        // nimmt; wo es sie nicht gibt (/account, /admin), sind beide 0.
        "-translate-x-[var(--rl-lotti-x)]",
        phase !== "end" && "desk:translate-x-0",
        show
          ? cn("translate-y-[var(--rl-lotti-y)] opacity-100", phase === "end" ? "desk:translate-y-14" : "desk:translate-y-0")
          : "pointer-events-none translate-y-[calc(var(--rl-lotti-y)+0.75rem)] opacity-0",
        show && liestWeiter && "invisible opacity-0 desk:visible desk:opacity-100",
      )}
    >
      <ArrowUp className="h-4 w-4" />
    </button>
  );
}
