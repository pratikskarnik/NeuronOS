"""
Request-scoped context variables.

Each WebSocket connection sets these before streaming the LangGraph agent so
that tools deep in the call stack can:
  1. Send structured JSON events back to the browser (tool_start, confirm_required …)
  2. Await user confirmation for destructive operations without threading hacks.

We use Python's contextvars rather than globals so concurrent connections
remain fully isolated — asyncio preserves ContextVar state across awaits within
the same task, but not across separate tasks/connections.
"""
import asyncio
import contextvars
from typing import Any, Callable, Awaitable, Optional

# ── Per-request context ────────────────────────────────────────────────────────

# Async callback: send a JSON-serialisable dict to the browser over WebSocket
_ws_send_var: contextvars.ContextVar[Optional[Callable[[dict], Awaitable[None]]]] = (
    contextvars.ContextVar("ws_send", default=None)
)

# Unique identifier for the current browser session / conversation thread
_session_id_var: contextvars.ContextVar[str] = contextvars.ContextVar(
    "session_id", default="default"
)

# ── Confirmation state (keyed by session_id) ───────────────────────────────────
# Each entry: (asyncio.Event to signal resolution, [bool] mutable result holder)
_pending_confirmations: dict[str, tuple[asyncio.Event, list[bool]]] = {}


# ── Setters (called once at WebSocket handler entry) ──────────────────────────

def set_ws_send(callback: Callable[[dict], Awaitable[None]]) -> None:
    _ws_send_var.set(callback)


def set_session_id(session_id: str) -> None:
    _session_id_var.set(session_id)


# ── Getters (called from tools) ───────────────────────────────────────────────

def get_ws_send() -> Optional[Callable[[dict], Awaitable[None]]]:
    return _ws_send_var.get()


def get_session_id() -> str:
    return _session_id_var.get()


# ── Confirmation mechanism ─────────────────────────────────────────────────────

async def request_confirmation(message: str) -> bool:
    """
    Send a confirm_required event to the browser and block until the user
    approves or rejects (or 60 s timeout → auto-reject).

    Returns True if approved, False otherwise.
    """
    send = _ws_send_var.get()
    session_id = _session_id_var.get()

    # If there's no WebSocket (e.g. unit tests), auto-approve.
    if send is None:
        return True

    event: asyncio.Event = asyncio.Event()
    result: list[bool] = [False]
    _pending_confirmations[session_id] = (event, result)

    await send({"type": "confirm_required", "message": message})

    try:
        await asyncio.wait_for(event.wait(), timeout=60.0)
        return result[0]
    except asyncio.TimeoutError:
        return False
    finally:
        _pending_confirmations.pop(session_id, None)


def resolve_confirmation(session_id: str, approved: bool) -> None:
    """Called by the WebSocket handler when the browser sends a confirm response."""
    entry = _pending_confirmations.get(session_id)
    if entry:
        event, result = entry
        result[0] = approved
        event.set()
