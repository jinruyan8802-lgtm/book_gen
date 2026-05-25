"""
LLM-powered Mermaid diagram repair.

Uses Mermaid 10.9.6 via headless Playwright to validate each block,
then falls back to LocalLLM for syntax correction when validation fails.
"""
import asyncio
import json
import re
import uuid
from pathlib import Path

from llm.client import LocalLLM
from visualization.renderers.mermaid_shared import (
    MERMAID_CDN,
    MermaidBlock,
    decode_mermaid_from_html,
    encode_mermaid_for_html,
    extract_mermaid_blocks_from_html,
)


def _validate_single_block(block: MermaidBlock, timeout: int = 30000) -> tuple[bool, str | None]:
    """Use headless Playwright with Mermaid 10.9.6 to validate one block."""
    blocks_json = json.dumps({block.html_id: block.raw_mermaid}, ensure_ascii=False)
    html_content = f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"></head>
<body>
<script>
window.__mermaidBlocks = {blocks_json};
</script>
<script type="module">
import mermaid from '{MERMAID_CDN}';
window.mermaid = mermaid;
mermaid.initialize({{ startOnLoad: false, securityLevel: 'loose' }});
window.__mermaidReady = true;
</script>
</body>
</html>"""

    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()

        console_errors = []
        page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)

        page.set_content(html_content, timeout=timeout)
        page.wait_for_function("window.__mermaidReady === true && window.__mermaidBlocks !== undefined", timeout=timeout)

        parse_script = """
        Promise.all(Object.entries(window.__mermaidBlocks).map(([id, code]) =>
            window.mermaid.parse(code)
                .then(() => ({ id, ok: true }))
                .catch(e => ({ id, ok: false, message: e.message || String(e) }))
        ))
        """
        try:
            raw_results = page.evaluate(parse_script)
            result = raw_results[0] if raw_results else {"ok": False, "message": "no result"}
        except Exception as e:
            result = {"ok": False, "message": str(e)}

    if not result.get("ok"):
        error_msg = result.get("message", "Unknown error")
        if console_errors:
            error_msg = f"{error_msg} | console errors: {'; '.join(console_errors)}"
        return False, error_msg
    return True, None


def _validate_single_block_with_timeout(block: MermaidBlock, timeout: int = 30000) -> tuple[bool, str | None]:
    """Wrapper that catches TimeoutError from page.set_content() and returns validation failure."""
    try:
        return _validate_single_block(block, timeout)
    except Exception as e:
        if "Timeout" in type(e).__name__ or "timeout" in str(e).lower():
            return False, f"Page.set_content timeout after {timeout}ms (CDN unreachable or slow)"
        return False, str(e)


class MermaidSelfHealer:
    def __init__(self):
        self.llm = LocalLLM()

    def _fix_block_via_llm(self, broken_mermaid: str, error_message: str) -> str | None:
        """Send broken mermaid + error to LLM with English fix prompt, return corrected mermaid (no markdown fences)."""
        prompt = (
            "You are a Mermaid diagram syntax fixer. The following Mermaid diagram has a syntax error.\n"
            f"Error message: {error_message}\n\n"
            f"Broken Mermaid diagram:\n```mermaid\n{broken_mermaid}\n```\n\n"
            "Fix the syntax error and return ONLY the corrected Mermaid diagram code, without any markdown fences, explanation, or surrounding text. "
            "Output only the raw Mermaid syntax."
        )
        try:
            response = asyncio.get_event_loop().run_until_complete(self.llm.complete(prompt))
            response = response.strip()
            if response.startswith("```mermaid"):
                response = response[10:]
            elif response.startswith("```"):
                response = response[3:]
            if response.endswith("```"):
                response = response[:-3]
            return response.strip()
        except Exception:
            return None

    def heal_block(self, block: MermaidBlock, max_retries: int = 2) -> tuple[str, bool, str | None]:
        """Validate block; if error, loop up to max_retries with LLM fixes. Return (fixed_mermaid, healed, error_msg)."""
        ok, error_message = _validate_single_block_with_timeout(block)
        if ok:
            print(f"Block {block.index}: OK")
            return (block.raw_mermaid, True, None)

        current = block.raw_mermaid
        for attempt in range(max_retries):
            print(f"Block {block.index}: 尝试修复...")
            fixed = self._fix_block_via_llm(current, error_message or "unknown error")
            if fixed is None:
                continue
            temp_block = MermaidBlock(block.index, block.html_id, fixed, block.line)
            ok, error_message = _validate_single_block_with_timeout(temp_block)
            if ok:
                print(f"Block {block.index}: 尝试修复... 成功")
                return (fixed, True, None)
            current = fixed

        print(f"Block {block.index}: LLM 修复失败，保留原文")
        return (block.raw_mermaid, False, error_message)

    def heal_html(self, html_path: Path, output_path: Path | None = None, inplace: bool = False, max_retries: int = 2) -> dict:
        """Read HTML, process all mermaid blocks serially, write output. Returns {"total": int, "healed": int, "failed": int, "fixed_path": Path}."""
        if inplace:
            output_path = html_path

        text = html_path.read_text(encoding="utf-8")
        blocks = extract_mermaid_blocks_from_html(html_path)

        if not blocks:
            final_output_path = output_path or (html_path.parent / f"{html_path.stem}_fixed.html")
            final_output_path.write_text(text, encoding="utf-8")
            return {"total": 0, "healed": 0, "failed": 0, "fixed_path": final_output_path}

        # Detect if we're inside an asyncio event loop - if so, run in thread to avoid Sync API conflict
        try:
            asyncio.get_running_loop()
            in_loop = True
        except RuntimeError:
            in_loop = False

        def heal_one(block: MermaidBlock) -> tuple[str, bool, str | None]:
            return self.heal_block(block, max_retries=max_retries)

        if in_loop:
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
                results = list(executor.map(heal_one, blocks))
        else:
            results = [self.heal_block(block, max_retries=max_retries) for block in blocks]

        # Build replacement map keyed by html_id (O(1) lookup instead of O(n) content matching)
        replacement_map: dict[str, tuple[str, str, bool]] = {}
        healed_count = 0
        failed_count = 0

        for block, (fixed_mermaid, healed, error_msg) in zip(blocks, results):
            replacement_map[block.html_id] = (block.raw_mermaid, fixed_mermaid, healed)
            if healed:
                healed_count += 1
            else:
                failed_count += 1

        # Synchronous string replacement - use html_id from div data attribute for O(1) lookup
        block_counter = [0]

        def process_block(m: re.Match) -> str:
            raw = m.group(1)
            content = decode_mermaid_from_html(raw.strip())
            idx = block_counter[0]
            block_counter[0] += 1

            if idx < len(blocks):
                block = blocks[idx]
                if block.html_id in replacement_map:
                    raw_mermaid, fixed_mermaid, healed = replacement_map[block.html_id]
                    if healed:
                        return f'<div class="mermaid">{encode_mermaid_for_html(fixed_mermaid)}</div>'
                    else:
                        return f'<pre class="mermaid-fallback">{encode_mermaid_for_html(content)}</pre>'

            # Fallback for unknown blocks
            return f'<pre class="mermaid-fallback">{encode_mermaid_for_html(content)}</pre>'

        fixed_text = re.sub(
            r'<div\s+class="mermaid"[^>]*>(.*?)</div>',
            process_block,
            text,
            flags=re.DOTALL,
        )

        final_output_path = output_path or (html_path.parent / f"{html_path.stem}_fixed.html")
        final_output_path.write_text(fixed_text, encoding="utf-8")

        print(f"完成：{healed_count} 已修复，{failed_count} 回退到原文")

        return {"total": len(blocks), "healed": healed_count, "failed": failed_count, "fixed_path": final_output_path}