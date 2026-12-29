"""Smoke tests for FastAPI health endpoint, ERP adapter protocol, and LangGraph import."""

from decimal import Decimal
from typing import TypedDict

import pytest
from fastapi.testclient import TestClient
from langgraph.graph import END, START, StateGraph

from tests.conftest import InMemoryMockERPAdapter
from trade_relay.api.app import app
from trade_relay.erp_adapter import ERPAdapterProtocol
from trade_relay.schemas import DataSourceRef, QuoteDraft, QuoteLineItem


def test_health_endpoint_returns_ok() -> None:
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["app"] == "trade-relay"
    assert payload["llm_mode"] == "fake"


def test_mock_erp_adapter_satisfies_protocol_and_idempotency(
    mock_erp_adapter: InMemoryMockERPAdapter,
) -> None:
    assert isinstance(mock_erp_adapter, ERPAdapterProtocol)

    items = mock_erp_adapter.search_items(keywords=["wifi"], required_features=["custom"])
    assert [item.item_code for item in items] == ["SMART-WIFI-PRO"]
    assert mock_erp_adapter.get_item_price("SMART-WIFI-PRO", "USD") == Decimal("25.50")
    assert mock_erp_adapter.get_item_price("SMART-WIFI-PRO", "EUR") is None
    assert mock_erp_adapter.get_stock_level("SMART-WIFI-PRO") == 200

    draft = QuoteDraft(
        draft_id="draft-idem-1",
        session_id="sess-idem",
        currency="USD",
        idempotency_key="idem-key-001",
        items=[
            QuoteLineItem(
                item_code="SMART-WIFI-PRO",
                item_name="Smart Wi-Fi Controller Pro",
                quantity=100,
                unit_price=Decimal("25.50"),
                currency="USD",
                moq=100,
                source=DataSourceRef(doctype="Item Price", record_id="IP-PRO-USD"),
            )
        ],
    )
    first_id = mock_erp_adapter.create_quotation_draft(draft)
    second_id = mock_erp_adapter.create_quotation_draft(draft)
    assert first_id == second_id
    assert len(mock_erp_adapter.created_drafts) == 1


def test_mock_erp_adapter_timeout_mode() -> None:
    adapter = InMemoryMockERPAdapter(timeout_mode=True)
    with pytest.raises(TimeoutError):
        adapter.get_stock_level("SMART-WIFI-PRO")


def test_langgraph_state_graph_compiles_on_python_310() -> None:
    class PingState(TypedDict):
        message: str

    def ping_node(state: PingState) -> PingState:
        return {"message": f"{state['message']}:pong"}

    builder = StateGraph(PingState)
    builder.add_node("ping", ping_node)
    builder.add_edge(START, "ping")
    builder.add_edge("ping", END)

    graph = builder.compile()
    result = graph.invoke({"message": "ping"})
    assert result == {"message": "ping:pong"}
