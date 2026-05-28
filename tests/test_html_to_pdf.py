"""Tests for html_to_pdf.py - HTML to PDF conversion with outline support."""
import pytest
import tempfile
from pathlib import Path
from pypdf import PdfReader

from visualization.html_to_pdf import (
    extract_headings_from_html,
    add_outline_to_pdf,
    html_to_pdf_with_outline,
    _build_outline_from_headings,
    _calc_page_for_y,
)

_HTML_PATH = Path("output/分布式系统/book/index.html")
_SKIP_MSG = "HTML test file not found"


@pytest.fixture
def html_path():
    """Provide path to real HTML file, skipping test if not found."""
    if not _HTML_PATH.exists():
        pytest.skip(_SKIP_MSG)
    return _HTML_PATH


@pytest.fixture
def pdf_output_path():
    """Provide temporary PDF output path with automatic cleanup."""
    path = Path(tempfile.mktemp(suffix=".pdf"))
    yield path
    path.unlink(missing_ok=True)


class TestExtractHeadings:
    """Test heading extraction from HTML."""

    def test_extracts_headings_from_real_html(self, html_path):
        """Test extraction from actual book HTML."""
        headings = extract_headings_from_html(html_path)
        assert len(headings) > 0

        levels = {h["level"] for h in headings}
        assert levels, "No headings found"

        for h in headings:
            assert h["text"], f"Empty text for heading: {h}"
            assert h["y"] >= 0, f"Negative Y for {h['text']}"

    def test_extracts_headings_from_simple_html(self):
        """Test extraction from simple HTML with known structure."""
        simple_html = Path(tempfile.mktemp(suffix=".html"))
        simple_html.write_text("""
<!DOCTYPE html>
<html><body>
<h1>Book Title</h1>
<div class="book-header"><h1>Don't extract me</h1></div>
<div class="toc"><h2>目录</h2></div>
<section class="chapter">
    <h2>Chapter 1</h2>
    <p>Content</p>
    <h3>Section 1.1</h3>
    <p>More content</p>
</section>
</body></html>
""", encoding="utf-8")

        try:
            headings = extract_headings_from_html(simple_html)
            header_h1s = [h for h in headings if h["level"] == 1 and "Don't extract" in h["text"]]
            assert len(header_h1s) == 0, "Should not extract book-header h1"

            chapter_h2s = [h for h in headings if h["text"] == "Chapter 1"]
            assert len(chapter_h2s) == 1

            h3s = [h for h in headings if h["text"] == "Section 1.1"]
            assert len(h3s) == 1
        finally:
            simple_html.unlink(missing_ok=True)


class TestPageCalculation:
    """Test page number calculation."""

    def test_calc_page_for_y(self):
        """Test Y coordinate to page number conversion."""
        assert _calc_page_for_y(0) == 0
        assert _calc_page_for_y(500) == 0
        assert _calc_page_for_y(1056) == 1
        assert _calc_page_for_y(2112) == 2


class TestOutlineBuilding:
    """Test outline building from headings."""

    def test_build_outline_assigns_pages(self):
        """Test that outline items get page numbers."""
        headings = [
            {"level": 2, "text": "Chapter 1", "y": 0},
            {"level": 3, "text": "Section 1.1", "y": 500},
            {"level": 2, "text": "Chapter 2", "y": 2000},
        ]
        outline = _build_outline_from_headings(headings)

        assert len(outline) == 3
        assert outline[0]["page"] == 0
        assert outline[1]["page"] == 0
        assert outline[2]["page"] == 1


class TestAddOutlineToPdf:
    """Test PDF outline addition."""

    def test_add_outline_creates_file(self):
        """Test that adding outline produces a valid PDF."""
        from reportlab.pdfgen import canvas
        from reportlab.lib.pagesizes import A4

        pdf_path = Path(tempfile.mktemp(suffix=".pdf"))
        c = canvas.Canvas(str(pdf_path), pagesize=A4)
        c.drawString(100, 700, "Test Page 1")
        c.showPage()
        c.drawString(100, 700, "Test Page 2")
        c.showPage()
        c.save()

        outline = [
            {"level": 1, "text": "Chapter 1", "page": 0},
            {"level": 2, "text": "Section 1.1", "page": 1},
        ]

        output_path = Path(tempfile.mktemp(suffix="_outlined.pdf"))
        result = add_outline_to_pdf(pdf_path, outline, output_path)

        assert result.exists()
        assert result.stat().st_size > 0

        reader = PdfReader(result)
        assert len(reader.pages) == 2

        pdf_path.unlink(missing_ok=True)
        output_path.unlink(missing_ok=True)


class TestHtmlToPdfWithOutline:
    """Integration tests for full HTML to PDF conversion."""

    def test_generates_pdf_from_real_html(self, html_path, pdf_output_path):
        """Test PDF generation from actual book HTML."""
        result = html_to_pdf_with_outline(html_path, pdf_output_path)

        assert result["pdf_path"].exists()
        assert result["pages"] > 0
        assert len(result["outline"]) > 0

        reader = PdfReader(result["pdf_path"])
        assert len(reader.pages) == result["pages"]

        for item in result["outline"]:
            assert item["page"] >= 0
            assert item["page"] < result["pages"]

    def test_pdf_has_correct_number_of_pages(self, html_path, pdf_output_path):
        """Test that PDF has reasonable page count for content."""
        result = html_to_pdf_with_outline(html_path, pdf_output_path)

        assert result["pages"] >= 10, f"Expected >= 10 pages, got {result['pages']}"
        assert result["pages"] <= 500, f"Expected <= 500 pages, got {result['pages']}"

    def test_pdf_contains_headings_in_outline(self, html_path, pdf_output_path):
        """Test that key headings from HTML appear in PDF outline."""
        headings = extract_headings_from_html(html_path)
        chapter_titles = {h["text"] for h in headings if h["level"] == 2 and "章" in h["text"]}

        if not chapter_titles:
            pytest.skip("No chapter titles found in HTML")

        result = html_to_pdf_with_outline(html_path, pdf_output_path)
        outline_texts = {item["text"] for item in result["outline"]}

        found = chapter_titles & outline_texts
        assert len(found) > 0, f"None of {chapter_titles} found in outline"

    def test_pdf_file_size_is_reasonable(self, html_path, pdf_output_path):
        """Test that generated PDF has reasonable file size."""
        result = html_to_pdf_with_outline(html_path, pdf_output_path)

        size = result["pdf_path"].stat().st_size
        assert size > 500_000, f"PDF too small: {size} bytes"
        assert size < 100_000_000, f"PDF too large: {size} bytes"

    def test_pdf_is_valid_and_readable(self, html_path, pdf_output_path):
        """Test that PDF can be opened and read by pypdf."""
        result = html_to_pdf_with_outline(html_path, pdf_output_path)

        reader = PdfReader(result["pdf_path"])
        page_count = len(reader.pages)

        assert page_count == result["pages"]
        assert page_count > 0

        for i in range(page_count):
            page = reader.pages[i]
            assert page is not None


class TestPdfTextConsistency:
    """Test that PDF content matches HTML content."""

    def test_pdf_contains_key_text_from_html(self, html_path, pdf_output_path):
        """Verify key text from HTML appears in PDF outline."""
        result = html_to_pdf_with_outline(html_path, pdf_output_path)

        outline_texts = " ".join(item["text"] for item in result["outline"])
        assert "分布式" in outline_texts or "前言" in outline_texts
        assert len(result["outline"]) > 5, "Outline should have many items"

    def test_outline_structure_matches_html_hierarchy(self, html_path, pdf_output_path):
        """Test that outline preserves heading hierarchy from HTML."""
        result = html_to_pdf_with_outline(html_path, pdf_output_path)

        levels = [item["level"] for item in result["outline"]]
        assert min(levels) >= 1
        assert max(levels) >= 2

        for item in result["outline"]:
            assert isinstance(item["page"], int)
            assert item["page"] >= 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])