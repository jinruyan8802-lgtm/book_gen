"""Write chapters node."""
import re
from difflib import SequenceMatcher
from typing import Any

from llm.client import LocalLLM
from graph.models import KnowledgeGraph
from pipeline.state import ExpansionState

logger = __import__('logging').getLogger(__name__)


SYSTEM_PROMPT = """你是一个专业的技术书籍作者。根据给定的章节大纲和知识图谱，撰写详细的技术书籍章节内容。

要求：
1. 直接撰写章节内容，不要询问额外信息
2. 如果章节信息不完整，根据章节标题和主题自行推断并撰写完整内容
3. 内容深入浅出，包含原理、实践和代码示例
4. 使用中文写作
5. 适当使用Mermaid图表说明架构
6. 章节之间保持连贯性

输出Markdown格式。"""


USER_PROMPT = """章节标题: {chapter_title}
章节编号: {section}
章节概述: {summary}
相关节点: {nodes}
图谱关键词: {keyword}

节点详细内容：
{node_details}

请撰写章节内容。确保内容与章节编号和标题对应，不要写其他章节的内容。"""


def normalize_string(s: str) -> str:
    """Normalize a string for fuzzy matching: lowercase, remove punctuation, strip spaces."""
    s = s.lower()
    s = re.sub(r'[^\w\s]', '', s)
    s = re.sub(r'\s+', '', s)
    return s


def fuzzy_match_node(node_name: str, node_names: list[str], threshold: float = 0.6) -> str | None:
    """Match a node name against a list using fuzzy matching."""
    normalized_input = normalize_string(node_name)

    for name in node_names:
        if normalize_string(name) == normalized_input:
            return name

    for name in node_names:
        norm_name = normalize_string(name)
        if norm_name in normalized_input or normalized_input in norm_name:
            return name

    best_match = None
    best_ratio = 0.0
    for name in node_names:
        ratio = SequenceMatcher(None, normalized_input, normalize_string(name)).ratio()
        if ratio > best_ratio and ratio >= threshold:
            best_ratio = ratio
            best_match = name

    return best_match


async def _write_single_chapter(
    chapter: dict[str, Any],
    kg: KnowledgeGraph,
    llm: LocalLLM
) -> tuple[str, str]:
    """Write a single chapter."""
    chapter_title = chapter.get("chapter", "")
    summary = chapter.get("summary", "")
    node_names = chapter.get("nodes", [])

    # Get all graph node names for fuzzy matching
    graph_node_names = [node.name for node in kg.nodes]

    # Fuzzy match node names from chapter against actual graph nodes
    matched_node_names = []
    for name in node_names:
        matched = fuzzy_match_node(name, graph_node_names)
        if matched:
            matched_node_names.append(matched)

    # Get node descriptions for context
    node_contexts = []
    for node in kg.nodes:
        if node.name in matched_node_names:
            desc = node.description if node.description else "（无描述）"
            node_contexts.append(f"## {node.name}\n{desc}")

    nodes_str = ", ".join(matched_node_names) if matched_node_names else "（无相关节点）"
    node_details = "\n\n".join(node_contexts) if node_contexts else "（无节点详情）"

    prompt = USER_PROMPT.format(
        chapter_title=chapter_title,
        section=chapter.get("section", ""),
        summary=summary,
        nodes=nodes_str,
        keyword=kg.keyword,
        node_details=node_details
    )

    content = await llm.complete(prompt, system=SYSTEM_PROMPT)
    return chapter_title, content


async def node_write_chapters(state: ExpansionState, llm: LocalLLM) -> dict[str, Any]:
    """Write all chapters sequentially to avoid LLM timeouts."""
    if not state.graph or not state.outline:
        return {"chapters": {}}

    kg = state.graph

    # Write chapters sequentially to avoid LLM overload
    chapters = {}
    for chapter in state.outline:
        try:
            title, content = await _write_single_chapter(chapter, kg, llm)
            logger.info(f"章节生成成功: {title}")
            chapters[title] = content
        except Exception as e:
            logger.warning(f"章节生成失败: {chapter.get('chapter', 'unknown')} - {e}")

    return {"chapters": chapters}