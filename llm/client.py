"""LLM client for OpenAI-compatible endpoints."""
import asyncio
from datetime import datetime, timezone
from typing import Any
import os

from openai import AsyncOpenAI
from exceptions import LLMAnalysisError


def _current_time_suffix() -> str:
    """Return current time string for LLM awareness."""
    now = datetime.now(timezone.utc)
    return f"\n\n[系统提示] 当前时间是 {now.year}年{now.month}月{now.day}日，UTC时间。所有关于'最近'、'当前'、'如今'的描述应以这个时间为准，请确保信息不过时。"


class LocalLLM:
    """Async LLM client for LM Studio / Ollama / vLLM."""

    def __init__(self, base_url: str | None = None, api_key: str | None = None,
                 model: str | None = None, timeout: int = 300):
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
        kwargs.setdefault("max_tokens", 8192)
        messages = []
        time_suffix = _current_time_suffix()
        if system:
            messages.append({"role": "system", "content": system + time_suffix})
        else:
            messages.append({"role": "system", "content": time_suffix})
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
        import re
        kwargs.setdefault("max_tokens", 4096)
        text = await self.complete(prompt, system, **kwargs)
        import json
        try:
            text = text.strip()
            # Strip <think>...</think> tags (handles nested/multiple tags)
            text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()
            # Strip markdown code blocks
            if text.startswith("```json"):
                text = text[7:]
            elif text.startswith("```"):
                text = text[3:]
            if text.endswith("```"):
                text = text[:-3]
            text = text.strip()
            return json.loads(text)
        except json.JSONDecodeError as e:
            # Try to extract JSON object/array from anywhere in the response
            try:
                match = re.search(r'(\{[\s\S]*\}|\[[\s\S]*\])', text)
                if match:
                    return json.loads(match.group(1))
            except (json.JSONDecodeError, AttributeError):
                pass
            raise LLMAnalysisError(f"Failed to parse JSON: {e}\nResponse: {text[:500]}") from e