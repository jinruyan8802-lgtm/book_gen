"""Tests for MermaidFixer."""
import pytest
from visualization.mermaid_fixer import MermaidFixer


class TestMermaidFixer:
    """Test cases for MermaidFixer."""

    @pytest.fixture
    def fixer(self):
        return MermaidFixer()

    # Parentheses as node labels
    def test_parentheses_as_labels(self, fixer):
        """B(中文) -> B[中文] when parentheses are used as node label."""
        input_code = 'graph TD\n    A[Start] --> B(网络延迟)\n    B --> C[End]'
        expected = 'graph TD\n    A[Start] --> B[网络延迟]\n    B --> C[End]'
        assert fixer.fix(input_code) == expected

    def test_parentheses_preserved_for_edge_labels(self, fixer):
        """Parentheses for edge labels should be preserved."""
        input_code = 'graph TD\n    A -->|label| B\n    A --> B'
        assert fixer.fix(input_code) == input_code

    def test_parentheses_preserved_for_subgraphs(self, fixer):
        """Parentheses in subgraph definitions should be preserved."""
        input_code = 'graph TD\n    subgraph A[Group]\n    end'
        assert fixer.fix(input_code) == input_code

    # String concatenation
    def test_string_concat_double_quotes(self, fixer):
        input_code = 'graph TD\n    A["开始"] --> B["E时：CAP权衡" + "P时：CAP权衡"]'
        expected = 'graph TD\n    A["开始"] --> B["E时：CAP权衡 P时：CAP权衡"]'
        assert fixer.fix(input_code) == expected

    def test_string_concat_mixed_quotes(self, fixer):
        input_code = 'A["text1" + \'text2\']'
        expected = 'A["text1 text2"]'
        assert fixer.fix(input_code) == expected

    # Newlines in brackets
    def test_newlines_in_square_brackets(self, fixer):
        input_code = 'graph TD\n    A[分布式系统\n挑战] --> B'
        expected = 'graph TD\n    A[分布式系统 挑战] --> B'
        assert fixer.fix(input_code) == expected

    def test_newlines_in_curly_braces(self, fixer):
        input_code = 'graph TD\n    A{key:\nvalue} --> B'
        expected = 'graph TD\n    A{key: value} --> B'
        assert fixer.fix(input_code) == expected

    def test_newlines_preserved_for_flowchart_decisions(self, fixer):
        """Plus/minus prefixed content in brackets should be preserved."""
        input_code = 'A{+新增} --> B'
        assert fixer.fix(input_code) == input_code

    # Edge label splits
    def test_edge_label_split(self, fixer):
        input_code = 'A -->|label\nmore| --> B'
        expected = 'A -->|label more| --> B'
        assert fixer.fix(input_code) == expected

    def test_edge_label_no_split(self, fixer):
        input_code = 'A -->|normal label| B'
        assert fixer.fix(input_code) == input_code

    # Mindmap root
    def test_mindmap_root(self, fixer):
        input_code = 'mindmap\n    root[(分布式系统)]\n        A[概念1]'
        expected = 'mindmap\n    root((分布式系统))\n        A[概念1]'
        assert fixer.fix(input_code) == expected

    # Multiple fixes
    def test_multiple_fixes_combined(self, fixer):
        input_code = '''graph TD
    A["E时：CAP权衡" + "P时：CAP权衡"] --> B(网络延迟)
    B --> C[分布式系统
挑战]
    C --> D["text1" + "text2"]'''
        result = fixer.fix(input_code)
        # Should fix string concat, parentheses, and newlines
        assert 'B[网络延迟]' in result
        assert 'C[分布式系统 挑战]' in result
        assert 'A["E时：CAP权衡 P时：CAP权衡"]' in result
        assert 'D["text1 text2"]' in result

    # Whitespace normalization
    def test_trailing_whitespace_removed(self, fixer):
        input_code = 'graph TD\n    A[Start]   \n    --> B[End]  \n'
        result = fixer.fix(input_code)
        assert '    A[Start]' in result
        assert not any(line.endswith(' ') for line in result.split('\n'))

    def test_consecutive_newlines_normalized(self, fixer):
        input_code = 'graph TD\n\n\n    A[Start]\n\n\n    --> B[End]'
        result = fixer.fix(input_code)
        assert '\n\n\n' not in result

    # Empty/edge cases
    def test_empty_code(self, fixer):
        assert fixer.fix('') == ''
        assert fixer.fix('   ') == '   '

    def test_code_with_only_whitespace(self, fixer):
        assert fixer.fix('   \n\n   ') == '   \n\n   '

    # Style node IDs with Chinese
    def test_style_node_id_with_chinese(self, fixer):
        """Chinese in style node ID should be stripped."""
        input_code = '    style Operator 方式 fill:#bbf,stroke:#333'
        expected = 'style Operator fill:#bbf,stroke:#333'
        assert fixer.fix(input_code) == expected

    def test_style_node_id_strips_to_empty(self, fixer):
        """If stripping Chinese leaves < 2 chars, skip the line."""
        input_code = '    style 传统方式 fill:#f9f,stroke:#333'
        result = fixer.fix(input_code)
        assert 'style' not in result  # line removed

    # Pie chart 3-part syntax
    def test_pie_three_parts(self, fixer):
        """Pie with "label" : value : description should merge description into label."""
        input_code = '''pie title test
    "传统K8s" : 40 : 基础设施
    "传统K8s" : 30 : 运维人力'''
        expected = '''pie title test
    "传统K8s (基础设施)" : 40
    "传统K8s (运维人力)" : 30'''
        assert fixer.fix(input_code) == expected