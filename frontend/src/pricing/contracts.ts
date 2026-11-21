/**
 * Frontend view of the pricing and project-details contracts.
 *
 * PROVISIONAL: mirrors docs/claude/plans/pricing-build-plan.md sections 7 and 8 until Person B
 * publishes the canonical Pydantic contracts (backend/app/pricing/contracts.py). Align field names
 * with B's bootstrap at the first integration checkpoint. Monetary values and rates are decimal
 * strings; `null` always means "unavailable", never zero.
 */
export type Decimal = string;

/* ---------- Project details (owned by Person C, backend/app/project_details.py) ---------- */
export type Provenance = "user" | "source" | "mock";
export type DetailField = "name" | "description" | "client";

export interface DetailValue {
  value: string;
  provenance: Provenance;
  locator: string | null;
  source_value: string | null;
}

export interface ProjectDetails {
  project_id: string;
  fields: Record<DetailField, DetailValue>;
  updated_at: string | null;
}

export type ProjectDetailsUpdate = Partial<Record<DetailField, string | null>>;

/* ---------- Estimates (owned by Person B) ---------- */
export interface EstimateRequest {
  base_period: string | null;
  future_years: number;
  annual_escalation: Decimal;
  company_margin: Decimal;
  risk_allowance: Decimal;
  overhead: Decimal;
  region: string | null;
  recipe_version: string | null;
  confirm_common_date?: boolean;
}

export type CostBasis =
  | "material_supply"
  | "direct_cost"
  | "installed_selling_rate"
  | "planning_benchmark"
  | "unknown";

export type ItemStatus =
  | "estimated"
  | "manual_cost"
  | "benchmark_only"
  | "needs_review"
  | "not_priced"
  | "excluded";

export interface Scenario {
  lower: Decimal | null;
  optimal: Decimal | null;
  upper: Decimal | null;
}

export interface Evidence {
  observation_id: string;
  supplier: string | null;
  source_url: string | null;
  locator: string | null;
  cost_basis: CostBasis;
  specification: string | null;
  price: Decimal | null;
  unit: string | null;
  effective_date: string | null;
  retrieval_date: string | null;
  region: string | null;
  delivery_basis: string | null;
  date_treatment: string | null;
}

export interface EstimateItem {
  item_id: string;
  oz: string;
  short_text: string;
  quantity: Decimal | null;
  unit: string | null;
  status: ItemStatus;
  /** True when every included input is a confirmed point value (Einzelwert / fixed assumption). */
  point_only: boolean;
  /** Purchased material input per BoQ unit (cost basis material_supply). */
  material_cost: Scenario | null;
  /** Comparable installed-work selling rates; never receives another margin. */
  installed_benchmark: Scenario | null;
  /** Calculated bid unit price after overhead, risk and margin. */
  bid_unit_price: Scenario | null;
  bid_total: Scenario | null;
  supplier_count: number;
  observation_count: number;
  /** Distinct earlier projects behind installed_benchmark. */
  benchmark_projects?: number;
  evidence: Evidence[];
  assumptions: string[];
  missing: string[];
}

export interface Coverage {
  active_items: number;
  priced_items: number;
  unresolved_items: number;
  excluded_items: number;
  fixed_assumption_items: number;
  range_evidence_items: number;
}

/** Aggregate per Titel over exactly the same item set as the BoQ totals. */
export interface TitleTotal {
  node_id: string;
  oz: string | null;
  name: string;
  totals: Scenario;
  priced_items: number;
  unresolved_items: number;
}

/** One material comparison group (same family, specification, unit, cost basis). */
export interface MaterialGroup {
  key: string;
  label: string;
  unit: string | null;
  cost_basis: CostBasis;
  observation_count: number;
  supplier_count: number;
  prices: Scenario;
  /** single = Einzelwert, small_sample = two observations, range = three or more independent suppliers. */
  evidence_level: "single" | "small_sample" | "range";
  base_date: string | null;
  date_treatment: string | null;
}

export interface Estimate {
  estimate_id: string;
  project_id: string;
  created_at: string;
  total_kind: "complete_total" | "partial_subtotal";
  totals: Scenario;
  coverage: Coverage;
  assumptions: EstimateRequest & { base_date?: string | null };
  versions: Record<string, string>;
  items: EstimateItem[];
  titles?: TitleTotal[];
  material_groups?: MaterialGroup[];
  /** Comparison prices from earlier projects: quantity x installed selling rate, no margin. */
  benchmark_totals?: Scenario;
  benchmark_coverage?: BenchmarkCoverage | null;
  excluded_sources?: ExcludedSource[];
}

export interface BenchmarkCoverage {
  matched_items: number;
  active_items: number;
  source_projects: number;
  pool_size: number;
  total_kind: "complete_total" | "partial_subtotal";
}

export interface ExcludedSource {
  source_id: string;
  reason: string;
  share: number;
}

/* ---------- Cost recipes (Person B endpoints) ---------- */
export interface RecipeMaterial {
  material_key: string;
  unit: string;
  consumption: Decimal;
  waste: Decimal;
  confirm_point_price: boolean;
  confirm_terms: boolean;
}

export type CostComponent = "labour" | "equipment" | "transport";

export interface CostRecipe {
  item_id: string;
  materials: RecipeMaterial[];
  labour: Decimal | null;
  equipment: Decimal | null;
  transport: Decimal | null;
  other_direct_cost: Decimal | null;
  included_elsewhere: CostComponent[];
  author: string | null;
  note: string | null;
}

export interface MaterialOption {
  material_key: string;
  label: string;
  unit: string;
  price: Decimal;
  supplier: string;
  effective_date: string | null;
  source_url: string | null;
  locator: string | null;
}
