"""Engram CLI — add memories, ask questions, manage wiki."""

from __future__ import annotations

import sys
from pathlib import Path

import click
from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table

from .config import load_config
from .memory.embeddings import get_embedding_function
from .memory.models import Memory
from .memory.store import MemoryStore
from .thinking.engine import ThinkingEngine
from .wiki.engine import WikiEngine

# Windows pipes default to a legacy encoding that can't hold emoji
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8")

console = Console()


def _get_data_dir() -> Path:
    return Path.home() / ".engram"


def _store() -> MemoryStore:
    config = load_config()
    embedding_fn = get_embedding_function(config)
    return MemoryStore(_get_data_dir(), embedding_fn=embedding_fn)


def _wiki() -> WikiEngine:
    return WikiEngine(_get_data_dir() / "wiki")


@click.group()
def main() -> None:
    """Engram — store everything, forget nothing."""


# ── Memory commands ──────────────────────────────────────────────────


@main.command()
@click.argument("content")
@click.option(
    "--type", "-t",
    "memory_type",
    required=True,
    type=click.Choice(sorted(Memory.VALID_TYPES)),
    help="Memory type",
)
@click.option("--project", "-p", default="", help="Project name")
@click.option("--tags", "-g", default="", help="Comma-separated tags")
@click.option("--synthesize", "-s", is_flag=True, default=False,
              help="Run LLM wiki synthesis after storing (requires configured LLM)")
def add(content: str, memory_type: str, project: str, tags: str, synthesize: bool) -> None:
    """Store a new memory verbatim.

    By default, just stores the memory. Use --synthesize to also update
    the wiki via a configured LLM (Ollama, OpenAI, Anthropic).

    When used via MCP with an AI agent, the agent handles wiki updates directly.
    """
    store = _store()
    tag_list = [t.strip() for t in tags.split(",") if t.strip()] if tags else []

    memory = Memory(content=content, type=memory_type, project=project, tags=tag_list)
    store.add(memory)
    store.close()

    console.print(
        Panel(
            f"[bold green]Stored[/] memory [cyan]{memory.id}[/]\n"
            f"Type: {memory.type} | Project: {project or '(none)'} | Tags: {', '.join(tag_list) or '(none)'}",
            title="Memory Added",
        )
    )

    if not synthesize:
        return

    _run_synthesis(memory)


@main.command()
@click.option("--last", "-n", default=5, help="Synthesize the last N memories")
@click.option("--project", "-p", default=None, help="Filter by project")
def ingest(last: int, project: str | None) -> None:
    """Run LLM wiki synthesis on recent memories.

    Use this to catch up the wiki when you've been adding memories without --synthesize,
    or when using Engram standalone without an AI agent.
    """
    from .llm.client import LLMClient
    from .llm.wiki_updater import WikiUpdater

    llm = LLMClient()
    if not llm.is_available():
        console.print(
            "[red]No LLM available.[/]\n"
            "Configure one with: engram config set-llm"
        )
        return

    store = _store()
    memories = store.list_recent(limit=last, project=project)
    store.close()

    if not memories:
        console.print("[yellow]No memories to ingest.[/]")
        return

    wiki = _wiki()
    updater = WikiUpdater(wiki, llm)

    console.print(f"Ingesting {len(memories)} memories into wiki...")
    all_touched: list[str] = []
    for mem in memories:
        with console.status(f"[dim]Processing: {mem.content[:50]}...[/]"):
            touched = updater.ingest(mem)
            all_touched.extend(touched)

    if all_touched:
        unique = sorted(set(all_touched))
        pages = ", ".join(f"[[{p}]]" for p in unique)
        console.print(f"[green]Wiki updated:[/] {escape(pages)}")
    else:
        console.print("[dim]No wiki changes needed.[/]")


@main.command()
@click.argument("query")
@click.option("--project", "-p", default=None, help="Filter by project")
@click.option("--type", "-t", "type_filter", default=None, help="Filter by type")
@click.option("--limit", "-n", default=10, help="Max results")
def search(query: str, project: str | None, type_filter: str | None, limit: int) -> None:
    """Semantic search over memories."""
    store = _store()
    results = store.search(query, project=project, type_filter=type_filter, limit=limit)
    store.close()

    if not results:
        console.print("[yellow]No memories found.[/]")
        return

    table = Table(title=f"Search: '{query}'")
    table.add_column("ID", style="cyan", width=12)
    table.add_column("Rel", justify="right", width=5)
    table.add_column("Type", width=10)
    table.add_column("Project", width=12)
    table.add_column("Content", overflow="fold")

    for r in results:
        table.add_row(
            r.memory.id,
            f"{r.relevance:.0%}",
            r.memory.type,
            r.memory.project or "-",
            escape(r.memory.content[:120] + ("..." if len(r.memory.content) > 120 else "")),
        )

    console.print(table)


@main.command()
@click.option("--project", "-p", default=None, help="Filter by project")
@click.option("--limit", "-n", default=20, help="Max results")
def recent(project: str | None, limit: int) -> None:
    """List recent memories."""
    store = _store()
    memories = store.list_recent(limit=limit, project=project)
    store.close()

    if not memories:
        console.print("[yellow]No memories found.[/]")
        return

    table = Table(title="Recent Memories")
    table.add_column("ID", style="cyan", width=12)
    table.add_column("Type", width=10)
    table.add_column("Project", width=12)
    table.add_column("Date", width=20)
    table.add_column("Content", overflow="fold")

    for m in memories:
        table.add_row(
            m.id,
            m.type,
            m.project or "-",
            m.created_at[:19],
            escape(m.content[:100] + ("..." if len(m.content) > 100 else "")),
        )

    console.print(table)


@main.command()
def stats() -> None:
    """Show memory and wiki statistics."""
    store = _store()
    total = store.count()
    projects = store.list_projects()
    store.close()

    wiki = _wiki()
    pages = wiki.list_pages()

    console.print(Panel(
        f"Memories: [bold]{total}[/]\n"
        f"Projects: {', '.join(projects) if projects else '(none)'}\n"
        f"Wiki pages: [bold]{len(pages)}[/]",
        title="Engram Stats",
    ))


# ── Ask (thinking brain) ────────────────────────────────────────────


@main.command()
@click.argument("question")
@click.option("--project", "-p", default=None, help="Scope to project")
def ask(question: str, project: str | None) -> None:
    """Ask the thinking brain — reasons over memories, detects patterns."""
    store = _store()
    wiki = _wiki()
    engine = ThinkingEngine(store, wiki)

    result = engine.ask(question, project=project)
    store.close()

    console.print(Panel(
        escape(result.answer),
        title=f"Engram: {question[:60]}",
        subtitle=f"{len(result.relevant_memories)} memories | {len(result.patterns)} patterns",
    ))


# ── Wiki commands ────────────────────────────────────────────────────


@main.group()
def wiki() -> None:
    """Manage the knowledge wiki."""


@wiki.command("get")
@click.argument("page_name")
def wiki_get(page_name: str) -> None:
    """Read a wiki page."""
    engine = _wiki()
    page = engine.get_page(page_name)

    if not page:
        console.print(f"[yellow]Page '{page_name}' not found.[/]")
        return

    console.print(Panel(escape(page.content), title=escape(page.title)))


@wiki.command("update")
@click.argument("page_name")
@click.argument("content")
def wiki_update(page_name: str, content: str) -> None:
    """Create or update a wiki page."""
    engine = _wiki()
    try:
        page = engine.update_page(page_name, content)
    except ValueError as e:
        raise click.ClickException(str(e)) from e
    console.print(f"[green]Updated[/] wiki page: \\[\\[{page.name}]] — {escape(page.title)}")


@wiki.command("list")
def wiki_list() -> None:
    """List all wiki pages."""
    engine = _wiki()
    pages = engine.list_pages()

    if not pages:
        console.print("[yellow]No wiki pages yet.[/]")
        return

    for name in pages:
        page = engine.get_page(name)
        title = page.title if page else name
        console.print(f"  \\[\\[{name}]] — {escape(title)}")


@wiki.command("log")
def wiki_log() -> None:
    """Show the wiki activity log."""
    engine = _wiki()
    page = engine.get_page("log")
    if page:
        console.print(escape(page.content))
    else:
        console.print("[yellow]No log entries yet.[/]")


# ── Config ──────────────────────────────────────────────────────────


@main.group()
def config() -> None:
    """Configure Engram (LLM provider for standalone CLI use)."""


@config.command("show")
def config_show() -> None:
    """Show current configuration."""
    from .config import show_config
    console.print(escape(show_config()))


@config.command("set-llm")
@click.option("--provider", type=click.Choice(
    ["groq", "nvidia", "ollama", "openai", "anthropic", "openrouter"]
), required=True)
@click.option("--model", default="", help="Model name (uses provider default if empty)")
@click.option("--api-key", default="", help="API key (for cloud providers)")
@click.option("--base-url", default="", help="Base URL override")
def config_set_llm(provider: str, model: str, api_key: str, base_url: str) -> None:
    """Configure the LLM provider for standalone wiki synthesis.

    \b
    Free providers:
      groq        — Free API, Llama 3.3 70B (recommended)
      nvidia      — Free credits, Llama 3.3 70B
      openrouter  — Some free models available
      ollama      — Local, free forever, needs local install

    \b
    Paid providers:
      openai      — GPT-4o-mini
      anthropic   — Claude Haiku
    """
    from .config import load_config, save_config
    from .llm.client import PROVIDERS

    defaults = PROVIDERS[provider]

    cfg = load_config()
    cfg["llm"]["provider"] = provider
    cfg["llm"]["model"] = model or defaults["model"]
    if api_key:
        cfg["llm"]["api_key"] = api_key
    cfg["llm"]["base_url"] = base_url or defaults["base_url"]
    save_config(cfg)
    console.print(f"[green]LLM configured:[/] {provider} / {cfg['llm']['model']}")


@config.command("set-embeddings")
@click.option("--nvidia-key", required=True, help="NVIDIA NIM API key for nv-embed-v1 embeddings")
def config_set_embeddings(nvidia_key: str) -> None:
    """Configure NVIDIA NIM embeddings (free tier available at build.nvidia.com).

    This upgrades search quality from the default MiniLM to NVIDIA's nv-embed-v1,
    one of the best embedding models available. Falls back to default if the key
    is invalid or the service is unreachable.
    """
    from .config import load_config, save_config
    from .memory.embeddings import NvidiaEmbeddingFunction

    # Verify the key works
    with console.status("[dim]Testing NVIDIA NIM connection...[/]"):
        try:
            fn = NvidiaEmbeddingFunction(api_key=nvidia_key)
            fn(["test connection"])
        except Exception as e:
            console.print(f"[red]NVIDIA NIM connection failed:[/] {e}")
            console.print("Check your API key and try again.")
            return

    cfg = load_config()
    cfg["nvidia_api_key"] = nvidia_key
    save_config(cfg)
    console.print("[green]NVIDIA embeddings configured![/] nv-embed-v1 will be used for all searches.")
    console.print("[dim]Restart your MCP server (or AI agent) for changes to take effect.[/]")


@config.command("test-llm")
def config_test_llm() -> None:
    """Test if the configured LLM is reachable."""
    from .llm.client import LLMClient
    llm = LLMClient()
    if llm.is_available():
        console.print(f"[green]LLM available[/] — {llm.config.provider} / {llm.config.model}")
        try:
            response = llm.complete("Reply with exactly: OK")
            console.print(f"Test response: {response[:100]}")
        except Exception as e:
            console.print(f"[yellow]Connected but completion failed:[/] {e}")
    else:
        console.print(
            f"[red]LLM not available[/] — {llm.config.provider} / {llm.config.model}\n"
            "Run `engram config set-llm` to configure."
        )


# ── Helpers ──────────────────────────────────────────────────────────


def _run_synthesis(memory: Memory) -> None:
    """Run LLM wiki synthesis on a single memory."""
    from .llm.client import LLMClient
    from .llm.wiki_updater import WikiUpdater

    llm = LLMClient()
    if not llm.is_available():
        console.print(
            "[dim]Wiki synthesis skipped — no LLM configured. "
            "Run `engram config set-llm` to set up.[/]"
        )
        return

    wiki = _wiki()
    updater = WikiUpdater(wiki, llm)

    with console.status("[dim]Updating wiki...[/]"):
        touched = updater.ingest(memory)

    if touched:
        pages = ", ".join(f"[[{p}]]" for p in touched)
        console.print(f"[dim]Wiki updated:[/] {escape(pages)}")


if __name__ == "__main__":
    main()
