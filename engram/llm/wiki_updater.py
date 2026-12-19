"""Wiki updater — LLM-powered ingest that synthesizes memories into wiki pages."""

from __future__ import annotations

import json
import re

from ..memory.models import Memory
from ..wiki.engine import WikiEngine
from .client import LLMClient

SYSTEM_PROMPT = """You are a disciplined wiki maintainer for a personal knowledge base.
Your job is to keep a structured, interlinked markdown wiki up to date as new knowledge arrives.

Rules you must follow:
- Use [[wikilinks]] when referencing other wiki pages. Always lowercase-hyphenated: [[state-management]], [[zone-js]]
- Never delete existing content. Only extend, revise, or reorganize.
- Keep pages concise and scannable — bullet points over prose.
- If a concept appears in 3+ memories, it deserves its own page.
- Every page must start with a # Heading.
- Cross-reference aggressively. If a bug relates to a project, link to the project page.
- Be specific. "Fixed by wrapping in runOutsideAngular()" is better than "fixed a bug".
"""

TRIAGE_PROMPT = """A new memory has been added to the knowledge base.

New memory:
Type: {type}
Project: {project}
Tags: {tags}
Content: {content}

Existing wiki pages (index):
{index}

Task:
1. Decide which existing pages need updating based on this memory.
2. Decide if any NEW pages should be created.
3. Output a JSON object with this exact structure:

{{
  "pages_to_update": ["page-name-1", "page-name-2"],
  "pages_to_create": ["new-page-name"],
  "reasoning": "brief explanation"
}}

Only include pages that are genuinely relevant. If nothing needs updating, return empty lists.
Page names must be lowercase-hyphenated, no .md extension.
"""

UPDATE_PROMPT = """You are updating a wiki page based on a new memory.

Wiki page "{page_name}" current content:
---
{current_content}
---

New memory to integrate:
Type: {type}
Project: {project}
Tags: {tags}
Content: {memory_content}

Task:
Rewrite the wiki page to integrate this new knowledge.
- Preserve all existing content (only remove if it's now wrong/superseded)
- Add new information in the appropriate section
- Use [[wikilinks]] to cross-reference related pages
- Keep it scannable with bullet points

Return ONLY the full updated markdown content of the page. No commentary, no code blocks wrapping it.
"""

CREATE_PROMPT = """You are creating a new wiki page.

Page name: {page_name}

New memory that triggered this page creation:
Type: {type}
Project: {project}
Tags: {tags}
Content: {memory_content}

Existing wiki pages for context (for cross-linking):
{index}

Task:
Write a new wiki page for "{page_name}".
- Start with # {title}
- Organize with sections as appropriate (## sections)
- Include the relevant information from the memory
- Use [[wikilinks]] to link to related pages
- Keep it concise and scannable

Return ONLY the markdown content. No commentary, no code blocks wrapping it.
"""


class WikiUpdater:
    """Takes a new memory, decides which wiki pages to touch, updates them via LLM."""

    def __init__(self, wiki: WikiEngine, llm: LLMClient) -> None:
        self.wiki = wiki
        self.llm = llm

    def ingest(self, memory: Memory) -> list[str]:
        """
        Process a new memory into the wiki.
        Returns list of page names that were created/updated.
        """
        # Build current index summary for context
        index_summary = self._build_index_summary()

        # Step 1: triage — what pages need touching?
        triage = self._triage(memory, index_summary)
        touched: list[str] = []

        # Step 2: update existing pages
        for page_name in triage.get("pages_to_update", []):
            page_name = _sanitize_page_name(page_name)
            try:
                self._update_page(page_name, memory, index_summary)
                touched.append(page_name)
            except Exception as e:
                self.wiki._append_log(f"Error updating [[{page_name}]]: {e}")

        # Step 3: create new pages
        for page_name in triage.get("pages_to_create", []):
            page_name = _sanitize_page_name(page_name)
            try:
                self._create_page(page_name, memory, index_summary)
                touched.append(page_name)
            except Exception as e:
                self.wiki._append_log(f"Error creating [[{page_name}]]: {e}")

        return touched

    def _triage(self, memory: Memory, index_summary: str) -> dict:
        """Ask LLM which pages need updating."""
        prompt = TRIAGE_PROMPT.format(
            type=memory.type,
            project=memory.project or "none",
            tags=", ".join(memory.tags) or "none",
            content=memory.content,
            index=index_summary or "No pages exist yet.",
        )

        response = self.llm.complete(prompt, system=SYSTEM_PROMPT)

        # Extract JSON from response
        try:
            json_match = re.search(r"\{.*\}", response, re.DOTALL)
            if json_match:
                return json.loads(json_match.group())
        except (json.JSONDecodeError, AttributeError):
            pass

        return {"pages_to_update": [], "pages_to_create": [], "reasoning": "parse error"}

    def _update_page(self, page_name: str, memory: Memory, index_summary: str) -> None:
        """Update an existing wiki page with new memory content."""
        page = self.wiki.get_page(page_name)
        current_content = page.content if page else f"# {_title_from_name(page_name)}\n\n"

        prompt = UPDATE_PROMPT.format(
            page_name=page_name,
            current_content=current_content,
            type=memory.type,
            project=memory.project or "none",
            tags=", ".join(memory.tags) or "none",
            memory_content=memory.content,
        )

        new_content = self.llm.complete(prompt, system=SYSTEM_PROMPT)
        self.wiki.update_page(page_name, new_content)

    def _create_page(self, page_name: str, memory: Memory, index_summary: str) -> None:
        """Create a new wiki page for a concept triggered by a memory."""
        title = _title_from_name(page_name)

        prompt = CREATE_PROMPT.format(
            page_name=page_name,
            title=title,
            type=memory.type,
            project=memory.project or "none",
            tags=", ".join(memory.tags) or "none",
            memory_content=memory.content,
            index=index_summary or "No other pages exist yet.",
        )

        content = self.llm.complete(prompt, system=SYSTEM_PROMPT)
        self.wiki.update_page(page_name, content)

    def _build_index_summary(self) -> str:
        """Build a compact index of existing wiki pages for LLM context."""
        pages = self.wiki.list_pages()
        if not pages:
            return ""

        lines = []
        for name in pages:
            page = self.wiki.get_page(name)
            title = page.title if page else name
            lines.append(f"- [[{name}]] — {title}")
        return "\n".join(lines)


# ── Helpers ──────────────────────────────────────────────────────────

def _sanitize_page_name(name: str) -> str:
    """Ensure page name is lowercase-hyphenated, no extension."""
    name = name.strip().lower()
    name = name.replace(".md", "").replace(" ", "-")
    name = re.sub(r"[^a-z0-9\-]", "", name)
    return name


def _title_from_name(name: str) -> str:
    """Convert 'state-management' → 'State Management'."""
    return " ".join(word.capitalize() for word in name.replace("-", " ").split())
