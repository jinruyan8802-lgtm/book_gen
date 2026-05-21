"""E2E tests for book PDF generation."""
import pytest
import tempfile
import shutil
from pathlib import Path


class TestBookPdfGeneration:
    """Test cases for PDF book generation."""

    @pytest.fixture
    def temp_output_dir(self):
        """Create a temporary output directory."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield Path(tmpdir)

    @pytest.fixture
    def sample_outline(self):
        """Sample book outline."""
        return [
            {"chapter": "chapter_1_前言", "section": "前言"},
            {"chapter": "chapter_2_第一章", "section": "第一章"},
        ]

    @pytest.fixture
    def sample_chapters(self):
        """Sample chapter markdown content."""
        return {
            "chapter_1_前言": """# 前言

这是前言内容。

## 引言

本书介绍测试主题。
""",
            "chapter_2_第一章": """# 第一章：测试主题

## 1.1 概述

这是第一章的内容。

```mermaid
graph TD
    A[开始] --> B[结束]
```
""",
        }

    def test_generate_book_pdf_creates_pdf(self, temp_output_dir, sample_outline, sample_chapters):
        """Test that generate_book_pdf creates a PDF file."""
        from visualization.book_generator import generate_book_pdf

        pdf_path = generate_book_pdf(
            sample_outline,
            sample_chapters,
            temp_output_dir,
            keyword="测试主题"
        )

        # Verify PDF was created
        assert pdf_path.exists(), f"PDF not created at {pdf_path}"
        assert pdf_path.suffix == ".pdf"

        # Verify PDF has content (non-zero size)
        assert pdf_path.stat().st_size > 0

        # Verify directory structure: output_dir/keyword/book_timestamp.pdf
        assert pdf_path.parent.name == "测试主题"
        assert pdf_path.name.endswith(".pdf")

    def test_generate_book_pdf_with_mermaid(self, temp_output_dir, sample_outline, sample_chapters):
        """Test that PDF generation handles Mermaid diagrams."""
        from visualization.book_generator import generate_book_pdf

        pdf_path = generate_book_pdf(
            sample_outline,
            sample_chapters,
            temp_output_dir,
            keyword="测试Mermaid"
        )

        assert pdf_path.exists()
        # PDF should be substantial since it includes rendered Mermaid
        assert pdf_path.stat().st_size > 1000

    def test_generate_book_pdf_empty_chapters(self, temp_output_dir, sample_outline):
        """Test PDF generation with empty chapter content."""
        from visualization.book_generator import generate_book_pdf

        empty_chapters = {"chapter_1_前言": ""}

        pdf_path = generate_book_pdf(
            sample_outline,
            empty_chapters,
            temp_output_dir,
            keyword="空书籍"
        )

        assert pdf_path.exists()

    def test_generate_book_pdf_directory_structure(self, temp_output_dir, sample_outline, sample_chapters):
        """Test that PDF is placed in correct directory structure."""
        from visualization.book_generator import generate_book_pdf

        keyword = "分布式系统"
        pdf_path = generate_book_pdf(
            sample_outline,
            sample_chapters,
            temp_output_dir,
            keyword=keyword
        )

        # Check: output_dir/keyword/book_timestamp.pdf
        keyword_dir = temp_output_dir / keyword.replace("/", "_")

        assert pdf_path.parent == keyword_dir, f"Expected {keyword_dir}, got {pdf_path.parent}"
        assert pdf_path.name.endswith(".pdf")

    def test_generate_book_pdf_slugifies_keyword(self, temp_output_dir, sample_outline, sample_chapters):
        """Test that keywords with slashes are slugified."""
        from visualization.book_generator import generate_book_pdf

        pdf_path = generate_book_pdf(
            sample_outline,
            sample_chapters,
            temp_output_dir,
            keyword="分布式/系统"
        )

        # Slash should be replaced with underscore
        assert ("分布式_系统") in str(pdf_path.parent)
        assert pdf_path.exists()
