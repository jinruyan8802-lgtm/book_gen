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