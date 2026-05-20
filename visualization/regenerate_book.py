"""Regenerate book HTML from existing debug chapters without LLM calls."""
import re
import json
import logging
from pathlib import Path
from typing import Dict

from graph.models import KnowledgeGraph
from graph.storage import GraphStore
from visualization.book_generator import generate_book_html

logger = logging.getLogger(__name__)

# Chinese number to Arabic mapping
_CN_TO_NUM = {
    '零': 0, '一': 1, '二': 2, '三': 3, '四': 4, '五': 5, '六': 6, '七': 7, '八': 8, '九': 9, '十': 10,
}


def _normalize_chapter_title(title: str) -> str:
    """Normalize spaces in chapter titles like '第 12 章' -> '第12章'."""
    return re.sub(r'第\s+(\d+)\s*章', lambda m: f'第{m.group(1)}章', title)


def _extract_chapter_num(title: str) -> int | None:
    """Extract chapter number from title like '第一章', '第12章', '第9章'.

    Returns int or None if no chapter number found.
    """
    m = re.search(r'第([零一二三四五六七八九十百千万\d]+)章', title)
    if not m:
        return None

    cn = m.group(1)

    # If it's already Arabic digits (like "12" or "9")
    if cn.isdigit():
        return int(cn)

    # Convert Chinese numerals
    total = 0
    for char in cn:
        if char in _CN_TO_NUM:
            total = total * 10 + _CN_TO_NUM[char] if total < 10 else total + _CN_TO_NUM[char]
        elif char.isdigit():
            total = total * 10 + int(char)

    # Handle special case "十" (ten)
    if cn == '十':
        return 10
    if cn.startswith('十'):
        return 10 + _CN_TO_NUM.get(cn[1], 0) if len(cn) > 1 else 10

    return total if total > 0 else None


def load_chapters_from_debug(chapters_dir: Path) -> Dict[str, str]:
    """Load chapter markdown files from debug_chapters directory.

    Returns dict mapping file_stem -> raw markdown content.
    Keeps all valid chapters (one per chapter number), skipping placeholders.
    """
    chapters = {}
    if not chapters_dir.exists():
        return chapters

    # Placeholder/error titles to skip
    skip_titles = {
        '需要澄清的问题', '关于此请求的说明', '关于章节内容的说明',
        '重要说明：缺少必要输入材料', 'chapter_10_第九章：微服务通信模式',
        'chapter_4_第三章：数据分片与存储', 'chapter_8_第四章：共识算法与容错机制',
    }

    # First pass: collect all valid chapters keyed by chapter_num
    # chapter_num -> (md_file, title)
    by_chapter: dict[int, tuple[Path, str]] = {}

    for md_file in sorted(chapters_dir.glob("chapter_*.md")):
        content = md_file.read_text(encoding="utf-8")
        title_match = re.search(r'^#\s+(.+)$', content, re.MULTILINE)
        if title_match:
            raw_title = title_match.group(1).strip()
            title = _normalize_chapter_title(raw_title)
        else:
            title = md_file.stem

        # Skip placeholder/error files
        if title in skip_titles or md_file.stem in skip_titles:
            continue

        ch_num = _extract_chapter_num(title)
        if ch_num is None:
            continue

        size = md_file.stat().st_size
        if ch_num not in by_chapter or size > by_chapter[ch_num][0].stat().st_size:
            by_chapter[ch_num] = (md_file, title)

    # Convert to dict with file_stem as key
    for ch_num, (md_file, title) in by_chapter.items():
        chapters[md_file.stem] = md_file.read_text(encoding="utf-8")

    return chapters


def generate_outline_from_chapters(chapters: dict[str, str]) -> list[dict]:
    """Generate a simple outline from loaded chapters.

    Returns list of dicts with 'chapter', 'section' keys.
    chapters dict maps file_stem -> raw markdown content.
    """
    outline = []

    for file_stem, content in chapters.items():
        # Extract title from markdown content
        title_match = re.search(r'^#\s+(.+)$', content, re.MULTILINE)
        if title_match:
            raw_title = title_match.group(1).strip()
            title = _normalize_chapter_title(raw_title)
        else:
            title = file_stem

        # Extract chapter number from title
        ch_num = _extract_chapter_num(title)
        if ch_num is not None:
            section = f"第{ch_num}章"
        else:
            section = '序章'

        outline.append({
            "chapter": file_stem,
            "section": section,
            "chapter_num": ch_num,
            "summary": "",
            "nodes": []
        })

    # Sort by chapter number (0 at end = preface)
    def sort_key(ch):
        num = ch.get('chapter_num')
        if num is None:
            return (1, 999)  # chapters without numbers at end
        return (0, num)  # chapters with numbers first

    outline.sort(key=sort_key)

    # Remove chapter_num from final output (only used for sorting)
    for ch in outline:
        ch.pop('chapter_num', None)

    return outline


def regenerate_book_from_debug(keyword: str, output_base: Path = None) -> Path | None:
    """Regenerate book HTML from existing debug_chapters without LLM calls.

    Args:
        keyword: The topic keyword (e.g. "分布式系统")
        output_base: Base output directory (defaults to ./output)

    Returns:
        Path to generated book directory, or None if failed.
    """
    if output_base is None:
        output_base = Path("output")

    keyword_dir = output_base / keyword.replace("/", "_")
    debug_chapters = keyword_dir / "debug_chapters"

    if not debug_chapters.exists():
        logger.error(f"Debug chapters not found: {debug_chapters}")
        return None

    # Load knowledge graph
    store = GraphStore(str(output_base))
    try:
        kg = store.load(keyword)
    except Exception as e:
        logger.error(f"Failed to load graph for '{keyword}': {e}")
        return None

    # Load chapters from debug files
    chapters = load_chapters_from_debug(debug_chapters)
    if not chapters:
        logger.error("No chapters found in debug_chapters")
        return None

    # Generate outline from chapters
    outline = generate_outline_from_chapters(chapters)

    # Save outline for reference
    outline_file = keyword_dir / "outline.json"
    outline_file.write_text(json.dumps(outline, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info(f"Saved outline to {outline_file}")

    # Generate book HTML
    logger.info(f"Generating book HTML with {len(chapters)} chapters...")
    book_dir = generate_book_html(kg, outline, chapters, output_base)
    logger.info(f"Book generated: {book_dir}")

    return book_dir


if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    keyword = sys.argv[1] if len(sys.argv) > 1 else "分布式系统"
    result = regenerate_book_from_debug(keyword)
    if result:
        print(f"\nBook generated: {result}")
    else:
        print("Failed to generate book")