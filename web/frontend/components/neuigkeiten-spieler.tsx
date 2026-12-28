"use client";

/**
 * Der Story-Spieler zu „Neu bei Ratslotse" — ein Tipp auf eine Video-Kachel
 * öffnet ihn (`components/release-news-card.tsx`).
 *
 * **Ein echter Dialog** (Radix): Fokusfalle, `Esc` schließt, der Fokus kehrt
 * zur Kachel zurück. Dazu die Bedienung, die man von Stories kennt:
 *
 * - oben je Clip ein Balken, der **mit der Videozeit** läuft — man sieht,
 *   wie lange dieser noch dauert und wie viele danach kommen;
 * - `←`/`→` und die Knöpfe „‹ Zurück"/„Weiter ›" blättern, `Leertaste`
 *   hält an;
 * - am Telefon: Tipp links/rechts blättert, Tipp in die Mitte hält an,
 *   **Wischen nach unten schließt**, seitwärts wischen blättert;
 * - „<Feature> ausprobieren →" führt zum Feature und schließt den Spieler.
 *
 * **Sound** (since 4.0.0): a clip with `media.sound` plays with music and
 * effects, because someone clicked on play. The button next to × (or `m`)
 * switches it off, and the device remembers that. A browser that refuses
 * sound gets the clip muted; the button then says so and one click turns it on.
 *
 * **Am Ende eines Clips steht erst ein Zwischenbild** (seit 10/2026): „Das
 * war …", „<Feature> ausprobieren →", „Als Nächstes: …" mit einem Balken, der
 * acht Sekunden läuft, dann kommt der nächste. Vorher begann er im selben
 * Augenblick, und man merkte kaum, dass jetzt ein anderes Feature lief.
 * Zeiger auf der Tafel oder Fokus auf einem ihrer Knöpfe hält den Balken an.
 *
 * **Danach kommt der nächste** — das ist der eine Selbstlauf,
 * und er ist keiner im Sinn von DESIGNSPRACHE §7: Ein Mensch hat den Spieler
 * geöffnet, um die Clips zu sehen; gewechselt wird erst, wenn der laufende zu
 * Ende ist, und die Balken kündigen es an. Mit `prefers-reduced-motion`
 * startet kein Clip von selbst (Standbild + Abspielknopf), und es schaltet
 * nichts weiter (`nachDemEnde` in `lib/neuigkeiten.ts`).
 *
 * **Immer dunkel**, auch im hellen Design — die Kinofläche eines
 * Videoplayers, keine dunkle Karte auf heller Seite (DESIGNSPRACHE, „Story-
 * Spieler"). Die Clips sind hell aufgenommen und stehen darauf als Bild.
 */

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import * as DialogPrimitive from "@radix-ui/react-dialog";
import { ArrowRight, ChevronLeft, ChevronRight, Pause, Play, RotateCcw, Volume2, VolumeX, X } from "lucide-react";
import {
  clipSoundWanted, kachelFarbe, nachDemEnde, rememberClipSound, seitenVerhaeltnis, ZWISCHENBILD_SEKUNDEN, type Highlight,
} from "@/lib/neuigkeiten";
import { cn } from "@/lib/utils";
import { useFlachesFenster, useTelefonBreite } from "@/lib/use-ultra";

/** Läuft die Person mit abgeschalteter Bewegung? Dann steht das Standbild
 *  statt des Clips, und am Ende schaltet nichts weiter. */
export function useRuhigeBewegung(): boolean {
  // Gleich beim ersten Rendern lesen, nicht erst im Effekt: Der Spieler
  // entsteht erst auf einen Tipp (also immer im Browser), und ein erster
  // Durchlauf mit „Bewegung an" hatte den Clip schon gestartet, bevor der
  // Effekt „reduziert" meldete (Browsertest 26-neuigkeiten).
  const [ruhig, setRuhig] = useState(() =>
    typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  useEffect(() => {
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    const lies = () => setRuhig(mq.matches);
    lies();
    mq.addEventListener("change", lies);
    return () => mq.removeEventListener("change", lies);
  }, []);
  return ruhig;
}

type Props = {
  offen: boolean;
  /** Die Abfolge: alle Kacheln — oder ein einzelnes Nebenbei-Highlight. */
  folge: Highlight[];
  start: number;
  /** Ein Nebenbei-Clip steht allein: kein „2 von 3", kein Weiterschalten. */
  nebenbei: boolean;
  /** Ein Clip wurde aufgeschlagen — die Kachel bekommt ihren Haken. */
  onGesehen: (h: Highlight) => void;
  onSchliessen: () => void;
  /** Wohin der Fokus nach dem Schließen zurückkehrt: die Kachel, die den
   *  Spieler geöffnet hat. Radix tut das nur für einen `Dialog.Trigger` —
   *  ohne ihn landete der Fokus nach `Esc` im Nichts (gemessen). */
  rueckkehr?: HTMLElement | null;
};

export function NeuigkeitenSpieler({ offen, folge, start, nebenbei, onGesehen, onSchliessen, rueckkehr }: Props) {
  // Festhalten, auch wenn die Karte den Spieler-Zustand beim Schließen
  // leert — Radix fragt erst NACH dem Ausblenden, wohin der Fokus soll.
  const ziel = useRef<HTMLElement | null>(null);
  useEffect(() => { if (rueckkehr) ziel.current = rueckkehr; }, [rueckkehr]);
  // The keys hang on the dialog itself: focus leaves the content whenever a
  // focused button goes away (the play button once the clip runs, the board
  // between two clips), and Radix then parks it on the dialog. On an element
  // inside it, the arrow keys and the space bar were dead from there on.
  const flaeche = useRef<HTMLDivElement>(null);
  const tasten = useRef<((e: React.KeyboardEvent) => void) | null>(null);
  return (
    <DialogPrimitive.Root open={offen} onOpenChange={(o) => { if (!o) onSchliessen(); }}>
      <DialogPrimitive.Portal>
        {/* Die Kinofläche: die dunkle Seitenfarbe, deckend. Halb durchsichtig
            (der Entwurf hatte 92 %) schimmerte die Startseite als graue
            Schrift durch — neben einem Clip, der selbst Schrift zeigt. */}
        <DialogPrimitive.Overlay
          className="cinema fixed inset-0 z-[var(--level-dialog)] bg-[hsl(213_50%_7%)] data-[state=open]:animate-in data-[state=open]:fade-in-0 data-[state=open]:duration-buehne data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=closed]:duration-abgang"
        />
        <DialogPrimitive.Content
          ref={flaeche}
          onKeyDown={(e) => tasten.current?.(e)}
          // Not on the first button, which is „Schließen“: the space bar
          // belongs to a focused button and would close the player instead of
          // pausing the clip.
          onOpenAutoFocus={(e) => { e.preventDefault(); flaeche.current?.focus({ preventScroll: true }); }}
          onCloseAutoFocus={(e) => {
            const el = ziel.current;
            if (!el?.isConnected) return;
            e.preventDefault();
            el.focus();
          }}
          className="fixed inset-0 z-[var(--level-dialog)] text-white outline-none data-[state=open]:animate-in data-[state=open]:fade-in-0 data-[state=open]:duration-buehne data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=closed]:duration-abgang"
        >
          {offen && folge.length > 0 && (
            <Inhalt
              key={`${start}-${nebenbei}-${folge.length}`}
              folge={folge} start={start} nebenbei={nebenbei}
              onGesehen={onGesehen} onSchliessen={onSchliessen} tastenRef={tasten}
            />
          )}
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  );
}

function Inhalt({ folge, start, nebenbei, onGesehen, onSchliessen, tastenRef }: Omit<Props, "offen" | "rueckkehr"> & {
  tastenRef: React.RefObject<((e: React.KeyboardEvent) => void) | null>;
}) {
  const ruhig = useRuhigeBewegung();
  const [i, setI] = useState(() => Math.max(0, Math.min(start, folge.length - 1)));
  const [spielt, setSpielt] = useState(false);
  const [zuEnde, setZuEnde] = useState(false);
  // Das Zwischenbild nach einem Clip, bevor der nächste kommt.
  const [zwischen, setZwischen] = useState(false);
  const video = useRef<HTMLVideoElement>(null);
  const balken = useRef<HTMLSpanElement>(null);
  const buehne = useRef<HTMLDivElement>(null);
  const h = folge[i];
  const n = folge.length;
  const farbe = kachelFarbe(h.color);
  // Am Telefon die hochkante Fassung, wenn es sie gibt: Der 16:9-Clip vom
  // Schreibtisch stand hier 340 px breit, seine Untertitel ~11 px hoch
  // (07.10.2026). Hochkant füllt er die Breite, und der Fuß wird schmal —
  // Titel und Text sagt der Clip selbst (Intro, Untertitel je Schritt).
  const telefon = useTelefonBreite();
  // Held sideways, a phone has no height to give away: the wide clip, and the
  // same narrow foot as upright. With title and text below it the clip was
  // 118 px high on 390 px, less than a third of the window.
  const flach = useFlachesFenster();
  const media = telefon && !flach && h.media_narrow ? h.media_narrow : h.media;
  const ratio = seitenVerhaeltnis(media?.aspect);
  const hochkant = ratio < 1 || flach;
  const kurzerKnopf = hochkant && h.action.length > 16;

  // Aufgeschlagen = angesehen (s. lib/neuigkeiten.ts).
  useEffect(() => { onGesehen(h); }, [h, onGesehen]);

  // Starten per Aufruf statt per `autoPlay`-Attribut: So entscheidet der
  // Bewegungs-Wunsch, bevor ein einziges Bild läuft.
  // Auch beim Wechsel der Fassung: Die Telefonbreite steht erst nach dem
  // ersten Rendern fest, dann tauscht das Video seine Quelle.
  const quelle = media?.src;
  // `soundWanted` is the person's choice, `soundBlocked` the browser's: it can
  // refuse a clip with sound that no click started. Only the first is kept.
  const [soundWanted, setSoundWanted] = useState(clipSoundWanted);
  const [soundBlocked, setSoundBlocked] = useState(false);
  const soundOn = soundWanted && !soundBlocked;
  const play = useCallback(() => {
    const v = video.current;
    if (!v) return;
    void v.play().catch((e: unknown) => {
      if (v.muted || !(e instanceof DOMException) || e.name !== "NotAllowedError") return; // der Knopf bleibt da
      v.muted = true;
      setSoundBlocked(true);
      void v.play().catch(() => { /* verweigert: der Knopf bleibt da */ });
    });
  }, []);
  const toggleSound = useCallback(() => {
    const on = !soundOn;
    // On the element at once: Safari grants sound only inside the click.
    if (video.current) video.current.muted = !on;
    setSoundWanted(on);
    setSoundBlocked(false);
    rememberClipSound(on);
  }, [soundOn]);
  useEffect(() => {
    if (!ruhig) play();
  }, [i, ruhig, quelle, play]);

  const zeige = useCallback((ziel: number) => {
    if (ziel < 0 || ziel >= n) return;
    setZwischen(false);
    setZuEnde(false);
    setSpielt(false);
    setI(ziel);
  }, [n]);
  const weiter = useCallback(() => { if (i < n - 1) zeige(i + 1); else onSchliessen(); }, [i, n, zeige, onSchliessen]);
  const zurueck = useCallback(() => zeige(i - 1), [i, zeige]);

  const umschalten = useCallback(() => {
    const v = video.current;
    if (!v) return;
    if (v.paused || v.ended) {
      if (v.ended) v.currentTime = 0;
      setZuEnde(false);
      setZwischen(false);
      play();
    } else {
      v.pause();
    }
  }, [play]);

  // Der Balken läuft mit der Videozeit. Direkt am Element statt über den
  // Zustand: sechzig Neuzeichnungen des ganzen Spielers je Sekunde für einen
  // Balken wären Verschwendung. Nur `transform` (DESIGNSPRACHE §7).
  useEffect(() => {
    let rahmen = 0;
    const schritt = () => {
      const v = video.current;
      const el = balken.current;
      if (el) {
        const anteil = v && v.duration > 0 ? Math.min(1, v.currentTime / v.duration) : 0;
        el.style.transform = `scaleX(${anteil})`;
      }
      rahmen = requestAnimationFrame(schritt);
    };
    rahmen = requestAnimationFrame(schritt);
    return () => cancelAnimationFrame(rahmen);
  }, [i]);

  const amEnde = () => {
    if (nachDemEnde({ index: i, anzahl: n, ruhig, nebenbei }) === "weiter") setZwischen(true);
    else setZuEnde(true);
  };

  // Tastatur: Pfeile blättern, Leertaste hält an. Auf einem Knopf gehört die
  // Leertaste dem Knopf.
  const tasten = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowRight") { e.preventDefault(); if (i < n - 1) zeige(i + 1); }
    else if (e.key === "ArrowLeft") { e.preventDefault(); zurueck(); }
    else if (e.key === "m" && !e.metaKey && !e.ctrlKey && !e.altKey && media?.sound) { e.preventDefault(); toggleSound(); }
    else if (e.key === " " && !(e.target instanceof HTMLButtonElement || e.target instanceof HTMLAnchorElement)) {
      e.preventDefault();
      umschalten();
    }
  };
  useEffect(() => {
    tastenRef.current = tasten;
    return () => { tastenRef.current = null; };
  });

  // Finger: Tipp links/rechts blättert, Mitte hält an; nach unten wischen
  // schließt, seitwärts wischen blättert. Die Maus klickt nur an und aus —
  // ein Klick rechts aufs Video, der weiterspringt, überrascht am Schreibtisch.
  const zeiger = useRef<{ x: number; y: number; art: string } | null>(null);
  const runter = (e: React.PointerEvent) => {
    if ((e.target as HTMLElement).closest("button, a")) return;
    zeiger.current = { x: e.clientX, y: e.clientY, art: e.pointerType };
  };
  const ziehen = (e: React.PointerEvent) => {
    const z = zeiger.current;
    if (!z || z.art === "mouse" || ruhig || !buehne.current) return;
    const dy = e.clientY - z.y;
    if (dy > 0 && Math.abs(dy) > Math.abs(e.clientX - z.x)) {
      buehne.current.style.transform = `translateY(${dy * 0.6}px)`;
      buehne.current.style.opacity = String(Math.max(0.4, 1 - dy / 600));
    }
  };
  const hoch = (e: React.PointerEvent) => {
    const z = zeiger.current;
    zeiger.current = null;
    if (buehne.current) { buehne.current.style.transform = ""; buehne.current.style.opacity = ""; }
    if (!z) return;
    const dx = e.clientX - z.x;
    const dy = e.clientY - z.y;
    const tipp = Math.abs(dx) < 10 && Math.abs(dy) < 10;
    // Auf dem Zwischenbild entscheiden seine Knöpfe; ein Tipp daneben täte
    // sonst etwas Unsichtbares (Clip neu starten, blättern). Wischen geht.
    if (zwischen && tipp) return;
    if (z.art === "mouse") { if (tipp) umschalten(); return; }
    if (dy > 90 && dy > Math.abs(dx)) { onSchliessen(); return; }
    if (Math.abs(dx) > 60 && Math.abs(dx) > Math.abs(dy)) { if (dx < 0) { if (i < n - 1) zeige(i + 1); } else zurueck(); return; }
    if (!tipp) return;
    const breite = (e.currentTarget as HTMLElement).getBoundingClientRect();
    const anteil = (e.clientX - breite.left) / breite.width;
    if (anteil < 0.3) zurueck();
    else if (anteil > 0.7) { if (i < n - 1) zeige(i + 1); }
    else umschalten();
  };

  const kennung = nebenbei ? `Außerdem · ${h.title}` : `${i + 1} von ${n} · ${h.title}`;
  const letzte = i >= n - 1;

  return (
    <div className="flex h-full flex-col px-4 pb-[max(1rem,env(safe-area-inset-bottom))] pt-[max(0.75rem,env(safe-area-inset-top))] sm:px-8 breit:px-14">
      {/* Kopf: Balken je Clip, darunter „2 von 3 · Mein Viertel" und ×. */}
      <div className="mx-auto w-full max-w-[1480px]">
        <div aria-hidden className="flex gap-1.5">
          {folge.map((k, j) => (
            <span key={`${k.url}#${k.title}`} className="h-1 flex-1 overflow-hidden rounded-full bg-white/25">
              <span
                ref={j === i ? balken : undefined}
                className="block h-full w-full origin-left bg-white"
                style={{ transform: `scaleX(${j < i ? 1 : 0})` }}
              />
            </span>
          ))}
        </div>
        <div className="mt-2 flex items-start justify-between gap-3">
          <DialogPrimitive.Title className="min-w-0 pt-1.5 text-[15px] font-semibold leading-snug sm:text-[17px]">
            {kennung}
          </DialogPrimitive.Title>
          <div className="-mr-2 flex shrink-0 gap-1">
            {media?.sound && (
              <button type="button" onClick={toggleSound} aria-label={soundOn ? "Ton ausschalten" : "Ton einschalten"} className={HEAD_BUTTON}>
                {soundOn ? <Volume2 className="h-6 w-6" /> : <VolumeX className="h-6 w-6" />}
              </button>
            )}
            <DialogPrimitive.Close aria-label="Schließen" className={HEAD_BUTTON}>
              <X className="h-6 w-6" />
            </DialogPrimitive.Close>
          </div>
        </div>
      </div>

      {/* Die Bühne: der Clip, so groß wie der Platz erlaubt. */}
      <div
        ref={buehne}
        onPointerDown={runter}
        onPointerMove={ziehen}
        onPointerUp={hoch}
        onPointerCancel={() => { zeiger.current = null; if (buehne.current) { buehne.current.style.transform = ""; buehne.current.style.opacity = ""; } }}
        className="flex min-h-0 flex-1 touch-none select-none items-center justify-center py-3 transition-[transform,opacity] duration-fluss ease-out-strong"
      >
        <div
          className="relative overflow-hidden rounded-2xl bg-black shadow-[0_40px_80px_-30px_rgba(0,0,0,0.8)]"
          style={{
            aspectRatio: String(ratio),
            // So breit wie möglich, aber nie höher als der Platz zwischen Kopf
            // und Fuß (rund 17 rem) — sonst schöbe ein Querformat-Clip auf
            // einem flachen Fenster die Knöpfe aus dem Bild.
            // Hochkant ist der Fuß nur eine Knopfzeile (rund 10 rem mit Kopf).
            width: `min(100%, 1240px, calc((100dvh - ${hochkant ? 10.5 : 17}rem) * ${ratio.toFixed(4)}))`,
          }}
        >
          {media?.kind === "video" ? (
            // One element for all clips, no `key`: Safari allows sound per
            // element, and a new one would start the second clip muted.
            <video
              ref={video}
              src={media.src}
              poster={media.poster ?? undefined}
              muted={!soundOn}
              playsInline
              preload="auto"
              onPlay={() => { setSpielt(true); setZuEnde(false); }}
              onPause={() => setSpielt(false)}
              onEnded={amEnde}
              aria-label={media.alt}
              className="absolute inset-0 h-full w-full object-contain"
            />
          ) : media ? (
            // eslint-disable-next-line @next/next/no-img-element -- statische Datei
            <img src={media.src} alt={media.alt} className="absolute inset-0 h-full w-full object-contain" />
          ) : null}

          {media?.kind === "video" && (
            <>
              {zwischen && i < n - 1 && (
                <Zwischenbild
                  gesehen={h} naechstes={folge[i + 1]} farbe={farbe} schmal={hochkant || telefon} flach={flach}
                  onWeiter={() => zeige(i + 1)} onNochmal={umschalten} onAusprobieren={onSchliessen}
                />
              )}
              {/* Steht der Clip (reduzierte Bewegung, angehalten, zu Ende),
                  sagt ein großer Knopf in der Mitte, wie es weitergeht. */}
              {!spielt && !zwischen && (
                <button
                  type="button"
                  onClick={umschalten}
                  aria-label={zuEnde ? "Noch einmal ansehen" : "Abspielen"}
                  className="absolute left-1/2 top-1/2 grid h-[72px] w-[72px] -translate-x-1/2 -translate-y-1/2 place-items-center rounded-full bg-white/[0.94] shadow-[0_10px_30px_-10px_rgba(0,0,0,0.5)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white focus-visible:ring-offset-2 focus-visible:ring-offset-black"
                >
                  {zuEnde
                    ? <RotateCcw className="h-7 w-7" style={{ color: farbe }} />
                    : <Play className="ml-1 h-8 w-8" style={{ color: farbe, fill: farbe }} />}
                </button>
              )}
              {!zwischen && <button
                type="button"
                onClick={umschalten}
                aria-label={spielt ? "Anhalten" : "Abspielen"}
                className="absolute bottom-2 left-2 grid h-8 w-8 place-items-center rounded-full bg-[hsl(212_55%_11%/0.7)] text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white sm:bottom-3 sm:left-3 sm:h-10 sm:w-10"
              >
                {spielt ? <Pause className="h-3.5 w-3.5 fill-current sm:h-4 sm:w-4" /> : <Play className="ml-0.5 h-3.5 w-3.5 fill-current sm:h-4 sm:w-4" />}
              </button>}
            </>
          )}
        </div>
      </div>

      {/* Fuß: was man sieht, und wohin es geht. */}
      <div className="mx-auto w-full max-w-[1240px]">
        <h3 className={cn("font-display text-[19px] font-bold leading-snug sm:text-[22px]", hochkant && "sr-only")}>{h.title}</h3>
        <DialogPrimitive.Description className={cn("mt-1 max-w-[76ch] text-[14.5px] leading-relaxed text-white/[0.86]", hochkant && "sr-only")}>
          {h.text}
        </DialogPrimitive.Description>
        {/* Schmal steht der Weg zum Feature allein in der ersten Zeile, Zurück
            und Weiter teilen sich die zweite: Drei Knöpfe nebeneinander
            brachen „Mein Viertel ausprobieren" auf 375 px in zwei Zeilen. */}
        <div className={cn("flex items-center justify-center gap-2.5 sm:mt-4 sm:flex-nowrap sm:gap-3.5", hochkant ? "flex-nowrap sm:mt-0" : "mt-3 flex-wrap")}>
          {!nebenbei && (
            <button
              type="button"
              onClick={zurueck}
              disabled={i === 0}
              aria-label={hochkant ? "Zurück" : undefined}
              className={cn(KNOPF_LEISE, hochkant ? "w-12 px-0 sm:px-0" : "order-2 flex-1 sm:order-none sm:flex-none")}
            >
              <ChevronLeft aria-hidden className="h-5 w-5" />
              {!hochkant && "Zurück"}
            </button>
          )}
          <Link
            href={h.url}
            onClick={onSchliessen}
            aria-label={kurzerKnopf ? h.action : undefined}
            className={cn("inline-flex min-h-12 min-w-0 items-center justify-center gap-2 rounded-full px-5 text-center text-[15px] font-bold text-white sm:order-none sm:basis-auto transition-[filter] duration-tipp maus:hover:brightness-110 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white focus-visible:ring-offset-2 focus-visible:ring-offset-black sm:flex-none sm:px-7 sm:text-[17px]",
              hochkant ? "flex-1 px-3" : "order-1 basis-full")}
            style={{ backgroundColor: farbe }}
          >
            {/* Hochkant teilt er sich die Zeile mit zwei runden Knöpfen —
                „Mein Viertel ausprobieren" brach dort auf zwei Zeilen. Der
                Titel steht ohnehin im Kopf. */}
            {kurzerKnopf ? "Ausprobieren" : h.action}
            <ArrowRight aria-hidden className="h-4 w-4 shrink-0" />
          </Link>
          <button
            type="button"
            onClick={weiter}
            aria-label={hochkant && !letzte ? "Weiter" : undefined}
            className={cn(KNOPF_LEISE, hochkant ? (letzte ? "px-4" : "w-12 px-0 sm:px-0") : "order-3 flex-1 sm:order-none sm:flex-none")}
          >
            {(!hochkant || letzte) && (letzte ? "Fertig" : "Weiter")}
            {!letzte && <ChevronRight aria-hidden className="h-5 w-5" />}
          </button>
        </div>
      </div>
    </div>
  );
}

/** Die Tafel zwischen zwei Clips: was man gerade gesehen hat, der Weg dorthin
 *  und was als Nächstes kommt — mit einem Balken, der zeigt, wann.
 *
 *  Der Balken läuft über eine CSS-Animation (nur `transform`), deren Ende den
 *  Wechsel auslöst; angehalten wird sie über `animation-play-state`, solange
 *  die Maus auf „Ausprobieren" oder „Nochmal ansehen" liegt oder einer der
 *  beiden den Fokus hat — wer gerade dorthin will, dem soll der Clip nicht
 *  unter dem Zeiger wechseln. Bewusst nicht die ganze Tafel: Die Maus ruht
 *  am Schreibtisch oft dort, wo man auf „Abspielen" geklickt hat, und der
 *  Balken stünde dann für immer still. */
function Zwischenbild({ gesehen, naechstes, farbe, schmal, flach, onWeiter, onNochmal, onAusprobieren }: {
  gesehen: Highlight; naechstes: Highlight; farbe: string; schmal: boolean;
  /** Little height: the two ways on side by side, without the title above. */
  flach: boolean;
  onWeiter: () => void; onNochmal: () => void; onAusprobieren: () => void;
}) {
  const [halt, setHalt] = useState(false);
  const weiterKnopf = useRef<HTMLButtonElement>(null);
  // Der Fokus geht auf „Als Nächstes" — Leertaste/Enter setzen die Story
  // fort, Tab erreicht „Ausprobieren".
  useEffect(() => { weiterKnopf.current?.focus({ preventScroll: true }); }, []);
  const anhalten = {
    onFocus: () => setHalt(true),
    onBlur: () => setHalt(false),
    // Only a mouse that moves holds the bar. The board appears under a resting
    // one — on 1280 px the play button of the first tile lies exactly where
    // „Ausprobieren“ comes up — and the browser reports that as entering.
    onPointerMove: (e: React.PointerEvent) => {
      if (e.pointerType === "mouse" && (e.movementX !== 0 || e.movementY !== 0)) setHalt(true);
    },
    onPointerLeave: (e: React.PointerEvent) => { if (e.pointerType === "mouse") setHalt(false); },
  };
  return (
    <div
      role="group"
      aria-label={`${gesehen.title} ist zu Ende`}
      className="absolute inset-0 flex flex-col items-center justify-center gap-4 p-5 text-center backdrop-blur-sm animate-in fade-in-0 duration-buehne"
      // Nachtblau wie der Spieler: Das letzte Bild eines Clips ist meist eine
      // helle Seite, und darauf trügen die weißen Knöpfe nicht.
      style={{ backgroundColor: "hsl(213 50% 7% / 0.86)" }}
    >
      <div className={cn("max-w-md", flach && "sr-only")}>
        <p className="font-mono text-[11px] font-semibold uppercase tracking-[0.12em] text-white/70">Das war</p>
        <p className="mt-1 font-display text-[19px] font-bold leading-snug text-white sm:text-[22px]">{gesehen.title}</p>
      </div>
      <div className={cn("w-full max-w-md items-stretch gap-2.5", flach ? "grid grid-cols-2" : "flex flex-col", !schmal && "sm:max-w-lg")}>
        <Link
          href={gesehen.url}
          onClick={onAusprobieren}
          {...anhalten}
          className="inline-flex min-h-12 items-center justify-center gap-2 rounded-[28px] px-5 text-[16px] font-bold leading-tight text-white transition-[filter] duration-tipp maus:hover:brightness-110 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white focus-visible:ring-offset-2 focus-visible:ring-offset-black"
          style={{ backgroundColor: farbe }}
        >
          {gesehen.action}
          <ArrowRight aria-hidden className="h-4 w-4 shrink-0" />
        </Link>
        <button
          ref={weiterKnopf}
          type="button"
          onClick={onWeiter}
          aria-label={`Als Nächstes: ${naechstes.title}`}
          className="relative inline-flex min-h-14 items-center justify-center gap-2 overflow-hidden rounded-[28px] bg-white/[0.14] px-5 py-2 text-white transition-colors duration-tipp maus:hover:bg-white/[0.22] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white"
        >
          {/* Der Balken: läuft einmal durch und löst dann den Wechsel aus. */}
          <span
            aria-hidden
            onAnimationEnd={onWeiter}
            className="absolute inset-y-0 left-0 w-full origin-left bg-white/[0.16] motion-reduce:hidden"
            style={{
              animation: `zwischenbild-lauf ${ZWISCHENBILD_SEKUNDEN}s linear forwards`,
              animationPlayState: halt ? "paused" : "running",
            }}
          />
          {/* Zweizeilig: „Als Nächstes: Mein Viertel" lief auf 375 px in
              eine Ellipse — gerade der Titel ist hier die Nachricht. */}
          <span className="relative flex min-w-0 flex-col items-center leading-tight">
            <span className="text-[11px] font-semibold uppercase tracking-[0.1em] text-white/70">Als Nächstes</span>
            <span className="line-clamp-2 text-[15px] font-semibold">{naechstes.title}</span>
          </span>
          <ChevronRight aria-hidden className="relative h-5 w-5 shrink-0" />
        </button>
        <button
          type="button"
          onClick={onNochmal}
          {...anhalten}
          className={cn("inline-flex min-h-11 items-center justify-center gap-1.5 rounded-full px-4 text-[14px] font-medium text-white/80 transition-colors duration-tipp maus:hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white", flach && "col-span-2")}
        >
          <RotateCcw aria-hidden className="h-4 w-4" /> Nochmal ansehen
        </button>
      </div>
    </div>
  );
}

const HEAD_BUTTON =
  "grid h-11 w-11 shrink-0 place-items-center rounded-full text-white transition-colors duration-tipp maus:hover:bg-white/10 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white";

const KNOPF_LEISE =
  "inline-flex min-h-12 shrink-0 items-center justify-center gap-1 rounded-full bg-white/[0.14] px-4 text-[15px] font-semibold text-white transition-colors duration-tipp maus:hover:bg-white/[0.22] disabled:opacity-40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white sm:px-6 sm:text-[17px]";
