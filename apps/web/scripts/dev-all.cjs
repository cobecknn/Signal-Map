const { spawn, spawnSync } = require("node:child_process");
const { existsSync } = require("node:fs");
const path = require("node:path");

const webDir = path.resolve(__dirname, "..");
const repoRoot = path.resolve(webDir, "../..");
const python = path.join(repoRoot, ".venv", process.platform === "win32" ? "Scripts" : "bin", process.platform === "win32" ? "python.exe" : "python");
const nextBin = require.resolve("next/dist/bin/next");
const apiPort = process.env.SIGNALMAP_API_PORT ?? "8010";
const host = process.env.SIGNALMAP_HOST ?? "127.0.0.1";
const childEnv = {
  ...process.env,
  SIGNALMAP_SNAPSHOT_MODE: process.env.SIGNALMAP_SNAPSHOT_MODE ?? "false",
  SIGNALMAP_API_URL: process.env.SIGNALMAP_API_URL ?? `http://${host}:${apiPort}`,
};
const children = [];
let shuttingDown = false;

function shutdown(code) {
  if (shuttingDown) return;
  shuttingDown = true;
  for (const child of children) {
    if (!child.pid || child.exitCode !== null || child.killed) continue;
    if (process.platform === "win32") {
      // Next.js starts workers; terminate the whole tree so the port is released.
      spawnSync("taskkill", ["/pid", String(child.pid), "/T", "/F"], { stdio: "ignore" });
    } else {
      child.kill("SIGTERM");
    }
  }
  process.exit(code);
}

function start(label, executable, args, cwd) {
  const child = spawn(executable, args, {
    cwd,
    env: childEnv,
    stdio: "inherit",
  });
  child.on("error", (error) => {
    console.error(`[${label}] failed to start:`, error.message);
    shutdown(1);
  });
  child.on("exit", (code, signal) => {
    if (!shuttingDown) {
      console.error(`[${label}] exited with ${signal ?? code ?? 0}`);
      shutdown(code ?? 1);
    }
  });
  children.push(child);
}

process.on("SIGINT", () => shutdown(0));
process.on("SIGTERM", () => shutdown(0));

if (!existsSync(python)) {
  console.error("Python environment missing. Create .venv and install requirements.txt first (see README.md).");
  process.exit(1);
}

start("api", python, ["-m", "uvicorn", "apps.api.main:app", "--host", host, "--port", apiPort], repoRoot);
start("web", process.execPath, [nextBin, "dev", "--hostname", host, "--port", "3000"], webDir);
