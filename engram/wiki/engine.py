"""Wiki engine — maintains markdown knowledge pages with cross-links."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path

from ..memory.models import WikiPage

DEFAULT_WIKI_DIR = Path.home() / ".engram" / "wiki"
RESERVED_PAGES = {"index", "log"}  # written by the engine itself


def _is_safe_name(name: str) -> bool:
    """A page name must be a plain file name, so it can't reach outside the wiki folder."""
    return bool(name.strip()) and not name.startswith(".") and not re.search(r'[\\/:*?"<>|\x00-\x1f]', name)


def _check_writable(name: str) -> None:
    if not _is_safe_name(name):
        raise ValueError(f"Invalid page name '{name}'. Use letters, numbers and hyphens.")
    if name.lower() in RESERVED_PAGES:
        raise ValueError(f"'{name}' is maintained by Engram and can't be edited.")


class WikiEngine:
    """Manages the markdown wiki in the knowledge brain layer."""

    def __init__(self, wiki_dir: Path | None = None) -> None:
        self.wiki_dir = wiki_dir or DEFAULT_WIKI_DIR
        self.wiki_dir.mkdir(parents=True, exist_ok=True)
        self._ensure_index()
        self._ensure_log()

    def _ensure_index(self) -> None:
        index_path = self.wiki_dir / "index.md"
        if not index_path.exists():
            index_path.write_text(
                "# Engram Wiki Index\n\n"
                "_Auto-maintained master index of all knowledge pages._\n\n"
                "## Pages\n\n"
                "_No pages yet. Use `engram wiki update <page>` to create one._\n",
                encoding="utf-8",
            )

    def _ensure_log(self) -> None:
        log_path = self.wiki_dir / "log.md"
        if not log_path.exists():
            log_path.write_text(
                "# Engram Wiki Log\n\n"
                "_Append-only log of all wiki activity._\n\n",
                encoding="utf-8",
            )

    def get_page(self, name: str) -> WikiPage | None:
        """Read a wiki page by name. Returns None if it doesn't exist."""
        if not _is_safe_name(name):
            return None
        path = self.wiki_dir / f"{name}.md"
        if not path.exists():
            return None

        content = path.read_text(encoding="utf-8")
        # Extract title from first heading
        title = name
        first_line = content.split("\n", 1)[0]
        if first_line.startswith("# "):
            title = first_line[2:].strip()

        # Extract wikilinks
        links = re.findall(r"\[\[([^\]]+)\]\]", content)

        return WikiPage(
            name=name,
            title=title,
            content=content,
            links=links,
        )

    def update_page(self, name: str, content: str) -> WikiPage:
        """Create or overwrite a wiki page. Snapshots before overwrite. Logs the action."""
        _check_writable(name)
        path = self.wiki_dir / f"{name}.md"
        is_new = not path.exists()

        # Snapshot existing content before overwrite — prevents data loss from bad LLM rewrites
        if not is_new:
            self._snapshot(name, path.read_text(encoding="utf-8"))

        path.write_text(content, encoding="utf-8")

        # Extract title and links
        title = name
        first_line = content.split("\n", 1)[0]
        if first_line.startswith("# "):
            title = first_line[2:].strip()
        links = re.findall(r"\[\[([^\]]+)\]\]", content)

        page = WikiPage(name=name, title=title, content=content, links=links)

        # Log the write
        action = "Created" if is_new else "Updated"
        self._append_log(f"{action} page: [[{name}]]")

        # Update the master index
        self._rebuild_index()

        return page

    def delete_page(self, name: str) -> bool:
        """Remove a wiki page. Returns True if it existed."""
        _check_writable(name)
        path = self.wiki_dir / f"{name}.md"
        if not path.exists():
            return False
        path.unlink()
        self._append_log(f"Deleted page: {name}")
        self._rebuild_index()
        return True

    def list_pages(self) -> list[str]:
        """List all wiki page names (excluding index and log)."""
        return sorted(
            p.stem
            for p in self.wiki_dir.glob("*.md")
            if p.stem not in RESERVED_PAGES
        )

    def _append_log(self, message: str) -> None:
        """Append an entry to wiki/log.md."""
        log_path = self.wiki_dir / "log.md"
        timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(f"- `{timestamp}` — {message}\n")

    def _snapshot(self, name: str, content: str) -> None:
        """Save a timestamped snapshot of a wiki page before overwriting."""
        snapshots_dir = self.wiki_dir / ".snapshots" / name
        snapshots_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
        n = 0  # the clock can repeat between quick edits
        while (snapshot_path := snapshots_dir / f"{timestamp}_{n:03d}.md").exists():
            n += 1
        snapshot_path.write_text(content, encoding="utf-8")

        # Keep only last 20 snapshots per page to avoid unbounded growth
        snapshots = sorted(snapshots_dir.glob("*.md"))
        for old in snapshots[:-20]:
            old.unlink()

    def _rebuild_index(self) -> None:
        """Regenerate index.md from all existing pages."""
        pages = self.list_pages()
        lines = [
            "# Engram Wiki Index\n",
            "_Auto-maintained master index of all knowledge pages._\n",
            "## Pages\n",
        ]
        if not pages:
            lines.append("_No pages yet._\n")
        else:
            for name in pages:
                page = self.get_page(name)
                title = page.title if page else name
                lines.append(f"- [[{name}]] — {title}")
            lines.append("")  # trailing newline

        (self.wiki_dir / "index.md").write_text("\n".join(lines), encoding="utf-8")
