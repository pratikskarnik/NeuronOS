import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env from the project root
load_dotenv(Path(__file__).parent.parent / ".env")

class Settings:
    LLM_PROVIDER       = os.getenv("LLM_PROVIDER", "groq")
    GROQ_API_KEY       = os.getenv("GROQ_API_KEY")
    GROQ_MODEL         = os.getenv("GROQ_MODEL", "meta-llama/llama-4-scout-17b-16e-instruct")
    OLLAMA_MODEL       = os.getenv("OLLAMA_MODEL")
    OLLAMA_BASE_URL    = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    ANTHROPIC_API_KEY  = os.getenv("ANTHROPIC_API_KEY")
    CLAUDE_MODEL       = os.getenv("CLAUDE_MODEL")
    OPENAI_API_KEY     = os.getenv("OPENAI_API_KEY")
    OPENAI_MODEL       = os.getenv("OPENAI_MODEL")
    EMBEDDING_MODEL    = os.getenv("EMBEDDING_MODEL", "text-embedding-3-small")
    DATABASE_URL       = os.getenv("DATABASE_URL")
    SQLITE_PATH        = os.getenv("SQLITE_PATH", "./data/tasks.db")
    HOST               = os.getenv("HOST", "0.0.0.0")
    PORT               = int(os.getenv("PORT", 8000))
    ENABLE_VECTOR_MEMORY = os.getenv("ENABLE_VECTOR_MEMORY", "0") == "1"

settings = Settings()
