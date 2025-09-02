"""Domain-specific exceptions for the RAG system."""


class RAGError(Exception):
    """Base exception for RAG-related errors."""
    pass


class RetrievalError(RAGError):
    """Raised when vector retrieval fails."""
    pass


class EmbeddingError(RAGError):
    """Raised when text embedding fails."""
    pass


class LLMError(RAGError):
    """Raised when LLM completion fails."""
    pass


class ParseError(RAGError):
    """Raised when transcript parsing fails."""
    pass


class ChunkingError(RAGError):
    """Raised when text chunking fails."""
    pass


class IndexError(RAGError):
    """Raised when index operations fail."""
    pass