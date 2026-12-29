"""Protocol defining the boundary between agents and ERPNext."""

from decimal import Decimal
from typing import Protocol, runtime_checkable

from trade_relay.schemas.business import QuoteDraft, SkuCandidate


@runtime_checkable
class ERPAdapterProtocol(Protocol):
    """Pure Python contract for querying and drafting ERPNext records."""

    def search_items(
        self,
        keywords: list[str],
        required_features: list[str] | None = None,
    ) -> list[SkuCandidate]:
        """Search catalog items matching keywords and optional required features."""
        ...

    def get_item_price(self, item_code: str, currency: str) -> Decimal | None:
        """Fetch active unit price for an item in the requested currency."""
        ...

    def get_stock_level(self, item_code: str) -> int | None:
        """Fetch available stock quantity. Does not represent confirmed lead time."""
        ...

    def create_quotation_draft(self, draft: QuoteDraft) -> str:
        """Create a draft quotation record and return its ERP record identifier."""
        ...
