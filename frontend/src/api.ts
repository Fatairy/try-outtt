import type {
  AnalysisResult,
  ExcelMapping,
  ExcelPreview,
  FindingReview,
  FindingReviewUpdate,
} from "./types";

async function parseResponse<T>(response: Response): Promise<T> {
  if (response.ok) return response.json() as Promise<T>;
  let message = "Die Anfrage konnte nicht verarbeitet werden.";
  try {
    const body = (await response.json()) as { detail?: string };
    if (body.detail) message = body.detail;
  } catch {
    // The generic German message deliberately hides server internals.
  }
  throw new Error(message);
}

export function isExcelFile(name: string): boolean {
  return /\.(xlsx|xlsm)$/i.test(name);
}

export async function uploadBoq(file: File, mapping?: ExcelMapping): Promise<AnalysisResult> {
  const body = new FormData();
  body.append("file", file);
  if (mapping) body.append("mapping", JSON.stringify(mapping));
  const response = await fetch("/api/projects", { method: "POST", body });
  return parseResponse<AnalysisResult>(response);
}

/** Sheets, columns with samples and the proposed column mapping. Nothing is stored. */
export async function previewExcel(
  file: File,
  sheet?: string,
  headerRow?: number,
): Promise<ExcelPreview> {
  const body = new FormData();
  body.append("file", file);
  if (sheet !== undefined) body.append("sheet", sheet);
  if (headerRow !== undefined) body.append("header_row", String(headerRow));
  const response = await fetch("/api/excel/preview", { method: "POST", body });
  return parseResponse<ExcelPreview>(response);
}

export async function getProject(projectId: string): Promise<AnalysisResult> {
  const response = await fetch(`/api/projects/${encodeURIComponent(projectId)}`);
  return parseResponse<AnalysisResult>(response);
}

/** Stores confirm, reject or a comment for one finding of a project. */
export async function reviewFinding(
  projectId: string,
  findingId: string,
  update: FindingReviewUpdate,
): Promise<FindingReview> {
  const response = await fetch(
    `/api/projects/${encodeURIComponent(projectId)}/findings/${encodeURIComponent(findingId)}/review`,
    {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(update),
    },
  );
  return parseResponse<FindingReview>(response);
}

export async function deleteProject(projectId: string): Promise<void> {
  const response = await fetch(`/api/projects/${encodeURIComponent(projectId)}`, {
    method: "DELETE",
  });
  if (!response.ok) await parseResponse(response);
}
