"""Write chapters node."""
import asyncio
import logging
from typing import Any

from llm.client import LocalLLM
from graph.models import KnowledgeGraph
from pipeline.state import ExpansionState

logger = logging.getLogger(__name__)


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

请撰写章节内容。确保内容与章节编号和标题对应，不要写其他章节的内容。"""


async def _write_single_chapter(
    chapter: dict[str, Any],
    kg: KnowledgeGraph,
    llm: LocalLLM
) -> tuple[str, str]:
    """Write a single chapter."""
    chapter_title = chapter.get("chapter", "")
    summary = chapter.get("summary", "")
    node_names = chapter.get("nodes", [])

    # Get node descriptions for context
    node_contexts = []
    for node in kg.nodes:
        if node.name in node_names:
            node_contexts.append(f"## {node.name}\n{node.description}")

    nodes_str = "\n\n".join(node_contexts)

    prompt = USER_PROMPT.format(
        chapter_title=chapter_title,
        section=chapter.get("section", ""),
        summary=summary,
        nodes=nodes_str,
        keyword=kg.keyword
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