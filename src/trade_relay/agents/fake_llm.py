"""Deterministic FakeLLM test double for offline development and pytest."""

from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


def _estimate_tokens(text: str) -> int:
    """Deterministic token estimate avoiding external tokenizer dependencies."""
    if not text:
        return 0
    return max(1, len(text) // 4)


class FakeLLMCall(BaseModel):
    """Audit record captured for each FakeLLM invocation."""

    prompt: str
    schema_name: str | None = None
    response_preview: str
    prompt_tokens: int
    completion_tokens: int


class _StructuredFakeLLM(Generic[T]):
    """Lightweight wrapper returned by FakeLLM.with_structured_output."""

    def __init__(self, parent: FakeLLM, schema: type[T]) -> None:
        self._parent = parent
        self._schema = schema

    def invoke(self, prompt: str) -> T:
        raw = self._parent._invoke_with_schema(prompt, schema_name=self._schema.__name__)
        return self._schema.model_validate(raw)


class FakeLLM:
    """Configurable fake LLM supporting sequential replies, keyword routing, and fault injection.

    Resolution priority for each invoke():
    1. If the 1-indexed call number is in ``fail_on_calls``, raise that exception.
    2. First matching substring key in ``keyword_responses`` (case-insensitive).
    3. Next item from ``responses`` (in FIFO order).
    4. ``default_response``.
    """

    def __init__(
        self,
        responses: list[Any] | None = None,
        keyword_responses: dict[str, Any] | None = None,
        default_response: Any = "ok",
        fail_on_calls: dict[int, Exception] | None = None,
    ) -> None:
        self._responses: list[Any] = list(responses) if responses is not None else []
        self._keyword_responses: dict[str, Any] = dict(keyword_responses or {})
        self._default_response: Any = default_response
        self._fail_on_calls: dict[int, Exception] = dict(fail_on_calls or {})
        self._call_count = 0
        self._calls: list[FakeLLMCall] = []

    def invoke(self, prompt: str) -> Any:
        """Invoke the fake model and return the resolved response."""
        return self._invoke_with_schema(prompt, schema_name=None)

    def _invoke_with_schema(self, prompt: str, schema_name: str | None) -> Any:
        self._call_count += 1
        if self._call_count in self._fail_on_calls:
            raise self._fail_on_calls[self._call_count]

        response = self._resolve_response(prompt)
        preview = str(response)
        self._calls.append(
            FakeLLMCall(
                prompt=prompt,
                schema_name=schema_name,
                response_preview=preview[:200],
                prompt_tokens=_estimate_tokens(prompt),
                completion_tokens=_estimate_tokens(preview),
            )
        )
        return response

    def _resolve_response(self, prompt: str) -> Any:
        prompt_lower = prompt.lower()
        for keyword, candidate in self._keyword_responses.items():
            if keyword.lower() in prompt_lower:
                return candidate
        if self._responses:
            return self._responses.pop(0)
        return self._default_response

    def with_structured_output(self, schema: type[T]) -> _StructuredFakeLLM[T]:
        """Return a wrapper that validates fake output against a Pydantic model."""
        return _StructuredFakeLLM(parent=self, schema=schema)

    @property
    def calls(self) -> list[FakeLLMCall]:
        """Return a shallow copy of recorded call history."""
        return list(self._calls)

    @property
    def total_tokens(self) -> int:
        """Return total estimated prompt + completion tokens across all recorded calls."""
        return sum(call.prompt_tokens + call.completion_tokens for call in self._calls)
