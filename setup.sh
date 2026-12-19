#!/usr/bin/env bash
# Engram setup — installs dependencies, optionally configures NVIDIA embeddings

set -e

echo ""
echo "  ╔══════════════════════════════════════╗"
echo "  ║         Engram Setup                 ║"
echo "  ║   Store everything, forget nothing   ║"
echo "  ╚══════════════════════════════════════╝"
echo ""

# 1. Create venv and install
if [ ! -d ".venv" ]; then
    echo "→ Creating virtual environment..."
    python3 -m venv .venv
fi

echo "→ Activating venv..."
source .venv/bin/activate

echo "→ Installing Engram..."
pip install -e . --quiet

# 2. Ask for NVIDIA API key (optional — upgrades embedding quality)
echo ""
echo "────────────────────────────────────────"
echo "NVIDIA NIM embeddings (optional, free)"
echo "────────────────────────────────────────"
echo ""
echo "NVIDIA's nv-embed-v1 gives much better search quality than the default."
echo "Get a free API key at: https://build.nvidia.com/explore"
echo ""
read -rp "Enter NVIDIA NIM API key (or press Enter to skip): " NVIDIA_KEY

if [ -n "$NVIDIA_KEY" ]; then
    # Saved to ~/.engram/config.json, used by both MCP and CLI
    echo "→ Testing NVIDIA connection..."
    if engram config set-embeddings --nvidia-key "$NVIDIA_KEY" | grep -q "configured"; then
        echo "✓ NVIDIA embeddings configured! Using nv-embed-v1 for search."
    else
        echo "✗ NVIDIA connection failed. Using default embeddings (MiniLM)."
        echo "  You can try again later with: engram config set-embeddings --nvidia-key <key>"
    fi
else
    echo "→ Skipped. Using default embeddings (MiniLM — works offline, no key needed)."
    echo "  You can add NVIDIA later with: engram config set-embeddings --nvidia-key <key>"
fi

# 3. Ask for LLM provider (for standalone CLI mode)
echo ""
echo "────────────────────────────────────────"
echo "LLM provider for CLI mode (optional)"
echo "────────────────────────────────────────"
echo ""
echo "If you use Engram via MCP (Claude Code, Cursor), you can skip this."
echo "For standalone CLI wiki synthesis, pick a provider:"
echo ""
echo "  1) groq     — Free, fast (recommended)"
echo "  2) nvidia   — Free credits"
echo "  3) ollama   — Local, free forever"
echo "  4) skip"
echo ""
read -rp "Choose [1-4, default=4]: " LLM_CHOICE

case "$LLM_CHOICE" in
    1)
        read -rp "Groq API key (https://console.groq.com/keys): " GROQ_KEY
        if [ -n "$GROQ_KEY" ]; then
            engram config set-llm --provider groq --api-key "$GROQ_KEY"
        fi
        ;;
    2)
        read -rp "NVIDIA NIM API key: " NV_LLM_KEY
        if [ -n "$NV_LLM_KEY" ]; then
            engram config set-llm --provider nvidia --api-key "$NV_LLM_KEY"
        fi
        ;;
    3)
        echo "→ Make sure Ollama is running (ollama serve)"
        engram config set-llm --provider ollama
        ;;
    *)
        echo "→ Skipped. Configure later with: engram config set-llm"
        ;;
esac

# 4. Done
echo ""
echo "────────────────────────────────────────"
echo "✓ Engram is ready!"
echo "────────────────────────────────────────"
echo ""
echo "Next steps:"
echo ""
echo "  MCP mode (recommended):"
echo "    Add to your AI agent config — see README.md"
echo ""
echo "  CLI mode:"
echo "    engram add \"your first memory\" --type note"
echo "    engram search \"something\""
echo "    engram stats"
echo ""
