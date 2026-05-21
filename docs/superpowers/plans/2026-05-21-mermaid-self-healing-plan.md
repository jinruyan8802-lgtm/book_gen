# Mermaid Self-Healing Pipeline — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement a self-healing pipeline that uses Playwright + Mermaid 10.9.6 to validate each mermaid block in the generated book HTML, and uses an LLM agent to fix broken blocks (up to 2 retries per block). Fallback to raw mermaid text in `<pre class="mermaid-fallback">` if all retries fail. Sequential processing. Output to `book/index_fixed.html`.

**Architecture:** Two-layer fix strategy. Layer 1 is the existing regex-based `MermaidFixer` (handles ~80% of cases). Layer 2 is the new LLM self-healer (post-processing step after `book_generator` produces `book/index.html`). The self-healer uses Playwright + Mermaid 10.9.6 for validation and the existing `LocalLLM` for fixes.

**Tech Stack:** `playwright`, `re`, `html`, `asyncio` (LocalLLM), existing `LocalLLM` client

---

## File Map

**New file:**
- `visualization/mermaid_self_healer.py` — core self-healing logic

**Modified files:**
- `main.py:242-247` — wire `--fix-mermaid` to call the new self-healer

**Dependencies (reuse existing):**
- `visualization.mermaid_checker_cli.MermaidBlock` — block extraction
- `visualization.mermaid_checker_cli.validate_blocks` — Playwright + Mermaid 10.9.6 validation
- `llm.client.LocalLLM` — LLM client for fix generation

**No changes to:**
- `mermaid_fixer.py`
- `book_generator.py`
- `mermaid_checker_cli.py` (the self-healer imports from it, not modifies it)

---

## Task 1: Create `visualization/mermaid_self_healer.py`

**Files:**
- Create: `visualization/mermaid_self_healer.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_mermaid_self_healer.py
import pytest
from pathlib import Path
from visualization.mermaid_self_healer import MermaidSelfHealer, extract_mermaid_blocks_from_html, fix_html_special_chars

class TestExtractMermaidBlocks:
    def test_extract_basic_blocks(self, tmp_path):
        html = '<div class="mermaid">graph TD\n    A[Start]</div>'
        f = tmp_path / "test.html"
        f.write_text(html)
        blocks = extract_mermaid_blocks_from_html(f)
        assert len(blocks) == 1
        assert "graph TD" in blocks[0].content

    def test_html_entity_decode(self, tmp_path):
        html = '<div class="mermaid">A &amp; B &lt; C &gt;</div>'
        f = tmp_path / "test.html"
        f.write_text(html)
        blocks = extract_mermaid_blocks_from_html(f)
        assert "A & B < C >" in blocks[0].content

class TestFixHtmlSpecialChars:
    def test_ampersand(self):
        assert fix_html_special_chars("A & B") == "A &amp; B"
    def test_angle_brackets(self):
        assert fix_html_special_chars("A < B > C") == "A &lt; B &gt; C"
    def test_quotes(self):
        assert fix_html_special_chars('A "B" C') == "A &quot;B&quot; C"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_mermaid_self_healer.py -v`
Expected: FAIL — module doesn't exist

- [ ] **Step 3: Write minimal implementation**

```python
"""Mermaid self-healing pipeline using Playwright + LLM agent."""
import re
import html
import asyncio
from pathlib import Path
from typing import NamedTuple

from llm.client import LocalLLM

MERMAID_CDN = "https://cdn.jsdelivr.net/npm/mermaid@10.9.6/dist/mermaid.esm.min.mjs"


class MermaidBlock(NamedTuple):
    index: int
    html_id: str
    raw_mermaid: str  # decoded, raw mermaid text
    line: int


def extract_mermaid_blocks_from_html(html_path: Path) -> list[MermaidBlock]:
    """Extract all mermaid blocks from an HTML file, with HTML entities decoded."""
    text = html_path.read_text(encoding="utf-8")
    blocks = []
    for i, m in enumerate(re.finditer(r'<div\s+class="mermaid"[^>]*>(.*?)</div>', text, re.DOTALL)):
        raw = m.group(1)
        content = (raw
            .replace('&lt;', '<')
            .replace('&gt;', '>')
            .replace('&amp;', '&')
            .replace('&quot;', '"')
            .replace('&#39;', "'")
            .strip())
        blocks.append(MermaidBlock(
            index=i + 1,
            html_id=f"mermaid-block-{i + 1}",
            raw_mermaid=content,
            line=m.start()
        ))
    return blocks


def fix_html_special_chars(text: str) -> str:
    """Escape HTML special characters for safe display in <pre>."""
    return (text
        .replace('&', '&amp;')
        .replace('<', '&lt;')
        .replace('>', '&gt;')
        .replace('"', '&quot;')
        .replace("'", '&#39;'))


def _validate_single_block(block: MermaidBlock, timeout: int = 30000) -> tuple[bool, str | None]:
    """Validate one mermaid block in headless Playwright. Returns (ok, error_message)."""
    from playwright.sync_api import sync_playwright

    blocks_json = f'{{"block-{block.index}": {json.dumps(block.raw_mermaid, ensure_ascii=False)}}}'
    html_content = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"></head><body>
<script>window.__mermaidBlocks = {blocks_json};</script>
<script type="module">
import mermaid from '{MERMAID_CDN}';
window.mermaid = mermaid;
mermaid.initialize({{ startOnLoad: false, securityLevel: 'loose' }});
window.__mermaidReady = true;
</script></body></html>"""

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page()
            page.set_content(html_content, timeout=timeout)
            page.wait_for_function("window.__mermaidReady === true", timeout=timeout)
            raw_results = page.evaluate(
                "Promise.all(Object.entries(window.__mermaidBlocks).map(([id, code]) => "
                "window.mermaid.parse(code).then(() => ({id, ok: true})).catch(e => ({id, ok: false, message: e.message||String(e)}))))"
            )
            browser.close()
            for r in raw_results:
                if r["id"] == f"block-{block.index}":
                    return r["ok"], r.get("message")
            return False, "Block not found in results"
    except Exception as e:
        return False, str(e)


class MermaidSelfHealer:
    def __init__(self):
        self.llm = LocalLLM()

    async def _fix_block_via_llm(self, broken_mermaid: str, error_message: str) -> str | None:
        """Ask LLM to fix the broken mermaid block. Returns fixed mermaid text or None."""
        prompt = (
            f"You are a Mermaid.js syntax fixer. Fix the following Mermaid diagram.\n\n"
            f"Original Mermaid code:\n```\n{broken_mermaid}\n```\n\n"
            f"Mermaid.js error message:\n{error_message}\n\n"
            f"Output ONLY the corrected mermaid code block — no markdown fences, no explanation.\n"
            f"The fixed code must pass Mermaid 10.9.6 validation.\n\n"
            f"Corrected Mermaid:\n"
        )
        try:
            response = await self.llm.complete(prompt)
            return response.strip().strip("```").strip()
        except Exception:
            return None

    async def heal_block(self, block: MermaidBlock, max_retries: int = 2) -> str:
        """
        Attempt to heal a single mermaid block.
        Returns the fixed mermaid text, or raw mermaid text (for fallback in <pre>).
        """
        ok, error = _validate_single_block(block)
        if ok:
            return block.raw_mermaid

        current = block.raw_mermaid
        for attempt in range(max_retries):
            fixed = await self._fix_block_via_llm(current, error or "Unknown error")
            if fixed:
                # Validate the fix
                temp_block = MermaidBlock(block.index, block.html_id, fixed, block.line)
                ok, error = _validate_single_block(temp_block)
                if ok:
                    return fixed
                current = fixed
            else:
                break

        # All retries exhausted — fallback to raw mermaid in <pre>
        return block.raw_mermaid

    def heal_html(self, html_path: Path, output_path: Path, max_retries: int = 2) -> dict:
        """
        Read HTML, heal all mermaid blocks sequentially, write output.
        Returns a summary dict.
        """
        text = html_path.read_text(encoding="utf-8")
        blocks = extract_mermaid_blocks_from_html(html_path)

        healed = []
        failed = []

        for block in blocks:
            result_mermaid = asyncio.run(self.heal_block(block, max_retries))
            healed.append({"index": block.index, "original": block.raw_mermaid, "result": result_mermaid})

        # Reconstruct HTML
        def replace_block(m: re.Match) -> str:
            raw = m.group(1)
            content = (raw
                .replace('&lt;', '<')
                .replace('&gt;', '>')
                .replace('&amp;', '&')
                .replace('&quot;', '"')
                .replace('&#39;', "'")
                .strip())
            # Find this block in healed list
            for h in healed:
                if h["original"] == content:
                    result = h["result"]
                    # Check if it was healed or fell to fallback
                    if result == content:
                        # No fix needed, re-encode and return
                        encoded = (result
                            .replace('&', '&amp;')
                            .replace('<', '&lt;')
                            .replace('>', '&gt;')
                            .replace('"', '&quot;')
                            .replace("'", '&#39;'))
                        return f'<div class="mermaid">{encoded}</div>'
                    else:
                        # Was fixed or fallback — encode and return
                        encoded = (result
                            .replace('&', '&amp;')
                            .replace('<', '&lt;')
                            .replace('>', '&gt;')
                            .replace('"', '&quot;')
                            .replace("'", '&#39;'))
                        return f'<pre class="mermaid-fallback">{encoded}</pre>'
            return m.group(0)  # no match found

        fixed_text = re.sub(
            r'<div\s+class="mermaid"[^>]*>(.*?)</div>',
            replace_block,
            text,
            flags=re.DOTALL,
        )

        output_path.write_text(fixed_text, encoding="utf-8")

        return {
            "total": len(blocks),
            "healed": sum(1 for h in healed if h["result"] != h["original"]),
            "failed": sum(1 for h in healed if h["result"] == h["original"]),
        }
```

- [ ] **Step 4: Run test to verify it fails**

Run: `pytest tests/test_mermaid_self_healer.py -v`
Expected: FAIL — import errors, `_validate_single_block` uses `json` without import

- [ ] **Step 5: Fix import issues**

```python
# Add missing import at top of mermaid_self_healer.py
import json
```

- [ ] **Step 6: Run test again**

Run: `pytest tests/test_mermaid_self_healer.py -v`
Expected: PASS

- [ ] **Step 7: Commit**

```bash
git add visualization/mermaid_self_healer.py tests/test_mermaid_self_healer.py
git commit -m "feat: add MermaidSelfHealer class with block extraction and HTML escaping"
```

---

## Task 2: Wire `--fix-mermaid` in `main.py` to call the self-healer

**Files:**
- Modify: `main.py:242-247`

- [ ] **Step 1: Replace the existing `fix_mermaid` block in `expand_command`**

Find this code at lines 242-247:
```python
if fix_mermaid:
    from visualization.mermaid_checker_cli import fix_html
    index_html = book_dir / "index.html"
    print(f"\n🔧 修复 Mermaid 语法...")
    fixed_path = fix_html(index_html)
    print(f"  ✅ 已生成修复后的文件: {fixed_path}")
```

Replace with:
```python
if fix_mermaid:
    from visualization.mermaid_self_healer import MermaidSelfHealer
    index_html = book_dir / "index.html"
    print(f"\n🔧 修复 Mermaid 语法 (self-healing with LLM)...")
    healee = MermaidSelfHealer()
    fixed_path = book_dir / "index_fixed.html"
    summary = healee.heal_html(index_html, fixed_path, max_retries=2)
    print(f"  ✅ 已生成修复后的文件: {fixed_path}")
    print(f"     修复结果: {summary['healed']} 已修复, {summary['failed']} 回退到原文")
```

- [ ] **Step 2: Run a quick syntax check**

Run: `python -c "import main; print('OK')"`
Expected: OK (no import errors)

- [ ] **Step 3: Commit**

```bash
git add main.py
git commit -m "feat: wire --fix-mermaid to MermaidSelfHealer in expand command"
```

---

## Task 3: Run end-to-end test

**Files:**
- Test: `output/kubernetes/book/index.html` (existing)

- [ ] **Step 1: Run the self-healer on an existing book HTML**

```bash
cd /home/jinru/workon/book_gen
source venv/bin/activate
python -c "
from pathlib import Path
from visualization.mermaid_self_healer import MermaidSelfHealer

healer = MermaidSelfHealer()
html_path = Path('output/kubernetes/book/index.html')
if html_path.exists():
    output_path = Path('output/kubernetes/book/index_fixed.html')
    summary = healer.heal_html(html_path, output_path, max_retries=2)
    print(f'Total: {summary[\"total\"]}, Healed: {summary[\"healed\"]}, Failed: {summary[\"failed\"]}')
else:
    print('No kubernetes book HTML found')
"
```

Expected: Runs without error, produces `output/kubernetes/book/index_fixed.html`

- [ ] **Step 2: Verify the fixed HTML has mermaid blocks**

Run: `grep -c 'class="mermaid"' output/kubernetes/book/index_fixed.html`
Expected: > 0

- [ ] **Step 3: Verify fallback blocks use `<pre class="mermaid-fallback">`**

Run: `grep -c 'class="mermaid-fallback"' output/kubernetes/book/index_fixed.html`
Expected: >= 0 (may be 0 if no failures)

- [ ] **Step 4: Commit**

```bash
git add -A
git commit -m "test: run self-healer on kubernetes book HTML"
```

---

## Task 4: Add CLI command for standalone self-healing

**Files:**
- Modify: `main.py` — add `python main.py heal <html>` command

- [ ] **Step 1: Add `heal` subcommand to main parser**

In `main()`, after the `check` subparser, add:
```python
# heal command
heal_parser = subparsers.add_parser("heal", help="Self-heal Mermaid blocks in HTML using LLM")
heal_parser.add_argument("html", type=Path, help="Path to HTML file to heal")
heal_parser.add_argument("--output", "-o", type=Path, help="Output path (default: <html>_fixed.html)")
heal_parser.add_argument("--retries", type=int, default=2, help="Max retries per block (default: 2)")
```

- [ ] **Step 2: Add `heal_command` function**

```python
def heal_command(html_path: Path, output_path: Path | None, max_retries: int):
    """Self-heal mermaid blocks in an HTML file."""
    from visualization.mermaid_self_healer import MermaidSelfHealer

    if not html_path.exists():
        print(f"  ❌ 文件不存在: {html_path}")
        return

    if output_path is None:
        output_path = html_path.with_name(html_path.stem + "_fixed" + html_path.suffix)

    print(f"🔧 自愈 Mermaid 语法: {html_path}")
    healee = MermaidSelfHealer()
    summary = healee.heal_html(html_path, output_path, max_retries=max_retries)
    print(f"  ✅ 已生成: {output_path}")
    print(f"     修复结果: {summary['healed']} 已修复, {summary['failed']} 回退到原文")
```

- [ ] **Step 3: Wire the command in `main()`**

```python
elif args.command == "heal":
    heal_command(args.html, args.output, args.retries)
```

- [ ] **Step 4: Run it**

Run: `python main.py heal output/kubernetes/book/index.html`
Expected: Runs, produces `_fixed.html`

- [ ] **Step 5: Commit**

```bash
git add main.py
git commit -m "feat: add standalone heal command for mermaid self-healing"
```

---

## Self-Review Checklist

- [ ] Spec coverage: Playwright validation ✓, LLM fix loop ✓, 2 retries ✓, fallback `<pre class="mermaid-fallback">` ✓, sequential ✓, `index_fixed.html` ✓
- [ ] Placeholder scan: no TBD/TODO
- [ ] Type consistency: `MermaidBlock` namedtuple used throughout; `_validate_single_block` returns `tuple[bool, str | None]`; `heal_html` returns `dict` with `total/healed/failed`
- [ ] All tasks have actual code (no "implement later")
- [ ] All commands have expected output described

---

**Plan complete and saved to `docs/superpowers/plans/2026-05-21-mermaid-self-healing-plan.md`. Two execution options:**

**1. Subagent-Driven (recommended)** - I dispatch a fresh subagent per task, review between tasks, fast iteration

**2. Inline Execution** - Execute tasks in this session using executing-plans, batch execution with checkpoints

Which approach?