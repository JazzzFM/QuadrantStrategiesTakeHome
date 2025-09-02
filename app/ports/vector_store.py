"""Port for vector storage operations."""

from abc import ABC, abstractmethod
from typing import List
import numpy as np

from app.domain.entities import Chunk, SearchResult


class VectorStore(ABC):
    """Interface for vector storage operations."""
    
    @abstractmethod
    async def create_index(self, dimension: int) -> None:
        """Create a new vector index with specified dimension."""
        pass
    
    @abstractmethod
    async def upsert_chunks(self, chunks: List[Chunk]) -> None:
        """Insert or update chunks in the vector store."""
        pass
    
    @abstractmethod
    async def search(self, query_vector: np.ndarray, top_k: int = 10) -> List[SearchResult]:
        """Search for similar vectors and return results with scores."""
        pass
    
    @abstractmethod
    async def delete_index(self) -> None:
        """Delete the vector index."""
        pass
    
    @abstractmethod
    async def index_exists(self) -> bool:
        """Check if the index exists."""
        pass