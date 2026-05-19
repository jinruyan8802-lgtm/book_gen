"""Subgraph focus node - user selects a node to expand."""
from typing import Any

from llm.client import LocalLLM
from graph.models import KnowledgeGraph
from pipeline.state import ExpansionState


SYSTEM_PROMPT = """给定一个技术话题，生成3-5个需要深入研究的子话题。

每个子话题需要：
- name: 子话题名称
- search_query: 适合搜索引擎的中英文查询词
- why_deep: 为什么需要深入这个子话题

输出JSON数组格式。"""


USER_PROMPT = """选中的话题: {node_name}
话题描述: {description}

请生成需要深入研究的子话题。"""


async def node_subgraph_focus(state: ExpansionState, llm: LocalLLM) -> dict[str, Any]:
    """Prepare sub-topics for the selected node."""
    if not state.graph or not state.selected_node_id:
        return {"topics": [], "error": "No node selected"}

    node = state.graph.get_node(state.selected_node_id)
    if not node:
        return {"topics": [], "error": f"Node {state.selected_node_id} not found"}

    prompt = USER_PROMPT.format(node_name=node.name, description=node.description)

    try:
        result = await llm.complete_json(prompt, system=SYSTEM_PROMPT)

        if isinstance(result, list):
            topics = result
        elif isinstance(result, dict) and "topics" in result:
            topics = result["topics"]
        else:
            topics = []

        return {"topics": topics}

    except Exception as e:
        return {"topics": [], "error": str(e)}