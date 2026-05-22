"""Build book outline from graph."""
from typing import Any

from llm.client import LocalLLM
from graph.models import KnowledgeGraph
from graph.networkx_helpers import topological_layers
from pipeline.state import ExpansionState


SYSTEM_PROMPT = """你是一个技术书籍大纲设计专家。根据知识图谱的结构，设计一本技术书籍的章节目录。

设计步骤：
1. 【聚类】先将节点按主题相似度分组，每组覆盖单一主题（如：同一协议、同一技术栈、同一层次）
2. 【章节分配】每个主题分组对应一个章节，确保章节主题明确、不重复
3. 【章节结构】每个章节使用平行结构：优先 1.1, 1.2, 1.3，而非 1.1.1, 1.1.2, 1.1.1.1
4. 【均匀性】章节内容长度应相对均衡，避免一个章节过长、一个过短

要求：
1. 章节应该按照逻辑顺序排列（基础 -> 核心 -> 应用 -> 进阶）
2. 每个章节应该对应图谱中的一个或多个相关节点
3. 包含前言和总结章节
4. 输出JSON数组格式

章节格式：
{"chapter": "章节名", "section": "节次(1/2/3...)", "nodes": ["相关节点名"], "summary": "章节概述"}"""


USER_PROMPT = """技术关键词: {keyword}

图谱节点类别统计: {stats}
拓扑层级: {layers}

请设计书籍大纲。"""


async def node_build_outline(state: ExpansionState, llm: LocalLLM) -> dict[str, Any]:
    """Build book outline from graph structure."""
    if not state.graph:
        return {"outline": [], "error": "No graph available"}

    kg = state.graph

    # Get layer info
    layers = topological_layers(kg)
    layer_info = {}
    for i, layer_nodes in enumerate(layers):
        layer_info[i] = [kg.get_node(nid).name if kg.get_node(nid) else nid for nid in layer_nodes]

    stats = kg.stats()

    prompt = USER_PROMPT.format(
        keyword=kg.keyword,
        stats=stats,
        layers=layer_info
    )

    try:
        result = await llm.complete_json(prompt, system=SYSTEM_PROMPT)

        if isinstance(result, list):
            outline = result
        elif isinstance(result, dict) and "outline" in result:
            outline = result["outline"]
        else:
            outline = []

        return {"outline": outline}

    except Exception as e:
        return {"outline": [], "error": str(e)}