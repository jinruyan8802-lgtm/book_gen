"""Shared utilities for mermaid HTML processing."""
from pathlib import Path
import re
from typing import NamedTuple


MERMAID_CDN = "https://cdn.jsdelivr.net/npm/mermaid@10.9.6/dist/mermaid.esm.min.mjs"


class MermaidBlock(NamedTuple):
    index: int
    html_id: str
    raw_mermaid: str
    line: int


def decode_mermaid_from_html(text: str) -> str:
    """Decode HTML entities in mermaid block content."""
    return (
        text.replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&amp;", "&")
        .replace("&quot;", '"')
        .replace("&#39;", "'")
    )


def encode_mermaid_for_html(text: str) -> str:
    """Escape &, <, >, ", ' to HTML entities for embedding in HTML."""
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&#39;")
    )


def extract_mermaid_blocks_from_html(html_path: Path) -> list[MermaidBlock]:
    """Extract all <div class="mermaid">...</div> from HTML."""
    text = html_path.read_text(encoding="utf-8")
    blocks = []
    for i, m in enumerate(re.finditer(r'<div\s+class="mermaid"[^>]*>(.*?)</div>', text, re.DOTALL)):
        raw = m.group(1)
        content = decode_mermaid_from_html(raw.strip())
        blocks.append(MermaidBlock(
            index=i + 1,
            html_id=f"mermaid-{i + 1}",
            raw_mermaid=content,
            line=m.start(),
        ))
    return blocks