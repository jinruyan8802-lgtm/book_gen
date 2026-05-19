"""DuckDuckGo search client."""
import asyncio
from dataclasses import dataclass

from exceptions import SearchError

try:
    from ddgs import DDGS
except ImportError:
    DDGS = None


@dataclass
class SearchResult:
    """A single search result."""
    title: str
    url: str
    snippet: str
    date: str | None = None


class DuckDuckGoSearch:
    """DuckDuckGo search wrapper (synchronous, wrapped for async)."""

    def __init__(self):
        if DDGS is None:
            raise ImportError("ddgs package not installed. Run: pip install ddgs")
        self._ddgs = DDGS()

    async def search(self, query: str, max_results: int = 5) -> list[SearchResult]:
        """Search DuckDuckGo and return results (runs sync call in thread pool)."""
        def _sync_search():
            results = []
            try:
                for r in self._ddgs.text(query, max_results=max_results):
                    results.append(SearchResult(
                        title=r.get("title", ""),
                        url=r.get("href", ""),
                        snippet=r.get("body", ""),
                        date=r.get("date", None)
                    ))
            except Exception as e:
                raise SearchError(f"Search failed for '{query}': {e}") from e
            return results

        return await asyncio.to_thread(_sync_search)

    async def search_batch(self, queries: list[str], max_results: int = 5) -> dict[str, list[SearchResult]]:
        """Search multiple queries in parallel."""
        tasks = [self.search(q, max_results) for q in queries]
        results_list = await asyncio.gather(*tasks, return_exceptions=True)

        output = {}
        for query, results in zip(queries, results_list):
            if isinstance(results, Exception):
                output[query] = []
            else:
                output[query] = results
        return output
