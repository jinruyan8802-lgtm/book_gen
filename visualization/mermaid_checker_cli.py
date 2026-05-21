"""
Mermaid syntax checker using Playwright + Mermaid 10.9.6.

Extracts mermaid blocks from an HTML file and validates each with real mermaid.js
in a headless browser. Outputs a markdown report alongside the HTML.

Usage:
    python -m visualization.mermaid_checker_cli output/分布式系统/book_20260520_143052/index.html
    python -m visualization.mermaid_checker_cli output/分布式系统/book_20260520_143052/index.html --output report.md
"""
import argparse
import json
import re
import sys
from pathlib import Path

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    print("Error: playwright not installed. Run: pip install playwright && playwright install chromium")
    sys.exit(1)


MERMAID_CDN = (
    "https://cdn.jsdelivr.net/npm/mermaid@10.9.6/dist/mermaid.esm.min.mjs"
)


class MermaidBlock:
    def __init__(self, index: int, html_id: str, content: str, line: int):
        self.index = index
        self.html_id = html_id
        self.content = content
        self.line = line


def extract_mermaid_blocks(html_path: Path) -> list[MermaidBlock]:
    """Extract all mermaid blocks from an HTML file."""
    text = html_path.read_text(encoding="utf-8")
    blocks = []
    # Match <div class="mermaid">...</div> — content may contain entities
    for i, m in enumerate(re.finditer(r'<div\s+class="mermaid"[^>]*>(.*?)</div>', text, re.DOTALL)):
        raw = m.group(1)
        # Unescape HTML entities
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
            content=content,
            line=m.start()
        ))
    return blocks


def validate_blocks(blocks: list[MermaidBlock], timeout: int = 30000) -> dict:
    """Validate mermaid blocks in a headless browser using mermaid 10.9.6."""
    blocks_json = json.dumps({f"block-{b.index}": b.content for b in blocks}, ensure_ascii=False)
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

    results = {}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()

        # Collect console errors
        console_errors = []
        page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)

        try:
            page.set_content(html_content, timeout=timeout)
            page.wait_for_function("window.__mermaidReady === true && window.__mermaidBlocks !== undefined", timeout=timeout)
        except Exception as e:
            browser.close()
            return {"error": f"Failed to initialize mermaid: {e}", "blocks": {}}

        # Use Promise.all instead of async function so sync evaluate() can await it properly
        parse_script = """
        Promise.all(Object.entries(window.__mermaidBlocks).map(([id, code]) =>
            window.mermaid.parse(code)
                .then(() => ({ id, ok: true }))
                .catch(e => ({ id, ok: false, message: e.message || String(e) }))
        ))
        """
        try:
            raw_results = page.evaluate(parse_script)
            for r in raw_results:
                results[r["id"]] = {"ok": r["ok"], "message": r.get("message")}
        except Exception as e:
            results["_eval_error"] = str(e)

        if console_errors:
            results["_console_errors"] = console_errors

        browser.close()

    return results


def fix_html(html_path: Path, output_path: Path | None = None) -> Path:
    """Fix Mermaid syntax in HTML file and write a new file.

    Uses MermaidFixer to clean all <div class="mermaid"> blocks.
    The original file is not modified.
    """
    from visualization.mermaid_fixer import MermaidFixer

    fixer = MermaidFixer()
    text = html_path.read_text(encoding="utf-8")

    def replace_block(m: re.Match) -> str:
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
        fixed = fixer.fix(content)
        # Re-encode HTML entities
        fixed = (
            fixed
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;")
            .replace("'", "&#39;")
        )
        return f'<div class="mermaid">{fixed}</div>'

    fixed_text = re.sub(
        r'<div\s+class="mermaid"[^>]*>(.*?)</div>',
        replace_block,
        text,
        flags=re.DOTALL,
    )

    if output_path is None:
        output_path = html_path.with_name(html_path.stem + "_fixed" + html_path.suffix)

    output_path.write_text(fixed_text, encoding="utf-8")
    return output_path


def format_report(html_path: Path, blocks: list[MermaidBlock], results: dict) -> str:
    """Format validation results as markdown."""
    lines = [
        f"# Mermaid Syntax Report",
        f"",
        f"**Source:** `{html_path}`",
        f"**Total blocks:** {len(blocks)}",
        f"",
        f"---",
        f"",
    ]

    ok_count = sum(1 for b in blocks if results.get(f"block-{b.index}", {}).get("ok", False))
    err_count = len(blocks) - ok_count
    lines.append(f"## Summary: {ok_count} OK, {err_count} error(s)")
    lines.append("")

    if "_console_errors" in results:
        lines.append(f"### Console Errors")
        for err in results["_console_errors"]:
            lines.append(f"```\n{err}\n```")
        lines.append("")

    if "_eval_error" in results:
        lines.append(f"**Evaluation error:** {results['_eval_error']}")
        lines.append("")

    lines.append(f"## Block Details")
    lines.append("")

    for b in blocks:
        r = results.get(f"block-{b.index}", {})
        status = "✅ OK" if r.get("ok") else "❌ SYNTAX ERROR"
        lines.append(f"### Block {b.index} {status}")
        lines.append(f"- Line ~{b.line}")
        if r.get("ok"):
            lines.append(f"```mermaid\n{b.content[:200]}...\n```" if len(b.content) > 200 else f"```mermaid\n{b.content}\n```")
        else:
            msg = r.get("message", "Unknown error")
            lines.append(f"**Error:** `{msg}`")
            lines.append(f"```mermaid\n{b.content[:300]}...\n```" if len(b.content) > 300 else f"```mermaid\n{b.content}\n```")
        lines.append("")

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Check Mermaid syntax in HTML using Playwright + Mermaid 10.9.6")
    parser.add_argument("html", type=Path, help="Path to HTML file to check")
    parser.add_argument("--output", "-o", type=Path, help="Output markdown report path (default: <html>.mermaid_report.md)")
    args = parser.parse_args()

    html_path = args.html
    if not html_path.exists():
        print(f"Error: file not found: {html_path}")
        return 1

    print(f"Extracting mermaid blocks from {html_path}...")
    blocks = extract_mermaid_blocks(html_path)
    if not blocks:
        print("No mermaid blocks found.")
        return 0

    print(f"Found {len(blocks)} mermaid block(s). Validating with Mermaid 10.9.6...")
    results = validate_blocks(blocks)

    if "error" in results:
        print(f"Error: {results['error']}")
        return 1

    ok = sum(1 for b in blocks if results.get(f"block-{b.index}", {}).get("ok", False))
    err = len(blocks) - ok
    print(f"Results: {ok} OK, {err} error(s)")

    output_path = args.output or html_path.with_name(html_path.stem + ".mermaid_report.md")
    report = format_report(html_path, blocks, results)
    output_path.write_text(report, encoding="utf-8")
    print(f"Report written to: {output_path}")

    # Print errors to stdout as well
    for b in blocks:
        r = results.get(f"block-{b.index}", {})
        if not r.get("ok"):
            print(f"\n❌ Block {b.index} error:")
            print(f"   {r.get('message', 'Unknown')[:200]}")
            print(f"   Content: {b.content[:100]}...")

    return 0 if err == 0 else 1


if __name__ == "__main__":
    sys.exit(main())