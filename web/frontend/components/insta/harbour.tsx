"use client";

import { useEffect, useRef, useState } from "react";
import Image from "next/image";
import { cn } from "@/lib/utils";

/** Lotti on the boat, as in our films. The picture stands from the start; the
 *  film (no sound, four seconds) begins with it and takes over once it really
 *  plays: Lotti waves hello once and then stands still, nothing moves beside
 *  the text for good. With reduced motion or data saving it stays a picture.
 *  Both are full height on a laptop with a double-density screen: do not export
 *  the film below 1080×1920, its last frame stays on the page. */
export function Harbour({ className }: { className?: string }) {
  const film = useRef<HTMLVideoElement>(null);
  const [plays, setPlays] = useState(false);
  useEffect(() => {
    const el = film.current;
    const saving = (navigator as { connection?: { saveData?: boolean } }).connection?.saveData;
    if (!el || saving || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    el.src = "/insta/harbour.mp4";
    el.play().catch(() => {}); // Low-power mode: the picture stays.
  }, []);
  return (
    <div aria-hidden className={cn("absolute inset-0 overflow-hidden", className)}>
      <Image src="/insta/harbour.webp" alt="" fill preload sizes="(min-width: 1024px) 460px, 100vw" className="object-cover object-[50%_27%] lg:object-center" />
      <video ref={film} muted playsInline preload="none" tabIndex={-1} onPlaying={() => setPlays(true)}
        className={cn("absolute inset-0 h-full w-full object-cover object-[50%_27%] lg:object-center transition-opacity duration-buehne", plays ? "opacity-100" : "opacity-0")} />
    </div>
  );
}
