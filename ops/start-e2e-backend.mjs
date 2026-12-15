/** Disposable backend for Playwright. Never attaches to an existing business DB. */
import { spawn, spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const backend = join(root, "backend");
mkdirSync(join(backend, "data"), { recursive: true });
const directory = mkdtempSync(join(backend, "data", "e2e-"));
const stateDirectory = join(
  root,
  "frontend",
  "node_modules",
  ".cache",
  "mayaflow",
);
const stateFile = join(stateDirectory, "e2e-state.json");
const python = process.env.PYTHON_BINARY || "python";
const port = process.env.E2E_API_PORT || "8017";
const env = {
  ...process.env,
  ENVIRONMENT: "development",
  DATABASE_URL: `sqlite:///${join(directory, "browser.db")}`,
  PUBLIC_URL: "http://127.0.0.1:4173",
  API_URL: `http://127.0.0.1:${port}`,
  ALLOWED_ORIGINS: "http://127.0.0.1:4173,http://localhost:4173",
  TRUSTED_HOSTS: "127.0.0.1,localhost,testserver",
  COOKIE_SECURE: "false",
  REQUIRE_EMAIL_VERIFICATION: "true",
  ENABLE_DEMO_SEED: "true",
  DEMO_PASSWORD: "Browser-QA-only-2026!",
  UPLOAD_DIR: join(directory, "uploads"),
  DEV_OUTBOX_DIR: join(directory, "outbox"),
  REDIS_URL: "",
  SMTP_HOST: "",
  AI_API_KEY: "",
  NEWS_API_KEY: "",
  STRIPE_SECRET_KEY: "",
  STRIPE_WEBHOOK_SECRET: "",
  CHAPA_SECRET_KEY: "",
  CHAPA_WEBHOOK_SECRET: "",
};
let server;
let stopping = false;
const clean = () => {
  if (stopping) return;
  stopping = true;
  server?.kill("SIGTERM");
};
process.on("SIGTERM", clean);
process.on("SIGINT", clean);
for (const args of [
  ["-m", "alembic", "upgrade", "head"],
  ["-m", "app.cli", "seed-demo"],
]) {
  const result = spawnSync(python, args, {
    cwd: backend,
    env,
    encoding: "utf8",
  });
  if (result.status !== 0) {
    process.stderr.write(
      result.stderr ||
        result.error?.message ||
        "Backend initialization failed.",
    );
    rmSync(directory, { recursive: true, force: true });
    process.exit(1);
  }
}
console.log("Disposable MayaFlow browser database initialized.");
mkdirSync(stateDirectory, { recursive: true });
// Only disposable, local test settings are written. Never serialize the host environment.
const stateKeys = [
  "ENVIRONMENT",
  "DATABASE_URL",
  "PUBLIC_URL",
  "API_URL",
  "ALLOWED_ORIGINS",
  "TRUSTED_HOSTS",
  "COOKIE_SECURE",
  "REQUIRE_EMAIL_VERIFICATION",
  "UPLOAD_DIR",
  "DEV_OUTBOX_DIR",
  "REDIS_URL",
  "SMTP_HOST",
  "AI_API_KEY",
  "NEWS_API_KEY",
  "STRIPE_SECRET_KEY",
  "STRIPE_WEBHOOK_SECRET",
  "CHAPA_SECRET_KEY",
  "CHAPA_WEBHOOK_SECRET",
];
writeFileSync(
  stateFile,
  JSON.stringify({
    backend,
    environment: Object.fromEntries(stateKeys.map((key) => [key, env[key]])),
  }),
  { mode: 0o600 },
);
server = spawn(
  python,
  [
    "-m",
    "uvicorn",
    "app.main:app",
    "--host",
    "127.0.0.1",
    "--port",
    port,
    "--no-access-log",
  ],
  { cwd: backend, env, stdio: "inherit" },
);
server.on("exit", (code) => {
  rmSync(directory, { recursive: true, force: true });
  rmSync(stateFile, { force: true });
  process.exit(stopping ? 0 : code || 0);
});
