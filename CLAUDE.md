# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## TODO:
1. 每章只有一个小节。需求弄清楚是图谱大纲生成问题，还是结构组织问题
2. 要求生成html目录结构：output/<topic>/<topic>_<timestamp>.html，但目前结构还是: output/<topic>_<timestamp>_xxx/index.html。错误示范：output/强化学习/强化学习_20260521_104824。希望示范：output/kubernetes/kubernetes_20260520_234929.html
3. Missing信息，例子：output/kubernetes/kubernetes_20260520_234929.html
```
I notice you've asked me to write section 7.1 of Chapter 7 about "Spring Cloud on K8s Practice," but there are some important pieces of information missing:

Missing Information Needed:
Chapter Outline for Section 7.1: You mentioned a chapter outline in your instructions, but the specific structure/sections for 7.1 is not provided.

Knowledge Graph Data: The actual knowledge graph content that should inform the writing is not included.

Content Scope: While I have the overview (configuration center, service discovery, circuit breaker/degradation), I need to know:

What specific technologies/tools to focus on?
Expected depth and length of each subsection?
Any particular code examples or use cases?
```
请看是生成book部分的问题，还是第一步build图谱的问题。
4. 继续fix问题：Syntax error in text mermaid version 10.9.6。目前一次fix之后还是有漏网之鱼。之前每次修复都是需要改进代码正则匹配，请看是否能用LLM+agent自动去纠正，最终生成一个正确的html可以显示的图，而不是每次碰到问题需要修改python代码的正则表达式

## Project Overview

`book_gen` builds interactive knowledge graphs from technical keywords. Given a topic like "分布式系统", it discovers related concepts, extracts relationships via LLM, and produces an interactive HTML graph viewer. From the graph, you can expand into a full technical book or drill into a specific sub-direction.

## Commands

```bash
cd /home/jinru/workon/book_gen
source venv/bin/activate

# --- Build / View ---
python main.py build "分布式系统"
python main.py build "分布式系统" --view      # Build + auto-open in browser
python main.py view "分布式系统"              # Re-render HTML from saved graph

# --- Expand ---
python main.py expand "分布式系统" --book                    # Full LLM pipeline -> HTML book
python main.py expand "分布式系统" --book --check-mermaid    # + validate Mermaid syntax
python main.py expand "分布式系统" --book --fix-mermaid     # + check and write fixed HTML (新文件)
python main.py expand "分布式系统" --book --skip-llm         # Regenerate HTML from debug_chapters (no LLM)
python main.py expand "分布式系统" --pdf                     # Generate PDF from debug_chapters
python main.py expand "分布式系统" --node node_002           # Deep-dive one node

# --- Mermaid check / fix ---
python main.py check output/分布式系统/book/index.html                 # Validate Mermaid syntax
python main.py check output/分布式系统/book/index.html --fix           # Validate + write fixed HTML (不会修改原文件)

# --- Mermaid syntax checker (standalone) ---
python -m visualization.mermaid_checker_cli output/分布式系统/book/index.html

# --- Tests ---
pytest                                 # Run all tests
pytest tests/test_mermaid_fixer.py     # Run single test file
pytest -v                              # Verbose output
```

## Environment Variables

| Variable | Default | Purpose |
|---|---|---|
| `LLM_BASE_URL` | `http://127.0.0.1:1234/v1` | OpenAI-compatible endpoint |
| `LLM_API_KEY` | `not-needed` | API key (often unused for local endpoints) |
| `LLM_MODEL` | `local-model` | Model identifier |

Set in shell or `.env` file before running.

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

`LocalLLM` wraps `AsyncOpenAI` with OpenAI-compatible endpoint. Reads `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` from env. Prompts are Chinese.

### Storage (graph/storage.py)

JSON-only persistence at `output/{keyword}/graph.json` via `GraphStore`. No database required.

### Visualization

- `html_renderer.py`: Generates `graph_viewer.html` with Mermaid.js mind-map + interactive sidebar (clickable nodes, category stats, history timeline)
- `book_generator.py`: Generates `book/index.html` with TOC and chapter content. Uses `mistune` (Markdown → HTML) with a custom `MermaidHTMLRenderer` that delegates Mermaid cleanup to `MermaidFixer.fix()`
- `mermaid_checker_cli.py`: Headless Playwright + Mermaid 10.9.6 validator for syntax-checking generated HTML

### Mermaid Fixer (visualization/mermaid_fixer.py)

`MermaidFixer` cleans LLM-generated Mermaid syntax. **Critical ordering**: `_fix_mindmap_root()` must run BEFORE `_fix_parentheses_as_labels()`. If reversed, root nodes like `root[(text)]` get corrupted because the parentheses fixer converts them to `root[text]` before the mindmap fixer can convert to `root((text))`.

Fixes applied:
1. Normalize consecutive newlines (max 2)
2. Strip trailing whitespace per line
3. `_fix_mindmap_root()`: `root[(text)]` → `root((text))`
4. `_fix_edge_label_splits()`: `|-->|label\nmore| -->` → joined edge labels
5. `_fix_newlines_in_brackets()`: `[a\nb]` → `[a b]`
6. `_fix_parentheses_as_labels()`: `B(中文)` → `B[中文]` (when `()` used as node labels)
7. `_fix_string_concat()`: `["a" + "b"]` → `["a b"]`

### Book Regeneration Flow (visualization/regenerate_book.py)

When `--skip-llm` is used, the pipeline bypasses LLM calls and reads existing chapter markdown from `output/{keyword}/debug_chapters/chapter_*.md`.

- `load_chapters_from_debug()`: Groups by extracted chapter number, selects largest file per chapter, skips known placeholder/error titles
- `_extract_chapter_num()`: Handles mixed Chinese/Arabic numerals (e.g. 第十二12章 → 12)
- `generate_outline_from_chapters()`: Builds outline JSON sorted by chapter number
- `generate_book_html()`: Renders final HTML via `MermaidHTMLRenderer`

## Output Structure

```
output/
  {keyword}/
    graph.json              # Serialized KnowledgeGraph
    graph_viewer.html       # Interactive graph viewer
    debug_chapters/         # Raw chapter markdown from LLM pipeline
      chapter_001_前言.md
      chapter_002_第一章xxx.md
      ...
    book/                   # Generated HTML book
      index.html
    book_*.pdf              # Generated PDF (when --pdf)
```

## Dependencies

| Module | Key Dependency |
|---|---|
| LLM calls | `openai` (AsyncOpenAI) |
| Search | `ddgs` (DuckDuckGo, sync → async wrapped) |
| Graph operations | `networkx` |
| Pipeline | `langgraph` (StateGraph) |
| Book rendering | `mistune` (Markdown → HTML) |
| Book PDF | `playwright` (CDP print-to-PDF) |
| Mermaid validation | `playwright` + Mermaid 10.9.6 CDN |
| Persistence | JSON only (no DB) |

## Key Patterns

- **LLM response parsing**: Use `normalize_category()` and `normalize_relationship()` instead of direct enum constructors — LLM outputs often contain aliases
- **Async concurrency**: `search_batch()` and `write_chapters()` use `asyncio.gather` for parallel execution
- **Pipeline nodes**: Each node is a standalone async function returning a dict, imported and wired in `agent.py`
- **Mermaid rendering**: `MermaidHTMLRenderer.block_code()` calls `MermaidFixer.fix()` for every `mermaid` code block before emitting HTML
