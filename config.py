"""Configuration for the knowledge graph builder."""
from dataclasses import dataclass, field
import os

from dotenv import load_dotenv

load_dotenv()


@dataclass
class Config:
    """Configuration with environment variable fallbacks."""

    # LLM settings
    LLM_BASE_URL: str = field(default_factory=lambda: os.getenv("LLM_BASE_URL", "http://127.0.0.1:1234/v1"))
    LLM_API_KEY: str = field(default_factory=lambda: os.getenv("LLM_API_KEY", "not-needed"))
    LLM_MODEL: str = field(default_factory=lambda: os.getenv("LLM_MODEL", "local-model"))
    LLM_TIMEOUT: int = 300

    # Search settings
    SEARCH_MAX_RESULTS: int = 5
    SEARCH_MAX_TOPICS: int = 8

    # Graph settings
    GRAPH_OUTPUT_DIR: str = field(
        default_factory=lambda: os.path.join(os.path.dirname(__file__), "output")
    )

    # ChromaDB settings
    CHROMA_DB_DIR: str = field(
        default_factory=lambda: os.path.join(os.path.dirname(__file__), "data", "chroma_db")
    )

    # Book generation settings
    BOOK_OUTPUT_DIR: str = field(
        default_factory=lambda: os.path.join(os.path.dirname(__file__), "output")
    )

    # Expansion settings
    DEFAULT_TOP_K: int = 5
    MIN_CONFIDENCE: float = 0.6


config = Config()