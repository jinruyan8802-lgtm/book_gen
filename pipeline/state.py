"""Pipeline state for LangGraph."""
from dataclasses import dataclass, field
from typing import Any

from graph.models import KnowledgeGraph, Node, Edge


@dataclass
class ExpansionState:
    """State passed through the knowledge graph pipeline."""

    # Mode: build, expand_all, expand_one
    mode: str = "build"

    # Input
    keyword: str = ""

    # Graph data
    graph: KnowledgeGraph | None = None

    # Seed topics
    topics: list[dict[str, Any]] = field(default_factory=list)

    # Search results: {topic_name: [SearchResult]}
    search_results: dict[str, list] = field(default_factory=dict)

    # Graph builder intermediate results
    new_nodes: list[Node] = field(default_factory=list)
    new_edges: list[Edge] = field(default_factory=list)

    # Selected node for expand_one mode
    selected_node_id: str = ""

    # Book generation
    outline: list[dict[str, Any]] = field(default_factory=list)
    chapters: dict[str, str] = field(default_factory=dict)
    interview_chapter: str = ""  # Markdown content for interview chapter

    # Error tracking
    error: str | None = None

    # LLM context for generation
    context: dict[str, Any] = field(default_factory=dict)