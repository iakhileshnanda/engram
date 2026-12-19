# Engram — Agent Instructions

> You are the brain. Engram is the storage. Use it to remember everything important.

This document tells any AI agent (Claude Code, Cursor, Windsurf, Copilot, etc.) how to use
Engram's MCP tools effectively. Read this before using any Engram tool.

## Available Tools

| Tool | Purpose |
|------|---------|
| `memory_add(content, type, project, tags[])` | Store a memory verbatim |
| `memory_search(query, project?, type_filter?, limit?)` | Semantic search over memories |
| `memory_list(project?, limit?)` | List recent memories |
| `wiki_get(page_name)` | Read a wiki page |
| `wiki_update(page_name, content)` | Create or update a wiki page |
| `wiki_list()` | List all wiki pages |
| `ask(question, project?)` | Search + pattern detection |

## When to Store Memories

**Always store** (type = what it is):
- Bug fixes → `type: "bug"` — include the root cause AND the solution, not just "fixed it"
- Architectural decisions → `type: "decision"` — include the WHY, not just the what
- Things learned → `type: "learning"` — the insight, not just the fact
- Ideas worth keeping → `type: "idea"`
- Quick notes → `type: "note"`

**Store verbatim.** Never summarize the user's words. Include the full context — what was tried, what failed, what worked, and why.

**Always include** `project` when the work is project-specific. Use consistent lowercase names (e.g., "myapp", "portfolio").

**Tag generously.** Tags enable cross-project pattern detection. Use specific, reusable tags.

## When to Update the Wiki

After storing a memory, decide whether the wiki needs updating:

**Update wiki when:**
- A bug fix reveals a pattern worth documenting
- An architectural decision was made that affects future work
- A learning applies broadly (not just this one instance)
- A concept or project page should exist but doesn't

**Skip wiki update when:**
- It's a quick note or trivial fix
- The memory doesn't add new knowledge to existing pages
- The same information is already captured in the wiki

## How to Update the Wiki

1. Call `wiki_list()` to see what pages exist
2. Call `wiki_get(page_name)` to read relevant pages
3. Call `wiki_update(page_name, new_content)` with the integrated content

**Wiki conventions:**
- Page names are `lowercase-hyphenated` (e.g., `state-management`, `auth-patterns`)
- Always start with `# Page Title`
- Use `[[wikilinks]]` to cross-reference other pages
- Use bullet points over prose — keep it scannable
- **Extend, don't replace** — preserve existing content unless it's wrong
- If a concept appears across 3+ memories, it deserves its own page
- Project pages (e.g., `[[myapp]]`) should track decisions, bugs, and patterns for that project

## When to Search Before Acting

**Always search Engram before:**
- Starting work on a bug — the user may have fixed something similar before
- Making an architectural decision — check if there's a past decision on this
- Answering a question about the user's past work or preferences

Use `memory_search()` for semantic queries and `ask()` when you want pattern detection included.

## Core Rules

1. **Never delete memories.** Append-only. Immutable once stored.
2. **Never modify stored memories.** The original content stays verbatim forever.
3. **Never summarize at write time.** Store the raw, full content.
4. **Log all wiki changes.** This happens automatically — every `wiki_update` logs to `wiki/log.md`.
5. **Be the brain.** Don't just store and retrieve — synthesize, connect, detect patterns.

## Data Location

All data lives in `~/.engram/`:
- `engram.db` — SQLite (memory metadata)
- `chroma/` — ChromaDB (vector embeddings)
- `wiki/` — Markdown knowledge pages
- `wiki/index.md` — Auto-maintained page index
- `wiki/log.md` — Append-only activity log
