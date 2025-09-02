"""OpenSearch vector store implementation."""

import os
import json
from typing import List, Dict, Any
import numpy as np
from opensearchpy import OpenSearch
from opensearchpy.exceptions import RequestError, NotFoundError

from app.ports.vector_store import VectorStore
from app.domain.entities import Chunk, SearchResult
from app.domain.errors import IndexError, RetrievalError
from app.adapters.opensearch.auth import create_opensearch_client


class OpenSearchVectorStore(VectorStore):
    """OpenSearch implementation of VectorStore port."""
    
    def __init__(self):
        self.client: OpenSearch = create_opensearch_client()
        self.index_name = os.getenv('OPENSEARCH_INDEX', 'voltura_focus_groups')
    
    async def create_index(self, dimension: int) -> None:
        """Create a new k-NN vector index with specified dimension."""
        try:
            # Check if index already exists
            if await self.index_exists():
                print(f"Index {self.index_name} already exists, skipping creation")
                return
            
            index_mapping = {
                "settings": {
                    "index": {
                        "knn": True,
                        "knn.algo_param.ef_search": 100,
                    },
                    "number_of_shards": 1,
                    "number_of_replicas": 0
                },
                "mappings": {
                    "properties": {
                        "id": {"type": "keyword"},
                        "transcript_id": {"type": "keyword"},
                        "speaker": {"type": "keyword"},
                        "timestamp": {"type": "keyword"},
                        "text": {"type": "text"},
                        "embedding": {
                            "type": "knn_vector",
                            "dimension": dimension,
                            "method": {
                                "name": "hnsw",
                                "engine": "nmslib",
                                "space_type": "cosinesimil",
                                "parameters": {
                                    "ef_construction": 200,
                                    "m": 16
                                }
                            }
                        }
                    }
                }
            }
            
            response = self.client.indices.create(
                index=self.index_name,
                body=index_mapping
            )
            
            print(f"Created index {self.index_name}: {response}")
            
        except RequestError as e:
            if "resource_already_exists_exception" in str(e):
                print(f"Index {self.index_name} already exists")
            else:
                raise IndexError(f"Failed to create index: {str(e)}")
        except Exception as e:
            raise IndexError(f"Failed to create index: {str(e)}")
    
    async def upsert_chunks(self, chunks: List[Chunk]) -> None:
        """Insert or update chunks in the vector store."""
        try:
            if not chunks:
                return
            
            # Prepare bulk operations
            bulk_body = []
            
            for chunk in chunks:
                if chunk.embedding is None:
                    raise ValueError(f"Chunk {chunk.id} has no embedding")
                
                # Index operation
                bulk_body.append({
                    "index": {
                        "_index": self.index_name,
                        "_id": chunk.id
                    }
                })
                
                # Document data
                doc = {
                    "id": chunk.id,
                    "transcript_id": chunk.transcript_id,
                    "speaker": chunk.speaker,
                    "timestamp": chunk.timestamp,
                    "text": chunk.text,
                    "embedding": chunk.embedding.tolist()
                }
                bulk_body.append(doc)
            
            # Execute bulk operation
            response = self.client.bulk(
                body=bulk_body,
                refresh=True  # Make documents immediately searchable
            )
            
            # Check for errors
            if response.get("errors"):
                errors = []
                for item in response.get("items", []):
                    if "index" in item and "error" in item["index"]:
                        errors.append(item["index"]["error"])
                
                if errors:
                    raise RetrievalError(f"Bulk upsert errors: {errors}")
            
            print(f"Successfully upserted {len(chunks)} chunks")
            
        except Exception as e:
            raise RetrievalError(f"Failed to upsert chunks: {str(e)}")
    
    async def search(self, query_vector: np.ndarray, top_k: int = 10) -> List[SearchResult]:
        """Search for similar vectors and return results with scores."""
        try:
            search_body = {
                "size": top_k,
                "query": {
                    "knn": {
                        "embedding": {
                            "vector": query_vector.tolist(),
                            "k": top_k
                        }
                    }
                },
                "_source": {
                    "excludes": ["embedding"]  # Don't return embeddings in results
                }
            }
            
            response = self.client.search(
                index=self.index_name,
                body=search_body
            )
            
            results = []
            for hit in response["hits"]["hits"]:
                source = hit["_source"]
                score = hit["_score"]
                
                chunk = Chunk(
                    id=source["id"],
                    transcript_id=source["transcript_id"],
                    speaker=source["speaker"],
                    timestamp=source["timestamp"],
                    text=source["text"],
                    embedding=None  # Don't load embedding for search results
                )
                
                results.append(SearchResult(chunk=chunk, score=score))
            
            return results
            
        except NotFoundError:
            raise RetrievalError(f"Index {self.index_name} not found")
        except Exception as e:
            raise RetrievalError(f"Failed to search: {str(e)}")
    
    async def delete_index(self) -> None:
        """Delete the vector index."""
        try:
            if await self.index_exists():
                self.client.indices.delete(index=self.index_name)
                print(f"Deleted index {self.index_name}")
            else:
                print(f"Index {self.index_name} does not exist")
        except Exception as e:
            raise IndexError(f"Failed to delete index: {str(e)}")
    
    async def index_exists(self) -> bool:
        """Check if the index exists."""
        try:
            return self.client.indices.exists(index=self.index_name)
        except Exception as e:
            raise IndexError(f"Failed to check index existence: {str(e)}")
    
    def get_index_info(self) -> Dict[str, Any]:
        """Get information about the current index."""
        try:
            if not self.client.indices.exists(index=self.index_name):
                return {"exists": False}
            
            stats = self.client.indices.stats(index=self.index_name)
            mapping = self.client.indices.get_mapping(index=self.index_name)
            
            return {
                "exists": True,
                "document_count": stats["indices"][self.index_name]["total"]["docs"]["count"],
                "size_bytes": stats["indices"][self.index_name]["total"]["store"]["size_in_bytes"],
                "mapping": mapping[self.index_name]["mappings"]
            }
        except Exception as e:
            return {"exists": False, "error": str(e)}