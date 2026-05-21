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
from typing import NamedTuple

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    raise ImportError(
        "playwright not installed. Run: pip install playwright && playwright install chromium"
    )

from llm.client import LocalLLM


MERMAID_CDN = (
    "https://cdn.jsdelivr.net/npm/mermaid@10.9.6/dist/mermaid.esm.min.mjs"
)


class MermaidBlock(NamedTuple):
    index: int
    html_id: str
    raw_mermaid: str
    line: int


def extract_mermaid_blocks_from_html(html_path: Path) -> list[MermaidBlock]:
    """Extract all <div class="mermaid">...</div> from HTML, decoding HTML entities."""
    text = html_path.read_text(encoding="utf-8")
    blocks = []
    for i, m in enumerate(re.finditer(r'<div\s+class="mermaid"[^>]*>(.*?)</div>', text, re.DOTALL)):
        raw = m.group(1)
        # Decode HTML entities
        content = (
            raw
            .replace("&lt;", "<")
            .replace("&gt;", ">")
            .replace("&amp;", "&")
            .replace("&quot;", '"')
            .replace("&#39;", "'")
            .strip()
        )
        blocks.append(MermaidBlock(
            index=i + 1,
            html_id=f"mermaid-{uuid.uuid4().hex[:8]}",
            raw_mermaid=content,
            line=m.start(),
        ))
    return blocks


def fix_html_special_chars(text: str) -> str:
    """Escape &, <, >, ", ' to HTML entities."""
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&#39;")
    )


async def _validate_single_block_async(block: MermaidBlock, timeout: int = 30000) -> tuple[bool, str | None]:
    """Use headless Playwright with Mermaid 10.9.6 to validate one block (async version)."""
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

    from playwright.async_api import async_playwright
    browser = None
    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch()
            page = await browser.new_page()

            console_errors = []
            page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)

            await page.set_content(html_content, timeout=timeout)
            await page.wait_for_function("window.__mermaidReady === true && window.__mermaidBlocks !== undefined", timeout=timeout)

            parse_script = f"""
            Promise.all(Object.entries(window.__mermaidBlocks).map(([id, code]) =>
                window.mermaid.parse(code)
                    .then(() => ({{ id, ok: true }}))
                    .catch(e => ({{ id, ok: false, message: e.message || String(e) }}))
            ))
            """
            try:
                raw_results = await page.evaluate(parse_script)
                result = raw_results[0] if raw_results else {"ok": False, "message": "no result"}
            except Exception as e:
                result = {"ok": False, "message": str(e)}
    finally:
        if browser:
            await browser.close()

    if not result.get("ok"):
        error_msg = result.get("message", "Unknown error")
        if console_errors:
            error_msg = f"{error_msg} | console errors: {'; '.join(console_errors)}"
        return False, error_msg
    return True, None


class MermaidSelfHealer:
    def __init__(self):
        self.llm = LocalLLM()

    async def _fix_block_via_llm(self, broken_mermaid: str, error_message: str) -> str | None:
        """Send broken mermaid + error to LLM with English fix prompt, return corrected mermaid (no markdown fences)."""
        prompt = (
            "You are a Mermaid diagram syntax fixer. The following Mermaid diagram has a syntax error.\n"
            f"Error message: {error_message}\n\n"
            f"Broken Mermaid diagram:\n```mermaid\n{broken_mermaid}\n```\n\n"
            "Fix the syntax error and return ONLY the corrected Mermaid diagram code, without any markdown fences, explanation, or surrounding text. "
            "Output only the raw Mermaid syntax."
        )
        try:
            response = await self.llm.complete(prompt)
            # Strip markdown fences if LLM accidentally includes them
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

    async def heal_block(self, block: MermaidBlock, max_retries: int = 2) -> str:
        """Validate block; if error, loop up to max_retries with LLM fixes. Return fixed mermaid or raw on failure."""
        ok, error_message = await _validate_single_block_async(block)
        if ok:
            return block.raw_mermaid

        current = block.raw_mermaid
        for attempt in range(max_retries):
            fixed = await self._fix_block_via_llm(current, error_message or "unknown error")
            if fixed is None:
                continue
            # Validate the fix
            temp_block = MermaidBlock(block.index, block.html_id, fixed, block.line)
            ok, error_message = await _validate_single_block_async(temp_block)
            if ok:
                return fixed
            current = fixed

        # All retries failed
        return block.raw_mermaid

    def heal_html(self, html_path: Path, output_path: Path, max_retries: int = 2) -> dict:
        """Read HTML, process all mermaid blocks, write output. Returns {"total": int, "healed": int, "failed": int}."""
        text = html_path.read_text(encoding="utf-8")
        blocks = extract_mermaid_blocks_from_html(html_path)

        if not blocks:
            output_path.write_text(text, encoding="utf-8")
            return {"total": 0, "healed": 0, "failed": 0}

        # --- First pass: heal all blocks sequentially in a single event loop ---
        async def heal_all() -> list[tuple[MermaidBlock, str]]:
            results = []
            for block in blocks:
                result = await self.heal_block(block, max_retries=max_retries)
                results.append(result)
            return list(zip(blocks, results))

        block_results = asyncio.run(heal_all())

        # --- Build replacement map ---
        # Map from html_id -> (raw_mermaid, fixed_mermaid) to handle duplicate content
        replacement_map: dict[str, tuple[str, str]] = {}
        healed_count = 0
        failed_count = 0

        for block, fixed_mermaid in block_results:
            replacement_map[block.html_id] = (block.raw_mermaid, fixed_mermaid)
            if fixed_mermaid != block.raw_mermaid:
                healed_count += 1
            else:
                # heal_block returned the raw content unchanged -> validation failed entirely
                failed_count += 1

        # --- Second pass: synchronous string replacement using collected results ---
        def process_block(m: re.Match) -> str:
            raw = m.group(1)
            content = (
                raw.replace("&lt;", "<")
                .replace("&gt;", ">")
                .replace("&amp;", "&")
                .replace("&quot;", '"')
                .replace("&#39;", "'")
                .strip()
            )
            # Find matching block by decoded content (html_id lookup happens via the block list)
            matched_entry = None
            for block, (raw_mermaid, fixed_mermaid) in replacement_map.items():
                if raw_mermaid == content:
                    matched_entry = (raw_mermaid, fixed_mermaid)
                    break
            if matched_entry is None:
                # Shouldn't happen, but guard against unknown blocks
                encoded = fix_html_special_chars(content)
                return f'<pre class="mermaid-fallback">{encoded}</pre>'

            raw_mermaid, fixed_mermaid = matched_entry
            if fixed_mermaid != content:
                # Healed successfully - use div.mermaid with HTML-escaped fixed content
                encoded = fix_html_special_chars(fixed_mermaid)
                return f'<div class="mermaid">{encoded}</div>'
            else:
                # Fallback (all retries failed) - use pre.mermaid-fallback with HTML-escaped raw
                encoded = fix_html_special_chars(content)
                return f'<pre class="mermaid-fallback">{encoded}</pre>'

        fixed_text = re.sub(
            r'<div\s+class="mermaid"[^>]*>(.*?)</div>',
            process_block,
            text,
            flags=re.DOTALL,
        )

        output_path.write_text(fixed_text, encoding="utf-8")

        return {"total": len(blocks), "healed": healed_count, "failed": failed_count}