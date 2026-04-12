# NeuronOS

A browser-based AI operating system. Talk to an AI agent in natural language — it controls your system, runs shell commands, manages files, automates the browser, controls the desktop GUI, and remembers everything across sessions.

Works on **Windows**, Linux, and macOS.

```
┌──────────────────────────────────────────────────────────────┐
│  🧠 NEURONOS                         [tool: run_command] ●   │
├───────────────┬──────────────────────────────────────────────┤
│  📁 Files     │                                              │
│  ├── Desktop/ │  You: open notepad and type hello world      │
│  ├── Docs/    │                                              │
│  └── ...      │  AI: I'll open Notepad and type for you.     │
│               │  ┌─ focus_window ──────────────────────────┐ │
│  📊 System    │  │ Notepad                        ✓ done  │ │
│  CPU  ██ 14%  │  ┌─ type_keys ─────────────────────────────┐ │
│  RAM  ████ 52%│  │ hello world                    ✓ done  │ │
│  C:\  ███ 61% │  Done! "hello world" typed in Notepad.      │
├───────────────┴──────────────────────────────────────────────┤
│  TERMINAL  $ Get-ChildItem $HOME | Select Name               │
└──────────────────────────────────────────────────────────────┘
```

## Prerequisites

- **Windows 10/11** (also works on Ubuntu 22.04+ and macOS)
- **Python 3.11+** — [python.org/downloads](https://www.python.org/downloads/)
- **Node.js 18+** — [nodejs.org](https://nodejs.org/)
- **Groq API key** (free tier available) — [console.groq.com](https://console.groq.com/)
- **PostgreSQL** (optional — only needed for semantic memory search)

---

## Installation

### 1. Clone the project

```powershell
git clone <repo-url> NeuronOS
cd NeuronOS
```

### 2. Set up the Python environment

```powershell
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # Linux / macOS

pip install -r requirements.txt
playwright install chromium
```

### 3. Install frontend dependencies

```powershell
cd frontend
npm install
cd ..
```

### 4. Configure environment

```powershell
copy .env.example .env
# Open .env in Notepad and set your GROQ_API_KEY
```

Minimum `.env` to get started (no database needed):

```env
LLM_PROVIDER=groq
GROQ_API_KEY=gsk_...
GROQ_MODEL=meta-llama/llama-4-scout-17b-16e-instruct
ENABLE_VECTOR_MEMORY=0
```

Get a free API key at [console.groq.com](https://console.groq.com/).

### 6. Create the data directory

```powershell
mkdir data
```

---

## Running NeuronOS

Open **two** PowerShell windows:

**Window 1 — Backend:**
```powershell
.venv\Scripts\activate
uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

**Window 2 — Frontend:**
```powershell
cd frontend
npm run dev
```

Open **http://localhost:5173** in your browser.

---

## Tool capabilities

| Category | Tools | Notes |
|----------|-------|-------|
| Shell | `run_command`, `read_file`, `write_file`, `list_directory`, `search_files` | PowerShell on Windows |
| Browser | `open_url`, `click_element`, `type_text`, `get_page_text`, `take_screenshot`, `run_js` | Playwright Chromium |
| Desktop | `get_active_window`, `focus_window`, `type_keys`, `move_mouse`, `click_mouse`, `desktop_screenshot` | PyAutoGUI (Win/Lin/Mac) |
| System | `get_stats`, `list_processes`, `kill_process`, `get_network_info` | psutil, C:\\ on Windows |
| Memory | `store_memory`, `search_memory`, `log_task`, `get_task_history` | pgvector + SQLite |

---

## LLM providers

Set `LLM_PROVIDER` in `.env` to switch providers:

| Value | Requires | Notes |
|-------|----------|-------|
| `groq` | `GROQ_API_KEY` from console.groq.com | **Default — fast cloud inference, free tier** |
| `ollama` | Ollama installed locally | Free, fully local, no API key |
| `anthropic` | `ANTHROPIC_API_KEY` from console.anthropic.com | Requires paid API (separate from Claude Pro) |
| `openai` | `OPENAI_API_KEY` | GPT-4o |

**Recommended Groq models:**

| Model | Notes |
|-------|-------|
| `meta-llama/llama-4-scout-17b-16e-instruct` | Best quality (default) |
| `llama-3.3-70b-versatile` | Strong all-rounder |
| `llama-3.1-8b-instant` | Fastest |

> **Claude Pro subscription** (claude.ai) does **not** include API access.
> API keys are a separate product at [console.anthropic.com](https://console.anthropic.com).

---

## Safety features

- **Dangerous command gate** — `del`, `rd /s`, `format`, `diskpart`, `rm -rf` etc. trigger a confirmation modal before running.
- **Process kill confirmation** — always asks before terminating a process.
- **File overwrite confirmation** — asks before overwriting existing files.
- **Subprocess timeout** — all commands killed after 30 s by default.
- **PyAutoGUI failsafe** — move mouse to top-left corner to abort any automation.

---

## Optional: PostgreSQL + pgvector (semantic memory)

By default `ENABLE_VECTOR_MEMORY=0` and memory falls back to SQLite recency-ordered history. To enable semantic search:

```powershell
# Install PostgreSQL for Windows from https://www.postgresql.org/download/windows/
# After installation, open pgAdmin or psql and run:
CREATE DATABASE neuronos;
\c neuronos
CREATE EXTENSION IF NOT EXISTS vector;
```

Then update `.env`:
```env
ENABLE_VECTOR_MEMORY=1
DATABASE_URL=postgresql://postgres:yourpassword@localhost:5432/neuronos
OPENAI_API_KEY=sk-...    # needed to generate embeddings
```

---

## Architecture

```
frontend/                    React 18 + Vite + TailwindCSS
  src/
    App.jsx                  Root layout (sidebar + chat + terminal)
    hooks/useWebSocket.js    WS connection, streaming, message state
    components/
      ChatPanel.jsx          Streaming chat, tool call cards, code highlight
      TerminalPanel.jsx      Live stdout/stderr viewer
      FileExplorer.jsx       Filesystem tree + file content modal
      SystemMonitor.jsx      Live CPU/RAM/Disk bars (polls every 3s)
      StatusBar.jsx          Active tool, connection status, clock

backend/
  main.py                    FastAPI + WebSocket endpoint
  config.py                  Pydantic settings (LLM_PROVIDER, Groq, Ollama, etc.)
  agent/
    graph.py                 LangGraph StateGraph — Groq/Ollama/Anthropic/OpenAI
    prompts.py               Claude system prompt
    context.py               Per-request contextvars (WS send + confirmations)
    tools/
      shell.py               PowerShell (Win) / bash (Linux) subprocess tools
      browser.py             Playwright browser automation
      desktop.py             PyAutoGUI mouse/keyboard/screenshot (cross-platform)
      system.py              psutil stats, cross-platform disk path
      memory.py              LangChain @tool wrappers for pgvector + SQLite
  memory/
    vector_store.py          pgvector embed + similarity search
    task_log.py              SQLite task history (no external deps)
```
