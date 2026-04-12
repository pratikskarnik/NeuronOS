"""
LangGraph agent graph for NeuronOS.

Architecture:
  ┌─────────┐   tool_calls?   ┌────────────┐
  │  agent  │ ─────────────► │   tools    │
  │  node   │ ◄───────────── │    node    │
  └─────────┘   tool results  └────────────┘
       │ no tool_calls
       ▼
      END

The agent node calls the configured LLM with the full conversation history +
system prompt. The tools node executes all requested tool calls in parallel.
A MemorySaver checkpointer persists conversation history keyed by session_id.

Supported LLM providers (set LLM_PROVIDER in .env):
  groq      — Groq cloud API, fast inference (default, requires GROQ_API_KEY)
  ollama    — local Ollama instance, free, no API key
  anthropic — Anthropic API (requires ANTHROPIC_API_KEY)
  openai    — OpenAI API (requires OPENAI_API_KEY)
"""
import json
import logging
from typing import Annotated

from langchain_core.messages import AnyMessage, SystemMessage, ToolMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, StateGraph, add_messages
from langgraph.prebuilt import ToolNode
from typing_extensions import TypedDict

from ..config import settings
from .prompts import SYSTEM_PROMPT
from .tools.browser import (
    click_element, get_page_text, open_url, run_js, take_screenshot, type_text,
)
from .tools.desktop import (
    click_mouse, desktop_screenshot, focus_window, get_active_window, move_mouse, type_keys,
)
from .tools.memory import get_task_history, log_task, search_memory, store_memory
from .tools.shell import list_directory, read_file, run_command, search_files, write_file
from .tools.system import get_network_info, get_stats, kill_process, list_processes

logger = logging.getLogger(__name__)

ALL_TOOLS = [
    # shell
    run_command, read_file, write_file, list_directory, search_files,
    # browser
    open_url, click_element, type_text, get_page_text, take_screenshot, run_js,
    # desktop
    get_active_window, focus_window, type_keys, move_mouse, click_mouse, desktop_screenshot,
    # system
    get_stats, list_processes, kill_process, get_network_info,
    # memory
    store_memory, search_memory, log_task, get_task_history,
]


class AgentState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]


def _build_llm():
    """
    Instantiate the chat model for the configured provider.
    All three options expose the same LangChain BaseChatModel interface,
    so the rest of the graph code is provider-agnostic.
    """
    provider = settings.LLM_PROVIDER

    if provider == "groq":
        try:
            from langchain_groq import ChatGroq
        except ImportError:
            raise RuntimeError("langchain-groq is not installed. Run: pip install langchain-groq")
        if not settings.GROQ_API_KEY:
            raise RuntimeError("GROQ_API_KEY is not set in .env")
        model_name = settings.GROQ_MODEL
        logger.info(f"Using Groq model: {model_name}")
        return ChatGroq(
            model=model_name,
            api_key=settings.GROQ_API_KEY,
            temperature=0.4,
            max_tokens=1024,
            streaming=True,
        )

    elif provider == "ollama":
        try:
            from langchain_ollama import ChatOllama
        except ImportError:
            raise RuntimeError("langchain-ollama is not installed. Run: pip install langchain-ollama")
        model_name = settings.OLLAMA_MODEL or ""
        logger.info(f"Using Ollama model: {model_name} @ {settings.OLLAMA_BASE_URL}")

        extra_body = {}
        if "qwen3" in model_name.lower():
            extra_body["think"] = False
            logger.info("Detected qwen3 model — disabling think mode for speed")

        return ChatOllama(
            model=model_name,
            base_url=settings.OLLAMA_BASE_URL,
            timeout=300,
            keep_alive="10m",
            num_predict=512,
            num_ctx=4096,
            temperature=0.4,
            top_k=30,
            top_p=0.85,
            reasoning=False,
            **extra_body,
        )

    elif provider == "anthropic":
        try:
            from langchain_anthropic import ChatAnthropic
        except ImportError:
            raise RuntimeError("langchain-anthropic is not installed. Run: pip install langchain-anthropic")
        if not settings.ANTHROPIC_API_KEY:
            raise RuntimeError("ANTHROPIC_API_KEY is not set in .env")
        logger.info(f"Using Anthropic model: {settings.CLAUDE_MODEL}")
        return ChatAnthropic(model=settings.CLAUDE_MODEL, api_key=settings.ANTHROPIC_API_KEY, streaming=True)

    elif provider == "openai":
        try:
            from langchain_openai import ChatOpenAI
        except ImportError:
            raise RuntimeError("langchain-openai is not installed. Run: pip install langchain-openai")
        if not settings.OPENAI_API_KEY:
            raise RuntimeError("OPENAI_API_KEY is not set in .env")
        logger.info(f"Using OpenAI model: {settings.OPENAI_MODEL}")
        return ChatOpenAI(model=settings.OPENAI_MODEL, api_key=settings.OPENAI_API_KEY, streaming=True)

    else:
        raise ValueError(f"Unknown LLM_PROVIDER: {provider!r}. Choose groq/ollama/anthropic/openai.")


def _sanitize_tool_messages(messages: list) -> list:
    """
    Ensure every ToolMessage has a non-empty string content.

    Groq (and some other providers) reject ToolMessages whose content is an
    empty string, None, or an empty list. This can happen when a tool returns
    [] or {} and LangChain passes the raw Python object as the content field.
    """
    sanitized = []
    for msg in messages:
        if isinstance(msg, ToolMessage):
            content = msg.content
            if isinstance(content, str):
                if not content.strip():
                    content = "(no output)"
            elif isinstance(content, list):
                if not content:
                    content = "(no output)"
                else:
                    content = json.dumps(content)
            elif content is None:
                content = "(no output)"
            else:
                content = json.dumps(content)
            if content != msg.content:
                msg = ToolMessage(
                    content=content,
                    tool_call_id=msg.tool_call_id,
                    name=getattr(msg, "name", None),
                )
        sanitized.append(msg)
    return sanitized


def build_graph():
    """Construct and compile the LangGraph StateGraph."""
    model = _build_llm().bind_tools(ALL_TOOLS)

    async def agent_node(state: AgentState) -> dict:
        messages = [SystemMessage(content=SYSTEM_PROMPT)] + _sanitize_tool_messages(state["messages"])
        response = await model.ainvoke(messages)
        return {"messages": [response]}

    def should_continue(state: AgentState) -> str:
        last = state["messages"][-1]
        if getattr(last, "tool_calls", None):
            return "tools"
        return END

    graph = StateGraph(AgentState)
    graph.add_node("agent", agent_node)
    graph.add_node("tools", ToolNode(ALL_TOOLS))
    graph.set_entry_point("agent")
    graph.add_conditional_edges("agent", should_continue, {"tools": "tools", END: END})
    graph.add_edge("tools", "agent")

    checkpointer = MemorySaver()
    compiled = graph.compile(checkpointer=checkpointer)
    logger.info(f"NeuronOS agent graph compiled — {len(ALL_TOOLS)} tools")
    return compiled


_graph = None


def get_graph():
    global _graph
    if _graph is None:
        _graph = build_graph()
    return _graph
