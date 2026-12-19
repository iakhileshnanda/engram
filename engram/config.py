"""Engram configuration — read/write ~/.engram/config.json."""

from __future__ import annotations

import copy
import json
from pathlib import Path

DEFAULT_CONFIG = {
    "nvidia_api_key": "",  # NVIDIA NIM key — enables nv-embed-v1 embeddings (free tier)
    "llm": {
        "provider": "groq",
        "model": "llama-3.3-70b-versatile",
        "base_url": "https://api.groq.com/openai/v1",
        "api_key": "",
        "timeout": 120,
        "temperature": 0.3,
    },
}

CONFIG_PATH = Path.home() / ".engram" / "config.json"


def load_config() -> dict:
    if not CONFIG_PATH.exists():
        return copy.deepcopy(DEFAULT_CONFIG)
    with open(CONFIG_PATH, encoding="utf-8") as f:
        return json.load(f)


def save_config(config: dict) -> None:
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2)
    print(f"Config saved to {CONFIG_PATH}")


def _mask(key: str) -> str:
    return f"…{key[-4:]}" if len(key) > 8 else ("set" if key else "")


def show_config() -> str:
    """The current config as JSON, with API keys masked."""
    config = load_config()
    config["nvidia_api_key"] = _mask(config.get("nvidia_api_key", ""))
    if "llm" in config:
        config["llm"]["api_key"] = _mask(config["llm"].get("api_key", ""))
    return json.dumps(config, indent=2, ensure_ascii=False)
