"""Sentence Transformers embeddings client implementation."""

import os
from typing import List
import numpy as np

try:
    from sentence_transformers import SentenceTransformer
    SENTENCE_TRANSFORMERS_AVAILABLE = True
except ImportError:
    SENTENCE_TRANSFORMERS_AVAILABLE = False

from app.ports.embedding_client import EmbeddingClient
from app.domain.errors import EmbeddingError


class SentenceTransformersClient(EmbeddingClient):
    """Sentence Transformers implementation of EmbeddingClient port."""
    
    def __init__(self, model_name: str = None):
        if not SENTENCE_TRANSFORMERS_AVAILABLE:
            raise EmbeddingError(
                "sentence-transformers is not installed. "
                "Install it with: pip install sentence-transformers"
            )
        
        self.model_name = model_name or os.getenv('EMBEDDING_MODEL', 'all-MiniLM-L6-v2')
        
        try:
            self.model = SentenceTransformer(self.model_name)
        except Exception as e:
            raise EmbeddingError(f"Failed to load model {self.model_name}: {str(e)}")
    
    async def embed_text(self, text: str) -> np.ndarray:
        """Generate embedding for a single text."""
        try:
            if not text.strip():
                raise EmbeddingError("Cannot embed empty text")
            
            # sentence-transformers encode method is synchronous
            embedding = self.model.encode(text.strip(), convert_to_numpy=True)
            return embedding.astype(np.float32)
            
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
            
            # sentence-transformers can handle batches efficiently
            embeddings = self.model.encode(
                clean_texts, 
                convert_to_numpy=True,
                show_progress_bar=False
            )
            
            # Convert to list of individual arrays
            return [embedding.astype(np.float32) for embedding in embeddings]
            
        except Exception as e:
            raise EmbeddingError(f"Failed to generate batch embeddings: {str(e)}")
    
    def get_dimension(self) -> int:
        """Return the dimension of embeddings produced by this client."""
        try:
            # Get dimension from model
            return self.model.get_sentence_embedding_dimension()
        except Exception:
            # Fallback dimensions for common models
            model_dimensions = {
                'all-MiniLM-L6-v2': 384,
                'all-mpnet-base-v2': 768,
                'all-MiniLM-L12-v2': 384,
                'paraphrase-MiniLM-L6-v2': 384,
            }
            
            if self.model_name in model_dimensions:
                return model_dimensions[self.model_name]
            else:
                print(f"Warning: Cannot determine dimension for {self.model_name}, defaulting to 384")
                return 384