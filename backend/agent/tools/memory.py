"""
Memory tools — thin LangChain @tool wrappers around vector_store and task_log
so the LangGraph agent can call them like any other tool.
"""
import logging
from typing import Any

from langchain_core.tools import tool

from ...config import settings
from ...memory import vector_store, task_log

logger = logging.getLogger(__name__)


@tool
def store_memory(content: str, metadata: dict = None) -> bool:
    """
    Embed and persistently store a memory in the vector database.
    Use this after completing significant tasks so you can recall them later.

    Args:
        content: The text to store (e.g. 'User prefers Python 3.11. Installed on 2025-01-15.').
        metadata: Optional dict with tags like {'category': 'preference', 'user': 'alice'}.
    """
    cfg = settings
    return vector_store.store(
        content=content,
        metadata=metadata or {},
        database_url=settings.DATABASE_URL,
        openai_api_key=settings.OPENAI_API_KEY,
        embedding_model=settings.EMBEDDING_MODEL,
    )


@tool
def search_memory(query: str, limit: int = 5) -> list[dict[str, Any]]:
    """
    Search stored memories semantically and return the most relevant results.
    Call this at the start of a task to recall related past interactions.

    Args:
        query: Natural language search query.
        limit: Maximum number of results to return (default 5).
    """
    cfg = settings
    return vector_store.search_similar(
        query=query,
        limit=limit,
        database_url=settings.DATABASE_URL,
        openai_api_key=settings.OPENAI_API_KEY,
        embedding_model=settings.EMBEDDING_MODEL,
    )


@tool
def log_task(task: str, result: str, tools_used: list[str] = None) -> bool:
    """
    Log a completed task to the structured SQLite task history.
    Call this when you finish a multi-step task.

    Args:
        task: Short description of the task (e.g. 'Set up Python virtual environment').
        result: Brief outcome (e.g. 'Created .venv in /home/user/project, installed deps').
        tools_used: List of tool names used (e.g. ['run_command', 'write_file']).
    """
    cfg = settings
    return task_log.log_task(
        task=task,
        result=result,
        tools_used=tools_used or [],
        sqlite_path=settings.SQLITE_PATH,
    )


@tool
def get_task_history(limit: int = 20) -> list[dict[str, Any]]:
    """
    Retrieve recent task history from the SQLite log.

    Args:
        limit: Number of most recent tasks to return (default 20).
    """
    cfg = settings
    return task_log.get_task_history(limit=limit, sqlite_path=settings.SQLITE_PATH)
