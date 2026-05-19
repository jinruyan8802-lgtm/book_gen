"""Graph data models."""
from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Any


class RelationshipType(str, Enum):
    """Types of relationships between nodes."""
    DEPENDS_ON = "depends_on"      # A requires B to understand
    RELATED_TO = "related_to"       # A and B are frequently mentioned together
    EVOLVED_FROM = "evolved_from"  # A is the next generation of B
    ALTERNATIVE_TO = "alternative_to"  # A and B solve similar problems differently
    IMPLEMENTS = "implements"       # A is an implementation of B


def normalize_relationship(rel: str) -> RelationshipType:
    """Normalize a relationship string to a RelationshipType enum value."""
    rel = rel.strip().lower()
    mapping = {
        "depends_on": RelationshipType.DEPENDS_ON,
        "depends": RelationshipType.DEPENDS_ON,
        "related_to": RelationshipType.RELATED_TO,
        "related": RelationshipType.RELATED_TO,
        "evolved_from": RelationshipType.EVOLVED_FROM,
        "evolved": RelationshipType.EVOLVED_FROM,
        "alternative_to": RelationshipType.ALTERNATIVE_TO,
        "alternative": RelationshipType.ALTERNATIVE_TO,
        "implements": RelationshipType.IMPLEMENTS,
        "implement": RelationshipType.IMPLEMENTS,
    }
    return mapping.get(rel, RelationshipType.RELATED_TO)


class NodeCategory(str, Enum):
    """Categories for graph nodes."""
    BASE_CONCEPT = "基础概念"
    CORE_COMPONENT = "核心组件"
    KEY_TECHNOLOGY = "关键技术"
    APPLICATION = "应用场景"
    HISTORY = "发展历史"
    LATEST_DEV = "最新发展"


# Mapping for category normalization
_CATEGORY_ALIASES: dict[str, NodeCategory] = {
    "基础概念": NodeCategory.BASE_CONCEPT,
    "核心组件": NodeCategory.CORE_COMPONENT,
    "关键技术": NodeCategory.KEY_TECHNOLOGY,
    "应用场景": NodeCategory.APPLICATION,
    "发展历史": NodeCategory.HISTORY,
    "最新发展": NodeCategory.LATEST_DEV,
    # Aliases
    "基础": NodeCategory.BASE_CONCEPT,
    "概念": NodeCategory.BASE_CONCEPT,
    "组件": NodeCategory.CORE_COMPONENT,
    "核心": NodeCategory.CORE_COMPONENT,
    "技术": NodeCategory.KEY_TECHNOLOGY,
    "应用": NodeCategory.APPLICATION,
    "历史": NodeCategory.HISTORY,
    "最新": NodeCategory.LATEST_DEV,
    "新发展": NodeCategory.LATEST_DEV,
    "基础设施": NodeCategory.CORE_COMPONENT,
    "基础设施层": NodeCategory.CORE_COMPONENT,
}


def normalize_category(cat: str) -> NodeCategory:
    """Normalize a category string to a NodeCategory enum value."""
    cat = cat.strip()
    if cat in _CATEGORY_ALIASES:
        return _CATEGORY_ALIASES[cat]
    # Fuzzy match - check if any alias key is contained in the category
    for alias, enum_val in _CATEGORY_ALIASES.items():
        if alias in cat or cat in alias:
            return enum_val
    # Default fallback
    return NodeCategory.KEY_TECHNOLOGY


@dataclass
class Source:
    """A source reference for a node."""
    title: str
    url: str
    date: str | None = None


@dataclass
class Node:
    """A node in the knowledge graph."""
    id: str
    name: str
    category: NodeCategory
    description: str = ""
    search_query: str = ""
    sources: list[Source] = field(default_factory=list)
    layer: int = 0  # topological layer (0 = root/most fundamental)
    is_expanded: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["category"] = self.category.value if isinstance(self.category, NodeCategory) else self.category
        return d

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Node":
        data = data.copy()
        if "category" in data and isinstance(data["category"], str):
            data["category"] = normalize_category(data["category"])
        if "sources" in data:
            data["sources"] = [Source(**s) if isinstance(s, dict) else s for s in data["sources"]]
        return cls(**data)


@dataclass
class Edge:
    """An edge in the knowledge graph."""
    source: str  # node id
    target: str  # node id
    rel_type: RelationshipType
    confidence: float = 0.8  # 0-1 confidence score
    reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["rel_type"] = self.rel_type.value if isinstance(self.rel_type, RelationshipType) else self.rel_type
        return d

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Edge":
        data = data.copy()
        if "rel_type" in data and isinstance(data["rel_type"], str):
            data["rel_type"] = normalize_relationship(data["rel_type"])
        return cls(**data)


@dataclass
class HistoryEvent:
    """A historical event in technology development."""
    year: str
    event: str
    node_ref: str | None = None
    description: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "HistoryEvent":
        return cls(**data)


@dataclass
class KnowledgeGraph:
    """The complete knowledge graph."""
    keyword: str
    version: str = "1.0"
    generated_at: str = ""
    nodes: list[Node] = field(default_factory=list)
    edges: list[Edge] = field(default_factory=list)
    history: list[HistoryEvent] = field(default_factory=list)
    latest_node_ids: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "keyword": self.keyword,
            "version": self.version,
            "generated_at": self.generated_at,
            "nodes": [n.to_dict() if isinstance(n, Node) else n for n in self.nodes],
            "edges": [e.to_dict() if isinstance(e, Edge) else e for e in self.edges],
            "history": [h.to_dict() if isinstance(h, HistoryEvent) else h for h in self.history],
            "latest": self.latest_node_ids,
            "stats": self.stats()
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "KnowledgeGraph":
        nodes = [Node.from_dict(n) if isinstance(n, dict) else n for n in data.get("nodes", [])]
        edges = [Edge.from_dict(e) if isinstance(e, dict) else e for e in data.get("edges", [])]
        history = [HistoryEvent.from_dict(h) if isinstance(h, dict) else h for h in data.get("history", [])]
        kg = cls(
            keyword=data.get("keyword", ""),
            version=data.get("version", "1.0"),
            generated_at=data.get("generated_at", ""),
            nodes=nodes,
            edges=edges,
            history=history,
            latest_node_ids=data.get("latest", [])
        )
        return kg

    def stats(self) -> dict[str, Any]:
        """Return statistics about the graph."""
        categories: dict[str, int] = {}
        for node in self.nodes:
            cat = node.category.value if isinstance(node.category, NodeCategory) else node.category
            categories[cat] = categories.get(cat, 0) + 1
        return {
            "total_nodes": len(self.nodes),
            "total_edges": len(self.edges),
            "categories": categories
        }

    def get_node(self, node_id: str) -> Node | None:
        """Get a node by ID."""
        for node in self.nodes:
            if node.id == node_id:
                return node
        return None

    def get_outgoing_edges(self, node_id: str) -> list[Edge]:
        """Get all edges outgoing from a node."""
        return [e for e in self.edges if e.source == node_id]

    def get_incoming_edges(self, node_id: str) -> list[Edge]:
        """Get all edges incoming to a node."""
        return [e for e in self.edges if e.target == node_id]