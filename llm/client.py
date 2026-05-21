"""LLM client for OpenAI-compatible endpoints."""
import asyncio
from typing import Any
import os

from openai import AsyncOpenAI
from exceptions import LLMAnalysisError


class LocalLLM:
    """Async LLM client for LM Studio / Ollama / vLLM."""

    def __init__(self, base_url: str | None = None, api_key: str | None = None,
                 model: str | None = None, timeout: int = 120):
        self.base_url = base_url or os.getenv("LLM_BASE_URL", "http://127.0.0.1:1234/v1")
        self.api_key = api_key or os.getenv("LLM_API_KEY", "not-needed")
        self.model = model or os.getenv("LLM_MODEL", "local-model")
        self.timeout = timeout
        self._client = None

    @property
    def client(self) -> AsyncOpenAI:
        if self._client is None:
            self._client = AsyncOpenAI(
                base_url=self.base_url,
                api_key=self.api_key,
                timeout=self.timeout
            )
        return self._client

    async def complete(self, prompt: str, system: str | None = None, **kwargs) -> str:
        """Send a completion request and return the response text."""
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                **kwargs
            )
            return response.choices[0].message.content or ""
        except Exception as e:
            raise LLMAnalysisError(f"LLM request failed: {e}") from e

    async def complete_json(self, prompt: str, system: str | None = None, **kwargs) -> dict[str, Any]:
        """Send a completion request and parse JSON response."""
        text = await self.complete(prompt, system, **kwargs)
        import json
        try:
            # Strip first, then extract JSON from markdown code blocks
            text = text.strip()
            if text.startswith("```json"):
                text = text[7:]
            elif text.startswith("```"):
                text = text[3:]
            if text.endswith("```"):
                text = text[:-3]
            text = text.strip()
            return json.loads(text)
        except json.JSONDecodeError as e:
            raise LLMAnalysisError(f"Failed to parse JSON: {e}\nResponse: {text[:500]}") from e