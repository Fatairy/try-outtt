import type { AnalysisResult } from "./types";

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

export async function uploadBoq(file: File): Promise<AnalysisResult> {
  const body = new FormData();
  body.append("file", file);
  const response = await fetch("/api/projects", { method: "POST", body });
  return parseResponse<AnalysisResult>(response);
}

export async function getProject(projectId: string): Promise<AnalysisResult> {
  const response = await fetch(`/api/projects/${encodeURIComponent(projectId)}`);
  return parseResponse<AnalysisResult>(response);
}

export async function deleteProject(projectId: string): Promise<void> {
  const response = await fetch(`/api/projects/${encodeURIComponent(projectId)}`, {
    method: "DELETE",
  });
  if (!response.ok) await parseResponse(response);
}
