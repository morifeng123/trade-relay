"""Shared pytest fixtures for TradeRelay offline tests."""

from __future__ import annotations

import json
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from trade_relay.agents.fake_llm import FakeLLM
from trade_relay.schemas.business import DataSourceRef, EvalCase, QuoteDraft, SkuCandidate

PROJECT_ROOT = Path(__file__).resolve().parent.parent
EVAL_CASES_PATH = PROJECT_ROOT / "eval" / "eval_cases.json"


class InMemoryMockERPAdapter:
    """In-memory ERPNext test double implementing ERPAdapterProtocol."""

    def __init__(self, timeout_mode: bool = False) -> None:
        self.timeout_mode = timeout_mode
        self._catalog: list[SkuCandidate] = [
            SkuCandidate(
                item_code="SMART-WIFI-PRO",
                item_name="Smart Wi-Fi Controller Pro",
                matched_features=["wifi", "custom"],
                match_reason="Supports Wi-Fi and OEM customization",
                moq=100,
                in_stock_qty=200,
                lead_time_days=14,
                source=DataSourceRef(doctype="Item", record_id="SMART-WIFI-PRO"),
            ),
            SkuCandidate(
                item_code="SMART-WIFI-LITE",
                item_name="Smart Wi-Fi Controller Lite",
                matched_features=["wifi"],
                match_reason="Supports Wi-Fi with unconfirmed lead time",
                moq=200,
                in_stock_qty=800,
                lead_time_days=None,
                source=DataSourceRef(doctype="Item", record_id="SMART-WIFI-LITE"),
            ),
        ]
        self._prices: dict[tuple[str, str], Decimal] = {
            ("SMART-WIFI-PRO", "USD"): Decimal("25.50"),
            ("SMART-WIFI-LITE", "USD"): Decimal("14.00"),
        }
        self._stock: dict[str, int] = {
            "SMART-WIFI-PRO": 200,
            "SMART-WIFI-LITE": 800,
        }
        self._drafts_by_idempotency: dict[str, str] = {}
        self.created_drafts: dict[str, QuoteDraft] = {}

    def _check_timeout(self) -> None:
        if self.timeout_mode:
            raise TimeoutError("Simulated ERPNext request timeout")

    def search_items(
        self,
        keywords: list[str],
        required_features: list[str] | None = None,
    ) -> list[SkuCandidate]:
        self._check_timeout()
        kw_lower = [k.lower() for k in keywords]
        req_lower = [f.lower() for f in (required_features or [])]
        results: list[SkuCandidate] = []
        for candidate in self._catalog:
            searchable = f"{candidate.item_code} {candidate.item_name}".lower()
            features = {feat.lower() for feat in candidate.matched_features}
            kw_match = not kw_lower or any(k in searchable for k in kw_lower)
            feat_match = all(f in features for f in req_lower)
            if kw_match and feat_match:
                results.append(candidate)
        return results

    def get_item_price(self, item_code: str, currency: str) -> Decimal | None:
        self._check_timeout()
        return self._prices.get((item_code, currency.upper()))

    def get_stock_level(self, item_code: str) -> int | None:
        self._check_timeout()
        return self._stock.get(item_code)

    def create_quotation_draft(self, draft: QuoteDraft) -> str:
        self._check_timeout()
        if draft.idempotency_key and draft.idempotency_key in self._drafts_by_idempotency:
            return self._drafts_by_idempotency[draft.idempotency_key]

        erp_name = f"QTN-MOCK-{len(self.created_drafts) + 1:04d}"
        self.created_drafts[erp_name] = draft.model_copy(update={"erp_draft_name": erp_name})
        if draft.idempotency_key:
            self._drafts_by_idempotency[draft.idempotency_key] = erp_name
        return erp_name


@pytest.fixture
def eval_cases() -> list[EvalCase]:
    """Load and validate the 9 fixed evaluation cases."""
    raw = json.loads(EVAL_CASES_PATH.read_text(encoding="utf-8"))
    return [EvalCase.model_validate(item) for item in raw]


@pytest.fixture
def fake_llm_factory() -> Callable[..., FakeLLM]:
    """Factory fixture producing configured FakeLLM instances."""

    def _create(**kwargs: Any) -> FakeLLM:
        return FakeLLM(**kwargs)

    return _create


@pytest.fixture
def mock_erp_adapter() -> InMemoryMockERPAdapter:
    """Return a fresh in-memory ERPNext mock adapter."""
    return InMemoryMockERPAdapter()
