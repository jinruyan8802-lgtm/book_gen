"""Build graph node - extract relationships and construct graph."""
import uuid
from datetime import datetime, timezone
from typing import Any

from llm.client import LocalLLM
from graph.models import KnowledgeGraph, Node, Edge, Source, HistoryEvent, NodeCategory, RelationshipType, normalize_category
from pipeline.state import ExpansionState
from config import config


SYSTEM_PROMPT_TEMPLATE = """你是一个技术知识图谱专家。从搜索结果中提取技术话题之间的关系，构建知识图谱。

对于每个发现的话题，你需要：
1. 确定其类别（基础概念/核心组件/关键技术/应用场景/发展历史/最新发展）
2. 识别与其他话题的关系
3. 评估置信度（0-1）

关系类型：
- depends_on: A依赖B（A需要先了解B）
- related_to: A与B相关（A和B经常一起讨论）
- evolved_from: A从B演进而来（A是B的下一代）
- alternative_to: A是B的替代方案（A和B解决类似问题）
- implements: A实现了B（A是B的具体实现）

[重要] 历史事件中的"年份"是指事件发生的真实年份。"latest"列表中应填写当前时间（{current_year}年）仍然活跃的最新发展趋势相关话题，不要填写已过时的话题。

输出JSON格式：
{{
  "nodes": [
    {{"name": "话题名", "category": "类别", "description": "简述", "layer": 0-3}}
  ],
  "edges": [
    {{"source": "话题A", "target": "话题B", "rel_type": "关系类型", "confidence": 0.0-1.0, "reason": "为什么有关系"}}
  ],
  "history": [
    {{"year": "年份", "event": "事件", "description": "描述"}}
  ],
  "latest": ["最新发展趋势相关的话题名"]
}}"""


USER_PROMPT = """技术关键词: {keyword}

搜索结果:
{search_results}

请提取话题关系，输出JSON。"""


async def node_build_graph(state: ExpansionState, llm: LocalLLM) -> dict[str, Any]:
    """Build the knowledge graph from search results."""
    # Format search results for LLM
    search_str = ""
    for topic_name, results in state.search_results.items():
        search_str += f"\n## {topic_name}\n"
        for r in results:
            search_str += f"- {r.get('title', '')}: {r.get('snippet', '')}\n"

    prompt = USER_PROMPT.format(keyword=state.keyword, search_results=search_str)

    system = SYSTEM_PROMPT_TEMPLATE.format(current_year=datetime.now(timezone.utc).year)

    try:
        result = await llm.complete_json(prompt, system=system)

        # Build nodes
        nodes = []
        name_to_id = {}
        for i, n in enumerate(result.get("nodes", [])):
            node_id = f"node_{i:03d}"
            name_to_id[n["name"]] = node_id

            # Find sources for this node
            sources = []
            for topic_name, results in state.search_results.items():
                if any(keyword.lower() in r.get('snippet', '').lower()
                       for r in results for keyword in n.get("name", "").split()):
                    for r in results[:2]:
                        sources.append(Source(
                            title=r.get("title", ""),
                            url=r.get("url", ""),
                            date=r.get("date")
                        ))

            nodes.append(Node(
                id=node_id,
                name=n.get("name", ""),
                category=normalize_category(n.get("category", "相关技术")),
                description=n.get("description", ""),
                layer=n.get("layer", 1)
            ))

        # Build edges
        edges = []
        for e in result.get("edges", []):
            source_id = name_to_id.get(e.get("source", ""))
            target_id = name_to_id.get(e.get("target", ""))
            if source_id and target_id:
                try:
                    rel_type = RelationshipType(e.get("rel_type", "related_to"))
                except ValueError:
                    rel_type = RelationshipType.RELATED_TO

                edges.append(Edge(
                    source=source_id,
                    target=target_id,
                    rel_type=rel_type,
                    confidence=e.get("confidence", 0.8),
                    reason=e.get("reason", "")
                ))

        # Build history
        history = []
        for h in result.get("history", []):
            history.append(HistoryEvent(
                year=h.get("year", ""),
                event=h.get("event", ""),
                description=h.get("description", "")
            ))

        # Build knowledge graph
        kg = KnowledgeGraph(
            keyword=state.keyword,
            generated_at=datetime.now(timezone.utc).isoformat(),
            nodes=nodes,
            edges=edges,
            history=history,
            latest_node_ids=[name_to_id.get(name, "") for name in result.get("latest", [])]
        )

        return {"graph": kg}

    except Exception as e:
        return {"graph": None, "error": str(e)}