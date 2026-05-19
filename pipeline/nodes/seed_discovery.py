"""Seed topic discovery node."""
from typing import Any

from llm.client import LocalLLM
from pipeline.state import ExpansionState


SYSTEM_PROMPT = """你是一个技术知识图谱专家。根据给定的技术关键词，生成5-8个相关的种子话题，用于构建知识图谱。

每个话题需要包含：
- name: 话题名称
- category: 类别（基础概念/核心组件/关键技术/应用场景/发展历史）
- search_query: 适合搜索引擎的中英文查询词
- why_important: 为什么这个话题重要

确保话题覆盖全面，从基础概念到高级应用，包括历史发展和最新趋势。"""


USER_PROMPT = """技术关键词: {keyword}

请生成相关的种子话题，输出JSON数组格式。"""


async def node_seed_discovery(state: ExpansionState, llm: LocalLLM) -> dict[str, Any]:
    """Discover seed topics for the keyword."""
    prompt = USER_PROMPT.format(keyword=state.keyword)

    try:
        result = await llm.complete_json(prompt, system=SYSTEM_PROMPT)

        # Parse result - expect a list
        if isinstance(result, dict) and "topics" in result:
            topics = result["topics"]
        elif isinstance(result, list):
            topics = result
        else:
            topics = []

        # Ensure each topic has required fields
        validated_topics = []
        for t in topics:
            if isinstance(t, dict):
                validated_topics.append({
                    "name": t.get("name", ""),
                    "category": t.get("category", "相关技术"),
                    "search_query": t.get("search_query", t.get("name", "")),
                    "why_important": t.get("why_important", "")
                })

        return {"topics": validated_topics}

    except Exception as e:
        return {"topics": [], "error": str(e)}