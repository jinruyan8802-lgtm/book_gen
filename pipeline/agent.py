"""LangGraph pipeline agent for knowledge graph building."""
import asyncio
from typing import Any

from langgraph.graph import StateGraph, END

from pipeline.state import ExpansionState
from pipeline.nodes import (
    seed_discovery, search_topics, build_graph,
    build_outline, write_chapters, subgraph_focus, expand_graph
)
from llm.client import LocalLLM
from search.duckduckgo import DuckDuckGoSearch
from graph.storage import GraphStore
from graph.models import KnowledgeGraph
from config import config


def create_build_graph_agent(llm: LocalLLM, search_client: DuckDuckGoSearch, store: GraphStore):
    """Create the main build graph pipeline."""

    async def run_seed_discovery(state: ExpansionState) -> dict[str, Any]:
        return await seed_discovery.node_seed_discovery(state, llm)

    async def run_search(state: ExpansionState) -> dict[str, Any]:
        return await search_topics.node_search_topics(state, search_client)

    async def run_build_graph(state: ExpansionState) -> dict[str, Any]:
        result = await build_graph.node_build_graph(state, llm)
        if result.get("graph"):
            store.save(result["graph"])
        return result

    workflow = StateGraph(ExpansionState)

    workflow.add_node("seed_discovery", run_seed_discovery)
    workflow.add_node("search_topics", run_search)
    workflow.add_node("build_graph", run_build_graph)

    workflow.set_entry_point("seed_discovery")
    workflow.add_edge("seed_discovery", "search_topics")
    workflow.add_edge("search_topics", "build_graph")
    workflow.add_edge("build_graph", END)

    return workflow.compile()


def create_expand_all_agent(llm: LocalLLM, store: GraphStore):
    """Create the expand-all-to-book pipeline."""

    async def run_build_outline(state: ExpansionState) -> dict[str, Any]:
        return await build_outline.node_build_outline(state, llm)

    async def run_write_chapters(state: ExpansionState) -> dict[str, Any]:
        return await write_chapters.node_write_chapters(state, llm)

    async def run_generate_interview(state: ExpansionState) -> dict[str, Any]:
        # interview_chapter is already generated in write_chapters
        return {"interview_chapter": state.interview_chapter}

    workflow = StateGraph(ExpansionState)

    workflow.add_node("build_outline", run_build_outline)
    workflow.add_node("write_chapters", run_write_chapters)
    workflow.add_node("generate_interview", run_generate_interview)

    workflow.set_entry_point("build_outline")
    workflow.add_edge("build_outline", "write_chapters")
    workflow.add_edge("write_chapters", "generate_interview")
    workflow.add_edge("generate_interview", END)

    return workflow.compile()


def create_expand_one_agent(llm: LocalLLM, search_client: DuckDuckGoSearch, store: GraphStore):
    """Create the expand-one-direction pipeline."""

    async def run_subgraph_focus(state: ExpansionState) -> dict[str, Any]:
        return await subgraph_focus.node_subgraph_focus(state, llm)

    async def run_search(state: ExpansionState) -> dict[str, Any]:
        return await search_topics.node_search_topics(state, search_client)

    async def run_expand_graph(state: ExpansionState) -> dict[str, Any]:
        result = await expand_graph.node_expand_graph(state, llm)
        if result.get("graph"):
            store.save(result["graph"])
        return result

    workflow = StateGraph(ExpansionState)

    workflow.add_node("subgraph_focus", run_subgraph_focus)
    workflow.add_node("search_topics", run_search)
    workflow.add_node("expand_graph", run_expand_graph)

    workflow.set_entry_point("subgraph_focus")
    workflow.add_edge("subgraph_focus", "search_topics")
    workflow.add_edge("search_topics", "expand_graph")
    workflow.add_edge("expand_graph", END)

    return workflow.compile()


class KnowledgeGraphAgent:
    """Main agent for knowledge graph operations."""

    def __init__(self):
        self.llm = LocalLLM()
        self.search = DuckDuckGoSearch()
        self.store = GraphStore(config.GRAPH_OUTPUT_DIR)

        self.build_agent = create_build_graph_agent(self.llm, self.search, self.store)
        self.expand_all_agent = create_expand_all_agent(self.llm, self.store)
        self.expand_one_agent = create_expand_one_agent(self.llm, self.search, self.store)

    async def build(self, keyword: str) -> ExpansionState:
        """Build a new knowledge graph for a keyword."""
        initial_state = ExpansionState(mode="build", keyword=keyword)
        result = await self.build_agent.ainvoke(initial_state)
        return result

    async def expand_all(self, graph: KnowledgeGraph) -> ExpansionState:
        """Expand graph into a book."""
        initial_state = ExpansionState(mode="expand_all", graph=graph)
        result = await self.expand_all_agent.ainvoke(initial_state)
        return result

    async def expand_one(self, graph: KnowledgeGraph, node_id: str) -> ExpansionState:
        """Expand one direction from a selected node."""
        initial_state = ExpansionState(
            mode="expand_one",
            graph=graph,
            selected_node_id=node_id
        )
        result = await self.expand_one_agent.ainvoke(initial_state)
        return result

    def load(self, keyword: str) -> KnowledgeGraph:
        """Load an existing graph."""
        return self.store.load(keyword)