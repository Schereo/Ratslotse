// Builds the app's embedded shared notes into ONE self-contained page:
//   ios/Resources/shared-note.html   (CSS and JS inline — the app loads it
//                                     with the server's address as origin,
//                                     so nothing may come from the network)
//   embed/notiz/bundle.lock.json     (what went in, with hashes)
//
//   npm run embed:notiz
//
// Why a lock: the page is generated from the web's own components
// (`shared-note.tsx`, `lib/shared-note-*.ts`, TipTap, Yjs). Whoever changes
// one of them without rebuilding ships the app with the old code — and
// nothing would notice. `tests/test_embed_notiz.py` recomputes the hashes and
// names this command when they drift.
//
// Three modules are swapped for the app (`shims/`): `@/lib/api` and
// `@/lib/page-image` go through the app, which holds the token;
// `next/dynamic` has no Next around it.

import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import * as esbuild from "esbuild";

const hier = path.dirname(fileURLToPath(import.meta.url));
const frontend = path.resolve(hier, "../..");
const repo = path.resolve(frontend, "../..");
const ziel = path.join(repo, "ios/Resources/shared-note.html");
const lock = path.join(hier, "bundle.lock.json");

const SHIMS = {
  "@/lib/api": "shims/api.ts",
  "@/lib/page-image": "shims/page-image.ts",
  "next/dynamic": "shims/next-dynamic.tsx",
};

const tauschen = {
  name: "app-shims",
  setup(build) {
    const filter = new RegExp(`^(${Object.keys(SHIMS).map((k) => k.replace(/[/@]/g, "\\$&")).join("|")})$`);
    build.onResolve({ filter }, (args) => ({ path: path.join(hier, SHIMS[args.path]) }));
  },
};

const ergebnis = await esbuild.build({
  absWorkingDir: frontend,
  entryPoints: [path.join(hier, "main.tsx")],
  bundle: true,
  format: "iife",
  platform: "browser",
  target: ["safari17"],
  jsx: "automatic",
  minify: true,
  legalComments: "none",
  write: false,
  metafile: true,
  tsconfig: path.join(frontend, "tsconfig.json"),
  define: { "process.env.NODE_ENV": '"production"' },
  // Ein paar Module fragen Umgebungswerte von Next ab; ohne Next gibt es
  // `process` nicht.
  banner: { js: 'var process={env:{NODE_ENV:"production"}};' },
  plugins: [tauschen],
  logLevel: "warning",
});

const js = ergebnis.outputFiles[0].text;
const eingaben = Object.keys(ergebnis.metafile.inputs)
  .filter((p) => !p.includes("node_modules"))
  .map((p) => path.relative(repo, path.resolve(frontend, p)))
  .sort();

// Tailwind nur über die Klassen, die im Paket wirklich vorkommen.
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "embed-notiz-"));
const cssDatei = path.join(tmp, "embed.css");
const inhalt = [...eingaben.map((p) => path.join(repo, p)), fileURLToPath(import.meta.url)].join(",");
execFileSync(path.join(frontend, "node_modules/.bin/tailwindcss"), [
  "-c", path.join(frontend, "tailwind.config.ts"),
  "-i", path.join(frontend, "app/globals.css"),
  "-o", cssDatei, "--minify", "--content", inhalt,
], { cwd: frontend, stdio: ["ignore", "ignore", "inherit"] });
const css = fs.readFileSync(cssDatei, "utf8");
fs.rmSync(tmp, { recursive: true, force: true });

// Ohne next/font: die Schrift des Systems, wie die übrige App sie umgibt.
const schrift = ":root{--font-inter:-apple-system,BlinkMacSystemFont,system-ui,sans-serif;"
  + "--font-display:-apple-system,BlinkMacSystemFont,system-ui,sans-serif}"
  + "html,body{-webkit-text-size-adjust:100%;-webkit-tap-highlight-color:transparent}";

// `</script` im Code würde das Inline-Skript vorzeitig schließen.
const sicher = js.replace(/<\/script/gi, "<\\/script");

const html = `<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>Gemeinsame Notiz</title>
<style>${css}${schrift}</style>
</head>
<body class="bg-card text-foreground antialiased">
<div id="root"></div>
<script>${sicher}</script>
</body>
</html>
`;
fs.writeFileSync(ziel, html);

// Die Pakete, die wirklich im Bündel stecken, mit ihrer Version — nicht die
// ganze package-lock.json: Ein Update von Playwright soll nicht verlangen,
// die Notizen der App neu zu bauen, eines von Yjs oder TipTap schon.
const pakete = {};
for (const p of Object.keys(ergebnis.metafile.inputs)) {
  // Der innerste Paketordner: `node_modules/a/node_modules/@b/c/…` → genau
  // der Schlüssel, unter dem package-lock.json das Paket führt.
  const m = p.match(/^(?:.*\/)?(node_modules\/(?:.*\/node_modules\/)?(?:@[^/]+\/)?[^/]+)\//);
  if (!m || pakete[m[1]]) continue;
  pakete[m[1]] = JSON.parse(fs.readFileSync(path.resolve(frontend, m[1], "package.json"), "utf8")).version;
}

const hash = (datei) => createHash("sha256").update(fs.readFileSync(path.join(repo, datei))).digest("hex");
const fest = [
  "web/frontend/tailwind.config.ts",
  "web/frontend/app/globals.css",
  "web/frontend/embed/notiz/build.mjs",
];
const alle = [...new Set([...eingaben, ...fest])].sort();
fs.writeFileSync(lock, JSON.stringify({
  output: path.relative(repo, ziel),
  output_sha256: createHash("sha256").update(html).digest("hex"),
  inputs: Object.fromEntries(alle.map((p) => [p, hash(p)])),
  packages: Object.fromEntries(Object.entries(pakete).sort()),
}, null, 2) + "\n");

console.log(`${path.relative(repo, ziel)}: ${(html.length / 1024).toFixed(0)} KB, ${eingaben.length} eigene Module`);
