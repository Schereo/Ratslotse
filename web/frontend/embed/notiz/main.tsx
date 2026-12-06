/* Entry of the app's embedded shared notes (`bridge.ts` says why it exists,
   `build.mjs` how it becomes one page). */

import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import type { Offen } from "@/components/notiz/notiz-schloss";
import { embedConfig, emit } from "./bridge";
import { beitreten } from "./einladung";
import { Panel } from "./panel";

function farbschema(dark: boolean) {
  document.documentElement.classList.toggle("dark", dark);
  document.documentElement.style.colorScheme = dark ? "dark" : "light";
}

/** The web view has no share sheet of its own, and the clipboard wants a
 *  gesture the app sees better. Both go to the app. */
function teilenUeberDieApp() {
  const nav = navigator as Navigator & { share?: unknown };
  Object.defineProperty(nav, "share", {
    configurable: true,
    value: (data: { url?: string }) => {
      if (data.url) emit({ type: "share", url: data.url });
      return Promise.resolve();
    },
  });
  if (nav.clipboard) {
    Object.defineProperty(nav.clipboard, "writeText", {
      configurable: true,
      value: (text: string) => {
        emit({ type: "copy", text });
        return Promise.resolve();
      },
    });
  }
}

async function start() {
  const cfg = embedConfig();
  farbschema(cfg.dark);
  window.ratslotseTheme = farbschema;
  teilenUeberDieApp();

  // Der Datenschlüssel: einmal als NICHT exportierbarer Schlüssel, dann weg
  // aus der Konfiguration — so wie im Web (`lib/notizen.ts`).
  const raw = Uint8Array.from(atob(cfg.dk), (c) => c.charCodeAt(0));
  const dk = await crypto.subtle.importKey("raw", raw, { name: "AES-GCM" }, false, ["encrypt", "decrypt"]);
  raw.fill(0);
  cfg.dk = "";
  const o: Offen = { owner: cfg.me.id, dk, keyVersion: cfg.keyVersion };

  // Eine Einladung zeichnet die App selbst; hier nur der Schritt mit dem Schlüssel.
  if (cfg.mode === "invite") {
    emit({ type: "ready" });
    await beitreten(o, cfg.invite ?? {});
    return;
  }

  const root = document.getElementById("root");
  if (!root || !cfg.target) return;
  createRoot(root).render(
    <StrictMode>
      <main className="p-4 pb-10">
        <Panel o={o} cfg={cfg} target={cfg.target} />
      </main>
    </StrictMode>,
  );
  emit({ type: "ready" });
}

void start().catch((e) => {
  const message = e instanceof Error && e.message ? e.message : "Das hat nicht geklappt.";
  emit({ type: "failed", message });
  const root = document.getElementById("root");
  if (root) root.textContent = message;
});
