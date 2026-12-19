# Engram

> Store everything, forget nothing.

A personal knowledge system that turns your AI coding assistant into a persistent memory. Every bug you fix, decision you make, and pattern you discover gets stored — and your AI never starts from zero again.

## How it works

**Your AI agent is the brain. Engram is the storage.**

Engram is an MCP server that gives your AI assistant (Claude Code, Cursor, Windsurf, etc.) tools to store and retrieve memories. The AI decides what's worth remembering, maintains a wiki of synthesized knowledge, and uses past context to give you better answers.

### Three layers

1. **Memory Store** — SQLite + ChromaDB. Everything stored verbatim. Never summarized. Never lost.
2. **Knowledge Wiki** — Markdown pages maintained by your AI. Cross-linked, structured, compounds over time. Auto-snapshotted before every update — nothing is ever lost.
3. **Pattern Engine** — Detects repeated bugs, past solutions, architectural decisions, recurring themes, and temporal patterns (surges, staleness, recurring issues).

## Setup

### Quick setup (recommended)

```bash
git clone https://github.com/iakhileshnanda/engram.git
cd engram
bash setup.sh
```

The setup script will:
- Create a virtual environment and install dependencies
- Ask for a **NVIDIA NIM API key** (optional, free) — upgrades search quality with `nv-embed-v1` embeddings
- Ask for an **LLM provider** (optional) — for standalone CLI wiki synthesis
- Save your keys to `~/.engram/config.json`

### Manual setup

```bash
git clone https://github.com/iakhileshnanda/engram.git
cd engram
python3 -m venv .venv && source .venv/bin/activate
pip install -e .
```

On Windows (PowerShell):

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e .
```

Engram needs Python 3.11 or newer. On Windows, use `.venv\\Scripts\\python.exe` in the MCP config below.
The first save downloads the MiniLM model (about 80 MB) once.

#### Configure NVIDIA embeddings (optional, free)

NVIDIA's `nv-embed-v1` is one of the best embedding models available and significantly improves search quality over the default. Get a free API key at [build.nvidia.com](https://build.nvidia.com/explore).

```bash
engram config set-embeddings --nvidia-key <your-key>
```

If no key is provided, Engram uses ChromaDB's built-in MiniLM embeddings — works offline, no setup needed.

| Embedding | Quality | Requires |
|-----------|---------|----------|
| **NVIDIA nv-embed-v1** | Best — top-tier semantic search | Free NVIDIA NIM key |
| **MiniLM (default)** | Good — works for most cases | Nothing (built-in) |

### Connect to your AI agent (MCP)

**Claude Code** — add to `~/.claude/settings.json`:

```json
{
  "mcpServers": {
    "engram": {
      "command": "/absolute/path/to/engram/.venv/bin/python",
      "args": ["-m", "engram.mcp.server"],
      "env": {
        "NVIDIA_API_KEY": "your-key-here"
      }
    }
  }
}
```

**Cursor** — add to `.cursor/mcp.json` in your project:

```json
{
  "mcpServers": {
    "engram": {
      "command": "/absolute/path/to/engram/.venv/bin/python",
      "args": ["-m", "engram.mcp.server"],
      "env": {
        "NVIDIA_API_KEY": "your-key-here"
      }
    }
  }
}
```

> The `env` block is optional. Remove it to use default MiniLM embeddings (no key needed).

**Any MCP-compatible tool** — same pattern. Point `command` to the venv python, `args` to `-m engram.mcp.server`.

Restart your AI tool. Engram's tools will be available automatically.

### (Optional) Standalone CLI with LLM

If you want to use Engram without an AI agent — via CLI only — configure an LLM for wiki synthesis:

```bash
# Local via Ollama (free, private)
ollama pull llama3.2
engram config test-llm

# Or free cloud providers
engram config set-llm --provider groq --api-key <key>     # Free, fast
engram config set-llm --provider nvidia --api-key <key>    # Free credits

# Or paid providers
engram config set-llm --provider anthropic --model claude-haiku-4-5-20251001 --api-key sk-...
engram config set-llm --provider openai --model gpt-4o-mini --api-key sk-...
```

## Usage

### Via AI agent (recommended)

Once MCP is configured, your AI agent has these tools:

| Tool | What it does |
|------|-------------|
| `memory_add` | Store a memory verbatim |
| `memory_search` | Semantic search across all memories |
| `memory_list` | List recent memories |
| `wiki_get` | Read a wiki page |
| `wiki_update` | Create/update a wiki page |
| `wiki_list` | List all wiki pages |
| `ask` | Search + pattern detection + temporal analysis |

Your AI reads `AGENTS.md` for guidelines on when to store, when to update the wiki, and when to search before acting. You don't need to manage anything — just work normally.

### Via CLI

```bash
# Store a memory
engram add "Fixed auth token refresh race condition" --type bug --project myapp

# Store with LLM wiki synthesis (standalone mode)
engram add "Decided to use Redis for session cache" --type decision --project myapp --synthesize

# Batch wiki synthesis for recent memories
engram ingest --last 10

# Search
engram search "authentication issues"
engram search "state management" --project myapp

# Ask with pattern detection
engram ask "What bugs have I seen with auth?"

# Browse wiki
engram wiki list
engram wiki get myapp

# Stats
engram stats
engram recent --project myapp

# Configure embeddings
engram config set-embeddings --nvidia-key <key>
engram config show
```

## Two modes

| | MCP Mode (AI agent) | CLI Mode (standalone) |
|---|---|---|
| Who stores memories | AI agent decides | You run `engram add` |
| Who updates wiki | AI agent via `wiki_update` | LLM via `--synthesize` or `engram ingest` |
| Who reasons | AI agent via `ask` + its own context | Pattern engine via `engram ask` |
| LLM needed | No — your AI agent IS the LLM | Yes — Ollama or cloud API |
| Embeddings | NVIDIA nv-embed-v1 (if key) or MiniLM | Same |
| Best for | Daily workflow inside IDE | Quick capture, offline use |

## Data safety

All data lives in `~/.engram/` — local, private, yours:

```
~/.engram/
  engram.db        # SQLite — memory metadata
  config.json      # Config (embeddings, LLM)
  chroma/          # ChromaDB — vector embeddings
  wiki/
    index.md       # Auto-maintained page index
    log.md         # Append-only activity log
    *.md           # Knowledge wiki pages
    .snapshots/    # Auto-saved before every wiki update
```

Wiki pages are **snapshotted before every update** — if an LLM synthesis goes wrong, the previous version is always recoverable in `.snapshots/`.

## Design principles

- **Store everything verbatim** — never summarize at write time
- **Append-only** — memories are immutable once stored
- **Wiki snapshots** — every wiki page is backed up before overwrite, nothing is ever lost
- **The AI is the brain** — Engram doesn't think, your AI agent does
- **Local-first** — all data on your machine, no cloud dependency
- **Agent-agnostic** — works with any MCP-compatible AI tool
- **Zero maintenance** — the wiki maintains itself through your AI's work
- **Free by default** — works with no API keys; optionally upgrade with free NVIDIA embeddings
