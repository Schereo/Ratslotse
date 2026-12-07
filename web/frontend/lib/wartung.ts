/**
 * Die Wartungsseite (seit 12/2026).
 *
 * **Wann.** Der Prod-Deploy legt `data/.release-maintenance` an, BEVOR er neuen
 * Code überträgt, und nimmt die Marke erst nach Migration und Vorprobe weg
 * (`kern/maintenance.py`, `.github/workflows/deploy.yml`). Solange sie steht,
 * verweigert die API jeden Datenbankzugriff. Gemessen waren das am 07.12.2026
 * rund zwei Minuten je Deploy. Bis dahin sah man in dieser Zeit leere Seiten
 * und „Da ist etwas schiefgegangen". Jetzt sieht man diese Seite.
 *
 * **Dieselbe Marke wie die API.** Das Frontend liest keine eigene Einstellung,
 * sondern die Datei, die auch die Datenbank sperrt. Seite und API sagen also
 * dasselbe, und ein abgebrochener Deploy, der die Marke stehen lässt, zeigt
 * ehrlich „Wartung" statt kaputter Seiten.
 *
 * **Was hier NICHT durchläuft.** `/api/*` gehört nicht in den Proxy: Dort puffert
 * Next jeden Anfragekörper (`proxyClientMaxBodySize`, 10 MB). Die API sagt die
 * Wartung selbst an (503 mit `wartung: true`, web/backend/app/main.py), und
 * eine schon offene Seite lädt daraufhin neu (`lib/api.ts`). Dateien (Skripte,
 * Bilder, Lotti) gehen ebenfalls vorbei, die liefert Next ohne Backend aus.
 */
import { existsSync } from "node:fs";
import path from "node:path";
import { NextResponse, type NextRequest } from "next/server";

/** Die Units starten das Frontend in `web/frontend`; die Marke legt der Deploy
 *  in `~/app/data` an, neben die Datenbanken. */
export const WARTUNGSMARKE = path.resolve(process.cwd(), "..", "..", "data", ".release-maintenance");

/** Ein `stat` je Seitenaufruf, gemessen wenige Mikrosekunden. Ein Zwischenspeicher
 *  wäre billiger, hielte die Seite aber noch nach dem Ende der Wartung fest. */
export function wartungAktiv(marke: string = WARTUNGSMARKE): boolean {
  return existsSync(marke);
}

/** Eine Seite, keine Datei und nicht die API. Nur Seiten bekommen die Wartungsseite. */
export function istSeite(pfad: string): boolean {
  return !pfad.startsWith("/api/") && !pfad.startsWith("/_next/") && !/\.[^/]+$/.test(pfad);
}

const KOPF = { "Retry-After": "30", "Cache-Control": "no-store" } as const;

/** Die Antwort während der Wartung, sonst `null`. 503 statt 200: Suchmaschinen
 *  behalten dann ihren Index und kommen später wieder. */
export function wartungsAntwort(req: NextRequest, aktiv: boolean = wartungAktiv()): NextResponse | null {
  if (!aktiv || !istSeite(req.nextUrl.pathname)) return null;
  if (req.method !== "GET" && req.method !== "HEAD") {
    return new NextResponse("Ratslotse wird gerade gewartet. In ein, zwei Minuten geht es weiter.\n", {
      status: 503, headers: { ...KOPF, "Content-Type": "text/plain; charset=utf-8" },
    });
  }
  return new NextResponse(req.method === "HEAD" ? null : WARTUNGSSEITE, {
    status: 503, headers: { ...KOPF, "Content-Type": "text/html; charset=utf-8" },
  });
}

/* Die Seite steht für sich: Während der Wartung kann sie nichts vom Backend
 * holen, und die Schriften des Builds liegen unter Namen mit Prüfsumme. Farben,
 * Abstände und Ton stammen aus DESIGNSPRACHE.md. Inter und Bricolage gelten,
 * wo sie installiert sind, sonst die Systemschrift. Lotti und das Logo kommen
 * aus `public/`, die gehen am Proxy vorbei.
 *
 * Das Skript fragt `/api/health`. Das antwortet erst wieder mit 200, wenn die
 * Marke weg ist UND die API läuft. Dann lädt die Seite neu, und man steht
 * wieder dort, wo man hinwollte. */
const WELLEN = (farbe: string, deckkraft: string) =>
  `url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='120' height='24' viewBox='0 0 120 24'%3E%3Cpath d='M0 12c10-8 20-8 30 0s20 8 30 0 20-8 30 0 20 8 30 0' fill='none' stroke='%23${farbe}' stroke-opacity='${deckkraft}' stroke-width='2'/%3E%3C/svg%3E")`;

export const WARTUNGSSEITE = `<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Kurze Wartung · Ratslotse</title>
<link rel="icon" href="/icon-192.png">
<meta name="theme-color" media="(prefers-color-scheme: light)" content="#ffffff">
<meta name="theme-color" media="(prefers-color-scheme: dark)" content="#101b28">
<script>
  try {
    var t = localStorage.getItem("theme");
    if (t === "dark" || t === "light") document.documentElement.setAttribute("data-theme", t);
  } catch (e) {}
</script>
<style>
  :root {
    --seite: hsl(204 45% 97.5%);
    --karte: #fff;
    --rahmen: hsl(208 32% 89%);
    --text: hsl(212 55% 11%);
    --gedaempft: hsl(207 18% 38.5%);
    --primaer: hsl(205 92% 34%);
    --auf-primaer: #fff;
    --wellen: ${WELLEN("0764a6", "0.07")};
    color-scheme: light;
  }
  @media (prefers-color-scheme: dark) {
    :root:not([data-theme="light"]) {
      --seite: hsl(213 50% 7%);
      --karte: hsl(212 42% 11%);
      --rahmen: hsl(211 36% 17%);
      --text: hsl(204 40% 96%);
      --gedaempft: hsl(206 23% 72.5%);
      --primaer: hsl(202 90% 60%);
      --auf-primaer: hsl(213 50% 7%);
      --wellen: ${WELLEN("3db1f5", "0.08")};
      color-scheme: dark;
    }
  }
  :root[data-theme="dark"] {
    --seite: hsl(213 50% 7%);
    --karte: hsl(212 42% 11%);
    --rahmen: hsl(211 36% 17%);
    --text: hsl(204 40% 96%);
    --gedaempft: hsl(206 23% 72.5%);
    --primaer: hsl(202 90% 60%);
    --auf-primaer: hsl(213 50% 7%);
    --wellen: ${WELLEN("3db1f5", "0.08")};
    color-scheme: dark;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; min-height: 100vh; min-height: 100dvh;
    display: flex; align-items: center; justify-content: center;
    padding: 24px 16px;
    background: var(--seite) var(--wellen);
    color: var(--text);
    font: 400 16px/1.6 Inter, ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
    -webkit-font-smoothing: antialiased;
  }
  main {
    width: 100%; max-width: 440px; text-align: center;
    background: var(--karte); border: 1px solid var(--rahmen); border-radius: 18px;
    box-shadow: 0 1px 2px rgba(0,0,0,0.04);
    padding: 28px 24px 26px;
  }
  .figur { display: block; width: 144px; height: 144px; margin: 0 auto 6px; }
  .figur img { width: 144px; height: 144px; }
  .marke {
    display: inline-flex; align-items: center; gap: 8px; margin: 0 0 10px;
    font: 500 12px/1.4 "IBM Plex Mono", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    letter-spacing: 0.07em; text-transform: uppercase; color: var(--gedaempft);
  }
  .marke img { width: 18px; height: 18px; border-radius: 4px; }
  h1 {
    margin: 0 0 8px;
    font: 700 24px/1.25 "Bricolage Grotesque", Inter, ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif;
    letter-spacing: -0.01em; text-wrap: balance;
  }
  p { margin: 0 auto; max-width: 34ch; color: var(--gedaempft); font-size: 15px; }
  .stand { margin: 16px auto 0; max-width: 36ch; font-size: 14px; color: var(--gedaempft); }
  .puls {
    display: inline-block; vertical-align: 1px; margin-right: 8px;
    width: 8px; height: 8px; border-radius: 50%; background: var(--primaer);
    animation: puls 1.6s ease-in-out infinite;
  }
  @keyframes puls { 0%, 100% { opacity: 1; } 50% { opacity: 0.35; } }
  @media (prefers-reduced-motion: reduce) { .puls { animation: none; } }
  button {
    margin-top: 20px; min-height: 40px; padding: 0 18px; border: 0; border-radius: 10px;
    background: var(--primaer); color: var(--auf-primaer);
    font-family: inherit; font-size: 15px; font-weight: 600; line-height: 1; cursor: pointer;
  }
  button:hover { filter: brightness(1.06); }
  button:focus-visible { outline: 2px solid var(--primaer); outline-offset: 3px; }
</style>
</head>
<body>
<main>
  <div class="figur">
    <lotti-figur quelle="/lotti/" groesse="144" regung="wartet"></lotti-figur>
    <noscript><img src="/lotti/standbild-wartet.png" alt=""></noscript>
  </div>
  <p class="marke"><img src="/logo-mark.png" alt="">Ratslotse · Kurze Wartung</p>
  <h1>Ratslotse wird gerade gewartet</h1>
  <p>Wir spielen eine neue Version ein. Das dauert meist nur ein, zwei Minuten.</p>
  <div class="stand" role="status" aria-live="polite"><span class="puls" aria-hidden="true"></span><span id="stand">Sobald alles wieder läuft, lädt diese Seite von selbst neu.</span></div>
  <div><button type="button" onclick="location.reload()">Jetzt neu laden</button></div>
</main>
<script type="module" src="/lotti/lotti-figur.js"></script>
<script>
  (function () {
    // Eigenständige Seite: Den API-Wrapper (lib/api.ts) gibt es hier nicht,
    // und mehr als „antwortet die API?" braucht sie nicht.
    var gesund = "/api/health";
    var stand = document.getElementById("stand");
    var runde = 0;
    function weiter() { runde++; setTimeout(pruefen, Math.min(5000 + runde * 1000, 15000)); }
    function pruefen() {
      fetch(gesund, { cache: "no-store" }).then(function (r) {
        if (!r.ok) return weiter();
        stand.textContent = "Wieder da – die Seite lädt neu …";
        location.reload();
      }, weiter);
    }
    setTimeout(pruefen, 5000);
  })();
</script>
</body>
</html>
`;
