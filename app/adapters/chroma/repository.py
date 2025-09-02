"""ChromaDB vector store implementation."""

import os
from typing import List, Dict, Any
import numpy as np
import chromadb
from chromadb.utils import embedding_functions

from app.ports.vector_store import VectorStore
from app.domain.entities import Chunk, SearchResult
from app.domain.errors import IndexError, RetrievalError

class ChromaVectorStore(VectorStore):
    """ChromaDB implementation of VectorStore port."""

    def __init__(self):
        self.client = chromadb.PersistentClient(path="./chroma_db")
        self.collection_name = os.getenv('CHROMA_COLLECTION', 'voltura_focus_groups')
        self.collection = self.client.get_or_create_collection(self.collection_name)

    async def create_index(self, dimension: int) -> None:
        """ChromaDB creates collections automatically, so this is a no-op."""
        print(f"ChromaDB collection '{self.collection_name}' is ready.")

    async def upsert_chunks(self, chunks: List[Chunk]) -> None:
        """Insert or update chunks in the vector store."""
        try:
            if not chunks:
                return

            self.collection.add(
                ids=[chunk.id for chunk in chunks],
                embeddings=[chunk.embedding.tolist() for chunk in chunks],
                documents=[chunk.text for chunk in chunks],
                metadatas=[
                    {
                        "transcript_id": chunk.transcript_id,
                        "speaker": chunk.speaker,
                        "timestamp": chunk.timestamp,
                    }
                    for chunk in chunks
                ],
            )
            print(f"Successfully upserted {len(chunks)} chunks to ChromaDB")

        except Exception as e:
            raise RetrievalError(f"Failed to upsert chunks to ChromaDB: {str(e)}")

    async def search(self, query_vector: np.ndarray, top_k: int = 10) -> List[SearchResult]:
        """Search for similar vectors and return results with scores."""
        try:
            results = self.collection.query(
                query_embeddings=[query_vector.tolist()],
                n_results=top_k,
            )

            search_results = []
            for i, result_id in enumerate(results["ids"][0]):
                metadata = results["metadatas"][0][i]
                document = results["documents"][0][i]
                score = results["distances"][0][i]

                chunk = Chunk(
                    id=result_id,
                    transcript_id=metadata.get("transcript_id"),
                    speaker=metadata.get("speaker"),
                    timestamp=metadata.get("timestamp"),
                    text=document,
                )
                search_results.append(SearchResult(chunk=chunk, score=score))
            
            return search_results

        except Exception as e:
            raise RetrievalError(f"Failed to search in ChromaDB: {str(e)}")

    async def delete_index(self) -> None:
        """Delete the vector index."""
        try:
            self.client.delete_collection(name=self.collection_name)
            print(f"Deleted ChromaDB collection {self.collection_name}")
        except Exception as e:
            raise IndexError(f"Failed to delete ChromaDB collection: {str(e)}")

    async def index_exists(self) -> bool:
        """Check if the index exists."""
        try:
            return self.collection is not None
        except Exception as e:
            raise IndexError(f"Failed to check ChromaDB collection existence: {str(e)}")

    def get_index_info(self) -> Dict[str, Any]:
        """Get information about the current index."""
        try:
            count = self.collection.count()
            return {
                "exists": True,
                "document_count": count,
            }
        except Exception as e:
            return {"exists": False, "error": str(e)}
