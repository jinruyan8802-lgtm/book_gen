"""Build book outline from graph."""
import re
from difflib import SequenceMatcher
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

图谱节点（名称: 描述）：
{nodes}

图谱节点类别统计: {stats}
拓扑层级: {layers}

请设计书籍大纲。"""


def normalize_string(s: str) -> str:
    """Normalize a string for fuzzy matching: lowercase, remove punctuation, strip spaces."""
    s = s.lower()
    s = re.sub(r'[^\w\s]', '', s)  # remove punctuation
    s = re.sub(r'\s+', '', s)  # remove all whitespace
    return s


def fuzzy_match_node(node_name: str, node_names: list[str], threshold: float = 0.6) -> str | None:
    """Try to match a node name against a list of node names using fuzzy matching.

    Returns the matched node name from node_names, or None if no match found.
    Uses normalized string comparison and containment check.
    """
    normalized_input = normalize_string(node_name)

    # First try exact match after normalization
    for name in node_names:
        if normalize_string(name) == normalized_input:
            return name

    # Then try containment (one contains the other)
    for name in node_names:
        norm_name = normalize_string(name)
        if norm_name in normalized_input or normalized_input in norm_name:
            return name

    # Finally try SequenceMatcher for similarity
    best_match = None
    best_ratio = 0.0
    for name in node_names:
        ratio = SequenceMatcher(None, normalized_input, normalize_string(name)).ratio()
        if ratio > best_ratio and ratio >= threshold:
            best_ratio = ratio
            best_match = name

    return best_match


def validate_and_fix_nodes(chapter: dict[str, Any], kg: KnowledgeGraph) -> dict[str, Any]:
    """Validate and fix node names in a chapter against the actual graph.

    Returns a new chapter dict with validated node names.
    """
    validated_nodes = []
    graph_node_names = [node.name for node in kg.nodes]

    for node_name in chapter.get("nodes", []):
        matched = fuzzy_match_node(node_name, graph_node_names)
        if matched:
            validated_nodes.append(matched)

    # Remove duplicates while preserving order
    seen = set()
    unique_nodes = []
    for n in validated_nodes:
        if n not in seen:
            seen.add(n)
            unique_nodes.append(n)

    chapter = chapter.copy()
    chapter["nodes"] = unique_nodes
    return chapter


def generate_fallback_summary(chapter: dict[str, Any], kg: KnowledgeGraph) -> str:
    """Generate a fallback summary for a chapter based on its assigned nodes."""
    node_names = chapter.get("nodes", [])
    if not node_names:
        return f"本章介绍{chapter.get('chapter', '本章节')}相关内容"

    # Collect node descriptions
    descriptions = []
    for node in kg.nodes:
        if node.name in node_names:
            desc = node.description[:100] if node.description else ""
            if desc:
                descriptions.append(desc)

    if descriptions:
        return f"本章介绍：{'；'.join(descriptions[:3])}"
    return f"本章介绍{chapter.get('chapter', '本章节')}相关概念与技术"


def format_nodes_for_prompt(kg: KnowledgeGraph) -> str:
    """Format all graph nodes as a string for the LLM prompt."""
    node_lines = []
    for node in kg.nodes:
        name = node.name
        desc = node.description[:200] if node.description else "（无描述）"
        node_lines.append(f"- {name}: {desc}")
    return "\n".join(node_lines) if node_lines else "（图谱无节点）"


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
    nodes_str = format_nodes_for_prompt(kg)

    prompt = USER_PROMPT.format(
        keyword=kg.keyword,
        nodes=nodes_str,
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

        # Validate and fix node names, generate fallback summaries
        validated_outline = []
        for chapter in outline:
            chapter = validate_and_fix_nodes(chapter, kg)

            # Generate fallback summary if empty
            if not chapter.get("summary"):
                chapter["summary"] = generate_fallback_summary(chapter, kg)

            validated_outline.append(chapter)

        return {"outline": validated_outline}

    except Exception as e:
        return {"outline": [], "error": str(e)}