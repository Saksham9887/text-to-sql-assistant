"""LLM client wrapper.

The assistant only needs an object with a ``complete(system, user) -> str``
method, which keeps it easy to test with a fake model and easy to swap
providers.
"""
from __future__ import annotations

import os
from typing import Protocol


class LLMClient(Protocol):
    def complete(self, system: str, user: str) -> str: ...


class AnthropicClient:
    """Thin wrapper around the Anthropic Messages API."""

    def __init__(self, model: str | None = None, max_tokens: int = 1000) -> None:
        if not os.getenv("ANTHROPIC_API_KEY"):
            raise RuntimeError(
                "ANTHROPIC_API_KEY is not set. Create a key at "
                "https://console.anthropic.com and export it first."
            )
        import anthropic  # imported lazily so tests run without the package

        self._client = anthropic.Anthropic()
        self.model = model or os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")
        self.max_tokens = max_tokens

    def complete(self, system: str, user: str) -> str:
        response = self._client.messages.create(
            model=self.model,
            max_tokens=self.max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        return "".join(
            block.text for block in response.content if getattr(block, "type", "") == "text"
        )
