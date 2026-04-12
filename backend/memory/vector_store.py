"""
pgvector-backed semantic memory store.

Schema (auto-created on first use):
  CREATE EXTENSION IF NOT EXISTS vector;
  CREATE TABLE memories (
      id          SERIAL PRIMARY KEY,
      content     TEXT NOT NULL,
      embedding   vector(1536),
      metadata    JSONB DEFAULT '{}',
      created_at  TIMESTAMPTZ DEFAULT NOW()
  );

Embeddings are generated via the OpenAI text-embedding-3-small model.
If OPENAI_API_KEY is absent or pgvector is unavailable, operations degrade
gracefully to no-ops with logged warnings.
"""
import json
import logging
from datetime import datetime
from typing import Any

logger = logging.getLogger(__name__)

try:
    import psycopg2
    import psycopg2.extras
    _PSYCOPG2_AVAILABLE = True
except ImportError:
    _PSYCOPG2_AVAILABLE = False
    logger.warning("psycopg2 not installed — pgvector memory disabled")

try:
    from openai import OpenAI
    _OPENAI_AVAILABLE = True
except ImportError:
    _OPENAI_AVAILABLE = False
    logger.warning("openai package not installed — semantic embeddings disabled")


# ── Lazy singletons ────────────────────────────────────────────────────────────

_db_conn = None
_openai_client = None


def _get_db(database_url: str):
    global _db_conn
    if _db_conn is None or _db_conn.closed:
        _db_conn = psycopg2.connect(database_url)
        _db_conn.autocommit = True
        _ensure_schema(_db_conn)
    return _db_conn


def _get_openai(api_key: str) -> "OpenAI | None":
    global _openai_client
    if not _OPENAI_AVAILABLE or not api_key:
        return None
    if _openai_client is None:
        _openai_client = OpenAI(api_key=api_key)
    return _openai_client


def _ensure_schema(conn) -> None:
    """Create the pgvector extension and memories table if they don't exist."""
    with conn.cursor() as cur:
        cur.execute("CREATE EXTENSION IF NOT EXISTS vector;")
        cur.execute("""
            CREATE TABLE IF NOT EXISTS memories (
                id         SERIAL PRIMARY KEY,
                content    TEXT NOT NULL,
                embedding  vector(1536),
                metadata   JSONB DEFAULT '{}',
                created_at TIMESTAMPTZ DEFAULT NOW()
            );
        """)
        cur.execute(
            "CREATE INDEX IF NOT EXISTS memories_embedding_idx "
            "ON memories USING ivfflat (embedding vector_cosine_ops) WITH (lists = 50);"
        )


# ── Public interface ───────────────────────────────────────────────────────────

def embed_text(text: str, api_key: str, model: str = "text-embedding-3-small") -> list[float] | None:
    """Return a 1536-dim embedding vector, or None if unavailable."""
    client = _get_openai(api_key)
    if client is None:
        return None
    try:
        resp = client.embeddings.create(input=text, model=model)
        return resp.data[0].embedding
    except Exception as e:
        logger.warning(f"Embedding failed: {e}")
        return None


def store(
    content: str,
    metadata: dict[str, Any],
    database_url: str,
    openai_api_key: str,
    embedding_model: str = "text-embedding-3-small",
) -> bool:
    """Embed `content` and insert it into the memories table. Returns success bool."""
    if not _PSYCOPG2_AVAILABLE:
        return False
    try:
        conn = _get_db(database_url)
        embedding = embed_text(content, openai_api_key, embedding_model)
        embedding_str = f"[{','.join(map(str, embedding))}]" if embedding else None

        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO memories (content, embedding, metadata) VALUES (%s, %s::vector, %s)",
                (content, embedding_str, json.dumps(metadata)),
            )
        return True
    except Exception as e:
        logger.error(f"store() failed: {e}")
        return False


def search_similar(
    query: str,
    limit: int,
    database_url: str,
    openai_api_key: str,
    embedding_model: str = "text-embedding-3-small",
) -> list[dict[str, Any]]:
    """
    Return the `limit` most semantically similar memories.
    Falls back to a recency-ordered text fetch if embeddings are unavailable.
    """
    if not _PSYCOPG2_AVAILABLE:
        return []
    try:
        conn = _get_db(database_url)
        embedding = embed_text(query, openai_api_key, embedding_model)

        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            if embedding:
                embedding_str = f"[{','.join(map(str, embedding))}]"
                cur.execute(
                    """
                    SELECT id, content, metadata, created_at,
                           1 - (embedding <=> %s::vector) AS similarity
                    FROM memories
                    ORDER BY embedding <=> %s::vector
                    LIMIT %s
                    """,
                    (embedding_str, embedding_str, limit),
                )
            else:
                # Graceful degradation: return most-recent memories
                cur.execute(
                    "SELECT id, content, metadata, created_at FROM memories ORDER BY created_at DESC LIMIT %s",
                    (limit,),
                )
            rows = cur.fetchall()
            return [
                {
                    "id": r["id"],
                    "content": r["content"],
                    "metadata": r["metadata"],
                    "created_at": r["created_at"].isoformat() if isinstance(r["created_at"], datetime) else str(r["created_at"]),
                    "similarity": float(r.get("similarity", 0.0)),
                }
                for r in rows
            ]
    except Exception as e:
        logger.error(f"search_similar() failed: {e}")
        return []
