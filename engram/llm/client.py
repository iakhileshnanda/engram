"""LLM client — unified interface for multiple providers (standalone CLI mode only)."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

# Provider defaults — base URLs and recommended models
PROVIDERS = {
    "groq": {
        "base_url": "https://api.groq.com/openai/v1",
        "model": "llama-3.3-70b-versatile",
    },
    "nvidia": {
        "base_url": "https://integrate.api.nvidia.com/v1",
        "model": "meta/llama-3.3-70b-instruct",
    },
    "ollama": {
        "base_url": "http://localhost:11434",
        "model": "llama3.2",
    },
    "openrouter": {
        "base_url": "https://openrouter.ai/api/v1",
        "model": "meta-llama/llama-3.3-70b-instruct:free",
    },
    "openai": {
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
    },
    "anthropic": {
        "base_url": "https://api.anthropic.com/v1",
        "model": "claude-haiku-4-5-20251001",
    },
}

PROVIDER_NAMES = list(PROVIDERS.keys())


@dataclass
class LLMConfig:
    """LLM provider configuration."""

    provider: str = "groq"
    model: str = "llama-3.3-70b-versatile"
    base_url: str = "https://api.groq.com/openai/v1"
    api_key: str = ""
    timeout: int = 120
    temperature: float = 0.3

    @classmethod
    def from_env(cls) -> LLMConfig:
        """Load config from environment variables."""
        provider = os.environ.get("ENGRAM_LLM_PROVIDER", "groq")
        defaults = PROVIDERS.get(provider, PROVIDERS["groq"])

        return cls(
            provider=provider,
            base_url=os.environ.get("ENGRAM_BASE_URL") or defaults["base_url"],
            model=os.environ.get("ENGRAM_MODEL") or defaults["model"],
            api_key=os.environ.get("ENGRAM_API_KEY", ""),
            timeout=int(os.environ.get("ENGRAM_TIMEOUT", "120")),
            temperature=float(os.environ.get("ENGRAM_TEMPERATURE", "0.3")),
        )

    @classmethod
    def from_file(cls, config_path: Path | None = None) -> LLMConfig:
        """Load config from ~/.engram/config.json, falling back to env."""
        path = config_path or (Path.home() / ".engram" / "config.json")
        if not path.exists():
            return cls.from_env()

        with open(path, encoding="utf-8") as f:
            data = json.load(f)

        config = cls.from_env()
        llm_data = data.get("llm", {})
        for key, value in llm_data.items():
            if hasattr(config, key):
                setattr(config, key, value)
        return config


class LLMClient:
    """Unified LLM client. Routes to the correct API based on provider."""

    def __init__(self, config: LLMConfig | None = None) -> None:
        self.config = config or LLMConfig.from_file()

    def complete(self, prompt: str, system: str = "") -> str:
        """Send a completion request. Returns the response text."""
        if self.config.provider == "ollama":
            return self._ollama(prompt, system)
        elif self.config.provider == "anthropic":
            return self._anthropic(prompt, system)
        else:
            # Groq, NVIDIA, OpenAI, OpenRouter — all OpenAI-compatible
            return self._openai_compat(prompt, system)

    def is_available(self) -> bool:
        """Check if the LLM backend is reachable."""
        try:
            if self.config.provider == "ollama":
                req = urllib.request.Request(
                    f"{self.config.base_url}/api/tags",
                    method="GET",
                )
                with urllib.request.urlopen(req, timeout=5):
                    return True
            else:
                return bool(self.config.api_key)
        except Exception:
            return False

    # ── Provider implementations ────────────────────────────────────

    def _ollama(self, prompt: str, system: str) -> str:
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        payload = json.dumps({
            "model": self.config.model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": self.config.temperature},
        }).encode()

        req = urllib.request.Request(
            f"{self.config.base_url}/api/chat",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.config.timeout) as resp:
            data = json.loads(resp.read())
            return data["message"]["content"].strip()

    def _openai_compat(self, prompt: str, system: str) -> str:
        """Works for Groq, NVIDIA NIM, OpenAI, OpenRouter — all OpenAI-compatible."""
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        payload = json.dumps({
            "model": self.config.model,
            "messages": messages,
            "temperature": self.config.temperature,
        }).encode()

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.config.api_key}",
        }
        req = urllib.request.Request(
            f"{self.config.base_url}/chat/completions",
            data=payload,
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.config.timeout) as resp:
            data = json.loads(resp.read())
            return data["choices"][0]["message"]["content"].strip()

    def _anthropic(self, prompt: str, system: str) -> str:
        payload = json.dumps({
            "model": self.config.model,
            "max_tokens": 4096,
            "temperature": self.config.temperature,
            "system": system or "You are a helpful assistant.",
            "messages": [{"role": "user", "content": prompt}],
        }).encode()

        headers = {
            "Content-Type": "application/json",
            "x-api-key": self.config.api_key,
            "anthropic-version": "2023-06-01",
        }
        req = urllib.request.Request(
            f"{self.config.base_url}/messages",
            data=payload,
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.config.timeout) as resp:
            data = json.loads(resp.read())
            return data["content"][0]["text"].strip()
