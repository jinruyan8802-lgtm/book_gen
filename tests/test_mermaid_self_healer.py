import pytest
from pathlib import Path
from visualization.mermaid_self_healer import MermaidSelfHealer, extract_mermaid_blocks_from_html, fix_html_special_chars


class TestExtractMermaidBlocks:
    def test_extract_basic_blocks(self, tmp_path):
        html = '<div class="mermaid">graph TD\n    A[Start]</div>'
        f = tmp_path / "test.html"
        f.write_text(html)
        blocks = extract_mermaid_blocks_from_html(f)
        assert len(blocks) == 1
        assert "graph TD" in blocks[0].raw_mermaid

    def test_html_entity_decode(self, tmp_path):
        html = '<div class="mermaid">A &amp; B &lt; C &gt;</div>'
        f = tmp_path / "test.html"
        f.write_text(html)
        blocks = extract_mermaid_blocks_from_html(f)
        assert "A & B < C >" in blocks[0].raw_mermaid


class TestFixHtmlSpecialChars:
    def test_ampersand(self):
        assert fix_html_special_chars("A & B") == "A &amp; B"
    def test_angle_brackets(self):
        assert fix_html_special_chars("A < B > C") == "A &lt; B &gt; C"
    def test_quotes(self):
        assert fix_html_special_chars('A "B" C') == "A &quot;B&quot; C"