#!/usr/bin/env node
/**
 * Startet `slots` isolierte Playwright-Läufe parallel auf einem Runner.
 *
 *     node tests/run-e2e-shard.mjs <shard> <shards> [slots]
 *
 * Jede Instanz bekommt:
 * - einen eigenen Teil-Shard aus `planShards(files, durations, shards * slots)`
 * - eigene Ports (`E2E_PORT=3000+k`, `E2E_API_PORT=8001+k`)
 * - einen eigenen Hardlink-Klon von `.next` (`.next-e2e-slot-<k>`) mit
 *   angepasster `routes-manifest.json` (zuerst `unlinkSync`, damit die
 *   Originaldatei im Hardlink unberührt bleibt!)
 * - eigene Auth-, Report- und Ergebnisordner
 *
 * Die Ausgaben werden je Slot gepuffert und erst nach Abschluss sauber
 * nacheinander ausgegeben, damit `scripts/e2e_durations.py` jede Zeile
 * fehlerfrei parsen kann.
 */
import { spawn, spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { planShards } from "./shard-specs.mjs";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const FRONTEND = path.resolve(HERE, "..");
const SPEC_DIR = path.join(HERE, "e2e");
const DURATIONS_FILE = path.join(HERE, "e2e-durations.json");
const BASE_BUILD_DIR = path.join(FRONTEND, ".next");
const BUILD_BACKEND_URL = "http://127.0.0.1:8001";

function positiveInt(raw, what) {
  const n = Number(raw);
  if (!Number.isInteger(n) || n < 1) {
    console.error(`${what} muss eine ganze Zahl ab 1 sein, nicht „${raw}".`);
    process.exit(1);
  }
  return n;
}

function specFiles() {
  return fs.readdirSync(SPEC_DIR).filter((f) => f.endsWith(".spec.ts")).sort();
}

function readDurations() {
  try {
    return JSON.parse(fs.readFileSync(DURATIONS_FILE, "utf8")).seconds ?? {};
  } catch {
    return {};
  }
}

function cloneBuild(slotDir, apiPort) {
  fs.rmSync(slotDir, { recursive: true, force: true });
  const cpArgs = process.platform === "linux"
    ? ["-al", BASE_BUILD_DIR, slotDir]
    : process.platform === "darwin"
      ? ["-cR", BASE_BUILD_DIR, slotDir]
      : ["-R", BASE_BUILD_DIR, slotDir];
  let res = spawnSync("cp", cpArgs, { stdio: "pipe" });
  if (res.status !== 0 && process.platform === "darwin") {
    fs.rmSync(slotDir, { recursive: true, force: true });
    res = spawnSync("cp", ["-R", BASE_BUILD_DIR, slotDir], { stdio: "pipe" });
  }
  if (res.status !== 0) {
    throw new Error(`cp ${cpArgs.join(" ")} failed: ${res.stderr.toString()}`);
  }

  const targetUrl = `http://127.0.0.1:${apiPort}`;
  if (targetUrl === BUILD_BACKEND_URL) return;

  // Zuerst unlink, damit wir bei Hardlinks nicht die geteilte Originaldatei überschreiben.
  for (const rel of ["routes-manifest.json", "required-server-files.json", "required-server-files.js"]) {
    const filePath = path.join(slotDir, rel);
    if (!fs.existsSync(filePath)) continue;
    const raw = fs.readFileSync(filePath, "utf8");
    if (!raw.includes(BUILD_BACKEND_URL)) continue;
    const updated = raw.replaceAll(BUILD_BACKEND_URL, targetUrl);
    fs.unlinkSync(filePath);
    fs.writeFileSync(filePath, updated, "utf8");
  }
}

function runSlot({ slotIndex, subShard, totalSubShards, specs, basePort, baseApiPort }) {
  return new Promise((resolve) => {
    const port = basePort + slotIndex;
    const apiPort = baseApiPort + slotIndex;
    const nextDirName = `.next-e2e-slot-${slotIndex}`;
    const slotBuildDir = path.join(FRONTEND, nextDirName);
    const authDir = path.join(HERE, "e2e", `.auth-slot-${slotIndex}`);
    const outputDir = `test-results-slot-${slotIndex}`;
    const reportDir = `playwright-report-slot-${slotIndex}`;

    if (specs.length === 0) {
      resolve({
        slotIndex, subShard, totalSubShards, specs, code: 0,
        output: `Slot ${slotIndex} (Teil ${subShard}/${totalSubShards}): keine Dateien.\n`,
        slotBuildDir,
      });
      return;
    }

    cloneBuild(slotBuildDir, apiPort);
    const args = ["playwright", "test", ...specs.map((f) => `tests/e2e/${f}`)];
    const env = {
      ...process.env,
      E2E_USE_PROD_SERVER: "1",
      E2E_PORT: String(port),
      E2E_API_PORT: String(apiPort),
      RATSLOTSE_NEXT_DIR: nextDirName,
      E2E_AUTH_DIR: authDir,
      E2E_OUTPUT_DIR: outputDir,
      E2E_REPORT_DIR: reportDir,
      // Two slots writing the same transpiled helper at once left one of them
      // half a file: "zustandsDatei is not a function" (30.12.2026).
      PWTEST_CACHE_DIR: path.join(os.tmpdir(), `playwright-cache-slot-${slotIndex}`),
    };

    const chunks = [];
    const child = spawn("npx", args, { cwd: FRONTEND, env, stdio: ["ignore", "pipe", "pipe"] });
    child.stdout.on("data", (d) => chunks.push(d));
    child.stderr.on("data", (d) => chunks.push(d));
    child.on("close", (code) => {
      resolve({
        slotIndex,
        subShard,
        totalSubShards,
        specs,
        code: code ?? 1,
        output: Buffer.concat(chunks).toString("utf8"),
        slotBuildDir,
      });
    });
    child.on("error", (err) => {
      resolve({
        slotIndex,
        subShard,
        totalSubShards,
        specs,
        code: 1,
        output: `Fehler beim Start von Slot ${slotIndex}: ${err.message}\n`,
        slotBuildDir,
      });
    });
  });
}

async function main() {
  const args = process.argv.slice(2);
  const shard = positiveInt(args[0], "Der Teil");
  const shards = positiveInt(args[1], "Die Zahl der Teile");
  const slots = args[2] !== undefined ? positiveInt(args[2], "Die Zahl der Slots") : 3;
  if (shard > shards) {
    console.error(`Teil ${shard} gibt es bei ${shards} Teilen nicht.`);
    process.exit(1);
  }
  if (!fs.existsSync(BASE_BUILD_DIR)) {
    console.error(`Vorab gebauter Next-Build fehlt unter ${BASE_BUILD_DIR}.`);
    process.exit(1);
  }

  const basePort = Number(process.env.E2E_PORT || 3000);
  const baseApiPort = Number(process.env.E2E_API_PORT || 8001);
  const totalSubShards = shards * slots;
  const plan = planShards(specFiles(), readDurations(), totalSubShards);

  const slotConfigs = [];
  for (let k = 0; k < slots; k++) {
    // Schlangenverteilung: paart schwerere mit leichteren Teil-Shards je Runner.
    const subShard = k % 2 === 0
      ? k * shards + shard
      : (k + 1) * shards - shard + 1;
    const { files } = plan[subShard - 1];
    slotConfigs.push({ slotIndex: k, subShard, totalSubShards, specs: files, basePort, baseApiPort });
  }

  const nonEmpty = slotConfigs.filter((s) => s.specs.length > 0);
  if (nonEmpty.length === 0) {
    console.error(`Runner ${shard}/${shards} ist komplett leer — Matrix/Slots zu groß.`);
    process.exit(1);
  }

  const startedAt = Date.now();
  let results = [];
  try {
    results = await Promise.all(slotConfigs.map((cfg) => runSlot(cfg)));
  } finally {
    for (const cfg of slotConfigs) {
      fs.rmSync(path.join(FRONTEND, `.next-e2e-slot-${cfg.slotIndex}`), { recursive: true, force: true });
    }
  }

  let failed = false;
  for (const res of results) {
    const label = res.code === 0 ? "OK" : `FEHLER (exit ${res.code})`;
    console.log(
      `\n=== Slot ${res.slotIndex} — Teil ${res.subShard}/${res.totalSubShards} (${res.specs.length} Dateien) [${label}] ===`,
    );
    if (res.specs.length) console.log(`Specs: ${res.specs.map((f) => `tests/e2e/${f}`).join(" ")}`);
    process.stdout.write(res.output);
    if (!res.output.endsWith("\n")) process.stdout.write("\n");
    if (res.code !== 0) failed = true;
  }

  const elapsed = ((Date.now() - startedAt) / 1000).toFixed(1);
  console.log(`\nRunner ${shard}/${shards} (${slots} Slots) fertig in ${elapsed}s.`);
  process.exit(failed ? 1 : 0);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
