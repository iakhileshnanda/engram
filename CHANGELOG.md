# Changelog

All notable changes to Engram are documented here.

## [0.1.1] — 2026-12-19

### Fixed
- Fresh installs work again: pinned `mcp` below 2 and `tokenizers` below 1
- A failed save no longer leaves a memory that search can't find, and earlier ones are repaired on start
- Switching embedding models re-indexes existing memories instead of failing
- Wiki page names can no longer reach files outside the wiki folder or overwrite the index and log
- Quick edits each keep their own snapshot
- Emoji and non-English text work on Windows
- `engram config show` masks API keys

### Added
- Tests and CI

## [0.1.0] — 2026-04-09

### Added
- Layer 1: Memory Brain — verbatim storage in SQLite + ChromaDB
- Layer 2: Knowledge Brain — LLM-maintained markdown wiki (auto-updated on every `add`)
- Layer 3: Thinking Brain — pattern detection (repeated bugs, past solutions, architectural decisions)
- CLI: `engram add`, `engram ask`, `engram search`, `engram recent`, `engram stats`, `engram wiki`, `engram config`
- MCP server exposing 5 tools: `memory_add`, `memory_search`, `wiki_get`, `wiki_update`, `ask`
- LLM client supporting Ollama (local), OpenAI-compatible, and Anthropic
- Graceful degradation — works without LLM, wiki just won't auto-update
- `--no-wiki` flag to skip LLM step on `add`
