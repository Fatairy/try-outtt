/**
 * Typed client for the agentic analysis API (docs/agents/CONTRACTS.md section 2).
 * All money and rates are decimal strings; null = unknown.
 */

export type Dec = string;

export interface RunStatus {
  phase: string;
  done: number;
  total: number;
  calls: number;
  tokens_in: number;
  tokens_out: number;
  cache_hits: number;
  model: string | boolean | null;
  error: string | null;
}

export interface Group {
  group_id: string;
  domain: string;
  material_family: string;
  work_type: string;
  unit: string;
  member_ids: string[];
  representative_id: string;
}

export interface MaterialUse {
  material_family: string;
  unit: string;
  consumption: Dec;
  evidence_ids: string[];
}

export interface GroupInputs {
  group_id: string;
  materials: MaterialUse[];
  hours_per_unit: Dec | null;
  hourly_rate_ids: string[];
  transport_per_unit: Dec | null;
  equipment_per_unit: Dec | null;
  band: Dec;
  inflation_min: Dec;
  inflation_max: Dec;
}

export interface EvidenceItem {
  evidence_id: string;
  kind: "material" | "hourly_rate" | "installed_rate" | "index";
  label: string;
  unit: string;
  value: Dec;
  price_date: string | null;
  match_score?: Dec | null;
}

export interface EvidencePack {
  group_id: string;
  items: EvidenceItem[];
  missing: string[];
}

export interface Hold {
  lever_id: string;
  evidence_ids: string[];
  quote: string | null;
}

export interface Step {
  step: number;
  conceder: "seller" | "buyer" | "both";
  r_seller: Dec;
  r_buyer: Dec;
  moved: string[];
  p_seller: Dec;
  p_buyer: Dec;
}

export type Side = "seller" | "buyer";

export interface Interval {
  group_id: string;
  low_ep: Dec;
  high_ep: Dec;
  fair_ep: Dec;
  L: Dec;
  H: Dec;
  outcome: "agreement" | "holds" | "point" | "cap";
  positions: Partial<Record<Side, Record<string, number>>>;
  holds: Partial<Record<Side, Hold[]>>;
  component_bounds: Record<string, [Dec, Dec]>;
  steps: Step[];
  arguments: Partial<Record<Side, string[]>>;
}

export interface GroupMember {
  item_id: string;
  oz: string;
  short_text: string;
  quantity: Dec | null;
  unit: string | null;
  deviation: boolean;
}

export interface GroupView {
  group: Group;
  label: string;
  members: GroupMember[];
  inputs: GroupInputs | null;
  suggested_inputs: GroupInputs | null;
  evidence: EvidencePack | null;
  interval: Interval | null;
  missing: string[];
}

export interface TitleSchedule {
  title_id: string;
  start: string;
  duration_months: number;
}

export interface Company {
  overhead: Dec;
  risk: Dec;
  margin: Dec;
}

export interface ItemPrice {
  item_id: string;
  status: "priced" | "partial" | "no_evidence" | "excluded";
  low_ep: Dec | null;
  high_ep: Dec | null;
  fair_ep: Dec | null;
  low_gp: Dec | null;
  high_gp: Dec | null;
  fair_gp: Dec | null;
  missing: string[];
}

export interface TitlePrice {
  title_id: string;
  name: string;
  low: Dec | null;
  high: Dec | null;
  fair: Dec | null;
  priced: number;
  unresolved: number;
}

export interface BoqPrice {
  low: Dec | null;
  high: Dec | null;
  fair: Dec | null;
  complete: boolean;
  priced: number;
  unresolved: number;
}

export interface Prices {
  items: ItemPrice[];
  titles: TitlePrice[];
  boq: BoqPrice | null;
}

export interface RiskScore {
  scope: "item" | "title" | "boq";
  ref_id: string;
  score: number | null;
  parts: Record<string, Dec>;
  value_share: Dec | null;
  value_share_estimated: boolean;
  change_order_class: "quantity" | "changed" | "additional" | null;
}

export interface SkimFinding {
  check_id: string;
  item_ids: string[];
  quote: string;
  reasoning: string;
  severity: "high" | "medium" | "low";
  category: "error" | "risk" | "change_order";
  change_order_class: "quantity" | "changed" | "additional" | null;
}

export class AnalysisApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

function base(projectId: string): string {
  return `/api/projects/${encodeURIComponent(projectId)}/analysis`;
}

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(url, init);
  } catch {
    throw new AnalysisApiError("Der Server ist nicht erreichbar.", 0);
  }
  if (!response.ok) {
    let message = `Anfrage fehlgeschlagen (${response.status}).`;
    try {
      const body = await response.json();
      if (typeof body?.detail === "string") message = body.detail;
    } catch {
      // keep the generic message
    }
    throw new AnalysisApiError(message, response.status);
  }
  return (await response.json()) as T;
}

function put<T>(url: string, body: unknown): Promise<T> {
  return request<T>(url, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export const startAnalysis = (projectId: string) =>
  request<RunStatus>(base(projectId), { method: "POST" });
export const getStatus = (projectId: string) => request<RunStatus>(base(projectId));
export const getGroups = (projectId: string) => request<GroupView[]>(`${base(projectId)}/groups`);
export const saveGroupInputs = (projectId: string, inputs: GroupInputs) =>
  put<GroupInputs>(`${base(projectId)}/groups/${encodeURIComponent(inputs.group_id)}/inputs`, inputs);
export const saveSchedule = (projectId: string, schedule: TitleSchedule[]) =>
  put<TitleSchedule[]>(`${base(projectId)}/schedule`, schedule);
export const getCompany = (projectId: string) => request<Company>(`${base(projectId)}/company`);
export const saveCompany = (projectId: string, company: Company) =>
  put<Company>(`${base(projectId)}/company`, company);
export const getPrices = (projectId: string) => request<Prices>(`${base(projectId)}/prices`);
export const getRisk = (projectId: string) => request<RiskScore[]>(`${base(projectId)}/risk`);
export const getSkimFindings = (projectId: string) =>
  request<SkimFinding[]>(`${base(projectId)}/findings`);
export const reportXlsxUrl = (projectId: string) => `${base(projectId)}/report.xlsx`;

/** Exact German formatting of a decimal string, rounded half up: "1234.565" -> "1.234,57". */
export function formatDecimal(value: Dec | null | undefined, places = 2): string {
  if (value === null || value === undefined || value === "") return "–";
  if (!/^-?\d+(\.\d+)?$/.test(value)) return value;
  const negative = value.startsWith("-");
  const [intRaw, fracRaw = ""] = value.replace("-", "").split(".");
  let digits = (intRaw + fracRaw.padEnd(places + 1, "0").slice(0, places + 1)).split("").map(Number);
  const roundUp = digits.pop()! >= 5;
  if (roundUp) {
    let i = digits.length - 1;
    while (i >= 0) {
      if (digits[i] === 9) {
        digits[i] = 0;
        i -= 1;
      } else {
        digits[i] += 1;
        break;
      }
    }
    if (i < 0) digits = [1, ...digits];
  }
  const all = digits.join("");
  const intPart = (all.slice(0, all.length - places) || "0").replace(/^0+(?=\d)/, "");
  const fracPart = all.slice(all.length - places);
  const grouped = intPart.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  const text = places > 0 ? `${grouped},${fracPart}` : grouped;
  const isZero = /^[0.,]+$/.test(text);
  return negative && !isZero ? `-${text}` : text;
}

export function formatEuro(value: Dec | null | undefined): string {
  return value === null || value === undefined || value === "" ? "–" : `${formatDecimal(value)} €`;
}
