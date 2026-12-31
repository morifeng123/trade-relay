"""Offline unit tests for ERPNextClient using httpx.MockTransport."""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Any

import httpx
import pytest

from trade_relay.erp_adapter import ERPAdapterProtocol, ERPNextClient
from trade_relay.schemas import DataSourceRef, QuoteDraft, QuoteLineItem


def _make_client(handler: Any) -> ERPNextClient:
    return ERPNextClient(
        base_url="http://erp.local",
        api_key="test_key",
        api_secret="test_secret",
        default_customer="Demo Trade Buyer",
        transport=httpx.MockTransport(handler),
    )


def test_erpnext_client_satisfies_protocol() -> None:
    client = _make_client(lambda request: httpx.Response(200, json={"data": []}))
    assert isinstance(client, ERPAdapterProtocol)
    client.close()


def test_search_items_maps_sku_candidates_and_keeps_lead_time_independent_of_stock() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "token test_key:test_secret"
        if request.url.path == "/api/resource/Item":
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "name": "SMART-WIFI-PRO",
                            "item_code": "SMART-WIFI-PRO",
                            "item_name": "Smart Wi-Fi Controller Pro",
                            "description": "Supports Wi-Fi and OEM custom firmware",
                            "min_order_qty": 100,
                            "lead_time_days": 14,
                        },
                        {
                            "name": "SMART-WIFI-LITE",
                            "item_code": "SMART-WIFI-LITE",
                            "item_name": "Smart Wi-Fi Controller Lite",
                            "description": "Entry Wi-Fi controller",
                            "min_order_qty": 200,
                            "lead_time_days": 0,
                        },
                        {
                            "name": "ZIGBEE-HUB",
                            "item_code": "ZIGBEE-HUB",
                            "item_name": "Zigbee Hub",
                            "description": "No wireless LAN",
                            "min_order_qty": 0,
                            "lead_time_days": None,
                        },
                    ]
                },
            )
        if request.url.path == "/api/resource/Bin":
            filters = json.loads(request.url.params["filters"])
            item_code = filters[0][3]
            if item_code == "SMART-WIFI-PRO":
                return httpx.Response(200, json={"data": [{"actual_qty": 120}, {"actual_qty": 80}]})
            if item_code == "SMART-WIFI-LITE":
                return httpx.Response(200, json={"data": [{"actual_qty": 800}]})
            return httpx.Response(200, json={"data": []})
        return httpx.Response(404)

    with _make_client(handler) as client:
        results = client.search_items(keywords=["wi-fi"])
        assert [item.item_code for item in results] == ["SMART-WIFI-PRO", "SMART-WIFI-LITE"]

        pro, lite = results
        assert pro.moq == 100
        assert pro.in_stock_qty == 200
        assert pro.lead_time_days == 14
        assert pro.source == DataSourceRef(doctype="Item", record_id="SMART-WIFI-PRO")

        # Stock is 800, but ERP lead_time_days=0 must map to None rather than inferring delivery.
        assert lite.in_stock_qty == 800
        assert lite.lead_time_days is None
        assert lite.source == DataSourceRef(doctype="Item", record_id="SMART-WIFI-LITE")

        custom_only = client.search_items(keywords=["wi-fi"], required_features=["custom"])
        assert [item.item_code for item in custom_only] == ["SMART-WIFI-PRO"]
        assert custom_only[0].matched_features == ["custom"]


def test_get_item_price_returns_decimal_or_none_for_missing_currency() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/resource/Item Price"
        filters = json.loads(request.url.params["filters"])
        currency = filters[1][3]
        if currency == "USD":
            return httpx.Response(200, json={"data": [{"price_list_rate": 25.5}]})
        return httpx.Response(200, json={"data": []})

    with _make_client(handler) as client:
        assert client.get_item_price("SMART-WIFI-PRO", "usd") == Decimal("25.5")
        assert client.get_item_price("SMART-WIFI-PRO", "EUR") is None


def test_get_stock_level_sums_warehouses_and_returns_none_when_empty() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        filters = json.loads(request.url.params["filters"])
        item_code = filters[0][3]
        if item_code == "SMART-WIFI-PRO":
            return httpx.Response(
                200,
                json={"data": [{"actual_qty": 120.0}, {"actual_qty": 80.0}]},
            )
        return httpx.Response(200, json={"data": []})

    with _make_client(handler) as client:
        assert client.get_stock_level("SMART-WIFI-PRO") == 200
        assert client.get_stock_level("UNKNOWN-SKU") is None


def test_create_quotation_draft_posts_draft_payload_and_returns_name() -> None:
    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert request.url.path == "/api/resource/Quotation"
        captured["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(200, json={"data": {"name": "SAL-QTN-2026-00001"}})

    draft = QuoteDraft(
        draft_id="draft-01",
        session_id="sess-01",
        currency="USD",
        items=[
            QuoteLineItem(
                item_code="SMART-WIFI-PRO",
                item_name="Smart Wi-Fi Controller Pro",
                quantity=500,
                unit_price=Decimal("25.50"),
                currency="USD",
                moq=100,
                source=DataSourceRef(doctype="Item Price", record_id="IP-PRO-USD"),
            )
        ],
    )

    with _make_client(handler) as client:
        erp_name = client.create_quotation_draft(draft)

    assert erp_name == "SAL-QTN-2026-00001"
    assert captured["body"] == {
        "quotation_to": "Customer",
        "party_name": "Demo Trade Buyer",
        "currency": "USD",
        "docstatus": 0,
        "items": [{"item_code": "SMART-WIFI-PRO", "qty": 500, "rate": 25.5}],
    }


def test_erpnext_client_propagates_timeout_without_fabricating_data() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("Simulated ERPNext timeout", request=request)

    with _make_client(handler) as client:
        with pytest.raises(httpx.ReadTimeout):
            client.get_item_price("SMART-WIFI-PRO", "USD")
