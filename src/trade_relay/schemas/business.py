"""Core Pydantic business contracts for TradeRelay."""

from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class WorkflowStage(str, Enum):
    """Explicit business lifecycle stages for the inquiry-to-quote workflow."""

    COLLECTING = "collecting"
    QUERYING = "querying"
    DRAFTING = "drafting"
    VALIDATING = "validating"
    PENDING_APPROVAL = "pending_approval"
    COMPLETED = "completed"
    NEEDS_CLARIFICATION = "needs_clarification"
    FAILED = "failed"
    REJECTED = "rejected"


class ApprovalStatus(str, Enum):
    """Human-in-the-loop approval decision status."""

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class DataSourceRef(BaseModel):
    """Traceable reference pointing back to an authoritative ERP record."""

    source_system: str = "ERPNext"
    doctype: str
    record_id: str
    fetched_at: datetime | None = None


class SessionInput(BaseModel):
    """Channel-agnostic session input boundary (supports web, text, and future ESP32)."""

    session_id: str
    text: str
    language: str | None = None
    channel: Literal["text", "web", "voice_sim", "esp32"] = "text"
    cancel_token: str | None = None


class InquirySpec(BaseModel):
    """Structured buyer inquiry extracted from conversation turns."""

    session_id: str
    language: str = "en"
    product_keywords: list[str] = Field(default_factory=list)
    required_features: list[str] = Field(default_factory=list)
    quantity: int | None = Field(default=None, gt=0)
    target_currency: str | None = None
    custom_requirements: list[str] = Field(default_factory=list)
    missing_fields: list[str] = Field(default_factory=list)


class SkuCandidate(BaseModel):
    """Catalog SKU match returned by Product Agent / ERP adapter."""

    item_code: str
    item_name: str
    matched_features: list[str] = Field(default_factory=list)
    match_reason: str
    moq: int | None = Field(default=None, gt=0)
    in_stock_qty: int | None = Field(default=None, ge=0)
    lead_time_days: int | None = Field(default=None, gt=0)
    source: DataSourceRef


class QuoteLineItem(BaseModel):
    """Single quoted SKU line with deterministic line total validation."""

    item_code: str
    item_name: str
    quantity: int = Field(gt=0)
    unit_price: Decimal = Field(ge=0)
    currency: str
    moq: int | None = Field(default=None, gt=0)
    line_total: Decimal | None = None
    lead_time_status: Literal["confirmed", "pending_confirmation"] = "pending_confirmation"
    source: DataSourceRef

    @model_validator(mode="after")
    def validate_line_total(self) -> "QuoteLineItem":
        expected = self.unit_price * self.quantity
        if self.line_total is None:
            self.line_total = expected
        elif self.line_total != expected:
            raise ValueError(
                f"line_total ({self.line_total}) does not match "
                f"unit_price * quantity ({expected})"
            )
        return self


class ValidationIssue(BaseModel):
    """Deterministic rule or review warning/error attached to a quote draft."""

    code: str
    severity: Literal["warning", "error"]
    message: str
    field: str | None = None


class QuoteDraft(BaseModel):
    """Quotation draft requiring deterministic consistency and human approval."""

    draft_id: str
    session_id: str
    currency: str
    items: list[QuoteLineItem] = Field(min_length=1)
    total_amount: Decimal | None = None
    issues: list[ValidationIssue] = Field(default_factory=list)
    requires_human_approval: bool = True
    erp_draft_name: str | None = None
    idempotency_key: str | None = None

    @model_validator(mode="after")
    def validate_currency_and_total(self) -> "QuoteDraft":
        mismatched = [item.item_code for item in self.items if item.currency != self.currency]
        if mismatched:
            raise ValueError(
                f"Line item currency mismatch against draft currency {self.currency}: "
                f"{', '.join(mismatched)}"
            )
        expected_total = sum((item.line_total for item in self.items), Decimal("0"))
        if self.total_amount is None:
            self.total_amount = expected_total
        elif self.total_amount != expected_total:
            raise ValueError(
                f"total_amount ({self.total_amount}) does not match "
                f"sum of line_totals ({expected_total})"
            )
        return self


class ApprovalDecision(BaseModel):
    """Decision recorded when a human reviewer approves or rejects a draft."""

    draft_id: str
    status: ApprovalStatus
    reviewer: str
    comment: str | None = None
    decided_at: datetime | None = None


class EvalCase(BaseModel):
    """Fixed evaluation scenario tracked across milestones M0-M5."""

    case_id: str
    name: str
    category: str
    language: str
    user_messages: list[str] = Field(min_length=1)
    mock_erp_scenario: str
    expected_stage: WorkflowStage
    expected_checks: list[str] = Field(min_length=1)
    target_milestones: list[str] = Field(min_length=1)
