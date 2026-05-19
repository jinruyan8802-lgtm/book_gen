"""Custom exceptions for knowledge graph builder."""


class KGBuildError(Exception):
    """Base exception for knowledge graph errors."""
    pass


class GraphNotFoundError(KGBuildError):
    """Raised when a graph cannot be found."""
    pass


class LLMAnalysisError(KGBuildError):
    """Raised when LLM analysis fails."""
    pass


class SearchError(KGBuildError):
    """Raised when web search fails."""
    pass


class GraphBuildError(KGBuildError):
    """Raised when graph building fails."""
    pass


class ExpansionError(KGBuildError):
    """Raised when expansion fails."""
    pass