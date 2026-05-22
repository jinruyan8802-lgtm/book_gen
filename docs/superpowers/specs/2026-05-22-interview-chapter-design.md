# Interview Chapter Generation — Design Spec

## Overview

After book HTML is generated, append an interview chapter (30 Q&A) as the last chapter. The chapter is generated via DuckDuckGo search + LLM, then injected into the book HTML before PDF generation.

## Flow

```
expand_all pipeline:
  build_outline → write_chapters → [NEW] generate_interview → (book HTML ready)

post-process:
  inject interview chapter into book HTML
  → html_to_pdf (same as before, no changes needed)
```

## New Node: generate_interview

**File**: `pipeline/nodes/generate_interview.py`

**Input state**: `ExpansionState` with `outline`, `chapters`, `graph`
**Output state**: same + `interview_chapter: str` (markdown content)

**Steps**:
1. Search: `DuckDuckGo.search("{keyword} 面试题")` with ~10 results
2. LLM generate 30 questions from graph nodes + search results

**LLM prompt strategy**:
- System: role as interview expert, generate diverse realistic questions
- User: graph node names/descriptions + search snippets → output 30 Q&A in markdown

**Output format**:
```markdown
## 第N章 {keyword} 面试题

### 简单（10题）

1. **题目** xxx
   **考察点**：xxx
   **答案**：xxx

2. ...

### 中等（12题）
...

### 困难（8题）
...
```

## Modify: write_chapters node

Update `write_chapters.node_write_chapters()` to call `generate_interview` after writing all book chapters:

```python
async def node_write_chapters(state: ExpansionState, llm: LocalLLM) -> dict[str, Any]:
    # existing: write book chapters
    chapters_result = await write_chapters_inner(state, llm)

    # NEW: generate interview chapter
    interview_result = await generate_interview.node_generate_interview(state, llm)

    return {
        "chapters": chapters_result["chapters"],
        "interview_chapter": interview_result["interview_chapter"]
    }
```

## Modify: book_generator.py

In `generate_book_html()`, after rendering all chapters, inject interview chapter before the closing `</body>`:

```python
if state.interview_chapter:
    book_html += render_markdown(state.interview_chapter)
```

## Modify: agent.py

Update `create_expand_all_agent()` to include the new node:

```python
workflow.add_node("generate_interview", run_generate_interview)
workflow.add_edge("write_chapters", "generate_interview")
workflow.add_edge("generate_interview", END)
```

## State Change

**Pipeline state** (`pipeline/state.py`):
```python
@dataclass
class ExpansionState:
    ...
    interview_chapter: str = ""  # NEW
```

## Search

No changes to existing `DuckDuckGoSearch` class. Use same `search()` method with query `"{keyword} 面试题"`.

## Error Handling

- If search fails: generate questions from graph nodes alone (graceful degradation)
- If LLM fails: return empty string, skip interview chapter (don't block book)

## Testing

- `tests/test_generate_interview.py`: test the new node with mock LLM
- Existing tests should pass unchanged