"""HTTP client adapter for ERPNext (Frappe REST API)."""

from __future__ import annotations

import json
from decimal import Decimal

import httpx

from trade_relay.config import get_settings
from trade_relay.schemas.business import DataSourceRef, QuoteDraft, SkuCandidate


class ERPNextClient:
    """Pure Python ERPNext REST client implementing ERPAdapterProtocol."""

    def __init__(
        self,
        base_url: str | None = None,
        api_key: str | None = None,
        api_secret: str | None = None,
        default_customer: str = "Demo Trade Buyer",
        timeout: float = 10.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        settings = get_settings()
        self._base_url = (base_url or settings.erpnext_base_url).rstrip("/")
        self._default_customer = default_customer
        key = api_key if api_key is not None else settings.erpnext_api_key
        secret = api_secret if api_secret is not None else settings.erpnext_api_secret

        self._client = httpx.Client(
            base_url=self._base_url,
            headers={"Authorization": f"token {key}:{secret}"},
            timeout=timeout,
            transport=transport,
        )

    def close(self) -> None:
        """Close the underlying HTTP connection pool."""
        self._client.close()

    def __enter__(self) -> ERPNextClient:
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self.close()

    def search_items(
        self,
        keywords: list[str],
        required_features: list[str] | None = None,
    ) -> list[SkuCandidate]:
        """Search enabled catalog items and map them to SkuCandidate contracts."""
        params = {
            "fields": json.dumps(
                [
                    "name",
                    "item_code",
                    "item_name",
                    "description",
                    "min_order_qty",
                    "lead_time_days",
                ]
            ),
            "filters": json.dumps([["Item", "disabled", "=", 0]]),
            "limit_page_length": 50,
        }
        response = self._client.get("/api/resource/Item", params=params)
        response.raise_for_status()

        rows = response.json().get("data", [])
        normalized_keywords = [kw.strip().lower() for kw in keywords if kw.strip()]
        features = [feat.strip() for feat in (required_features or []) if feat.strip()]

        candidates: list[SkuCandidate] = []
        for row in rows:
            item_code = str(row.get("item_code") or row.get("name") or "")
            item_name = str(row.get("item_name") or item_code)
            description = str(row.get("description") or "")
            searchable = f"{item_code} {item_name} {description}".lower()

            matched_keywords = [kw for kw in normalized_keywords if kw in searchable]
            if normalized_keywords and not matched_keywords:
                continue

            matched_features = [feat for feat in features if feat.lower() in searchable]
            if len(matched_features) != len(features):
                continue

            raw_moq = row.get("min_order_qty")
            moq = int(raw_moq) if raw_moq is not None and raw_moq > 0 else None

            raw_lead_time = row.get("lead_time_days")
            lead_time_days = (
                int(raw_lead_time) if raw_lead_time is not None and raw_lead_time > 0 else None
            )

            in_stock_qty = self.get_stock_level(item_code)
            match_reason = (
                f"Matched keywords: {', '.join(matched_keywords)}"
                if matched_keywords
                else "Matched active catalog item"
            )
            candidates.append(
                SkuCandidate(
                    item_code=item_code,
                    item_name=item_name,
                    matched_features=matched_features,
                    match_reason=match_reason,
                    moq=moq,
                    in_stock_qty=in_stock_qty,
                    lead_time_days=lead_time_days,
                    source=DataSourceRef(
                        doctype="Item",
                        record_id=str(row.get("name") or item_code),
                    ),
                )
            )

        return candidates

    def get_item_price(self, item_code: str, currency: str) -> Decimal | None:
        """Fetch active selling price for an item in the requested currency."""
        params = {
            "fields": json.dumps(["price_list_rate"]),
            "filters": json.dumps(
                [
                    ["Item Price", "item_code", "=", item_code],
                    ["Item Price", "currency", "=", currency.upper()],
                    ["Item Price", "selling", "=", 1],
                ]
            ),
            "limit_page_length": 1,
        }
        response = self._client.get("/api/resource/Item Price", params=params)
        response.raise_for_status()

        rows = response.json().get("data", [])
        if not rows:
            return None

        rate = rows[0].get("price_list_rate")
        if rate is None:
            return None
        return Decimal(str(rate))

    def get_stock_level(self, item_code: str) -> int | None:
        """Fetch total available stock across warehouses. Does not imply lead time."""
        params = {
            "fields": json.dumps(["actual_qty"]),
            "filters": json.dumps([["Bin", "item_code", "=", item_code]]),
        }
        response = self._client.get("/api/resource/Bin", params=params)
        response.raise_for_status()

        rows = response.json().get("data", [])
        if not rows:
            return None

        total_qty = sum((row.get("actual_qty") or 0) for row in rows)
        return int(total_qty)

    def create_quotation_draft(self, draft: QuoteDraft) -> str:
        """Create a Draft (docstatus=0) Quotation in ERPNext and return its name."""
        payload = {
            "quotation_to": "Customer",
            "party_name": self._default_customer,
            "currency": draft.currency,
            "docstatus": 0,
            "items": [
                {
                    "item_code": item.item_code,
                    "qty": item.quantity,
                    "rate": float(item.unit_price),
                }
                for item in draft.items
            ],
        }
        response = self._client.post("/api/resource/Quotation", json=payload)
        response.raise_for_status()
        return str(response.json()["data"]["name"])
