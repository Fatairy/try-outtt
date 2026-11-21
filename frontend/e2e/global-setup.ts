import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { SKIP_REASON, e2eDataDir, excelSamplePath, findDataset, repoRoot } from "./dataset";

/** Fresh e2e database and uploads; the Excel sample is derived from the real X83 if available. */
export default function globalSetup(): void {
  // Only inside cache/e2e (git-ignored). The backend opens its database per request, so removing
  // the files between runs is safe even if the server is already up.
  fs.rmSync(path.join(e2eDataDir, "mechatum.sqlite3"), { force: true });
  fs.rmSync(path.join(e2eDataDir, "uploads"), { recursive: true, force: true });

  if (!findDataset()) {
    // The list reporter does not print skip reasons, so name it here once.
    console.log(`E2E: ${SKIP_REASON}. Der Fehlerfall ohne Datensatz wird trotzdem geprüft.`);
    return;
  }
  fs.rmSync(excelSamplePath(), { force: true });
  execFileSync(
    "uv",
    ["run", "python", "scripts/make_excel_sample.py", "--out", path.join("cache", "e2e", "samples")],
    // Windows resolves uv.exe/uv.cmd through the shell.
    { cwd: repoRoot, shell: process.platform === "win32", stdio: ["ignore", "pipe", "inherit"] },
  );
}
