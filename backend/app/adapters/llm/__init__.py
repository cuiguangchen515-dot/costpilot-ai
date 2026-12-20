"""LLM adapter interface — vendor-agnostic by design.

CostPilot must not be bound to a single model vendor. Engines call
`LLMAdapter.complete(...)`; the concrete implementation is chosen by config.
A no-op `NullLLMAdapter` is provided so the skeleton runs without any key.
"""
from .base import LLMAdapter, LLMRequest, LLMResponse, NullLLMAdapter

__all__ = ["LLMAdapter", "LLMRequest", "LLMResponse", "NullLLMAdapter"]
