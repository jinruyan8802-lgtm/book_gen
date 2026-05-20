"""Mermaid checker - verifies mermaid blocks in markdown and HTML."""
import re
import sys
import json
from pathlib import Path
from typing import NamedTuple


class MermaidBlock(NamedTuple):
    source: str  # 'markdown' or 'html'
    file: str
    block_num: int
    content: str


def extract_from_markdown(md_text: str, filename: str) -> list[MermaidBlock]:
    """Extract mermaid blocks from markdown text."""
    blocks = []
    # Match ```mermaid blocks
    pattern = r'```mermaid\n(.*?)\n```'
    for i, m in enumerate(re.finditer(pattern, md_text, re.DOTALL)):
        blocks.append(MermaidBlock(
            source='markdown',
            file=filename,
            block_num=i + 1,
            content=m.group(1).strip()
        ))
    return blocks


def extract_from_html(html_text: str, filename: str) -> list[MermaidBlock]:
    """Extract mermaid blocks from HTML."""
    blocks = []
    pattern = r'<div class="mermaid">([^<]+)</div>'
    for i, m in enumerate(re.finditer(pattern, html_text)):
        content = m.group(1).strip()
        # Unescape HTML entities
        content = content.replace('&lt;', '<').replace('&gt;', '>').replace('&amp;', '&')
        blocks.append(MermaidBlock(
            source='html',
            file=filename,
            block_num=i + 1,
            content=content
        ))
    return blocks


def check_syntax(code: str) -> tuple[bool, str | None]:
    """Check Mermaid syntax - currently a placeholder since mermaid.parse is JS-only."""
    # The Python mermaid package doesn't have parse() - it's a different implementation
    # For now, we do basic structural validation
    try:
        # Basic structural checks that would cause Mermaid to fail
        if code.count('{') != code.count('}'):
            return False, "Mismatched braces"
        if code.count('[') != code.count(']'):
            return False, "Mismatched brackets"
        if code.count('(') != code.count(')'):
            return False, "Mismatched parentheses"
        if code.count('"') % 2 != 0:
            return False, "Unmatched quotes"
        return True, None
    except Exception as e:
        return False, str(e)


def main(keyword_dir: Path) -> int:
    """Check mermaid blocks in a book generation output directory."""
    if not keyword_dir.exists():
        print(f"Error: Directory not found: {keyword_dir}")
        return 1

    book_html = keyword_dir / "book" / "index.html"
    if not book_html.exists():
        print(f"Error: Book HTML not found: {book_html}")
        return 1

    debug_chapters = keyword_dir / "debug_chapters"
    if not debug_chapters.exists():
        print(f"Error: Debug chapters not found: {debug_chapters}")
        return 1

    # Read HTML
    html_text = book_html.read_text(encoding='utf-8')
    html_blocks = extract_from_html(html_text, str(book_html))

    # Read all markdown files
    md_blocks = []
    for md_file in sorted(debug_chapters.glob("*.md")):
        md_text = md_file.read_text(encoding='utf-8')
        md_blocks.extend(extract_from_markdown(md_text, md_file.name))

    print("=" * 70)
    print("MERMAID BLOCK VERIFICATION REPORT")
    print("=" * 70)
    print(f"\n📊 Summary:")
    print(f"   Markdown source blocks: {len(md_blocks)}")
    print(f"   HTML output blocks: {len(html_blocks)}")

    if len(md_blocks) != len(html_blocks):
        print(f"\n⚠️  Block count mismatch: {len(md_blocks)} markdown vs {len(html_blocks)} html")
        print(f"   This may indicate some chapters failed to render.")

    # Run syntax validation on HTML blocks
    print("\n" + "-" * 70)
    print("SYNTAX VALIDATION (HTML blocks)")
    print("-" * 70)

    error_count = 0
    warn_count = 0
    for i, block in enumerate(html_blocks):
        valid, err = check_syntax(block.content)
        if valid is False:
            error_count += 1
            print(f"\n❌ Block {i + 1}: SYNTAX ERROR - {err}")
            print(f"   Preview: {block.content[:80]}...")
        elif valid is None:
            warn_count += 1

    if error_count == 0 and warn_count == 0:
        print(f"\n✅ All {len(html_blocks)} HTML blocks passed basic structural validation")

    # Show block type distribution
    print("\n" + "-" * 70)
    print("BLOCK TYPE DISTRIBUTION")
    print("-" * 70)

    html_types = {}
    for b in html_blocks:
        first_line = b.content.split('\n')[0].strip()
        html_types[first_line] = html_types.get(first_line, 0) + 1

    for t, c in sorted(html_types.items(), key=lambda x: -x[1]):
        print(f"   {c:3d}x {t}")

    print()
    return 0 if error_count == 0 else 1


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python -m visualization.mermaid_checker <keyword_dir>")
        print("Example: python -m visualization.mermaid_checker output/分布式系统")
        sys.exit(1)

    keyword_dir = Path(sys.argv[1])
    sys.exit(main(keyword_dir))