# pipeline/nodes/generate_interview.py
"""Generate interview chapter from graph + search results."""
import logging
from typing import Any

from llm.client import LocalLLM
from pipeline.state import ExpansionState

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """你是一个专业的技术面试专家。根据知识图谱和搜索结果，生成30道高质量的面试题和答案。

要求：
1. 题目分为三档：简单（10题）、中等（12题）、困难（8题）
2. 每道题包含：题目、考察点、答案
3. 答案详细且准确，适中长度（50-150字）
4. 涵盖图谱中的核心概念、关键技术和应用场景
5. 使用中文写作

输出Markdown格式。"""

SEARCH_QUERY = "{keyword} 面试题"

async def node_generate_interview(
    state: ExpansionState,
    llm: LocalLLM,
    search_client=None
) -> dict[str, Any]:
    """Generate 30 interview Q&A based on graph and search results."""
    if not state.graph:
        return {"interview_chapter": ""}

    kg = state.graph

    # Build node context for LLM
    node_contexts = []
    for node in kg.nodes:
        name = node.name
        desc = node.description or ""
        cat = node.category.value if hasattr(node.category, 'value') else str(node.category)
        node_contexts.append(f"- {name}（{cat}）：{desc[:100]}")

    nodes_str = "\n".join(node_contexts[:30])  # limit to 30 nodes

    # Search for real interview questions
    search_snippets = []
    if search_client:
        try:
            results = await search_client.search(SEARCH_QUERY.replace("{keyword}", kg.keyword), max_results=10)
            for r in results:
                snippet = r.get("snippet", "") if isinstance(r, dict) else str(r)
                search_snippets.append(snippet[:200])
        except Exception as e:
            logger.warning(f"Search failed, using graph only: {e}")

    search_context = "\n".join(search_snippets) if search_snippets else "（无搜索结果）"

    user_prompt = f"""技术关键词：{kg.keyword}

图谱节点：
{nodes_str}

网络搜索结果（面试相关）：
{search_context}

请生成30道面试题，按难度分组。"""

    try:
        content = await llm.complete(user_prompt, system=SYSTEM_PROMPT)
        return {"interview_chapter": content}
    except Exception as e:
        logger.error(f"Interview generation failed: {e}")
        return {"interview_chapter": ""}