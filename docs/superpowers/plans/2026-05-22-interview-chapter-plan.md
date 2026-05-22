# Interview Chapter Generation — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** After book HTML is generated, append 30 interview Q&A as the last chapter using DuckDuckGo search + LLM.

**Architecture:** New `generate_interview` pipeline node searches for real interview questions, LLM generates 30 Q&A from graph data, then injects into book HTML before PDF.

**Tech Stack:** LangGraph, DuckDuckGo search, LocalLLM, mistune

---

## File Map

| File | Change |
|------|--------|
| `pipeline/state.py` | Add `interview_chapter: str = ""` field |
| `pipeline/nodes/generate_interview.py` | **CREATE** — new node |
| `pipeline/nodes/write_chapters.py` | Call `generate_interview` after writing chapters |
| `pipeline/agent.py` | Add `generate_interview` node to `expand_all` workflow |
| `visualization/book_generator.py` | Inject `interview_chapter` into HTML before `</body>` |

---

## Task 1: Add `interview_chapter` field to ExpansionState

**Files:**
- Modify: `pipeline/state.py:39`

- [ ] **Step 1: Add field**

```python
# pipeline/state.py line 39, after chapters field
interview_chapter: str = ""  # Markdown content for interview chapter
```

---

## Task 2: Create `generate_interview.py` node

**Files:**
- Create: `pipeline/nodes/generate_interview.py`
- Test: `tests/test_generate_interview.py`

- [ ] **Step 1: Write test**

```python
# tests/test_generate_interview.py
import pytest
from unittest.mock import AsyncMock, MagicMock
from pipeline.nodes.generate_interview import node_generate_interview
from pipeline.state import ExpansionState

@pytest.fixture
def mock_state():
    from graph.models import KnowledgeGraph, Node
    kg = KnowledgeGraph(keyword="分布式系统")
    kg.nodes = [
        Node(id="n1", name="分布式一致性", description="讨论分布式系统中的数据一致性问题", category="CORE_COMPONENT"),
        Node(id="n2", name="Raft算法", description="一种分布式一致性算法", category="KEY_TECHNOLOGY"),
    ]
    state = ExpansionState(mode="expand_all", keyword="分布式系统", graph=kg, outline=[{"chapter": "分布式一致性", "section": "1", "nodes": ["分布式一致性"]}])
    return state

@pytest.mark.asyncio
async def test_generates_interview_chapter(mock_state):
    mock_llm = AsyncMock()
    mock_llm.complete.return_value = "## 第N章 分布式系统面试题\n\n### 简单\n\n1. **题目**"
    mock_search = MagicMock()
    mock_search.search.return_value = ["分布式系统面试题1", "分布式系统面试题2"]

    result = await node_generate_interview(mock_state, mock_llm, mock_search)
    assert "interview_chapter" in result
    assert len(result["interview_chapter"]) > 0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_generate_interview.py -v`
Expected: `ERROR tests/test_generate_interview.py - ModuleNotFoundError: No module named 'pipeline.nodes.generate_interview'`

- [ ] **Step 3: Write implementation**

```python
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
            results = search_client.search(SEARCH_QUERY.format(keyword=kg.keyword), num=10)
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_generate_interview.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add pipeline/nodes/generate_interview.py tests/test_generate_interview.py
git commit -m "feat: add interview chapter generation node"
```

---

## Task 3: Update `write_chapters.py` to call `generate_interview`

**Files:**
- Modify: `pipeline/nodes/write_chapters.py:83-100`

- [ ] **Step 1: Update `node_write_chapters`**

After `chapters` is built, call `generate_interview`:

```python
# Add import at top of file
from pipeline.nodes.generate_interview import node_generate_interview

# In node_write_chapters(), after building chapters dict (around line 96):
    # Generate interview chapter
    interview_chapter = ""
    try:
        from search.duckduckgo import DuckDuckGoSearch
        search_client = DuckDuckGoSearch()
        result = await node_generate_interview(state, llm, search_client)
        interview_chapter = result.get("interview_chapter", "")
    except Exception as e:
        logger.warning(f"Interview chapter generation failed: {e}")

    return {"chapters": chapters, "interview_chapter": interview_chapter}
```

- [ ] **Step 2: Commit**

```bash
git add pipeline/nodes/write_chapters.py
git commit -m "feat: call generate_interview after writing chapters"
```

---

## Task 4: Update `agent.py` to include new node in workflow

**Files:**
- Modify: `pipeline/agent.py:48-66`

- [ ] **Step 1: Update `create_expand_all_agent`**

```python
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
```

- [ ] **Step 2: Commit**

```bash
git add pipeline/agent.py
git commit -m "feat: add generate_interview node to expand_all workflow"
```

---

## Task 5: Update `book_generator.py` to inject interview chapter

**Files:**
- Modify: `visualization/book_generator.py:268-277`

- [ ] **Step 1: Add interview chapter section**

In `generate_book_html()`, after the summary section (around line 270), add:

```python
# Before the closing </section> of summary, or after summary section:
# Build interview chapter section HTML
interview_section_html = ""
if interview_chapter:
    interview_content = _markdown(_preprocess_markdown(interview_chapter, chapter_title="面试题"))
    interview_section_html = f'''
<section id="interview" class="chapter">
    <h2>面试题</h2>
    <div class="chapter-content">{interview_content}</div>
</section>
'''

# In the html template string, add after the summary section (before </body>):
# Find:
# </section>
#
# <script src="https://cdn.jsdelivr.net/npm/mermaid
# Replace with:
# </section>
#
# {interview_section_html}
#
# <script src="https://cdn.jsdelivr.net/npm/mermaid
```

Also update the TOC to include interview chapter:

```python
# In chapter_items building (line 254-256), add:
<li><a href="#interview">附录 面试题</a></li>
```

- [ ] **Step 2: Update function signature**

```python
def generate_book_html(
    kg: KnowledgeGraph,
    outline: list[dict],
    chapters: dict[str, str],
    output_dir: Path,
    interview_chapter: str = ""  # NEW parameter
) -> Path:
```

- [ ] **Step 3: Commit**

```bash
git add visualization/book_generator.py
git commit -m "feat: inject interview chapter into book HTML"
```

---

## Task 6: Update `main.py` to pass `interview_chapter` to `generate_book_html`

**Files:**
- Modify: `main.py` (find where `generate_book_html` is called)

- [ ] **Step 1: Find and update call site**

Look for `generate_book_html` call in main.py and add `interview_chapter=state.interview_chapter`.

- [ ] **Step 2: Commit**

```bash
git add main.py
git commit -m "feat: pass interview_chapter to generate_book_html"
```

---

## Task 7: Run full pipeline test

- [ ] **Step 1: Run existing tests**

```bash
pytest tests/ -v --tb=short
```

Expected: All existing tests pass.

- [ ] **Step 2: Commit all remaining changes**

```bash
git status
git add -A
git commit -m "feat: add interview chapter generation to full pipeline"
```

---

## Verification Checklist

- [ ] `pipeline/state.py` has `interview_chapter: str = ""`
- [ ] `pipeline/nodes/generate_interview.py` exists and exports `node_generate_interview`
- [ ] `write_chapters.py` calls `node_generate_interview` and returns `interview_chapter`
- [ ] `agent.py` `create_expand_all_agent` includes `generate_interview` node
- [ ] `generate_book_html` accepts `interview_chapter` parameter and renders it in HTML
- [ ] TOC in HTML includes interview chapter link
- [ ] `main.py` passes `state.interview_chapter` to `generate_book_html`
- [ ] All tests pass