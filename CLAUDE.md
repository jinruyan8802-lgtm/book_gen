# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

`book_gen` builds interactive knowledge graphs from technical keywords. Given a topic like "分布式系统", it discovers related concepts, extracts relationships via LLM, and produces an interactive HTML graph viewer. From the graph, you can expand into a full technical book or drill into a specific sub-direction.

## Commands

```bash
cd /home/jinru/workon/book_gen
source venv/bin/activate

# Build knowledge graph (outputs to output/{keyword}/graph_viewer.html)
python main.py build "分布式系统"
python main.py build "分布式系统" --view   # Build + auto-open in browser

# View/re-render existing graph HTML
python main.py view "分布式系统"

# Expand all topics into a book (output to output/{keyword}/book/index.html)
python main.py expand "分布式系统" --book

# Deep-dive one node (runs expand_one pipeline for a specific node)
python main.py expand "分布式系统" --node node_002
```

## Architecture

### Three LangGraph Pipelines

**build** — `seed_discovery → search_topics → build_graph`
1. `seed_discovery`: LLM generates 5-8 seed topics with categories and search queries
2. `search_topics`: DuckDuckGo parallel search per topic
3. `build_graph`: LLM extracts nodes, edges, history events from search results → `KnowledgeGraph`

**expand_all** — `build_outline → write_chapters`
1. `build_outline`: LLM designs book chapters from graph topology
2. `write_chapters`: LLM writes all chapters sequentially using node descriptions as context (sequential to avoid LLM timeout)

**expand_one** — `subgraph_focus → search_topics → expand_graph`
1. `subgraph_focus`: LLM generates 3-5 sub-topics for selected node
2. `search_topics`: DuckDuckGo searches sub-topics
3. `expand_graph`: LLM links new nodes to existing graph

### Core State

`ExpansionState` (pipeline/state.py) carries all state: mode, keyword, graph, topics, search_results, outline, chapters, selected_node_id.

### Data Models (graph/models.py)

- **NodeCategory**: BASE_CONCEPT, CORE_COMPONENT, KEY_TECHNOLOGY, APPLICATION, HISTORY, LATEST_DEV
- **RelationshipType**: DEPENDS_ON, RELATED_TO, EVOLVED_FROM, ALTERNATIVE_TO, IMPLEMENTS
- **KnowledgeGraph**: nodes[], edges[], history[], latest_node_ids[], stats()
- **normalize_category()** / **normalize_relationship()**: fuzzy mapping for LLM output validation (handles aliases like "基础设施层" → CORE_COMPONENT)

### LLM Client (llm/client.py)

`LocalLLM` wraps `AsyncOpenAI` with OpenAI-compatible endpoint. Reads `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` from env (defaults: `http://127.0.0.1:1234/v1`, `not-needed`, `local-model`). Prompts are Chinese.

### Storage (graph/storage.py)

JSON-only persistence at `output/{keyword}/graph.json` via `GraphStore`. No database required.

### Visualization

- `html_renderer.py`: Generates `graph_viewer.html` with Mermaid.js mind-map + interactive sidebar (clickable nodes, category stats, history timeline)
- `book_generator.py`: Generates `book/index.html` with TOC and chapter content

## Dependencies

| Module | Key Dependency |
|---|---|
| LLM calls | `openai` (AsyncOpenAI) |
| Search | `ddgs` (DuckDuckGo, sync → async wrapped) |
| Graph operations | `networkx` |
| Pipeline | `langgraph` (StateGraph) |
| Book PDF | `playwright` (CDP print-to-PDF) |
| Persistence | JSON only (no DB) |

## Key Patterns

- **LLM response parsing**: Use `normalize_category()` and `normalize_relationship()` instead of direct enum constructors — LLM outputs often contain aliases
- **Async concurrency**: `search_batch()` and `write_chapters()` use `asyncio.gather` for parallel execution
- **Pipeline nodes**: Each node is a standalone async function returning a dict, imported and wired in `agent.py`
