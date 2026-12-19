"""Embedding functions — NVIDIA NIM when available, ChromaDB default otherwise."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any

from chromadb.api.types import Documents, EmbeddingFunction, Embeddings

NVIDIA_EMBED_URL = "https://integrate.api.nvidia.com/v1/embeddings"
NVIDIA_EMBED_MODEL = "nvidia/nv-embed-v1"
# NV-Embed-v1 has a max batch size — split large batches to avoid 413 errors
NVIDIA_MAX_BATCH = 50


class NvidiaEmbeddingFunction(EmbeddingFunction[Documents]):
    """Uses NVIDIA NIM nv-embed-v1 for high-quality embeddings (free tier available)."""

    def __init__(self, api_key: str, model: str = NVIDIA_EMBED_MODEL) -> None:
        self.api_key = api_key
        self.model = model

    def __call__(self, input: Documents) -> Embeddings:
        all_embeddings: Embeddings = []

        # Batch to avoid payload limits
        for i in range(0, len(input), NVIDIA_MAX_BATCH):
            batch = input[i : i + NVIDIA_MAX_BATCH]
            all_embeddings.extend(self._embed_batch(batch))

        return all_embeddings

    def _embed_batch(self, texts: list[str]) -> list[list[float]]:
        payload = json.dumps({
            "model": self.model,
            "input": texts,
            "input_type": "passage",
            "encoding_format": "float",
        }).encode()

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }

        req = urllib.request.Request(
            NVIDIA_EMBED_URL,
            data=payload,
            headers=headers,
            method="POST",
        )

        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read())

        # Sort by index to maintain order
        sorted_data = sorted(data["data"], key=lambda x: x["index"])
        return [item["embedding"] for item in sorted_data]


def get_embedding_function(config: dict[str, Any] | None = None) -> EmbeddingFunction | None:
    """Return NVIDIA embedding function if API key is configured, else None (ChromaDB default).

    Args:
        config: Config dict with optional nvidia_api_key or llm.api_key for nvidia provider.

    Returns:
        NvidiaEmbeddingFunction if key available, None to use ChromaDB default.
    """
    # Check environment variable first (works without any config file)
    api_key = os.environ.get("NVIDIA_API_KEY", "")

    # Then check config dict
    if not api_key and config:
        api_key = config.get("nvidia_api_key", "")

    # Fall back to LLM config if provider is nvidia
    if not api_key and config:
        llm_config = config.get("llm", {})
        if llm_config.get("provider") == "nvidia":
            api_key = llm_config.get("api_key", "")

    if not api_key:
        return None

    # Verify the key works before committing to it
    try:
        fn = NvidiaEmbeddingFunction(api_key=api_key)
        fn(["test"])
        return fn
    except Exception:
        return None
