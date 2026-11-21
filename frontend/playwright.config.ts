import path from "node:path";
import { fileURLToPath } from "node:url";
import { defineConfig } from "@playwright/test";

// Own ports and an own data directory: the e2e run never touches `make dev` or its database.
const BACKEND_PORT = 8100;
const FRONTEND_PORT = 5174;
const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const e2eDataDir = path.join(repoRoot, "cache", "e2e");

export default defineConfig({
  testDir: "./e2e",
  testMatch: "**/*.e2e.ts",
  workers: 1,
  retries: 0,
  reporter: "list",
  globalSetup: "./e2e/global-setup.ts",
  use: {
    baseURL: `http://127.0.0.1:${FRONTEND_PORT}`,
    trace: "retain-on-failure",
  },
  webServer: [
    {
      command: `uv run python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port ${BACKEND_PORT}`,
      cwd: repoRoot,
      url: `http://127.0.0.1:${BACKEND_PORT}/api/health`,
      env: { BOQ_DATA_DIR: e2eDataDir },
      reuseExistingServer: false,
      timeout: 120_000,
    },
    {
      command: `npm run dev -- --port ${FRONTEND_PORT} --strictPort`,
      url: `http://127.0.0.1:${FRONTEND_PORT}`,
      env: { BOQ_API_URL: `http://127.0.0.1:${BACKEND_PORT}` },
      reuseExistingServer: false,
      timeout: 120_000,
    },
  ],
});
