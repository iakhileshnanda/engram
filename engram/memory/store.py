"""Memory store — SQLite for metadata, ChromaDB for vector search."""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Any

import chromadb
from chromadb.api.types import EmbeddingFunction

from .models import Memory, SearchResult

DEFAULT_DATA_DIR = Path.home() / ".engram"


def _collection_name(embedding_fn: EmbeddingFunction | None) -> str:
    """One index per embedding model, because their vectors can't be mixed."""
    if embedding_fn is None:
        return "memories"
    model = getattr(embedding_fn, "model", type(embedding_fn).__name__)
    return "memories-" + re.sub(r"[^A-Za-z0-9]+", "-", model).strip("-").lower()


class MemoryStore:
    """Dual-store: SQLite (structured queries) + ChromaDB (semantic search)."""

    def __init__(
        self,
        data_dir: Path | None = None,
        embedding_fn: EmbeddingFunction | None = None,
    ) -> None:
        self.data_dir = data_dir or DEFAULT_DATA_DIR
        self.data_dir.mkdir(parents=True, exist_ok=True)

        # SQLite
        self.db_path = self.data_dir / "engram.db"
        self._conn = sqlite3.connect(str(self.db_path))
        self._conn.row_factory = sqlite3.Row
        self._init_db()

        # ChromaDB — use NVIDIA embeddings if available, else default MiniLM
        self._chroma = chromadb.PersistentClient(
            path=str(self.data_dir / "chroma")
        )
        collection_kwargs: dict[str, Any] = {
            "name": _collection_name(embedding_fn),
            "metadata": {"hnsw:space": "cosine"},
        }
        if embedding_fn is not None:
            collection_kwargs["embedding_function"] = embedding_fn
        self._collection = self._chroma.get_or_create_collection(**collection_kwargs)
        self._index_missing()

    def _init_db(self) -> None:
        self._conn.executescript("""
            CREATE TABLE IF NOT EXISTS memories (
                id TEXT PRIMARY KEY,
                content TEXT NOT NULL,
                type TEXT NOT NULL,
                project TEXT DEFAULT '',
                tags TEXT DEFAULT '[]',
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_memories_type ON memories(type);
            CREATE INDEX IF NOT EXISTS idx_memories_project ON memories(project);
            CREATE INDEX IF NOT EXISTS idx_memories_created ON memories(created_at);
        """)
        self._conn.commit()

    def add(self, memory: Memory) -> Memory:
        """Store a memory in both SQLite and ChromaDB. Append-only.

        The row is committed only once the search index has accepted it, so a
        failed save leaves nothing behind that search could never find.
        """
        self._conn.execute(
            "INSERT INTO memories (id, content, type, project, tags, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                memory.id,
                memory.content,
                memory.type,
                memory.project,
                json.dumps(memory.tags),
                memory.created_at,
            ),
        )
        try:
            self._index([memory])
        except Exception:
            self._conn.rollback()
            raise
        self._conn.commit()

        return memory

    def _index(self, memories: list[Memory]) -> None:
        """Add memories to the search index, with metadata for filtering."""
        self._collection.add(
            ids=[m.id for m in memories],
            documents=[m.content for m in memories],
            metadatas=[
                {
                    "type": m.type,
                    "project": m.project,
                    "tags": json.dumps(m.tags),
                    "created_at": m.created_at,
                }
                for m in memories
            ],
        )

    def _index_missing(self) -> None:
        """Index stored memories that search can't find yet.

        Covers saves interrupted halfway and switching to a different embedding model.
        """
        if self._collection.count() >= self.count():
            return
        indexed = set(self._collection.get(include=[])["ids"])
        missing = [m for m in self.list_recent(limit=-1) if m.id not in indexed]
        for i in range(0, len(missing), 100):
            self._index(missing[i : i + 100])

    def search(
        self,
        query: str,
        project: str | None = None,
        type_filter: str | None = None,
        limit: int = 10,
    ) -> list[SearchResult]:
        """Semantic search via ChromaDB, optionally scoped by project/type."""
        where_filters: dict | None = None
        conditions = []
        if project:
            conditions.append({"project": project})
        if type_filter:
            conditions.append({"type": type_filter})

        if len(conditions) == 1:
            where_filters = conditions[0]
        elif len(conditions) > 1:
            where_filters = {"$and": conditions}

        results = self._collection.query(
            query_texts=[query],
            n_results=limit,
            where=where_filters if where_filters else None,
        )

        if not results["ids"] or not results["ids"][0]:
            return []

        # Hydrate full Memory objects from SQLite
        search_results = []
        for mem_id, distance in zip(
            results["ids"][0], results["distances"][0]
        ):
            row = self._conn.execute(
                "SELECT * FROM memories WHERE id = ?", (mem_id,)
            ).fetchone()
            if row:
                memory = Memory(
                    id=row["id"],
                    content=row["content"],
                    type=row["type"],
                    project=row["project"],
                    tags=json.loads(row["tags"]),
                    created_at=row["created_at"],
                )
                search_results.append(SearchResult(memory=memory, score=distance))

        return search_results

    def get(self, memory_id: str) -> Memory | None:
        """Get a single memory by ID."""
        row = self._conn.execute(
            "SELECT * FROM memories WHERE id = ?", (memory_id,)
        ).fetchone()
        if not row:
            return None
        return Memory(
            id=row["id"],
            content=row["content"],
            type=row["type"],
            project=row["project"],
            tags=json.loads(row["tags"]),
            created_at=row["created_at"],
        )

    def list_recent(self, limit: int = 20, project: str | None = None) -> list[Memory]:
        """List recent memories, optionally filtered by project."""
        if project:
            rows = self._conn.execute(
                "SELECT * FROM memories WHERE project = ? ORDER BY created_at DESC LIMIT ?",
                (project, limit),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM memories ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()

        return [
            Memory(
                id=r["id"],
                content=r["content"],
                type=r["type"],
                project=r["project"],
                tags=json.loads(r["tags"]),
                created_at=r["created_at"],
            )
            for r in rows
        ]

    def count(self, project: str | None = None) -> int:
        """Count memories, optionally filtered by project."""
        if project:
            row = self._conn.execute(
                "SELECT COUNT(*) as c FROM memories WHERE project = ?", (project,)
            ).fetchone()
        else:
            row = self._conn.execute("SELECT COUNT(*) as c FROM memories").fetchone()
        return row["c"]

    def list_projects(self) -> list[str]:
        """List all distinct project names."""
        rows = self._conn.execute(
            "SELECT DISTINCT project FROM memories WHERE project != '' ORDER BY project"
        ).fetchall()
        return [r["project"] for r in rows]

    def close(self) -> None:
        self._conn.close()
