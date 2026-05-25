"""Graph storage - JSON only."""
import hashlib
import json
from pathlib import Path

from graph.models import KnowledgeGraph
from exceptions import GraphNotFoundError


def _safe_keyword_dir(keyword: str) -> str:
    """Convert keyword to a safe directory name."""
    return keyword.replace(" ", "_").replace("/", "_").replace("\\", "_")


class GraphStore:
    """Persistent storage for knowledge graphs (JSON-based)."""

    def __init__(self, output_dir: str):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def _graph_dir(self, keyword: str) -> Path:
        return self.output_dir / _safe_keyword_dir(keyword)

    def save(self, kg: KnowledgeGraph) -> Path:
        """Save graph to JSON file."""
        graph_dir = self._graph_dir(kg.keyword)
        graph_dir.mkdir(parents=True, exist_ok=True)

        json_path = graph_dir / "graph.json"
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(kg.to_dict(), f, ensure_ascii=False, indent=2)

        return json_path

    def load(self, keyword: str) -> KnowledgeGraph:
        """Load graph from JSON file."""
        graph_dir = self._graph_dir(keyword)
        json_path = graph_dir / "graph.json"

        if not json_path.exists():
            raise GraphNotFoundError(f"No graph found for keyword: {keyword}")

        with open(json_path, encoding="utf-8") as f:
            data = json.load(f)

        return KnowledgeGraph.from_dict(data)

    def exists(self, keyword: str) -> bool:
        """Check if a graph exists for the keyword."""
        json_path = self._graph_dir(keyword) / "graph.json"
        return json_path.exists()
