"""Data models for Engram."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass
class Memory:
    """A single verbatim memory entry."""

    content: str
    type: str  # bug, decision, idea, learning, note
    project: str = ""
    tags: list[str] = field(default_factory=list)
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    VALID_TYPES = {"bug", "decision", "idea", "learning", "note"}

    def __post_init__(self) -> None:
        if self.type not in self.VALID_TYPES:
            raise ValueError(
                f"Invalid type '{self.type}'. Must be one of: {', '.join(sorted(self.VALID_TYPES))}"
            )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "content": self.content,
            "type": self.type,
            "project": self.project,
            "tags": self.tags,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: dict) -> Memory:
        return cls(
            id=data["id"],
            content=data["content"],
            type=data["type"],
            project=data.get("project", ""),
            tags=data.get("tags", []),
            created_at=data.get("created_at", ""),
        )


@dataclass
class WikiPage:
    """A wiki page in the knowledge brain."""

    name: str  # filename without .md
    title: str
    content: str
    links: list[str] = field(default_factory=list)  # outgoing [[wikilinks]]
    updated_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


@dataclass
class SearchResult:
    """A memory search result with relevance score."""

    memory: Memory
    score: float  # 0.0 = perfect match, higher = less relevant (ChromaDB distance)

    @property
    def relevance(self) -> float:
        """Normalized relevance: 1.0 = perfect, 0.0 = irrelevant."""
        return max(0.0, 1.0 - self.score)
