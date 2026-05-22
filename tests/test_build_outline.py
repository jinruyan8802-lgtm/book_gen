"""Tests for build_outline.py."""
import pytest

from graph.models import KnowledgeGraph, Node, NodeCategory
from pipeline.utils import normalize_string, fuzzy_match_node
from pipeline.nodes.build_outline import (
    validate_and_fix_nodes,
    generate_fallback_summary,
    format_nodes_for_prompt,
)


class TestNormalizeString:
    """Tests for normalize_string function."""

    def test_lowercase_conversion(self):
        assert normalize_string("Hello World") == "helloworld"

    def test_removes_punctuation(self):
        assert normalize_string("分布式系统 (Distributed)") == "分布式系统distributed"

    def test_removes_whitespace(self):
        assert normalize_string("分布式 系统") == "分布式系统"

    def test_handles_empty_string(self):
        assert normalize_string("") == ""

    def test_preserves_chinese(self):
        assert normalize_string("分布式系统") == "分布式系统"


class TestFuzzyMatchNode:
    """Tests for fuzzy_match_node function."""

    def test_exact_match_returns_node_name(self):
        node_names = ["分布式系统", "一致性协议", "Raft算法"]
        result = fuzzy_match_node("分布式系统", node_names)
        assert result == "分布式系统"

    def test_normalized_exact_match(self):
        node_names = ["分布式系统", "一致性协议"]
        result = fuzzy_match_node("分布式系统", node_names)
        assert result == "分布式系统"

    def test_containment_match(self):
        node_names = ["分布式系统", "一致性协议"]
        result = fuzzy_match_node("分布式", node_names)
        assert result == "分布式系统"

    def test_no_match_returns_none(self):
        node_names = ["分布式系统", "一致性协议"]
        result = fuzzy_match_node("完全不相关的词", node_names)
        assert result is None

    def test_similarity_match(self):
        node_names = ["分布式系统", "一致性协议", "Raft算法"]
        result = fuzzy_match_node("分布式系", node_names, threshold=0.5)
        # Should match "分布式系统" via similarity
        assert result == "分布式系统"

    def test_empty_node_names_returns_none(self):
        result = fuzzy_match_node("分布式系统", [])
        assert result is None


class TestValidateAndFixNodes:
    """Tests for validate_and_fix_nodes function."""

    def setup_method(self):
        """Set up a test knowledge graph."""
        self.kg = KnowledgeGraph(
            keyword="测试",
            nodes=[
                Node(id="n1", name="分布式系统", category=NodeCategory.BASE_CONCEPT, description="分布式系统基础"),
                Node(id="n2", name="一致性协议", category=NodeCategory.CORE_COMPONENT, description="一致性协议描述"),
                Node(id="n3", name="Raft算法", category=NodeCategory.KEY_TECHNOLOGY, description="Raft共识算法"),
            ]
        )

    def test_validates_correct_node_names(self):
        chapter = {"chapter": "第一章", "nodes": ["分布式系统", "一致性协议"]}
        result = validate_and_fix_nodes(chapter, self.kg)
        assert result["nodes"] == ["分布式系统", "一致性协议"]

    def test_fixes_fuzzy_matched_node_names(self):
        chapter = {"chapter": "第一章", "nodes": ["分布式", "一致性"]}
        result = validate_and_fix_nodes(chapter, self.kg)
        assert "分布式系统" in result["nodes"]
        assert "一致性协议" in result["nodes"]

    def test_removes_unmatched_node_names(self):
        chapter = {"chapter": "第一章", "nodes": ["不存在的节点"]}
        result = validate_and_fix_nodes(chapter, self.kg)
        assert result["nodes"] == []

    def test_removes_duplicates(self):
        chapter = {"chapter": "第一章", "nodes": ["分布式系统", "分布式系统"]}
        result = validate_and_fix_nodes(chapter, self.kg)
        assert result["nodes"] == ["分布式系统"]


class TestGenerateFallbackSummary:
    """Tests for generate_fallback_summary function."""

    def setup_method(self):
        """Set up a test knowledge graph."""
        self.kg = KnowledgeGraph(
            keyword="测试",
            nodes=[
                Node(id="n1", name="分布式系统", category=NodeCategory.BASE_CONCEPT, description="分布式系统基础概念"),
                Node(id="n2", name="一致性协议", category=NodeCategory.CORE_COMPONENT, description="一致性协议描述"),
            ]
        )

    def test_generates_summary_from_nodes(self):
        chapter = {"chapter": "分布式系统介绍", "nodes": ["分布式系统", "一致性协议"]}
        result = generate_fallback_summary(chapter, self.kg)
        assert "分布式系统" in result or "分布式" in result

    def test_returns_default_when_no_nodes(self):
        chapter = {"chapter": "测试章节", "nodes": []}
        result = generate_fallback_summary(chapter, self.kg)
        assert "测试章节" in result

    def test_truncates_long_descriptions(self):
        chapter = {"chapter": "测试", "nodes": ["分布式系统"]}
        result = generate_fallback_summary(chapter, self.kg)
        # Description is truncated to 100 chars
        assert len(result) <= 200


class TestFormatNodesForPrompt:
    """Tests for format_nodes_for_prompt function."""

    def test_formats_single_node(self):
        kg = KnowledgeGraph(
            keyword="测试",
            nodes=[
                Node(id="n1", name="分布式系统", category=NodeCategory.BASE_CONCEPT, description="分布式系统基础")
            ]
        )
        result = format_nodes_for_prompt(kg)
        assert "- 分布式系统:" in result
        assert "分布式系统基础" in result

    def test_formats_multiple_nodes(self):
        kg = KnowledgeGraph(
            keyword="测试",
            nodes=[
                Node(id="n1", name="节点1", category=NodeCategory.BASE_CONCEPT, description="描述1"),
                Node(id="n2", name="节点2", category=NodeCategory.CORE_COMPONENT, description="描述2"),
            ]
        )
        result = format_nodes_for_prompt(kg)
        assert "- 节点1:" in result
        assert "- 节点2:" in result

    def test_handles_empty_graph(self):
        kg = KnowledgeGraph(keyword="测试", nodes=[])
        result = format_nodes_for_prompt(kg)
        assert "（图谱无节点）" in result

    def test_truncates_long_descriptions(self):
        long_desc = "A" * 300
        kg = KnowledgeGraph(
            keyword="测试",
            nodes=[
                Node(id="n1", name="节点", category=NodeCategory.BASE_CONCEPT, description=long_desc)
            ]
        )
        result = format_nodes_for_prompt(kg)
        # Description should be truncated to 200 chars
        assert len(result) < len(long_desc) * 2

    def test_uses_default_for_missing_description(self):
        kg = KnowledgeGraph(
            keyword="测试",
            nodes=[
                Node(id="n1", name="节点", category=NodeCategory.BASE_CONCEPT, description="")
            ]
        )
        result = format_nodes_for_prompt(kg)
        assert "（无描述）" in result