"""Port for language model operations."""

from abc import ABC, abstractmethod
from typing import List, Dict, Any

from app.domain.entities import Chunk


class LLMClient(ABC):
    """Interface for language model operations."""
    
    @abstractmethod
    async def generate_answer(
        self,
        question: str,
        context_chunks: List[Chunk],
        max_quotes: int = 6
    ) -> Dict[str, Any]:
        """Generate an answer with quotes based on context chunks."""
        pass
    
    @abstractmethod
    def get_model_name(self) -> str:
        """Return the name of the model being used."""
        pass