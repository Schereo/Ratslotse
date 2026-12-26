"use client";

import { useEffect, useState } from "react";
import Image from "next/image";
import { X } from "lucide-react";

import { useScrollPhase } from "@/lib/scroll-phase";
import { cn } from "@/lib/utils";
import { LOTTI_BASE } from "@/lib/asset-paths";

/**
 * Der schwebende Lotti-Knopf — unten rechts, auf jeder Seite, auf jedem Gerät.
 *
 * **Die Bauform ist Absicht** (Tim, 21.09.2026): der Chat-Knopf, wie man ihn
 * von Hilfe- und Sales-Seiten kennt. Der erste Entwurf hatte ihn auf dem Handy
 * in die Kopfleiste gelegt, mit Verweis auf Design 9a③ („kein FAB mehr") —
 * das war zu vorsichtig gelesen: 9a③ hat den **Navigations**-FAB aus der
 * Tab-Leiste genommen, den angehobenen „Fragen"-Knopf. Ein Chat-Knopf ist
 * keine Navigation.
 *
 * **Wo er sitzt, rechnet er sich aus zwei Variablen zusammen**, nie aus einer
 * eigenen Zahl:
 * - `--rl-unten` ist die Höhe der Tab-Leiste (aus `components/nav.tsx`, im
 *   App-Layout gesetzt). Darüber muss er liegen, sonst verdeckt er sie.
 * - `--rl-composer` ist die Höhe des Andock-Composers auf `/fragen` (dort live
 *   gemessen, weil sie mit Chips und Karten wächst). Ohne sie läge der Knopf
 *   genau auf dem Senden-Pfeil — derselbe Konflikt, wegen dem `BackToTop` auf
 *   der Fragen-Seite gar nicht erst erscheint. Gesetzt ist sie nur, solange
 *   der Composer wirklich unten andockt; am Schreibtisch steht er in der
 *   Bühne, und der Knopf sitzt dort wie auf jeder anderen Seite.
 *
 * **`z-[45]` — die Lotti-Ebene** (Knopf, Fenster, Anstupser, Markier-Knopf;
 * Release-Prüfung 03.10.2026): über der Tab-Leiste und dem Composer (`z-40`)
 * und über allem, was eine Seite auf ihre Karte legt (Leaflet hält seine
 * Ebenen bis 1000 im eigenen Stapel, `.leaflet-container { isolation:
 * isolate }`; die Chips auf `/karte` stehen bei `z-10`) — aber UNTER den
 * modalen Dialogen (`components/ui/dialog.tsx`, `sheet.tsx`: `z-50`). Bis
 * dahin stand alles bei `z-50`: Dann entscheidet die Reihenfolge im DOM, und
 * der Knopf lag hell über der Abdunkelung des Melde-Dialogs in „Mein Viertel“.
 *
 * **Das Gesicht ist die 3D-Lotti, nicht das flache Logo** (Tims Wunsch
 * 21.09.2026). Der Kopf ist aus dem Standbild der Ruhe-Pose geschnitten
 * (`public/lotti/kopf.png`, 192 px, aus `standbild-ruht.png`) — die anderen
 * Posen taugen nicht: `mag-das` hat geschlossene Augen und sähe auf einem
 * Knopf aus wie eingeschlafen, bei `lacht` verdeckt die Mütze die Augen.
 * Die runde Fläche kommt aus dem CSS und nicht aus dem Bild, damit sie im
 * Dunkelmodus den dortigen Primärton nimmt; der Kopf ist etwas größer als
 * der Kreis und wird von ihm beschnitten — wie ein Porträt.
 *
 * **Beim Lesen macht sie Platz** (Tim, 26.12.2026). Am Handy lag der Knopf
 * beim Scrollen auf Pfeilen, „Merken" und Beträgen, am Ende der Suche ließ
 * sich „Nächste Seite" gar nicht treffen. Beim Runterscrollen rückt Lotti
 * deshalb klein an den Rand und schaut nur noch um die Ecke; beim Hochscrollen
 * und am Seitenanfang steht sie wieder groß da (`lib/scroll-phase.ts`). Weg
 * ist sie nie, und die Tippfläche bleibt 44 px: Der Knopf selbst ist die
 * unsichtbare Fläche, der Kreis darin schrumpft weiter als sie. Groß bleibt
 * sie, solange ihr Fenster offen ist, sie anklopft oder die Tastatur auf ihr
 * steht. Am Rechner (`desk:`) ändert sich nichts.
 *
 * `data-lotti` am Wurzelelement sagt den Nachbarn, wie viel Platz sie gerade
 * nimmt (`--rl-lotti-x`/`-y` in globals.css) — „Nach oben" steht daneben.
 *
 * **Unter dem Zeiger schaut Lotti auf** (Tims Wunsch 22.09.2026: „dass ich
 * außerhalb des Mauszeigers weiß, dass ich den anklicken kann"). Der Knopf
 * hebt sich 2 px, der Schatten öffnet sich (`shadow-knopf-hover`), und der
 * Kopf darin richtet sich auf: aus seinen +3 px auf 0, 6° geneigt, 5 %
 * größer. Alles in `duration-fluss`/`ease-out-strong`, alles in einem Zug —
 * eine Regung, kein Effekt, und nichts, was ohne Zeiger von allein läuft
 * (Regel „Endlos laufende Bewegung braucht eine Pause", § 7).
 *
 * Drei Gitter davor, jedes aus einer eigenen Regel:
 * - `maus:` (pointer: fine) statt `hover:` — Touch-Browser lassen den Hover
 *   nach dem Tippen kleben; auf dem Handy darf sich gar nichts ändern.
 * - `motion-safe:` nur um die Bewegung, nicht um Farbe und Schatten: Wer
 *   reduzierte Bewegung eingestellt hat, soll trotzdem sehen, dass hier
 *   etwas anklickbar ist.
 * - Der Fokus-Ring bleibt unangetastet. Er ist in Tailwind ein eigener
 *   Box-Shadow-Kanal (`--tw-ring-shadow`); der Hover-Schatten füllt
 *   `--tw-shadow` und verdrängt ihn deshalb nicht.
 */
export function LottiKnopf({ offen, klopftAn = false, onToggle }: {
  offen: boolean;
  /** Der Anstupser steht gerade über dem Knopf — dann bleibt sie groß. */
  klopftAn?: boolean;
  onToggle: () => void;
}) {
  const phase = useScrollPhase();
  const [tastaturFokus, setTastaturFokus] = useState(false);
  const klein = (phase === "down" || phase === "end") && !offen && !klopftAn && !tastaturFokus;

  useEffect(() => {
    document.documentElement.dataset.lotti = klein ? "klein" : "gross";
  }, [klein]);
  useEffect(() => () => { delete document.documentElement.dataset.lotti; }, []);

  return (
    <button
      type="button"
      onClick={onToggle}
      onFocus={(e) => setTastaturFokus(e.currentTarget.matches(":focus-visible"))}
      onBlur={() => setTastaturFokus(false)}
      aria-expanded={offen}
      aria-controls="lotti-fenster"
      aria-label={offen ? "Lotti schließen" : "Lotti fragen"}
      data-lotti-knopf
      className={cn(
        "group fixed right-4 z-[45] h-14 w-14 origin-bottom-right rounded-full focus:outline-none print:hidden",
        "transition-transform duration-weg ease-out-strong",
        // Über Tab-Leiste UND Composer. `--rl-composer` ist 0, wo es keinen
        // gibt — die Formel gilt damit auf jeder Seite unverändert.
        "bottom-[calc(var(--rl-unten,0px)+var(--rl-composer,0px)+0.75rem)]",
        "desk:right-6 desk:bottom-[calc(var(--rl-composer,0px)+1.5rem)]",
        // Klein: 44 px, bündig am Rand und 4 px über der Leiste. Rechts eckig,
        // sonst fiele der Kreis am Rand aus seiner eigenen Tippfläche.
        klein && "translate-x-4 translate-y-2 scale-[0.7858] rounded-r-none",
        klein && "desk:translate-x-0 desk:translate-y-0 desk:scale-100 desk:rounded-full",
      )}
    >
      <span
        className={cn(
          "absolute inset-0 flex items-center justify-center overflow-hidden rounded-full",
          "bg-primary text-primary-foreground shadow-lifted",
          "transition-[transform,background-color,box-shadow] duration-weg ease-out-strong desk:duration-fluss",
          // Der Zeiger-Zustand (s. Kopfkommentar): Farbe und Schatten IMMER,
          // das Anheben nur unter `motion-safe`. `maus:` statt blankem
          // `hover:`, weil Touch-Browser den Hover nach dem Tippen kleben
          // lassen — der Knopf bliebe dann angehoben stehen, ohne dass ein
          // Zeiger da wäre.
          "maus:group-hover:bg-primary/90 maus:group-hover:shadow-knopf-hover",
          // Die Tastatur bleibt der lauteste Zustand: Der Ring ist ein eigener
          // Box-Shadow-Kanal (`--tw-ring-shadow`) und wird vom Hover-Schatten
          // nicht überschrieben — beides steht nebeneinander.
          "group-focus-visible:ring-2 group-focus-visible:ring-ring group-focus-visible:ring-offset-2",
          // Klein schaut ein 38-px-Kreis zu drei Vierteln um die Ecke.
          klein
            ? "translate-x-[0.9rem] scale-[0.86] group-active:scale-[0.8] desk:translate-x-0 desk:scale-100 desk:group-active:scale-95"
            : "group-active:scale-95",
          "maus:motion-safe:group-hover:-translate-y-0.5",
        )}
      >
        {offen
          ? <X className="h-6 w-6" aria-hidden />
          : (
            <Image
              src={`${LOTTI_BASE}kopf.png`}
              alt=""
              width={192}
              height={192}
              priority
              // Größer als der Kreis (70 px in 56 px) und leicht nach unten gerückt:
              // Der Kopf soll die Fläche FÜLLEN und vom Rand beschnitten werden wie
              // ein Porträt. Passgenau eingesetzt bliebe rundherum Blau stehen, und
              // die Figur sähe verloren aus.
              // Der Kopf hebt sich und neigt sich, sobald ein Zeiger da ist:
              // aus +3 px auf 0 und 6° nach links, dazu ein Hauch Vergrößerung.
              // Das ist eine Regung, kein Effekt — dieselbe Bewegung, die die
              // 3D-Lotti macht, wenn sie aufschaut. `data-[offen]` gibt es
              // nicht: Offen steht hier das Kreuz, nicht der Kopf.
              className={cn(
                "pointer-events-none h-[4.4rem] w-[4.4rem] translate-y-[3px] select-none",
                "transition-transform duration-fluss ease-out-strong",
                "maus:motion-safe:group-hover:translate-y-[1px]",
                "maus:motion-safe:group-hover:-rotate-[5deg] maus:motion-safe:group-hover:scale-[1.03]",
              )}
            />
          )}
      </span>
    </button>
  );
}
