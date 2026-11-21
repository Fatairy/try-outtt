import type { CostRecipe, Estimate, EstimateRequest, MaterialOption, ProjectDetails, ProjectDetailsUpdate } from "./contracts";

/** The endpoint exists but returned an error, or the service is not mounted yet. */
export class PricingApiError extends Error {
  constructor(
    message: string,
    readonly unavailable: boolean,
    readonly notFound = false,
  ) {
    super(message);
  }
}

async function parse<T>(response: Response, unavailableMessage: string): Promise<T> {
  if (response.ok) return response.json() as Promise<T>;
  let detail: string | null = null;
  try {
    const body = (await response.json()) as { detail?: unknown };
    if (typeof body.detail === "string") detail = body.detail;
  } catch {
    // Keep server internals hidden.
  }
  // 404 without a German detail means the route is not mounted (yet); 501/503 mean not available.
  // FastAPI answers an unmounted route with the English default "Not Found"; our own 404s are German.
  const routeMissing = response.status === 404 && (!detail || detail === "Not Found");
  const unavailable = routeMissing || response.status === 405 || response.status === 501 || response.status === 503;
  throw new PricingApiError(
    unavailable ? unavailableMessage : (detail ?? "Die Anfrage konnte nicht verarbeitet werden."),
    unavailable,
    response.status === 404 && !unavailable,
  );
}

const detailsUnavailable = "Projektinformationen sind in dieser Version noch nicht verfügbar.";
const pricingUnavailable =
  "Der Preiskalkulations-Dienst ist in dieser Version noch nicht verfügbar. Es werden keine Preise angezeigt.";

function projectPath(projectId: string): string {
  return `/api/projects/${encodeURIComponent(projectId)}`;
}

export async function getProjectDetails(projectId: string): Promise<ProjectDetails> {
  return parse(await fetch(`${projectPath(projectId)}/details`), detailsUnavailable);
}

export async function updateProjectDetails(
  projectId: string,
  update: ProjectDetailsUpdate,
): Promise<ProjectDetails> {
  const response = await fetch(`${projectPath(projectId)}/details`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(update),
  });
  return parse(response, detailsUnavailable);
}

export async function createEstimate(projectId: string, request: EstimateRequest): Promise<Estimate> {
  const response = await fetch(`${projectPath(projectId)}/estimates`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(request),
  });
  return parse(response, pricingUnavailable);
}

export async function getEstimate(projectId: string, estimateId: string): Promise<Estimate> {
  const response = await fetch(`${projectPath(projectId)}/estimates/${encodeURIComponent(estimateId)}`);
  return parse(response, pricingUnavailable);
}

/* The last saved estimate per project is remembered in the browser so a reload shows it again. */
const storageKey = (projectId: string) => `mechatum.estimate.${projectId}`;

export function rememberEstimate(projectId: string, estimateId: string): void {
  try {
    window.localStorage.setItem(storageKey(projectId), estimateId);
  } catch {
    // Storage may be disabled; reload then simply starts empty.
  }
}

export function recalledEstimate(projectId: string): string | null {
  try {
    return window.localStorage.getItem(storageKey(projectId));
  } catch {
    return null;
  }
}

export function forgetEstimate(projectId: string): void {
  try {
    window.localStorage.removeItem(storageKey(projectId));
  } catch {
    // ignore
  }
}

export async function listMaterials(): Promise<MaterialOption[]> {
  return parse(await fetch("/api/pricing/materials"), pricingUnavailable);
}

export async function getRecipes(projectId: string): Promise<CostRecipe[]> {
  const body = await parse<{ recipes: CostRecipe[] }>(
    await fetch(`${projectPath(projectId)}/cost-recipes`),
    pricingUnavailable,
  );
  return body.recipes;
}

export async function saveRecipes(projectId: string, recipes: CostRecipe[]): Promise<CostRecipe[]> {
  const response = await fetch(`${projectPath(projectId)}/cost-recipes`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ recipes }),
  });
  return (await parse<{ recipes: CostRecipe[] }>(response, pricingUnavailable)).recipes;
}

export interface PriceReferenceResult {
  source_id: string;
  added: number;
  unchanged: number;
  skipped_without_price_or_text: number;
}

/** F4.1: store the priced items of this project as comparison prices for later uploads. */
export async function addPriceReference(projectId: string, label: string, year: number): Promise<PriceReferenceResult> {
  const response = await fetch(`${projectPath(projectId)}/price-reference`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ label, year }),
  });
  return parse(response, pricingUnavailable);
}
