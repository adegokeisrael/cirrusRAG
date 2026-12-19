"""Model-agnostic LLM clients.

All baselines and CIRRUS use the same client so comparisons share one
generator. ``openai`` works with any OpenAI-compatible server (OpenAI, Azure
via proxy, vLLM, TGI, LM Studio, Together, Groq). ``ollama`` is the same
protocol at Ollama's local endpoint. ``anthropic`` uses the Messages API.
``extractive`` means no LLM: answers are composed deterministically from the
evidence package (reproducible, zero cost, useful for tests and CI).
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Protocol

from cirrus.config import LLMConfig
from cirrus.text import estimate_tokens


@dataclass
class LLMResult:
    text: str
    prompt_tokens: int
    completion_tokens: int
    latency_ms: float
    model: str


class LLMClient(Protocol):
    model: str

    def complete(self, system: str, user: str) -> LLMResult: ...


class OpenAICompatibleLLM:
    def __init__(self, cfg: LLMConfig, default_base: str = "https://api.openai.com/v1"):
        import httpx

        self.cfg = cfg
        self.model = cfg.model
        headers = {"Authorization": f"Bearer {cfg.api_key}"} if cfg.api_key else {}
        self._client = httpx.Client(base_url=(cfg.base_url or default_base).rstrip("/"), headers=headers, timeout=cfg.timeout_s)

    def complete(self, system: str, user: str) -> LLMResult:
        t0 = time.perf_counter()
        resp = self._client.post(
            "/chat/completions",
            json={
                "model": self.model,
                "temperature": self.cfg.temperature,
                "max_tokens": self.cfg.max_tokens,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            },
        )
        resp.raise_for_status()
        data = resp.json()
        text = data["choices"][0]["message"]["content"] or ""
        usage = data.get("usage") or {}
        return LLMResult(
            text=text,
            prompt_tokens=int(usage.get("prompt_tokens") or estimate_tokens(system + user)),
            completion_tokens=int(usage.get("completion_tokens") or estimate_tokens(text)),
            latency_ms=(time.perf_counter() - t0) * 1000,
            model=self.model,
        )


class AnthropicLLM:
    def __init__(self, cfg: LLMConfig):
        import httpx

        self.cfg = cfg
        self.model = cfg.model
        self._client = httpx.Client(
            base_url=(cfg.base_url or "https://api.anthropic.com").rstrip("/"),
            headers={"x-api-key": cfg.api_key or "", "anthropic-version": "2023-06-01", "content-type": "application/json"},
            timeout=cfg.timeout_s,
        )

    def complete(self, system: str, user: str) -> LLMResult:
        t0 = time.perf_counter()
        resp = self._client.post(
            "/v1/messages",
            json={
                "model": self.model,
                "max_tokens": self.cfg.max_tokens,
                "temperature": self.cfg.temperature,
                "system": system,
                "messages": [{"role": "user", "content": user}],
            },
        )
        resp.raise_for_status()
        data = resp.json()
        text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
        usage = data.get("usage") or {}
        return LLMResult(
            text=text,
            prompt_tokens=int(usage.get("input_tokens") or estimate_tokens(system + user)),
            completion_tokens=int(usage.get("output_tokens") or estimate_tokens(text)),
            latency_ms=(time.perf_counter() - t0) * 1000,
            model=self.model,
        )


def build_llm(cfg: LLMConfig) -> LLMClient | None:
    if cfg.provider == "openai":
        return OpenAICompatibleLLM(cfg)
    if cfg.provider == "ollama":
        return OpenAICompatibleLLM(cfg, default_base="http://localhost:11434/v1")
    if cfg.provider == "anthropic":
        return AnthropicLLM(cfg)
    return None
