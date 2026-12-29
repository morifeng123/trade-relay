"""Minimal FastAPI app entry point."""

from fastapi import FastAPI

from trade_relay import __version__
from trade_relay.config import get_settings


def create_app() -> FastAPI:
    """Create and configure the TradeRelay FastAPI application."""
    settings = get_settings()
    application = FastAPI(
        title="TradeRelay API",
        version=__version__,
        description="Multi-Agent AI backend for global trade show inquiries and quotations.",
    )

    @application.get("/health")
    def health() -> dict[str, str]:
        return {
            "status": "ok",
            "app": "trade-relay",
            "version": __version__,
            "llm_mode": settings.llm_mode,
        }

    return application


app = create_app()
