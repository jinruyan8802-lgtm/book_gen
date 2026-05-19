"""NetworkX helpers for graph operations."""
import networkx as nx

from graph.models import KnowledgeGraph, Edge, RelationshipType


def build_networkx(kg: KnowledgeGraph) -> nx.DiGraph:
    """Convert KnowledgeGraph to NetworkX directed graph."""
    G = nx.DiGraph()

    for node in kg.nodes:
        G.add_node(node.id, **{
            "name": node.name,
            "category": node.category.value if hasattr(node.category, 'value') else node.category,
            "layer": node.layer,
            "description": node.description
        })

    for edge in kg.edges:
        G.add_edge(edge.source, edge.target,
                   rel_type=edge.rel_type.value if hasattr(edge.rel_type, 'value') else edge.rel_type,
                   confidence=edge.confidence,
                   reason=edge.reason)

    return G


def topological_layers(kg: KnowledgeGraph) -> list[set[str]]:
    """Get nodes grouped by topological layer (BFS from roots)."""
    G = build_networkx(kg)

    # Find root nodes (no incoming edges)
    roots = [n for n in G.nodes() if G.in_degree(n) == 0]

    layers = []
    remaining = set(G.nodes())
    current = set(roots)

    while current:
        layers.append(current)
        remaining -= current
        next_layer = set()
        for node in current:
            for _, successor in G.edges(node):
                # Check if all predecessors are in previous layers
                predecessors = set(G.predecessors(successor))
                if predecessors.issubset(layers[-1]) and successor not in layers[-1]:
                    next_layer.add(successor)
        current = next_layer

    if remaining:
        # Orphan nodes
        layers.append(remaining)

    return layers


def find_ancestors(kg: KnowledgeGraph, node_id: str) -> set[str]:
    """Find all ancestor nodes (prerequisites)."""
    G = build_networkx(kg)
    return nx.ancestors(G, node_id)


def find_descendants(kg: KnowledgeGraph, node_id: str) -> set[str]:
    """Find all descendant nodes (topics that depend on this)."""
    G = build_networkx(kg)
    return nx.descendants(G, node_id)


def shortest_path(kg: KnowledgeGraph, source: str, target: str) -> list[str] | None:
    """Find shortest path between two nodes."""
    G = build_networkx(kg)
    try:
        return nx.shortest_path(G, source, target)
    except nx.NetworkXNoPath:
        return None


def get_dependencies(kg: KnowledgeGraph, node_id: str) -> list[tuple[str, Edge]]:
    """Get direct dependencies (incoming edges) for a node."""
    deps = []
    for edge in kg.edges:
        if edge.target == node_id:
            deps.append((edge.source, edge))
    return deps


def get_dependents(kg: KnowledgeGraph, node_id: str) -> list[tuple[str, Edge]]:
    """Get direct dependents (outgoing edges) for a node."""
    deps = []
    for edge in kg.edges:
        if edge.source == node_id:
            deps.append((edge.target, edge))
    return deps