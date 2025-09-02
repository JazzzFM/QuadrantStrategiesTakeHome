"""Port for text embedding operations."""

from abc import ABC, abstractmethod
from typing import List
import numpy as np


class EmbeddingClient(ABC):
    """Interface for text embedding operations."""
    
    @abstractmethod
    async def embed_text(self, text: str) -> np.ndarray:
        """Generate embedding for a single text."""
        pass
    
    @abstractmethod
    async def embed_batch(self, texts: List[str]) -> List[np.ndarray]:
        """Generate embeddings for multiple texts."""
        pass
    
    @abstractmethod
    def get_dimension(self) -> int:
        """Return the dimension of embeddings produced by this client."""
        pass