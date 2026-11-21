from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field


class NodeKind(StrEnum):
    LOT = "lot"
    TITLE = "title"
    SUBTITLE = "subtitle"


class ItemType(StrEnum):
    NORMAL = "normal"
    CONTINGENCY = "contingency"
    ALTERNATIVE = "alternative"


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
    source_quote: str = ""
    quantity_text: str | None = None
    unit_text: str | None = None
    unit_price_text: str | None = None
    total_price_text: str | None = None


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


class ImportIssue(BaseModel):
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


class Project(BaseModel):
    id: str
    filename: str
    exchange_phase: str | None = None
    source_sha256: str
    created_at: datetime
    import_log: ImportLog
    preliminary_remarks: list[str] = Field(default_factory=list)


class BoQDocument(BaseModel):
    nodes: list[BoQNode]
    items: list[Item]
    import_log: ImportLog
    exchange_phase: str | None = None
    preliminary_remarks: list[str] = Field(default_factory=list)


class AnalysisResult(BaseModel):
    project: Project
    nodes: list[BoQNode]
    items: list[Item]
    findings: list[Finding]
