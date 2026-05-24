import pytest
import tempfile
from pathlib import Path


def test_generate_book_markdown_returns_path_and_content():
    from visualization.book_generator import generate_book_markdown

    outline = [
        {"chapter": "第一章 基础理论", "section": "第1章"},
        {"chapter": "第二章 核心组件", "section": "第2章"},
    ]
    chapters = {
        "第一章 基础理论": "本章介绍基础理论。\n\n## 1.1 概念\n\n概念内容。",
        "第二章 核心组件": "本章介绍核心组件。\n\n## 2.1 组件\n\n组件内容。",
    }
    output_dir = Path(tempfile.mkdtemp())
    keyword = "测试主题"

    md_path, full_md = generate_book_markdown(outline, chapters, output_dir, keyword)

    assert md_path.exists()
    assert md_path.suffix == ".md"
    assert full_md.startswith(f"# {keyword}")
    assert "## 目录" in full_md
    assert "## 第一章 基础理论" in full_md
    assert "## 第二章 核心组件" in full_md
    assert "## 总结" in full_md


def test_markdown_to_pdf_returns_path():
    from visualization.book_generator import markdown_to_pdf

    # Use a simple known markdown
    full_md = """# 测试主题

## 目录
- 第1章 第一章

---

## 前言
前言内容。

---

## 第一章
章节内容。

---

## 总结
总结内容。
"""
    output_dir = Path(tempfile.mkdtemp())
    keyword = "测试主题"

    pdf_path = markdown_to_pdf(full_md, output_dir, keyword)

    assert pdf_path.exists()
    assert pdf_path.suffix == ".pdf"
    assert pdf_path.stat().st_size > 1000


def test_generate_book_pdf_still_works():
    """Verify refactored generate_book_pdf still produces valid PDF."""
    from visualization.book_generator import generate_book_pdf

    outline = [{"chapter": "第一章", "section": "第1章"}]
    chapters = {"第一章": "章节内容。"}
    output_dir = Path(tempfile.mkdtemp())
    keyword = "测试"

    pdf_path = generate_book_pdf(outline, chapters, output_dir, keyword)

    assert pdf_path.exists()
    assert pdf_path.suffix == ".pdf"
    assert pdf_path.stat().st_size > 1000