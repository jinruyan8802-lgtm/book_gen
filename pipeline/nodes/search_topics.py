"""Search topics node."""
import asyncio
from typing import Any

from search.duckduckgo import DuckDuckGoSearch, SearchResult
from pipeline.state import ExpansionState
from config import config


async def node_search_topics(state: ExpansionState, search_client: DuckDuckGoSearch) -> dict[str, Any]:
    """Search for each topic."""
    queries = []
    topic_map = {}

    for topic in state.topics:
        query = topic.get("search_query", topic.get("name", ""))
        if query:
            queries.append(query)
            topic_map[query] = topic

    if not queries:
        return {"search_results": {}}

    # Batch search
    results = await search_client.search_batch(queries, max_results=config.SEARCH_MAX_RESULTS)

    # Map results back to topics
    topic_results = {}
    for topic in state.topics:
        query = topic.get("search_query", topic.get("name", ""))
        topic_results[topic.get("name", "")] = [
            {"title": r.title, "url": r.url, "snippet": r.snippet, "date": r.date}
            for r in results.get(query, [])
        ]

    return {"search_results": topic_results}