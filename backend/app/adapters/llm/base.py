"""Vendor-neutral LLM adapter contract."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Optional

from pydantic import BaseModel, Field


class LLMMessage(BaseModel):
    role: str          # "system" | "user" | "assistant"
    content: str


class LLMRequest(BaseModel):
    messages: list[LLMMessage] = Field(default_factory=list)
    temperature: float = 0.2
    max_tokens: Optional[int] = None
    tools: list[dict[str, Any]] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class LLMResponse(BaseModel):
    content: str = ""
    tool_calls: list[dict[str, Any]] = Field(default_factory=list)
    model: str = ""
    raw: dict[str, Any] = Field(default_factory=dict)


class LLMAdapter(ABC):
    """Interface every model backend (OpenAI-compatible, local, etc.) implements."""

    name: str = "abstract"

    @abstractmethod
    def complete(self, request: LLMRequest) -> LLMResponse:
        ...

    @abstractmethod
    def is_available(self) -> bool:
        ...


class NullLLMAdapter(LLMAdapter):
    """Safe default: never calls a model. Used so the skeleton runs keyless.

    Engines that need real generation must fail loudly (not fake results) when
    this adapter is in use — see `requires_real_model()` guard below.
    """

    name = "null"

    def is_available(self) -> bool:
        return False

    def complete(self, request: LLMRequest) -> LLMResponse:
        raise RuntimeError(
            "NullLLMAdapter cannot generate content. Configure a real LLM adapter "
            "(e.g. OpenAI-compatible) before using AI design features."
        )


def requires_real_model(adapter: LLMAdapter) -> None:
    """Guard for engine code: refuse to fabricate a result without a real model."""
    if not adapter.is_available():
        raise RuntimeError(
            "AI generation requested but no real LLM adapter is configured. "
            "This is intentional: CostPilot must not emit fake design results."
        )
