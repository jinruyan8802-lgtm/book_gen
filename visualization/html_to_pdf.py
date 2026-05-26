"""
HTML to PDF converter with outline/bookmark support.

Uses Playwright CDP (Chrome DevTools Protocol) to render HTML with Mermaid diagrams,
then pypdf to add hierarchical bookmarks.
"""
import asyncio
import re
import tempfile
from pathlib import Path
from typing import Any

from pypdf import PdfReader, PdfWriter


# -------------------------------------------------------------------
# Heading extraction
# -------------------------------------------------------------------

def extract_headings_from_html(html_path: Path) -> list[dict[str, Any]]:
    """Extract headings from HTML with their DOM Y positions.

    Returns list of dicts with keys: level (1-4), text, y (Y position in px).
    Heading level is determined by h1-h4 tags.
    """
    from bs4 import BeautifulSoup

    text = html_path.read_text(encoding="utf-8")
    soup = BeautifulSoup(text, "html.parser")

    headings = []
    # Only process headings inside chapter-content or toc areas
    for tag in soup.find_all(["h1", "h2", "h3", "h4"]):
        level = int(tag.name[1])  # h1->1, h2->2, etc.
        text_content = tag.get_text(strip=True)
        if not text_content:
            continue

        # Skip the main book title h1
        if level == 1 and tag.find_parent("div", class_="book-header"):
            continue

        # Get approximate Y position (siblings before this heading)
        y = _estimate_y_position(tag)
        headings.append({"level": level, "text": text_content[:100], "y": y})

    return headings


def _estimate_y_position(heading_tag) -> float:
    """Estimate Y position of a heading tag based on DOM tree traversal in document order."""

    body = heading_tag.find_parent("body")
    if not body:
        return 0.0

    # Walk through ALL descendants in document order, accumulating heights
    y = 0.0
    prev_next = heading_tag.previous_element
    # Walk backwards from heading to start of body
    elements = []
    current = heading_tag.previous_element
    while current and current != body:
        elements.append(current)
        current = current.previous_element
    elements.reverse()
    # Now elements contains everything before heading in document order
    for el in elements:
        if hasattr(el, "name") and el.name:
            tag_heights = {
                "div": 200, "section": 400, "p": 30, "ul": 50, "ol": 50,
                "pre": 100, "table": 80, "h1": 60, "h2": 50, "h3": 40, "h4": 35,
                "blockquote": 40, "hr": 20, "br": 0,
            }
            y += tag_heights.get(el.name, 0)
        elif hasattr(el, "string") and el.string and el.string.strip():
            # Text node - rough line-based estimate
            lines = len(el.string.strip()) // 80
            y += max(1, lines) * 30
    return y


# -------------------------------------------------------------------
# Playwright rendering
# -------------------------------------------------------------------

async def _render_html_to_pdf_async(
    html_path: Path,
    output_path: Path,
    *,
    page_size: str = "A4",
    margin: str | dict = "1.5cm",
    scale: float = 0.85,
    timeout: int = 60000,
) -> None:
    """Use headless Playwright/Chromium to render HTML to PDF via CDP."""
    from playwright.async_api import async_playwright

    html_url = f"file://{html_path.absolute()}"

    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page()

        # Set viewport - use wider and taller for large Mermaid diagrams and code blocks
        await page.set_viewport_size(viewport_size={"width": 960, "height": 1600})

        await page.goto(html_url, timeout=timeout, wait_until="networkidle")

        # Inject Google Font (Noto Color Emoji) before rendering
        # This ensures emoji like ⭐ ❌ render correctly in PDF
        try:
            await page.add_style_tag(content="""
                @import url('https://fonts.googleapis.com/css2?family=Noto+Color+Emoji&display=swap');
                body, .chapter-content, td, th {
                    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Color Emoji', sans-serif;
                }
                /* Allow Mermaid diagrams to flow naturally without clipping */
                .mermaid {
                    overflow: visible;
                    page-break-inside: avoid;
                }
            """)
            await page.wait_for_timeout(1000)  # Wait for font to load
        except Exception:
            pass

        # Wait for mermaid to finish rendering — check that each .mermaid div
        # contains an SVG (mermaid replaces the div content with rendered SVG)
        try:
            await page.wait_for_function(
                "Array.from(document.querySelectorAll('.mermaid')).every(m => m.querySelector('svg'))",
                timeout=20000,
            )
        except Exception as e:
            # Log but don't fail — mermaid blocks that can't render still leave a div
            print(f"Warning: mermaid render timeout: {e}")

        # Inject font and replace emoji stars with images for reliable PDF rendering
        # This handles emoji rendering issues in headless Chrome/Chromium environments
        await page.evaluate("""
            () => {
                // Replace star emoji with styled text to avoid font issues
                const replaces = [
                    ['⭐', '<span style="color:#f59e0b;">★</span>'],
                    ['❌', '<span style="color:#ef4444;">✗</span>'],
                ];
                document.querySelectorAll('td, th').forEach(el => {
                    let html = el.innerHTML;
                    replaces.forEach(([emoji, replacement]) => {
                        html = html.split(emoji).join(replacement);
                    });
                    el.innerHTML = html;
                });
            }
        """)

        # Fix code blocks for PDF: override overflow-x to prevent clipping
        await page.evaluate("""
            () => {
                document.querySelectorAll('pre').forEach(el => {
                    el.style.overflowX = 'visible';
                    el.style.maxWidth = '100%';
                });
            }
        """)

        # CDP print to PDF with page numbers
        margin_obj = {
            "top": margin,
            "bottom": margin,
            "left": margin,
            "right": margin,
        }
        # Use Playwright's displayHeaderFooter feature with page number template
        footer_template = """
        <div style="font-size: 10px; width: 100%; text-align: center; color: #666;">
            Page <span class="pageNumber"></span> of <span class="totalPages"></span>
        </div>
        """
        await page.pdf(
            path=str(output_path),
            format=page_size,
            margin=margin_obj,
            print_background=True,
            scale=scale,
            display_header_footer=True,
            footer_template=footer_template,
        )
        await browser.close()


def render_html_to_pdf(
    html_path: Path,
    output_path: Path,
    *,
    page_size: str = "A4",
    margin: str | dict = "1.5cm",
    scale: float = 0.85,
    timeout: int = 60000,
) -> None:
    """Synchronous wrapper for Playwright PDF rendering."""
    try:
        asyncio.run(_render_html_to_pdf_async(
            html_path, output_path,
            page_size=page_size, margin=margin, scale=scale, timeout=timeout,
        ))
    except RuntimeError:
        # Already in an event loop - use the running loop instead
        loop = asyncio.get_running_loop()
        loop.run_until_complete(_render_html_to_pdf_async(
            html_path, output_path,
            page_size=page_size, margin=margin, scale=scale, timeout=timeout,
        ))


# -------------------------------------------------------------------
# Page number calculation
# -------------------------------------------------------------------

def _calc_page_for_y(y: float, page_height_px: float = 1056) -> int:
    """Convert DOM Y coordinate to 0-indexed page number."""
    if y <= 0:
        return 0
    return max(0, int(y // page_height_px))


def _build_outline_from_headings(headings: list[dict[str, Any]], page_height_px: float = 1056) -> list[dict[str, Any]]:
    """Assign page numbers to headings based on Y coordinate estimates."""
    return [
        {"level": h["level"], "text": h["text"], "page": _calc_page_for_y(h["y"], page_height_px)}
        for h in headings
    ]


def add_outline_to_pdf(
    pdf_path: Path,
    outline: list[dict[str, Any]],
    output_path: Path | None = None,
) -> Path:
    """Add hierarchical bookmarks/outline to a PDF using pypdf.

    Args:
        pdf_path: Source PDF file.
        outline: List of {"level": int, "text": str, "page": int}.
        output_path: Destination PDF (defaults to pdf_path if not provided).

    Returns:
        Path to the PDF with bookmarks.
    """
    if output_path is None:
        output_path = pdf_path

    reader = PdfReader(pdf_path)
    writer = PdfWriter()
    for page in reader.pages:
        writer.add_page(page)

    if not outline:
        with open(output_path, "wb") as f:
            writer.write(f)
        return output_path

    # Build hierarchical outline tree
    # Flattened outline items with their page numbers
    outline_root = writer.add_outline_item("目录", page_number=0)

    # Stack for tracking parent items at each level
    # Each entry is (level, outline_item)
    stack: list[tuple[int, Any]] = [(0, outline_root)]

    for item in outline:
        level = item["level"]
        text = item["text"][:50]  # pypdf title length limit
        page_num = item["page"]

        # Find the correct parent by popping up the stack to find level-1
        while stack and stack[-1][0] >= level:
            stack.pop()

        parent = stack[-1][1] if stack else outline_root
        pdf_item = writer.add_outline_item(
            text,
            page_number=min(page_num, len(writer.pages) - 1),
            parent=parent,
        )
        stack.append((level, pdf_item))

    with open(output_path, "wb") as f:
        writer.write(f)

    return output_path


# -------------------------------------------------------------------
# Main entry point
# -------------------------------------------------------------------

def html_to_pdf_with_outline(
    html_path: Path,
    output_path: Path,
    *,
    page_size: str = "A4",
    margin: str = "1.5cm",
    scale: float = 0.85,
    timeout: int = 60000,
) -> dict[str, Any]:
    """Convert HTML to PDF with proper outline/bookmarks.

    Args:
        html_path: Source HTML file (with Mermaid diagrams supported).
        output_path: Destination PDF file.
        page_size: Paper size (A4, Letter, etc.).
        margin: Page margins.
        scale: Page scale factor.
        timeout: Rendering timeout in ms.

    Returns:
        {
            "outline": list of {"level", "text", "page"},
            "pages": int,
            "pdf_path": Path,
        }
    """
    html_path = Path(html_path)
    output_path = Path(output_path)

    headings = extract_headings_from_html(html_path)

    # 2. Render HTML to PDF via Playwright
    render_html_to_pdf(
        html_path,
        output_path,
        page_size=page_size,
        margin=margin,
        scale=scale,
        timeout=timeout,
    )

    # 3. Count pages
    reader = PdfReader(output_path)
    total_pages = len(reader.pages)

    # 4. Build outline with page numbers
    outline = _build_outline_from_headings(headings)

    # 5. Add bookmarks to PDF
    bookmarked_path = add_outline_to_pdf(output_path, outline)

    return {
        "outline": outline,
        "pages": total_pages,
        "pdf_path": bookmarked_path,
    }


# -------------------------------------------------------------------
# CLI entry point
# -------------------------------------------------------------------

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Convert HTML to PDF with outline/bookmarks")
    parser.add_argument("html", type=Path, help="Source HTML file path")
    parser.add_argument("-o", "--output", type=Path, help="Output PDF path (default: same name as HTML)")
    parser.add_argument("--page-size", default="A4", help="Paper size (default: A4)")
    parser.add_argument("--margin", default="1.5cm", help="Page margin (default: 1.5cm)")
    parser.add_argument("--scale", type=float, default=0.9, help="Scale factor (default: 0.9)")
    args = parser.parse_args()

    html_path = args.html
    if not html_path.exists():
        print(f"❌ File not found: {html_path}")
        raise SystemExit(1)

    output_path = args.output or html_path.with_suffix(".pdf")

    print(f"🔄 Converting: {html_path} -> {output_path}")

    result = html_to_pdf_with_outline(
        html_path,
        output_path,
        page_size=args.page_size,
        margin=args.margin,
        scale=args.scale,
    )

    print(f"✅ PDF generated: {result['pdf_path']}")
    print(f"   📄 Pages: {result['pages']}")
    print(f"   🔖 Bookmarks: {len(result['outline'])}")
    print("\n📑 Outline preview:")
    for item in result["outline"][:10]:
        indent = "  " * (item["level"] - 1)
        print(f"   {indent}p.{item['page']} [{item['level']}] {item['text'][:60]}")
    if len(result["outline"]) > 10:
        print(f"   ... and {len(result['outline']) - 10} more items")