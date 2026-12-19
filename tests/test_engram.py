"""Offline tests: a tiny word-count embedding stands in for the real model."""

import json

import pytest
from chromadb.api.types import EmbeddingFunction

from engram import config
from engram.memory.models import Memory
from engram.memory.store import MemoryStore
from engram.wiki.engine import WikiEngine

WORDS = ["login", "token", "redis", "cache", "colour", "button"]


class FakeEmbedding(EmbeddingFunction):
    def __init__(self, model="fake", size=6):
        self.model, self.size, self.broken = model, size, False

    def __call__(self, input):
        if self.broken:
            raise RuntimeError("embedding service is down")
        return [([float(w in t.lower()) for w in WORDS] + [0.1] * 4)[: self.size] for t in input]


@pytest.fixture
def wiki(tmp_path):
    return WikiEngine(tmp_path / "wiki")


def test_search_finds_the_right_memory_and_respects_filters(tmp_path):
    store = MemoryStore(tmp_path, FakeEmbedding())
    store.add(Memory("Login token expired", "bug", project="a"))
    store.add(Memory("Redis cache chosen", "decision", project="b"))
    assert store.search("token login")[0].memory.content == "Login token expired"
    assert [r.memory.project for r in store.search("login", project="b")] == ["b"]


def test_failed_save_leaves_nothing_behind(tmp_path):
    fn = FakeEmbedding()
    store = MemoryStore(tmp_path, fn)
    fn.broken = True
    with pytest.raises(Exception):
        store.add(Memory("Login token expired", "bug"))
    fn.broken = False
    assert store.count() == 0


def test_memory_missing_from_search_is_repaired_on_start(tmp_path):
    store = MemoryStore(tmp_path, FakeEmbedding())
    memory = store.add(Memory("Login token expired", "bug"))
    store._collection.delete(ids=[memory.id])
    assert store.search("login") == []
    assert len(MemoryStore(tmp_path, FakeEmbedding()).search("login")) == 1


def test_switching_embedding_model_keeps_memories_searchable(tmp_path):
    MemoryStore(tmp_path, FakeEmbedding()).add(Memory("Login token expired", "bug"))
    other = MemoryStore(tmp_path, FakeEmbedding("vendor/bigger-model", size=10))
    assert len(other.search("login")) == 1


@pytest.mark.parametrize("name", ["../escaped", "..\\escaped", "/tmp/x", "C:x", ".hidden", "", "index", "Log"])
def test_unsafe_or_reserved_page_names_are_refused(wiki, name):
    with pytest.raises(ValueError):
        wiki.update_page(name, "# x")


def test_reading_outside_the_wiki_is_refused(wiki):
    (wiki.wiki_dir.parent / "secret.md").write_text("secret")
    assert wiki.get_page("../secret") is None


def test_pages_keep_every_language_and_every_version(wiki):
    for i in range(5):
        wiki.update_page("notes", f"# नमस्ते 🔴 v{i}")
    assert wiki.get_page("notes").title == "नमस्ते 🔴 v4"
    assert len(list((wiki.wiki_dir / ".snapshots" / "notes").glob("*.md"))) == 4


def test_config_show_hides_keys_and_defaults_stay_clean(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CONFIG_PATH", tmp_path / "config.json")
    cfg = config.load_config()
    cfg["nvidia_api_key"] = cfg["llm"]["api_key"] = "example-key-1234"
    assert config.DEFAULT_CONFIG["llm"]["api_key"] == ""
    config.save_config(cfg)
    assert "example-key" not in config.show_config()
    assert json.loads(config.show_config())["nvidia_api_key"] == "…1234"


def test_mcp_server_exposes_its_tools():
    import asyncio

    from engram.mcp.server import mcp

    names = {tool.name for tool in asyncio.run(mcp.list_tools())}
    assert names == {"memory_add", "memory_search", "memory_list", "wiki_get", "wiki_update", "wiki_list", "ask"}
