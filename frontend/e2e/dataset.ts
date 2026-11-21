import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

export const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
export const e2eDataDir = path.join(repoRoot, "cache", "e2e");
export const BACKEND_URL = "http://127.0.0.1:8100";

export const PROJEKT_004 = "GAEB-[PROJEKT_004].X83";
export const PROJEKT_004_PDF = "LV-Ausdruck-[PROJEKT_004].pdf";
export const LV24069_D86 = "[ORT_024] LV24069.D86";

export const SKIP_REASON =
  'Datensatz "Challenge A Dataset" nicht gefunden – E2E mit Originaldaten übersprungen';

/** The original dataset folder (it is git-ignored and lives in one of two places), or null. */
export function findDataset(): string | null {
  // E2E_DATASET_DIR replaces the search (used to try the skip path without touching the dataset).
  const candidates =
    process.env.E2E_DATASET_DIR !== undefined
      ? [process.env.E2E_DATASET_DIR]
      : [
          path.join(repoRoot, "Dataset", "Challenge A Dataset"),
          path.join(repoRoot, "Challenge A Dataset"),
        ];
  return candidates.find((candidate) => fs.statSync(candidate, { throwIfNoEntry: false })?.isDirectory()) ?? null;
}

/** Path of a dataset file, or null if the dataset or the file is missing. */
export function datasetFile(name: string): string | null {
  const dataset = findDataset();
  if (!dataset) return null;
  const file = path.join(dataset, name);
  return fs.existsSync(file) ? file : null;
}

/** The X83-derived workbook that global-setup writes with `make_excel_sample.py`. */
export function excelSamplePath(): string {
  return path.join(e2eDataDir, "samples", "GAEB-[PROJEKT_004].xlsx");
}
