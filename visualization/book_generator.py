"""Book generator - HTML and PDF output."""
from datetime import datetime
from pathlib import Path
import logging

from mistune import Markdown, HTMLRenderer
from mistune.plugins.table import table as table_plugin
from mistune.plugins.math import math as math_plugin

from graph.models import KnowledgeGraph
from config import config

logger = logging.getLogger(__name__)


def _preprocess_markdown(text: str, chapter_title: str = "") -> str:
    """Preprocess markdown to handle HTML artifacts from LLM."""
    import re

    # Replace <br> with proper markdown line break (two spaces + newline)
    text = text.replace("<br>", "  \n")
    text = text.replace("<br/>", "  \n")
    text = text.replace("<br />", "  \n")

    # Convert inline $$...$$ to block $$...$$ format for MathJax display math
    text = re.sub(r'\$\$([^\n$]+?)\$\$', r'$$\n\1\n$$', text)

    # Strip leading H1 tag if it matches the chapter title (LLM often adds redundant title)
    if chapter_title:
        # Remove <h1>chapter_title</h1> or similar from the start
        escaped = re.escape(chapter_title)
        text = re.sub(rf'^<h1>\s*{escaped}\s*</h1>\s*', '', text, flags=re.IGNORECASE)
        text = re.sub(rf'^<h1>\s*{escaped}[^<]*</h1>\s*', '', text, flags=re.IGNORECASE)

    return text


class MermaidHTMLRenderer(HTMLRenderer):
    """HTML renderer that outputs Mermaid diagrams properly."""

    def block_code(self, code: str, info: str | None = None) -> str:
        if info == "mermaid" or (info and info.startswith("mermaid")):
            code = code.strip()
            return f'<div class="mermaid">{code}</div>\n'
        return super().block_code(code, info)

    def block_math(self, text: str) -> str:
        # Use MathJax display math format
        return f'<div class="math">\\[{' '.join(text.split())}\\]</div>\n'

    def inline_math(self, text: str) -> str:
        # Use MathJax inline math format
        return f'<span class="math">\\({text}\\)</span>'


# Use custom renderer with table and math plugins
_markdown = Markdown(renderer=MermaidHTMLRenderer(), plugins=[table_plugin, math_plugin])


def generate_book_markdown(
    outline: list[dict],
    chapters: dict[str, str],
    output_dir: Path,
    keyword: str = "book"
) -> tuple[Path, str]:
    """Generate merged Markdown book from chapters.

    Args:
        outline: List of chapter outlines with 'chapter' and 'section' keys.
        chapters: Dict mapping chapter title -> raw markdown content.
        output_dir: Base output directory.
        keyword: Book title keyword.

    Returns:
        Tuple of (Path to saved .md file, full markdown string).
    """
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    keyword_slug = keyword.replace("/", "_").replace(" ", "_")
    keyword_dir = output_dir / keyword_slug
    keyword_dir.mkdir(parents=True, exist_ok=True)

    # Build full book markdown
    md_lines = [f"# {keyword}\n\n"]
    md_lines.append("## 目录\n")
    for ch in outline:
        title = ch.get("chapter", "")
        section = ch.get("section", "")
        md_lines.append(f"- {section} {title}")
    md_lines.append("\n---\n\n")

    # Add preface
    md_lines.append("## 前言\n\n")
    md_lines.append(f"本书围绕 **{keyword}** 这一技术主题，系统性地介绍了相关概念、核心组件、关键技术和应用场景。\n\n")
    md_lines.append("本书的内容基于知识图谱构建，覆盖了该领域的完整知识体系。\n\n")
    md_lines.append("---\n\n")

    # Add chapters
    for ch in outline:
        title = ch.get("chapter", "")
        raw_content = chapters.get(title)
        if raw_content is None:
            logger.warning(f"Chapter not found in chapters dict: {title}")
            raw_content = "内容待生成..."
        md_lines.append(f"## {title}\n\n")
        md_lines.append(raw_content)
        md_lines.append("\n\n---\n\n")

    # Add summary
    md_lines.append("## 总结\n\n")
    md_lines.append(f"本书介绍了 {keyword} 的完整知识体系，包括基础概念、核心组件、关键技术和应用场景。\n\n")
    md_lines.append("通过学习本书内容，读者可以建立起对该技术领域的系统性认知。\n")

    full_md = "".join(md_lines)

    md_path = keyword_dir / f"{keyword_slug}_{timestamp}.md"
    try:
        md_path.write_text(full_md, encoding="utf-8")
    except OSError as e:
        logger.error(f"Failed to write markdown to {md_path}: {e}")
        raise

    logger.info(f"Markdown generated: {md_path}")
    return md_path, full_md


def markdown_to_pdf(
    full_md: str,
    output_dir: Path,
    keyword: str = "book"
) -> Path:
    """Convert markdown string to PDF with pypdf outline bookmarks.

    Args:
        full_md: Complete markdown content as string.
        output_dir: Base output directory.
        keyword: Book title keyword.

    Returns:
        Path to the generated PDF file.
    """
    from md2pdf.converter import convert_markdown_to_pdf

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    keyword_slug = keyword.replace("/", "_").replace(" ", "_")
    keyword_dir = output_dir / keyword_slug
    keyword_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = keyword_dir / f"{keyword_slug}_{timestamp}.pdf"

    try:
        convert_markdown_to_pdf(
            markdown_text=full_md,
            output_path=str(pdf_path),
            title=keyword,
            enable_mermaid=True,
            page_numbers=True,
            page_size='a4',
            orientation='portrait',
            font_name=str(Path.home() / '.local/share/fonts/wqy-microhei.ttf'),
            mermaid_scale=2,
            mermaid_theme='default',
            emoji_strategy='auto'
        )
    except Exception as e:
        logger.warning(f"Failed to convert markdown to PDF: {e}")
        raise

    # Add PDF outline (bookmarks) using pypdf
    try:
        from pypdf import PdfReader, PdfWriter
        import re

        reader = PdfReader(pdf_path)
        writer = PdfWriter()
        for page in reader.pages:
            writer.add_page(page)

        # Extract headings from markdown to build outline
        headings = []
        for match in re.finditer(r'^(#{1,2})\s+(.+)$', full_md, re.MULTILINE):
            level = len(match.group(1))
            text = match.group(2).strip()[:50]
            if text and text not in ['目录', '前言', '总结']:
                headings.append((level, text))

        # Build outline tree
        if headings:
            outline_root = writer.add_outline_item("目录", page_number=0)
            prev_items = {1: outline_root}

            for level, text in headings:
                if level == 1:
                    item = writer.add_outline_item(text, page_number=0, parent=outline_root)
                    prev_items[1] = item
                elif level == 2:
                    parent = prev_items.get(1, outline_root)
                    item = writer.add_outline_item(text, page_number=0, parent=parent)
                    prev_items[2] = item

        with open(pdf_path, 'wb') as f:
            writer.write(f)
    except Exception as e:
        logger.warning(f"Failed to add PDF outline: {e}")

    logger.info(f"PDF generated: {pdf_path}")
    return pdf_path


def generate_book_pdf(
    outline: list[dict],
    chapters: dict[str, str],
    output_dir: Path,
    keyword: str = "book"
) -> Path:
    """Generate PDF book from chapters using md2pdf with Mermaid support.

    Args:
        outline: List of chapter outlines with 'chapter' and 'section' keys.
        chapters: Dict mapping chapter file_stem -> raw markdown content.
        output_dir: Base output directory.
        keyword: Keyword for directory naming.

    Returns:
        Path to the generated PDF file.
    """
    from md2pdf.converter import convert_markdown_to_pdf

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    keyword_slug = keyword.replace("/", "_").replace(" ", "_")
    keyword_dir = output_dir / keyword_slug
    keyword_dir.mkdir(parents=True, exist_ok=True)

    # Build full book markdown
    md_lines = [f"# {keyword}\n\n"]
    md_lines.append("## 目录\n")
    for ch in outline:
        title = ch.get("chapter", "")
        section = ch.get("section", "")
        md_lines.append(f"- {section} {title}")
    md_lines.append("\n---\n\n")

    # Add preface
    md_lines.append("## 前言\n\n")
    md_lines.append(f"本书围绕 **{keyword}** 这一技术主题，系统性地介绍了相关概念、核心组件、关键技术和应用场景。\n\n")
    md_lines.append("本书的内容基于知识图谱构建，覆盖了该领域的完整知识体系。\n\n")
    md_lines.append("---\n\n")

    # Add chapters
    for i, ch in enumerate(outline):
        title = ch.get("chapter", f"Chapter {i+1}")
        raw_content = chapters.get(title, "内容待生成...")
        md_lines.append(f"## {title}\n\n")
        md_lines.append(raw_content)
        md_lines.append("\n\n---\n\n")

    # Add summary
    md_lines.append("## 总结\n\n")
    md_lines.append(f"本书介绍了 {keyword} 的完整知识体系，包括基础概念、核心组件、关键技术和应用场景。\n\n")
    md_lines.append("通过学习本书内容，读者可以建立起对该技术领域的系统性认知。\n")

    full_md = "".join(md_lines)
    keyword_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = keyword_dir / f"{keyword_slug}_{timestamp}.pdf"

    convert_markdown_to_pdf(
        markdown_text=full_md,
        output_path=str(pdf_path),
        title=keyword,
        enable_mermaid=True,
        page_numbers=True,
        page_size='a4',
        orientation='portrait',
        font_name=str(Path.home() / '.local/share/fonts/wqy-microhei.ttf'),
        mermaid_scale=2,
        mermaid_theme='default',
        emoji_strategy='auto'
    )

    # Add PDF outline (bookmarks) using pypdf
    try:
        from pypdf import PdfReader, PdfWriter
        import re

        reader = PdfReader(pdf_path)
        writer = PdfWriter()
        for page in reader.pages:
            writer.add_page(page)

        # Extract headings from markdown to build outline
        headings = []
        for match in re.finditer(r'^(#{1,2})\s+(.+)$', full_md, re.MULTILINE):
            level = len(match.group(1))
            text = match.group(2).strip()[:50]
            if text and text not in ['目录', '前言', '总结']:
                headings.append((level, text))

        # Build outline tree
        if headings:
            outline_root = writer.add_outline_item("目录", page_number=0)
            prev_items = {1: outline_root}

            for level, text in headings:
                if level == 1:
                    item = writer.add_outline_item(text, page_number=0, parent=outline_root)
                    prev_items[1] = item
                elif level == 2:
                    parent = prev_items.get(1, outline_root)
                    item = writer.add_outline_item(text, page_number=0, parent=parent)
                    prev_items[2] = item

        with open(pdf_path, 'wb') as f:
            writer.write(f)
    except Exception as e:
        logger.warning(f"Failed to add PDF outline: {e}")

    logger.info(f"PDF generated: {pdf_path}")
    return pdf_path


def generate_book_html(
    kg: KnowledgeGraph,
    outline: list[dict],
    chapters: dict[str, str],
    output_dir: Path,
    interview_chapter: str = ""  # NEW parameter
) -> Path:
    """Generate HTML book from chapters."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    keyword_slug = kg.keyword.replace("/", "_").replace(" ", "_")
    book_dir = output_dir / keyword_slug
    book_dir.mkdir(parents=True, exist_ok=True)

    # Build chapter list HTML
    chapter_items = []
    for i, ch in enumerate(outline):
        title = ch.get("chapter", f"Chapter {i+1}")
        section = ch.get("section", "")
        chapter_items.append(f'<li><a href="#ch{i+1}">{section} {title}</a></li>')

    chapters_html = []
    for i, ch in enumerate(outline):
        title = ch.get("chapter", f"Chapter {i+1}")
        raw_content = chapters.get(title, "内容待生成...")
        content = _markdown(_preprocess_markdown(raw_content, chapter_title=title))
        chapters_html.append(f'''
        <section id="ch{i+1}" class="chapter">
            <h2>{title}</h2>
            <div class="chapter-content">{content}</div>
        </section>
        ''')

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

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{kg.keyword} - 技术书籍 {timestamp}</title>
<style>
:root {{
    --bg: #fafafa;
    --surface: #fff;
    --text: #1a1a1a;
    --text-muted: #666;
    --accent: #2563eb;
    --border: #e5e5e5;
}}
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
        background: var(--bg); color: var(--text); line-height: 1.8; max-width: 820px; margin: 0 auto; padding: 1.5rem; }}
.book-header {{ text-align: center; padding: 2rem 0; border-bottom: 2px solid var(--border); margin-bottom: 1.5rem; }}
.book-header h1 {{ font-size: 2.5rem; margin-bottom: 1rem; }}
.book-header .meta {{ color: var(--text-muted); }}
.toc {{ background: var(--surface); border: 1px solid var(--border); border-radius: 8px; padding: 1.5rem; margin-bottom: 2rem; }}
.toc h2 {{ margin-bottom: 1rem; }}
.toc ul {{ list-style: none; }}
.toc li {{ padding: 0.5rem 0; border-bottom: 1px solid var(--border); }}
.toc a {{ color: var(--accent); text-decoration: none; }}
.toc a:hover {{ text-decoration: underline; }}
.chapter {{ background: var(--surface); border: 1px solid var(--border); border-radius: 8px; padding: 2rem; margin-bottom: 2rem; }}
.chapter h2 {{ font-size: 1.75rem; color: var(--accent); margin-bottom: 1.5rem; padding-bottom: 0.5rem; border-bottom: 1px solid var(--border); }}
.chapter-content {{ font-size: 1rem; }}
.chapter-content h3 {{ font-size: 1.25rem; margin: 1.5rem 0 1rem; }}
.chapter-content p {{ margin-bottom: 1rem; }}
.chapter-content pre {{ background: #fffbe6; color: #333; padding: 1rem; border-radius: 4px; overflow-x: auto; margin: 1rem 0; border: 1px solid #ffe58f; word-break: break-all; white-space: pre-wrap; }}
.chapter-content code {{ font-family: 'Fira Code', monospace; }}
.chapter-content table {{ width: 100%; border-collapse: collapse; margin: 1rem 0; }}
.chapter-content th, .chapter-content td {{ border: 1px solid var(--border); padding: 0.75rem; text-align: left; }}
.chapter-content th {{ background: var(--bg); font-weight: 600; }}
.chapter-content tr:nth-child(even) {{ background: #f9f9f9; }}
.mermaid {{ background: #f8f8f8; padding: 1rem; border-radius: 8px; margin: 1rem 0; }}
.chapter-content .math {{ display: block; text-align: center; margin: 1rem 0; overflow-x: auto; }}
</style>
<script src="https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-mml-chtml.js"></script>
</head>
<body>
<div class="book-header">
    <h1>{kg.keyword}</h1>
    <p class="meta">技术书籍 | 生成时间: {timestamp} | 节点数: {kg.stats()['total_nodes']} | 关系数: {kg.stats()['total_edges']}</p>
</div>

<div class="toc">
    <h2>📖 目录</h2>
    <ul>
        <li><a href="#intro">前言</a></li>
        {''.join(chapter_items)}
        <li><a href="#summary">总结</a></li>
        <li><a href="#interview">附录 面试题</a></li>
    </ul>
</div>

<section id="intro" class="chapter">
    <h2>前言</h2>
    <div class="chapter-content">
        <p>本书围绕 <strong>{kg.keyword}</strong> 这一技术主题，系统性地介绍了相关概念、核心组件、关键技术和应用场景。</p>
        <p>本书的内容基于知识图谱构建，覆盖了该领域的完整知识体系。</p>
    </div>
</section>

{''.join(chapters_html)}

<section id="summary" class="chapter">
    <h2>总结</h2>
    <div class="chapter-content">
        <p>本书介绍了 {kg.keyword} 的完整知识体系，包括基础概念、核心组件、关键技术和应用场景。</p>
        <p>通过学习本书内容，读者可以建立起对该技术领域的系统性认知。</p>
    </div>
</section>

{interview_section_html}
<script src="https://cdn.jsdelivr.net/npm/mermaid@10.9.6/dist/mermaid.min.js"></script>
<script>
mermaid.initialize({{ startOnLoad: true, securityLevel: 'loose' }});
console.log("Mermaid version:", mermaid.version || "10.9.6");
</script>
</body>
</html>"""

    book_html_path = book_dir / f"{keyword_slug}_{timestamp}.html"
    book_html_path.write_text(html, encoding="utf-8")

    # 调用 self-healer 验证和修复 Mermaid
    from visualization.mermaid_self_healer import MermaidSelfHealer
    print(f"\n 验证并修复 Mermaid 语法...")
    healer = MermaidSelfHealer()
    result = healer.heal_html(book_html_path, inplace=True)

    return book_html_path