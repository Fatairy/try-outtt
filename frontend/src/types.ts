export type Decimal = string;
export type NodeKind = "lot" | "title" | "subtitle";
export type ItemType = "normal" | "contingency" | "alternative";
export type Severity = "high" | "medium" | "low";

export interface BoQNode {
  id: string;
  parent_id: string | null;
  kind: NodeKind;
  name: string;
  preliminary_remarks: string[];
  total_price: Decimal | null;
  source_id: string | null;
  source_line: number | null;
  /** PDF imports: page of the source line (1-based). */
  source_page?: number | null;
}

export interface Item {
  id: string;
  node_id: string | null;
  oz: string;
  short_text: string;
  long_text: string;
  quantity: Decimal | null;
  unit: string | null;
  unit_price: Decimal | null;
  total_price: Decimal | null;
  item_type: ItemType;
  in_total: boolean;
  lump_sum?: boolean;
  source_id: string | null;
  source_line: number | null;
  /** PDF imports: page of the source line (1-based). */
  source_page?: number | null;
  /** A damaged or truncated file may have cut this position off; its findings say so. */
  possibly_incomplete?: boolean;
}

export interface Finding {
  id: string;
  check_id: string;
  source: "rule" | "model";
  category: "error" | "risk" | "change_order";
  severity: Severity;
  item_numbers: string[];
  item_ids: string[];
  quote: string;
  reasoning: string;
  value_share: Decimal | null;
  action: "bidder_question" | "notice_of_concern" | "risk_markup" | "change_order_note" | "none";
  confidence: Decimal | null;
  /** True for every finding of an import whose structure was only guessed (PDF): "unsicher". */
  uncertain?: boolean;
}

export interface ImportIssue {
  /** PDF imports: page of the issue (1-based); `line` is then the line on that page. */
  page?: number | null;
  line: number | null;
  item_number: string | null;
  message: string;
}

export interface ImportLog {
  title_count: number;
  item_count: number;
  total_amount: Decimal | null;
  total_status: "priced" | "unpriced" | "partial";
  unreadable: ImportIssue[];
  warnings: ImportIssue[];
  /** True if the structure was recognised by rules from a PDF text layer: "unsicher". */
  uncertain?: boolean;
}

export type ExcelField =
  | "oz"
  | "short_text"
  | "long_text"
  | "quantity"
  | "unit"
  | "unit_price"
  | "total_price"
  | "item_type";

/** Column indexes are 0-based, `header_row` is the 1-based Excel row. */
export interface ExcelMapping {
  sheet: string;
  header_row: number;
  columns: Partial<Record<ExcelField, number>>;
}

export interface ExcelColumn {
  index: number;
  letter: string;
  header: string;
  samples: string[];
}

export interface ExcelPreview {
  filename: string;
  sheets: string[];
  mapping: ExcelMapping;
  columns: ExcelColumn[];
  missing_required: ExcelField[];
  detected: boolean;
}

export interface Project {
  id: string;
  filename: string;
  exchange_phase: string | null;
  source_format?: "gaeb_xml" | "excel" | "gaeb90" | "pdf";
  excel_mapping?: ExcelMapping | null;
  source_sha256: string;
  created_at: string;
  import_log: ImportLog;
  preliminary_remarks: string[];
}

export type ReviewStatus = "open" | "confirmed" | "rejected";

/** The estimator's decision on one finding (F2.5). */
export interface FindingReview {
  status: ReviewStatus;
  comment: string;
  updated_at: string | null;
}

export interface FindingReviewUpdate {
  status: ReviewStatus;
  comment: string;
}

export interface AnalysisResult {
  project: Project;
  nodes: BoQNode[];
  items: Item[];
  findings: Finding[];
  /** By finding id; a finding without an entry is still open. */
  reviews?: Record<string, FindingReview>;
}
