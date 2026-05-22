# tests/test_generate_interview.py
import pytest
from unittest.mock import AsyncMock, MagicMock
from pipeline.nodes.generate_interview import node_generate_interview
from pipeline.state import ExpansionState

@pytest.fixture
def mock_state():
    from graph.models import KnowledgeGraph, Node
    kg = KnowledgeGraph(keyword="分布式系统")
    kg.nodes = [
        Node(id="n1", name="分布式一致性", description="讨论分布式系统中的数据一致性问题", category="CORE_COMPONENT"),
        Node(id="n2", name="Raft算法", description="一种分布式一致性算法", category="KEY_TECHNOLOGY"),
    ]
    state = ExpansionState(mode="expand_all", keyword="分布式系统", graph=kg, outline=[{"chapter": "分布式一致性", "section": "1", "nodes": ["分布式一致性"]}])
    return state

@pytest.mark.asyncio
async def test_generates_interview_chapter(mock_state):
    mock_llm = AsyncMock()
    mock_llm.complete.return_value = "## 第N章 分布式系统面试题\n\n### 简单\n\n1. **题目**"
    mock_search = MagicMock()
    mock_search.search.return_value = [
        {"snippet": "分布式系统面试题1"},
        {"snippet": "分布式系统面试题2"}
    ]

    result = await node_generate_interview(mock_state, mock_llm, mock_search)
    assert "interview_chapter" in result
    assert len(result["interview_chapter"]) > 0

@pytest.mark.asyncio
async def test_returns_empty_when_no_graph():
    """Test that when state.graph is None, it returns empty string."""
    state = ExpansionState(mode="expand_all", keyword="分布式系统", graph=None)
    mock_llm = AsyncMock()

    result = await node_generate_interview(state, mock_llm, None)
    assert result == {"interview_chapter": ""}