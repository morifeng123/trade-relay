"""Unit tests for the offline FakeLLM test double."""

from collections.abc import Callable
from typing import Any

import pytest
from pydantic import ValidationError

from trade_relay.agents.fake_llm import FakeLLM
from trade_relay.schemas import InquirySpec


def test_fake_llm_sequential_responses_and_token_tracking(
    fake_llm_factory: Callable[..., FakeLLM],
) -> None:
    llm = fake_llm_factory(responses=["first reply", "second reply"], default_response="fallback")

    assert llm.invoke("hello world") == "first reply"
    assert llm.invoke("follow up prompt") == "second reply"
    assert llm.invoke("extra call") == "fallback"

    assert len(llm.calls) == 3
    assert llm.total_tokens > 0
    assert llm.calls[0].response_preview == "first reply"
    assert llm.calls[0].schema_name is None


def test_fake_llm_keyword_response_takes_priority(
    fake_llm_factory: Callable[..., FakeLLM],
) -> None:
    llm = fake_llm_factory(
        responses=["seq-1"],
        keyword_responses={"moq": "MOQ is 100 units"},
    )

    assert llm.invoke("What is the MOQ for this device?") == "MOQ is 100 units"
    assert llm.invoke("Another question") == "seq-1"


def test_fake_llm_with_structured_output_validates_schema(
    fake_llm_factory: Callable[..., FakeLLM],
) -> None:
    valid_payload: dict[str, Any] = {
        "session_id": "sess-01",
        "language": "en",
        "product_keywords": ["smart device"],
        "required_features": ["wifi"],
        "quantity": 500,
        "target_currency": "USD",
    }
    llm = fake_llm_factory(responses=[valid_payload])
    structured = llm.with_structured_output(InquirySpec)

    spec = structured.invoke("I want 500 Wi-Fi smart devices")
    assert isinstance(spec, InquirySpec)
    assert spec.quantity == 500
    assert llm.calls[0].schema_name == "InquirySpec"


def test_fake_llm_with_structured_output_raises_on_invalid_payload(
    fake_llm_factory: Callable[..., FakeLLM],
) -> None:
    invalid_payload: dict[str, Any] = {
        "session_id": "sess-02",
        "quantity": -10,
    }
    llm = fake_llm_factory(responses=[invalid_payload])
    structured = llm.with_structured_output(InquirySpec)

    with pytest.raises(ValidationError):
        structured.invoke("bad quantity")


def test_fake_llm_fail_on_calls_injects_exception(
    fake_llm_factory: Callable[..., FakeLLM],
) -> None:
    llm = fake_llm_factory(
        responses=["ok-1", "ok-3"],
        fail_on_calls={2: RuntimeError("simulated LLM outage")},
    )

    assert llm.invoke("call 1") == "ok-1"
    with pytest.raises(RuntimeError, match="simulated LLM outage"):
        llm.invoke("call 2")
    assert llm.invoke("call 3") == "ok-3"
