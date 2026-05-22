"""Tests for write_chapters.py."""
import pytest
from unittest.mock import AsyncMock

from graph.models import KnowledgeGraph, Node, NodeCategory
from pipeline.nodes.write_chapters import _write_single_chapter


class TestWriteSingleChapter:
    """Tests for _write_single_chapter function."""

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

    @pytest.mark.asyncio
    async def test_writes_chapter_with_matched_nodes(self):
        """Test that chapter is written with correctly matched node names."""
        chapter = {
            "chapter": "第一章 分布式系统",
            "section": "1",
            "summary": "介绍分布式系统",
            "nodes": ["分布式系统", "一致性协议"]
        }
        mock_llm = AsyncMock()
        mock_llm.complete.return_value = "# 第一章\n\ncontent here"

        result_title, result_content = await _write_single_chapter(chapter, self.kg, mock_llm)

        assert result_title == "第一章 分布式系统"
        assert "# 第一章" in result_content
        mock_llm.complete.assert_called_once()

    @pytest.mark.asyncio
    async def test_fuzzy_matches_nodes(self):
        """Test that fuzzy matching works when LLM returns approximate node names."""
        chapter = {
            "chapter": "第一章",
            "section": "1",
            "summary": "介绍",
            "nodes": ["分布式", "一致"]  # partial names that should fuzzy match
        }
        mock_llm = AsyncMock()
        mock_llm.complete.return_value = "# content"

        title, content = await _write_single_chapter(chapter, self.kg, mock_llm)

        # Should call LLM with fuzzy matched node names
        call_args = mock_llm.complete.call_args
        prompt = call_args[0][0]
        # The prompt should contain the matched node names
        assert "分布式系统" in prompt or "一致性协议" in prompt

    @pytest.mark.asyncio
    async def test_handles_unmatched_nodes(self):
        """Test that unmatched nodes are handled gracefully."""
        chapter = {
            "chapter": "第一章",
            "section": "1",
            "summary": "介绍",
            "nodes": ["完全不存在的节点"]
        }
        mock_llm = AsyncMock()
        mock_llm.complete.return_value = "# content"

        title, content = await _write_single_chapter(chapter, self.kg, mock_llm)

        # Should still call LLM but with "（无相关节点）"
        call_args = mock_llm.complete.call_args
        prompt = call_args[0][0]
        assert "（无相关节点）" in prompt or "无相关节点" in prompt

    @pytest.mark.asyncio
    async def test_includes_node_details_in_prompt(self):
        """Test that node details are included in the prompt."""
        chapter = {
            "chapter": "第一章",
            "section": "1",
            "summary": "介绍",
            "nodes": ["分布式系统"]
        }
        mock_llm = AsyncMock()
        mock_llm.complete.return_value = "# content"

        await _write_single_chapter(chapter, self.kg, mock_llm)

        call_args = mock_llm.complete.call_args
        prompt = call_args[0][0]
        # Should include node description
        assert "分布式系统基础" in prompt or "## 分布式系统" in prompt