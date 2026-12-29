"""Unit tests for TradeRelay Pydantic business schemas and eval cases."""

from decimal import Decimal

import pytest
from pydantic import ValidationError

from trade_relay.schemas import (
    ApprovalDecision,
    ApprovalStatus,
    DataSourceRef,
    EvalCase,
    QuoteDraft,
    QuoteLineItem,
    SessionInput,
    SkuCandidate,
)

EXPECTED_CATEGORIES = {
    "normal_inquiry",
    "sku_ambiguity",
    "missing_specs",
    "low_stock",
    "missing_lead_time",
    "currency_mismatch",
    "duplicate_request",
    "erp_timeout",
    "approval_rejected",
}


def _make_line_item(
    currency: str = "USD",
    unit_price: str = "12.50",
    quantity: int = 10,
    line_total: Decimal | None = None,
) -> QuoteLineItem:
    return QuoteLineItem(
        item_code="SMART-WIFI-PRO",
        item_name="Smart Wi-Fi Controller Pro",
        quantity=quantity,
        unit_price=Decimal(unit_price),
        currency=currency,
        moq=100,
        line_total=line_total,
        source=DataSourceRef(doctype="Item Price", record_id="IP-001"),
    )


def test_quote_line_item_computes_line_total_deterministically() -> None:
    item = _make_line_item(unit_price="12.50", quantity=10)
    assert item.line_total == Decimal("125.00")


def test_quote_line_item_rejects_mismatched_line_total() -> None:
    with pytest.raises(ValidationError, match="line_total"):
        _make_line_item(unit_price="12.50", quantity=10, line_total=Decimal("100.00"))


def test_quote_draft_computes_total_amount_deterministically() -> None:
    draft = QuoteDraft(
        draft_id="draft-1",
        session_id="sess-1",
        currency="USD",
        items=[
            _make_line_item(unit_price="20.00", quantity=5),
            _make_line_item(unit_price="5.50", quantity=4),
        ],
    )
    assert draft.total_amount == Decimal("122.00")
    assert draft.requires_human_approval is True


def test_quote_draft_rejects_mismatched_total_amount() -> None:
    with pytest.raises(ValidationError, match="total_amount"):
        QuoteDraft(
            draft_id="draft-2",
            session_id="sess-1",
            currency="USD",
            items=[_make_line_item(unit_price="20.00", quantity=5)],
            total_amount=Decimal("99.99"),
        )


def test_quote_draft_rejects_cross_currency_line_items() -> None:
    with pytest.raises(ValidationError, match="currency mismatch"):
        QuoteDraft(
            draft_id="draft-3",
            session_id="sess-1",
            currency="USD",
            items=[
                _make_line_item(currency="USD"),
                _make_line_item(currency="EUR"),
            ],
        )


def test_sku_candidate_keeps_lead_time_independent_of_stock() -> None:
    candidate = SkuCandidate(
        item_code="SMART-WIFI-LITE",
        item_name="Smart Wi-Fi Controller Lite",
        match_reason="Matched Wi-Fi keyword",
        in_stock_qty=500,
        lead_time_days=None,
        source=DataSourceRef(doctype="Item", record_id="SMART-WIFI-LITE"),
    )
    assert candidate.in_stock_qty == 500
    assert candidate.lead_time_days is None


def test_session_input_and_approval_decision_contracts() -> None:
    inp = SessionInput(session_id="s-1", text="Hello", language="en", channel="text")
    assert inp.cancel_token is None

    decision = ApprovalDecision(
        draft_id="draft-1",
        status=ApprovalStatus.APPROVED,
        reviewer="sales_lead",
    )
    assert decision.status == ApprovalStatus.APPROVED


def test_eval_cases_cover_all_nine_fixed_scenarios(eval_cases: list[EvalCase]) -> None:
    assert len(eval_cases) == 9
    case_ids = {case.case_id for case in eval_cases}
    categories = {case.category for case in eval_cases}
    assert len(case_ids) == 9
    assert categories == EXPECTED_CATEGORIES
