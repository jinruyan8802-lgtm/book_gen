"""Expand graph node - add new nodes/edges to existing graph."""
import uuid
from typing import Any

from llm.client import LocalLLM
from graph.models import KnowledgeGraph, Node, Edge, RelationshipType, NodeCategory, normalize_relationship
from pipeline.state import ExpansionState


SYSTEM_PROMPT = """分析新增子话题与现有图谱节点之间的关系。

对于每个新增话题，判断：
1. 与现有话题的依赖关系（depends_on, related_to, evolved_from）
2. 关系置信度（0-1）
3. 关系原因

输出JSON格式：
{
  "new_edges": [
    {"source": "现有话题名", "target": "新话题名", "rel_type": "关系类型", "confidence": 0.0-1.0, "reason": "原因"}
  ]
}"""


USER_PROMPT = """现有图谱话题: {existing_nodes}
新增子话题: {new_topics}

请分析关系。"""


async def node_expand_graph(state: ExpansionState, llm: LocalLLM) -> dict[str, Any]:
    """Expand graph with new nodes."""
    if not state.graph:
        return {"graph": None, "error": "No graph to expand"}

    kg = state.graph

    # Existing node names
    existing_names = [n.name for n in kg.nodes]

    # New topics
    new_topics = state.topics

    prompt = USER_PROMPT.format(
        existing_nodes=", ".join(existing_names),
        new_topics=", ".join([t.get("name", "") for t in new_topics])
    )

    try:
        result = await llm.complete_json(prompt, system=SYSTEM_PROMPT)

        # Add new nodes
        name_to_id = {n.name: n.id for n in kg.nodes}
        new_nodes = []
        new_edges = []

        for t in new_topics:
            node_id = f"node_{len(kg.nodes) + len(new_nodes):03d}"
            name_to_id[t.get("name", "")] = node_id

            new_nodes.append(Node(
                id=node_id,
                name=t.get("name", ""),
                category=NodeCategory.KEY_TECHNOLOGY,
                description="",
                search_query=t.get("search_query", ""),
                is_expanded=False
            ))

        # Add new edges
        for e in result.get("new_edges", []):
            source_id = name_to_id.get(e.get("source", ""))
            target_id = name_to_id.get(e.get("target", ""))

            if source_id and target_id:
                rel_type = normalize_relationship(e.get("rel_type", "related_to"))

                new_edges.append(Edge(
                    source=source_id,
                    target=target_id,
                    rel_type=rel_type,
                    confidence=e.get("confidence", 0.8),
                    reason=e.get("reason", "")
                ))

        # Update graph
        kg.nodes.extend(new_nodes)
        kg.edges.extend(new_edges)

        return {"graph": kg}

    except Exception as e:
        return {"graph": None, "error": str(e)}