"""MCP server — exposes Engram tools to any AI agent (Claude Code, Cursor, etc.)."""

from __future__ import annotations

from pathlib import Path

from mcp.server.fastmcp import FastMCP

from ..config import load_config
from ..memory.embeddings import get_embedding_function
from ..memory.models import Memory
from ..memory.store import MemoryStore
from ..thinking.engine import ThinkingEngine
from ..wiki.engine import WikiEngine

mcp = FastMCP(
    "engram",
    instructions="""Engram is a personal knowledge store. You are the brain — Engram is the storage.

After storing important memories (bugs, decisions, learnings), check if relevant wiki pages
should be updated. Use wiki_get to read existing pages and wiki_update to integrate new knowledge.
Skip wiki updates for trivial notes. Read AGENTS.md in the project root for full guidelines.""",
)

DATA_DIR = Path.home() / ".engram"

# Singleton instances — avoid cold-starting SQLite + ChromaDB on every tool call
_store_instance: MemoryStore | None = None
_wiki_instance: WikiEngine | None = None


def _store() -> MemoryStore:
    global _store_instance
    if _store_instance is None:
        config = load_config()
        embedding_fn = get_embedding_function(config)
        _store_instance = MemoryStore(DATA_DIR, embedding_fn=embedding_fn)
    return _store_instance


def _wiki() -> WikiEngine:
    global _wiki_instance
    if _wiki_instance is None:
        _wiki_instance = WikiEngine(DATA_DIR / "wiki")
    return _wiki_instance


# ── Memory tools ─────────────────────────────────────────────────────


@mcp.tool()
def memory_add(
    content: str,
    type: str,
    project: str = "",
    tags: list[str] | None = None,
) -> str:
    """Store a memory verbatim. Never summarize — save the raw content exactly as given.

    After calling this, consider updating relevant wiki pages via wiki_get + wiki_update
    if the memory contains a bug fix, architectural decision, or important learning.

    Args:
        content: The full verbatim content to remember
        type: One of: bug, decision, idea, learning, note
        project: Project name (e.g. 'myapp', 'portfolio')
        tags: Optional list of tags for categorization
    """
    store = _store()
    memory = Memory(
        content=content,
        type=type,
        project=project,
        tags=tags or [],
    )
    store.add(memory)
    count = store.count(project=project or None)

    wiki = _wiki()
    pages = wiki.list_pages()
    pages_hint = f"Existing wiki pages: {', '.join(pages)}" if pages else "No wiki pages yet."

    return (
        f"Stored memory {memory.id} (type={type}, project={project or 'none'}, "
        f"tags={memory.tags}). "
        f"Total memories: {count}. {pages_hint}"
    )


@mcp.tool()
def memory_search(
    query: str,
    project: str | None = None,
    type_filter: str | None = None,
    limit: int = 10,
) -> str:
    """Semantic search across all stored memories.

    Args:
        query: Natural language search query
        project: Optional project filter
        type_filter: Optional type filter (bug, decision, idea, learning, note)
        limit: Max results (default 10)
    """
    store = _store()
    results = store.search(query, project=project, type_filter=type_filter, limit=limit)

    if not results:
        return "No memories found."

    lines = []
    for r in results:
        meta = f"[{r.memory.type}]"
        if r.memory.project:
            meta += f" [{r.memory.project}]"
        tags = f" tags:{','.join(r.memory.tags)}" if r.memory.tags else ""
        lines.append(
            f"- ({r.relevance:.0%}) {meta}{tags} {r.memory.content}"
        )

    return "\n".join(lines)


@mcp.tool()
def memory_list(
    project: str | None = None,
    limit: int = 20,
) -> str:
    """List recent memories, optionally filtered by project.

    Args:
        project: Optional project filter
        limit: Max results (default 20)
    """
    store = _store()
    memories = store.list_recent(limit=limit, project=project)
    projects = store.list_projects()
    total = store.count()

    lines = [f"Total: {total} memories across projects: {', '.join(projects) or 'none'}\n"]
    for m in memories:
        tags = f" tags:{','.join(m.tags)}" if m.tags else ""
        lines.append(f"- [{m.type}] [{m.project or 'none'}]{tags} {m.content[:150]}")

    return "\n".join(lines)


# ── Wiki tools ───────────────────────────────────────────────────────


@mcp.tool()
def wiki_get(page_name: str) -> str:
    """Read a wiki page by name. Returns the full markdown content.

    Args:
        page_name: Page name without .md extension (e.g. 'angular-patterns', 'myapp')
    """
    engine = _wiki()
    page = engine.get_page(page_name)
    if not page:
        available = engine.list_pages()
        return f"Page '{page_name}' not found. Available: {', '.join(available) or 'none'}"
    return page.content


@mcp.tool()
def wiki_update(page_name: str, content: str) -> str:
    """Create or update a wiki page with markdown content.

    Use [[wikilinks]] to cross-reference other pages. Page names are lowercase-hyphenated.
    Always start pages with a # heading. Preserve existing content — extend, don't replace.

    Args:
        page_name: Page name without .md extension (lowercase-hyphenated)
        content: Full markdown content for the page
    """
    engine = _wiki()
    page = engine.update_page(page_name, content)
    return f"Updated wiki page: [[{page.name}]] ({len(page.links)} wikilinks)"


@mcp.tool()
def wiki_list() -> str:
    """List all wiki pages with their titles."""
    engine = _wiki()
    pages = engine.list_pages()
    if not pages:
        return "No wiki pages yet. Create one with wiki_update."

    lines = []
    for name in pages:
        page = engine.get_page(name)
        title = page.title if page else name
        lines.append(f"- [[{name}]] — {title}")
    return "\n".join(lines)


# ── Thinking brain ───────────────────────────────────────────────────


@mcp.tool()
def ask(question: str, project: str | None = None) -> str:
    """Search memories, detect patterns, and return structured context for reasoning.

    Returns relevant memories + detected patterns (repeated bugs, past solutions,
    architectural decisions, recurring themes). Use this as context to formulate
    your answer to the user.

    Args:
        question: Natural language question
        project: Optional project scope
    """
    store = _store()
    wiki = _wiki()
    engine = ThinkingEngine(store, wiki)
    result = engine.ask(question, project=project)
    return result.answer


def run_server() -> None:
    """Start the MCP server via stdio transport."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    run_server()
