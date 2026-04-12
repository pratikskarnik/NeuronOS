"""
NeuronOS FastAPI backend.

Endpoints:
  WS  /ws                  — bidirectional streaming agent interface
  GET /health              — backend + LLM provider health check
  GET /files               — directory listing (query param: path)
  GET /files/content       — file text content  (query param: path)
  GET /system/stats        — live CPU/RAM/disk snapshot
  GET /memory/history      — last N tasks from SQLite

WebSocket message protocol (server → browser):
  {"type": "token",          "content": "..."}           streaming text token
  {"type": "tool_start",     "tool": "...", "args": {}}  tool call starting
  {"type": "tool_result",    "tool": "...", "result": {}} tool call result
  {"type": "confirm_required","message": "..."}           user confirmation needed
  {"type": "error",          "message": "..."}            unrecoverable error
  {"type": "done"}                                        stream finished

WebSocket message protocol (browser → server):
  {"type": "message",  "content": "user text"}           user chat message
  {"type": "confirm",  "approved": true/false}            confirmation response
"""
import asyncio
import json
import logging
import re
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from langchain_core.messages import HumanMessage

from .agent.context import resolve_confirmation, set_session_id, set_ws_send
from .agent.graph import get_graph
from .agent.os_info import summary as os_summary
from .agent.tools.browser import shutdown_browser
from .config import settings
from .memory.task_log import get_task_history

# ── Logging — INFO for our code, WARNING for noisy third-party libs ───────────
logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(name)s  %(message)s")
for _noisy in ("httpcore", "httpx", "urllib3", "asyncio", "langchain", "langsmith"):
    logging.getLogger(_noisy).setLevel(logging.WARNING)
logger = logging.getLogger(__name__)


# ── Provider health checks ────────────────────────────────────────────────────


def _get_active_model() -> str:
    """Return the model name for the currently configured provider."""
    return {
        "groq": settings.GROQ_MODEL,
        "ollama": settings.OLLAMA_MODEL,
        "anthropic": settings.CLAUDE_MODEL,
        "openai": settings.OPENAI_MODEL,
    }.get(settings.LLM_PROVIDER) or "unknown"


async def _check_provider() -> None:
    """Run provider-specific startup checks."""
    provider = settings.LLM_PROVIDER

    if provider == "groq":
        if not settings.GROQ_API_KEY:
            logger.error("GROQ_API_KEY is not set in .env — get one at console.groq.com")
        else:
            logger.info(f"Groq configured — model: {settings.GROQ_MODEL}")

    elif provider == "ollama":
        import urllib.request, json as _json
        url = f"{settings.OLLAMA_BASE_URL}/api/tags"
        try:
            def _fetch():
                with urllib.request.urlopen(url, timeout=5) as r:
                    return _json.loads(r.read())
            data = await asyncio.to_thread(_fetch)
            pulled = [m["name"] for m in data.get("models", [])]
            logger.info(f"Ollama reachable — pulled models: {pulled}")
            model = settings.OLLAMA_MODEL or ""
            if model and not any(model.split(":")[0] in m for m in pulled):
                logger.error(f"Model '{model}' NOT pulled — run:  ollama pull {model}")
            else:
                logger.info(f"Model '{model}' ready.")
        except Exception as e:
            logger.error(f"Cannot reach Ollama at {url}: {e}  —  run: ollama serve")

    elif provider == "anthropic":
        if not settings.ANTHROPIC_API_KEY:
            logger.error("ANTHROPIC_API_KEY is not set in .env")
        else:
            logger.info(f"Anthropic configured — model: {settings.CLAUDE_MODEL}")

    elif provider == "openai":
        if not settings.OPENAI_API_KEY:
            logger.error("OPENAI_API_KEY is not set in .env")
        else:
            logger.info(f"OpenAI configured — model: {settings.OPENAI_MODEL}")

    else:
        logger.error(f"Unknown LLM_PROVIDER: {provider!r}")


# ── Lifespan ───────────────────────────────────────────────────────────────────

async def _warm_ollama() -> None:
    """Pre-load the Ollama model into RAM so the first user message is fast."""
    if settings.LLM_PROVIDER != "ollama":
        return
    import urllib.request, json as _json
    url = f"{settings.OLLAMA_BASE_URL}/api/generate"
    body = _json.dumps({
        "model": settings.OLLAMA_MODEL,
        "prompt": "hi",
        "stream": False,
        "options": {"num_predict": 1},
    }).encode()
    logger.info(f"Pre-warming model '{settings.OLLAMA_MODEL}' (loading into RAM)…")
    try:
        def _call():
            req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=300) as r:
                return _json.loads(r.read())
        await asyncio.to_thread(_call)
        logger.info("Model pre-warmed and ready.")
    except Exception as e:
        logger.warning(f"Pre-warm failed (model will load on first message): {e}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    info = os_summary()
    logger.info(
        f"NeuronOS starting — OS: {info['os']} {info['release']}  "
        f"Shell: {info['shell']}  Home: {info['home']}  User: {info['username']}"
    )
    logger.info(f"LLM provider: {settings.LLM_PROVIDER}  model: {_get_active_model()}")
    await _check_provider()
    try:
        get_graph()
        logger.info("Agent graph compiled and ready.")
    except Exception as e:
        logger.error(f"Failed to build agent graph: {e}", exc_info=True)
    await _warm_ollama()
    yield
    await shutdown_browser()
    logger.info("NeuronOS shutdown complete.")


# ── App ────────────────────────────────────────────────────────────────────────

app = FastAPI(title="NeuronOS", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── REST endpoints ─────────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    status = {
        "backend": "ok",
        "llm_provider": settings.LLM_PROVIDER,
        "model": _get_active_model(),
        **os_summary(),
    }
    if settings.LLM_PROVIDER == "groq":
        status["groq"] = "configured" if settings.GROQ_API_KEY else "missing GROQ_API_KEY"
        status["model_ready"] = bool(settings.GROQ_API_KEY)
    elif settings.LLM_PROVIDER == "ollama":
        import urllib.request, json as _json
        try:
            def _fetch():
                with urllib.request.urlopen(f"{settings.OLLAMA_BASE_URL}/api/tags", timeout=3) as r:
                    return _json.loads(r.read())
            data = await asyncio.to_thread(_fetch)
            pulled = [m["name"] for m in data.get("models", [])]
            status["ollama"] = "reachable"
            status["pulled_models"] = pulled
            model = settings.OLLAMA_MODEL or ""
            status["model_ready"] = any(model.split(":")[0] in m for m in pulled)
        except Exception as e:
            status["ollama"] = f"unreachable: {e}"
            status["model_ready"] = False
    elif settings.LLM_PROVIDER == "anthropic":
        status["model_ready"] = bool(settings.ANTHROPIC_API_KEY)
    elif settings.LLM_PROVIDER == "openai":
        status["model_ready"] = bool(settings.OPENAI_API_KEY)
    return status


@app.get("/files")
async def list_files(path: str = "~"):
    from pathlib import Path
    try:
        p = Path(path).expanduser().resolve()
        entries = []
        for entry in sorted(p.iterdir(), key=lambda e: (e.is_file(), e.name)):
            try:
                stat = entry.stat()
                entries.append({
                    "name": entry.name,
                    "path": str(entry),
                    "type": "file" if entry.is_file() else "directory",
                    "size": stat.st_size if entry.is_file() else None,
                    "modified": stat.st_mtime,
                })
            except PermissionError:
                entries.append({"name": entry.name, "path": str(entry), "type": "unknown"})
        return {"path": str(p), "entries": entries}
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


@app.get("/system/stats")
async def system_stats():
    try:
        import psutil, time
        from .agent.os_info import PRIMARY_DISK as _disk_path
        mem = psutil.virtual_memory()
        disk = psutil.disk_usage(_disk_path)
        return {
            "cpu_percent": psutil.cpu_percent(interval=0.2),
            "memory_used_gb": round(mem.used / 1e9, 2),
            "memory_total_gb": round(mem.total / 1e9, 2),
            "memory_percent": mem.percent,
            "disk_used_gb": round(disk.used / 1e9, 2),
            "disk_total_gb": round(disk.total / 1e9, 2),
            "disk_percent": disk.percent,
            "uptime_seconds": round(time.time() - psutil.boot_time()),
            "processes": _top_processes(),
        }
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


def _top_processes(n: int = 5) -> list:
    try:
        import psutil
        procs = []
        for p in psutil.process_iter(["pid", "name", "cpu_percent", "memory_percent"]):
            try:
                procs.append(p.info)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
        procs.sort(key=lambda x: x.get("cpu_percent") or 0, reverse=True)
        return procs[:n]
    except Exception:
        return []


@app.get("/files/content")
async def file_content(path: str):
    from pathlib import Path
    try:
        p = Path(path).expanduser().resolve()
        text = p.read_text(encoding="utf-8", errors="replace")
        return {"path": str(p), "content": text}
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


@app.get("/memory/history")
async def memory_history(limit: int = 20):
    return get_task_history(limit=limit, sqlite_path=settings.SQLITE_PATH)


# ── WebSocket endpoint ─────────────────────────────────────────────────────────
#
# Architecture:
#
#   main loop (receive)       agent task (produce)        sender task (write)
#   ┌──────────────────┐      ┌────────────────────┐      ┌────────────────┐
#   │ ws.receive_text() │      │ graph.astream()     │      │ out_queue.get()│
#   │  ↓                │      │  ↓ for each chunk   │      │  ↓             │
#   │ parse JSON        │      │  send(payload)      │─────►│ ws.send_json() │
#   │  ↓                │      │  = queue.put()      │      │                │
#   │ dispatch msg_type │      └────────────────────┘      └────────────────┘
#   └──────────────────┘
#
# Only _sender() ever calls ws.send_json(). This eliminates the concurrent-
# write race that caused silent message drops with Starlette WebSocket.
# ───────────────────────────────────────────────────────────────────────────────

@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws.accept()
    session_id = str(uuid.uuid4())
    logger.info(f"[ws] connected  session={session_id}")

    # ── Output queue — single-writer pattern ──────────────────────────────────
    out_queue: asyncio.Queue = asyncio.Queue()

    async def send(payload: dict) -> None:
        """Enqueue a message. Never touches the WebSocket directly."""
        await out_queue.put(payload)

    async def _sender():
        """Sole coroutine that drains the queue and writes to the WebSocket."""
        while True:
            payload = await out_queue.get()
            if payload is None:
                break
            try:
                await ws.send_json(payload)
            except Exception as e:
                logger.error(f"[sender] ws.send_json failed: {e}")

    sender_task = asyncio.create_task(_sender())

    # Inject context so tools / confirmation callbacks can reach this WS.
    # asyncio.create_task copies the current context, so ContextVars set here
    # are visible inside the agent task and any tools it invokes.
    set_ws_send(send)
    set_session_id(session_id)

    # Build / fetch the compiled graph
    try:
        graph = get_graph()
    except Exception as e:
        logger.error(f"get_graph() failed: {e}", exc_info=True)
        await send({"type": "error", "message": f"Agent failed to start: {e}"})
        await send({"type": "done"})
        await out_queue.put(None)
        await sender_task
        return

    thread_config = {"configurable": {"thread_id": session_id}}
    agent_task: asyncio.Task | None = None

    try:
        while True:
            raw = await ws.receive_text()
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                await send({"type": "error", "message": "Invalid JSON"})
                continue

            msg_type = msg.get("type", "message")

            # ── Confirmation response ─────────────────────────────────────────
            if msg_type == "confirm":
                resolve_confirmation(session_id, bool(msg.get("approved", False)))
                continue

            # ── New chat message ──────────────────────────────────────────────
            if msg_type == "message":
                user_text = msg.get("content", "").strip()
                if not user_text:
                    continue

                # Cancel any still-running agent before starting a new one
                if agent_task and not agent_task.done():
                    agent_task.cancel()
                    try:
                        await agent_task
                    except asyncio.CancelledError:
                        pass

                logger.info(f"[ws] user: {user_text!r}")
                agent_task = asyncio.create_task(
                    _stream_agent(graph, user_text, thread_config, send)
                )

    except WebSocketDisconnect:
        logger.info(f"[ws] disconnected  session={session_id}")
    except Exception as e:
        logger.error(f"[ws] error: {e}", exc_info=True)
        await send({"type": "error", "message": str(e)})
    finally:
        if agent_task and not agent_task.done():
            agent_task.cancel()
            try:
                await asyncio.wait_for(agent_task, timeout=2.0)
            except (asyncio.CancelledError, asyncio.TimeoutError):
                pass
        await out_queue.put(None)
        await sender_task


# ── Agent streaming ────────────────────────────────────────────────────────────

async def _stream_agent(graph, user_text: str, thread_config: dict, send) -> None:
    """
    Stream the LangGraph agent's output to the browser in real time.

    Uses graph.astream(stream_mode="updates") which yields one dict per node
    completion. Each chunk has shape:
        {"agent": {"messages": [AIMessage(...)]}}
        {"tools": {"messages": [ToolMessage(...), ...]}}

    The queue-based send() ensures every payload reaches the browser even
    though this coroutine runs as a background task.
    """
    input_state = {"messages": [HumanMessage(content=user_text)]}

    try:
        got_response = False

        async for chunk in graph.astream(
            input_state, config=thread_config, stream_mode="updates"
        ):
            for node_name, node_data in chunk.items():
                if not isinstance(node_data, dict):
                    continue
                messages = node_data.get("messages", [])

                if node_name == "agent":
                    for msg in messages:
                        content = getattr(msg, "content", "") or ""
                        tool_calls = getattr(msg, "tool_calls", [])

                        # ── Stream text content word-by-word ──────────────────
                        text = _extract_text(content)
                        if text:
                            for token in _tokenize(text):
                                await send({"type": "token", "content": token})
                            got_response = True

                        # ── Announce tool calls ───────────────────────────────
                        for tc in tool_calls:
                            await send({
                                "type": "tool_start",
                                "tool": tc.get("name", ""),
                                "args": tc.get("args", {}),
                            })
                            got_response = True

                elif node_name == "tools":
                    for msg in messages:
                        await send({
                            "type": "tool_result",
                            "tool": getattr(msg, "name", "tool"),
                            "result": getattr(msg, "content", str(msg)),
                        })

        if not got_response:
            model_id = _get_active_model()
            provider = settings.LLM_PROVIDER
            hints = {
                "groq": (
                    "  1. GROQ_API_KEY is set in .env\n"
                    "  2. GROQ_MODEL is a valid model name\n"
                    "  3. Check your Groq dashboard at console.groq.com"
                ),
                "ollama": (
                    f"  1. Ollama is running     → ollama serve\n"
                    f"  2. Model is pulled       → ollama pull {model_id}\n"
                    "  3. OLLAMA_MODEL in .env matches the pulled name"
                ),
                "anthropic": (
                    "  1. ANTHROPIC_API_KEY is set in .env\n"
                    "  2. CLAUDE_MODEL is a valid model name"
                ),
                "openai": (
                    "  1. OPENAI_API_KEY is set in .env\n"
                    "  2. OPENAI_MODEL is a valid model name"
                ),
            }
            await send({
                "type": "error",
                "message": (
                    f"No response from model ({provider}: {model_id}).\n\n"
                    f"Checklist:\n{hints.get(provider, '  Check your .env configuration')}"
                ),
            })

        await send({"type": "done"})

    except asyncio.CancelledError:
        logger.info("[agent] cancelled")
        raise

    except Exception as e:
        logger.error(f"[agent] error: {e}", exc_info=True)
        await send({"type": "error", "message": f"Agent error: {e}"})
        await send({"type": "done"})


# ── Helpers ────────────────────────────────────────────────────────────────────

_THINK_RE = re.compile(r"<think>[\s\S]*?</think>", re.IGNORECASE)


def _extract_text(content) -> str:
    """Normalise AIMessage.content to a plain string.

    Strips <think>…</think> blocks that qwen3/qwen3.5 models may emit
    even when thinking is disabled.
    """
    if isinstance(content, str):
        text = _THINK_RE.sub("", content).strip()
        return text
    if isinstance(content, list):
        # Anthropic-style content blocks: [{"type": "text", "text": "..."}]
        parts = []
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text":
                parts.append(block.get("text", ""))
            elif isinstance(block, str):
                parts.append(block)
        return _THINK_RE.sub("", " ".join(parts)).strip()
    return ""


def _tokenize(text: str) -> list[str]:
    """Split text into word tokens for simulated streaming."""
    words = text.split(" ")
    tokens = []
    for i, word in enumerate(words):
        if i < len(words) - 1:
            tokens.append(word + " ")
        else:
            tokens.append(word)
    return tokens
