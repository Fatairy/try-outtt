from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, model_validator


class NodeKind(StrEnum):
    LOT = "lot"
    TITLE = "title"
    SUBTITLE = "subtitle"


class ItemType(StrEnum):
    NORMAL = "normal"
    CONTINGENCY = "contingency"
    ALTERNATIVE = "alternative"


class ExcelField(StrEnum):
    """Target fields of the Excel column mapping, in the order they are detected."""

    OZ = "oz"
    SHORT_TEXT = "short_text"
    LONG_TEXT = "long_text"
    QUANTITY = "quantity"
    UNIT = "unit"
    UNIT_PRICE = "unit_price"
    TOTAL_PRICE = "total_price"
    ITEM_TYPE = "item_type"


REQUIRED_EXCEL_FIELDS = (ExcelField.OZ, ExcelField.SHORT_TEXT)


class Severity(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class Category(StrEnum):
    ERROR = "error"
    RISK = "risk"
    CHANGE_ORDER = "change_order"


class Action(StrEnum):
    BIDDER_QUESTION = "bidder_question"
    NOTICE_OF_CONCERN = "notice_of_concern"
    RISK_MARKUP = "risk_markup"
    CHANGE_ORDER_NOTE = "change_order_note"
    NONE = "none"


class BoQNode(BaseModel):
    id: str
    parent_id: str | None = None
    kind: NodeKind
    name: str = ""
    preliminary_remarks: list[str] = Field(default_factory=list)
    total_price: Decimal | None = None
    source_id: str | None = None
    source_line: int | None = None
    # PDF imports: page of the source line (1-based).
    source_page: int | None = None
    source_quote: str = ""


class Item(BaseModel):
    id: str
    node_id: str | None = None
    oz: str
    short_text: str = ""
    long_text: str = ""
    quantity: Decimal | None = None
    unit: str | None = None
    unit_price: Decimal | None = None
    total_price: Decimal | None = None
    item_type: ItemType = ItemType.NORMAL
    in_total: bool = True
    lump_sum: bool = False
    source_id: str | None = None
    source_line: int | None = None
    source_page: int | None = None
    source_quote: str = ""
    quantity_text: str | None = None
    unit_text: str | None = None
    unit_price_text: str | None = None
    total_price_text: str | None = None
    # A damaged or truncated file may have cut this item off; its findings carry a note.
    possibly_incomplete: bool = False


class Finding(BaseModel):
    id: str
    check_id: str
    source: Literal["rule", "model"] = "rule"
    category: Category = Category.ERROR
    severity: Severity
    item_numbers: list[str]
    item_ids: list[str] = Field(default_factory=list)
    quote: str
    reasoning: str
    value_share: Decimal | None = None
    action: Action = Action.BIDDER_QUESTION
    confidence: Decimal | None = None
    # True for every finding of an import whose structure was only guessed (PDF): "unsicher".
    uncertain: bool = False


class ImportIssue(BaseModel):
    # PDF imports: page of the issue (1-based); `line` is then the line on that page.
    page: int | None = None
    line: int | None = None
    item_number: str | None = None
    message: str


class ImportLog(BaseModel):
    title_count: int = 0
    item_count: int = 0
    total_amount: Decimal | None = None
    total_status: Literal["priced", "unpriced", "partial"] = "unpriced"
    unreadable: list[ImportIssue] = Field(default_factory=list)
    warnings: list[ImportIssue] = Field(default_factory=list)
    # True if the structure was recognised by rules from a PDF text layer: "unsicher".
    uncertain: bool = False


class ExcelMapping(BaseModel):
    """Which sheet, which header row (1-based Excel row) and which column (0-based) per field."""

    sheet: str
    header_row: int = Field(ge=1)
    columns: dict[ExcelField, int]

    @model_validator(mode="after")
    def _columns_are_distinct(self) -> "ExcelMapping":
        indexes = list(self.columns.values())
        if any(index < 0 for index in indexes):
            raise ValueError("column index must not be negative")
        if len(set(indexes)) != len(indexes):
            raise ValueError("a column is mapped to more than one field")
        return self


class ExcelColumn(BaseModel):
    index: int
    letter: str
    header: str
    samples: list[str] = Field(default_factory=list)


class ExcelPreview(BaseModel):
    filename: str
    sheets: list[str]
    mapping: ExcelMapping
    columns: list[ExcelColumn]
    missing_required: list[ExcelField]
    detected: bool


class Project(BaseModel):
    id: str
    filename: str
    exchange_phase: str | None = None
    source_format: Literal["gaeb_xml", "excel", "gaeb90", "pdf"] = "gaeb_xml"
    excel_mapping: ExcelMapping | None = None
    source_sha256: str
    created_at: datetime
    import_log: ImportLog
    preliminary_remarks: list[str] = Field(default_factory=list)


MissingField = Literal["quantity", "unit", "short_text", "long_text"]


class BoQDocument(BaseModel):
    nodes: list[BoQNode]
    items: list[Item]
    import_log: ImportLog
    exchange_phase: str | None = None
    source_format: Literal["gaeb_xml", "excel", "gaeb90", "pdf"] = "gaeb_xml"
    excel_mapping: ExcelMapping | None = None
    preliminary_remarks: list[str] = Field(default_factory=list)
    # Fields the file format does not carry (GAEB 90 D84): rules that need them are skipped.
    missing_fields: list[MissingField] = Field(default_factory=list)


class ReviewStatus(StrEnum):
    OPEN = "open"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"


MAX_REVIEW_COMMENT = 2000


class FindingReview(BaseModel):
    """The estimator's decision on one finding of a project (F2.5)."""

    status: ReviewStatus = ReviewStatus.OPEN
    comment: str = Field(default="", max_length=MAX_REVIEW_COMMENT)
    updated_at: datetime | None = None


class FindingReviewUpdate(BaseModel):
    status: ReviewStatus
    comment: Annotated[
        str, StringConstraints(strip_whitespace=True, max_length=MAX_REVIEW_COMMENT)
    ] = ""


class AnalysisResult(BaseModel):
    project: Project
    nodes: list[BoQNode]
    items: list[Item]
    findings: list[Finding]
    # By finding id. Findings without an entry are still open.
    reviews: dict[str, FindingReview] = Field(default_factory=dict)
