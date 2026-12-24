#!/usr/bin/env node
// Precompresses the static files of a Next build: next to every script and
// stylesheet under <build>/static it writes `<file>.br` (Brotli, quality 11)
// and `<file>.gz` (gzip, level 9).
//
//   node scripts/vorkomprimieren.mjs .next-build/static
//
// Why (12/2026): nginx on the VM serves /_next/static/ straight from disk
// (deploy/blaugruen/README.md, "Kompression") and picks the `.br` or `.gz`
// file the browser accepts. Brotli at quality 11 packs the scripts of
// /haushalt 18 % smaller than gzip, but takes about 5 s per MB: affordable
// once per build in the runner, not per request on the server. Compressing
// on the fly (quality 5) gains only 9 %.
//
// Only text formats; woff2 and png are compressed already. A variant that
// comes out no smaller than the file is not written, nginx then sends the
// file itself.

import { readdir, readFile, stat, writeFile } from "node:fs/promises";
import { join, extname } from "node:path";
import { availableParallelism } from "node:os";
import { promisify } from "node:util";
import { brotliCompress, gzip, constants } from "node:zlib";

const brotli = promisify(brotliCompress);
const gz = promisify(gzip);
const TEXT = new Set([".js", ".mjs", ".css", ".json", ".svg", ".txt", ".map"]);
// Below this size the saving is a few bytes and not worth a second file.
const MIN_BYTES = 512;

async function* files(dir) {
  for (const entry of await readdir(dir, { withFileTypes: true })) {
    const path = join(dir, entry.name);
    if (entry.isDirectory()) yield* files(path);
    else if (entry.isFile()) yield path;
  }
}

async function compress(path) {
  const data = await readFile(path);
  const [br, gzipped] = await Promise.all([
    brotli(data, {
      params: {
        [constants.BROTLI_PARAM_QUALITY]: 11,
        [constants.BROTLI_PARAM_MODE]: constants.BROTLI_MODE_TEXT,
        [constants.BROTLI_PARAM_SIZE_HINT]: data.length,
      },
    }),
    gz(data, { level: 9 }),
  ]);
  if (br.length < data.length) await writeFile(`${path}.br`, br);
  if (gzipped.length < data.length) await writeFile(`${path}.gz`, gzipped);
  return { raw: data.length, br: Math.min(br.length, data.length), gz: Math.min(gzipped.length, data.length) };
}

async function main() {
  const root = process.argv[2];
  if (!root) {
    console.error("Usage: vorkomprimieren.mjs <build>/static");
    process.exit(2);
  }
  if (!(await stat(root)).isDirectory()) throw new Error(`${root} is not a directory`);

  const queue = [];
  for await (const path of files(root)) {
    if (TEXT.has(extname(path)) && (await stat(path)).size >= MIN_BYTES) queue.push(path);
  }
  // zlib runs on the libuv pool; more parallel jobs than cores only queue up.
  const width = Math.max(1, availableParallelism());
  const sum = { files: 0, raw: 0, br: 0, gz: 0 };
  const start = Date.now();
  for (let i = 0; i < queue.length; i += width) {
    for (const r of await Promise.all(queue.slice(i, i + width).map(compress))) {
      sum.files += 1;
      sum.raw += r.raw;
      sum.br += r.br;
      sum.gz += r.gz;
    }
  }
  const kb = (n) => `${Math.round(n / 1024)} KB`;
  console.log(
    `Vorkomprimiert: ${sum.files} Dateien, ${kb(sum.raw)} → Brotli ${kb(sum.br)}, gzip ${kb(sum.gz)} ` +
      `(${((Date.now() - start) / 1000).toFixed(1)} s)`,
  );
  if (sum.files === 0) {
    // A build without a single script means the path is wrong, not that
    // there was nothing to do.
    console.error("FEHLER: keine Skripte oder Stylesheets gefunden.");
    process.exit(1);
  }
}

await main();
