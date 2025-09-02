"""OpenAI embeddings client implementation."""

import os
from typing import List
import numpy as np
from openai import AsyncOpenAI

from app.ports.embedding_client import EmbeddingClient
from app.domain.errors import EmbeddingError


class OpenAIEmbeddingClient(EmbeddingClient):
    """OpenAI implementation of EmbeddingClient port."""
    
    def __init__(self):
        api_key = os.getenv('OPENAI_API_KEY')
        if not api_key:
            raise ValueError("OPENAI_API_KEY environment variable is required")
        
        self.client = AsyncOpenAI(api_key=api_key)
        self.model = os.getenv('EMBEDDING_MODEL', 'text-embedding-3-small')
        
        # Model dimensions mapping
        self._dimensions = {
            'text-embedding-3-small': 1536,
            'text-embedding-3-large': 3072,
            'text-embedding-ada-002': 1536,
        }
    
    async def embed_text(self, text: str) -> np.ndarray:
        """Generate embedding for a single text."""
        try:
            if not text.strip():
                raise EmbeddingError("Cannot embed empty text")
            
            response = await self.client.embeddings.create(
                model=self.model,
                input=text.strip(),
                encoding_format="float"
            )
            
            if not response.data:
                raise EmbeddingError("No embedding data returned from OpenAI")
            
            embedding = np.array(response.data[0].embedding, dtype=np.float32)
            return embedding
            
        except Exception as e:
            raise EmbeddingError(f"Failed to generate embedding: {str(e)}")
    
    async def embed_batch(self, texts: List[str]) -> List[np.ndarray]:
        """Generate embeddings for multiple texts."""
        try:
            if not texts:
                return []
            
            # Filter out empty texts
            clean_texts = [text.strip() for text in texts if text.strip()]
            if not clean_texts:
                raise EmbeddingError("No valid texts to embed")
            
            # OpenAI has a limit on batch size, so we might need to chunk
            batch_size = 100  # Conservative batch size
            all_embeddings = []
            
            for i in range(0, len(clean_texts), batch_size):
                batch_texts = clean_texts[i:i + batch_size]
                
                response = await self.client.embeddings.create(
                    model=self.model,
                    input=batch_texts,
                    encoding_format="float"
                )
                
                if not response.data or len(response.data) != len(batch_texts):
                    raise EmbeddingError("Mismatch between input texts and returned embeddings")
                
                batch_embeddings = [
                    np.array(embedding.embedding, dtype=np.float32)
                    for embedding in response.data
                ]
                all_embeddings.extend(batch_embeddings)
            
            return all_embeddings
            
        except Exception as e:
            raise EmbeddingError(f"Failed to generate batch embeddings: {str(e)}")
    
    def get_dimension(self) -> int:
        """Return the dimension of embeddings produced by this client."""
        if self.model in self._dimensions:
            return self._dimensions[self.model]
        else:
            # Default dimension for unknown models
            print(f"Warning: Unknown model {self.model}, defaulting to 1536 dimensions")
            return 1536