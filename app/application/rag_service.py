"""RAG service that orchestrates the retrieval-augmented generation pipeline."""

import os
from typing import List, Optional
import numpy as np

from app.domain.entities import Query, Answer, Quote, Chunk
from app.domain.errors import RAGError, RetrievalError, EmbeddingError, LLMError
from app.ports.vector_store import VectorStore
from app.ports.embedding_client import EmbeddingClient
from app.ports.llm_client import LLMClient
from app.utils.rerank import mmr_rerank
from app.utils.quotes import extract_quotes_from_chunks, ensure_minimum_quotes


class RAGService:
    """Application service that orchestrates the RAG pipeline."""
    
    def __init__(
        self,
        vector_store: VectorStore,
        embedding_client: EmbeddingClient,
        llm_client: LLMClient
    ):
        self.vector_store = vector_store
        self.embedding_client = embedding_client
        self.llm_client = llm_client
        
        # Configuration from environment
        self.top_k = int(os.getenv('TOP_K', '6'))
        self.max_quotes = int(os.getenv('MAX_QUOTES', '6'))
    
    async def ask_question(self, question: str) -> Answer:
        """
        Process a question through the complete RAG pipeline.
        
        Args:
            question: The user's question
            
        Returns:
            Answer object with response and supporting quotes
        """
        try:
            # Step 1: Create query and embed it
            query = Query(text=question)
            query.embedding = await self.embedding_client.embed_text(question)
            
            # Step 2: Retrieve similar chunks from vector store
            search_results = await self.vector_store.search(
                query_vector=query.embedding,
                top_k=self.top_k
            )
            
            if not search_results:
                return Answer(
                    answer="I don't have any relevant information to answer this question.",
                    quotes=[],
                    meta={
                        "top_k": self.top_k,
                        "model": self.llm_client.get_model_name(),
                        "chunks_found": 0
                    }
                )
            
            # Step 3: Re-rank results using MMR for diversity
            reranked_results = mmr_rerank(
                search_results=search_results,
                query_embedding=query.embedding,
                lambda_param=0.5,  # Balance relevance and diversity
                top_k=self.top_k
            )
            
            # Step 4: Extract context chunks
            context_chunks = [result.chunk for result in reranked_results]
            
            # Step 5: Generate answer using LLM
            llm_response = await self.llm_client.generate_answer(
                question=question,
                context_chunks=context_chunks,
                max_quotes=self.max_quotes
            )
            
            # Step 6: Process quotes from LLM response
            quotes = []
            for quote_data in llm_response.get("quotes", []):
                quote = Quote(
                    transcript_id=quote_data.get("transcript_id", ""),
                    speaker=quote_data.get("speaker", ""),
                    timestamp=quote_data.get("timestamp", ""),
                    quotation=quote_data.get("quotation", "")
                )
                quotes.append(quote)
            
            # Step 7: Fallback quote extraction if LLM didn't provide enough quotes
            if len(quotes) < 2 and context_chunks:
                extracted_quotes = extract_quotes_from_chunks(
                    chunks=context_chunks,
                    query=question,
                    max_quotes=self.max_quotes
                )
                
                # Merge quotes, avoiding duplicates
                all_quotes = quotes.copy()
                existing_quotations = {q.quotation for q in quotes}
                
                for extracted_quote in extracted_quotes:
                    if extracted_quote.quotation not in existing_quotations:
                        all_quotes.append(extracted_quote)
                        if len(all_quotes) >= self.max_quotes:
                            break
                
                quotes = all_quotes
            
            # Step 8: Ensure minimum quotes when evidence exists
            quotes = ensure_minimum_quotes(
                quotes=quotes,
                chunks=context_chunks,
                min_quotes=2
            )
            
            # Step 9: Create final answer
            answer = Answer(
                answer=llm_response.get("answer", "Unable to generate response"),
                quotes=quotes[:self.max_quotes],
                meta={
                    "top_k": self.top_k,
                    "model": self.llm_client.get_model_name(),
                    "chunks_found": len(context_chunks),
                    "quotes_count": len(quotes)
                }
            )
            
            return answer
            
        except EmbeddingError as e:
            raise RAGError(f"Embedding failed: {str(e)}")
        except RetrievalError as e:
            raise RAGError(f"Retrieval failed: {str(e)}")
        except LLMError as e:
            raise RAGError(f"LLM generation failed: {str(e)}")
        except Exception as e:
            raise RAGError(f"RAG pipeline failed: {str(e)}")
    
    async def load_documents(
        self,
        chunks: List[Chunk]
    ) -> None:
        """
        Load document chunks into the vector store.
        
        Args:
            chunks: List of chunks to load
        """
        try:
            if not chunks:
                return
            
            # Generate embeddings for all chunks
            texts = [chunk.text for chunk in chunks]
            embeddings = await self.embedding_client.embed_batch(texts)
            
            if len(embeddings) != len(chunks):
                raise RAGError("Mismatch between chunks and embeddings")
            
            # Attach embeddings to chunks
            for chunk, embedding in zip(chunks, embeddings):
                chunk.embedding = embedding
            
            # Store in vector store
            await self.vector_store.upsert_chunks(chunks)
            
        except Exception as e:
            raise RAGError(f"Failed to load documents: {str(e)}")
    
    async def create_index(self) -> None:
        """Create the vector index if it doesn't exist."""
        try:
            if await self.vector_store.index_exists():
                print("Index already exists, skipping creation")
                return
            
            dimension = self.embedding_client.get_dimension()
            await self.vector_store.create_index(dimension)
            print(f"Created vector index with dimension {dimension}")
            
        except Exception as e:
            raise RAGError(f"Failed to create index: {str(e)}")
    
    async def delete_index(self) -> None:
        """Delete the vector index."""
        try:
            await self.vector_store.delete_index()
        except Exception as e:
            raise RAGError(f"Failed to delete index: {str(e)}")
    
    async def get_index_info(self) -> dict:
        """Get information about the current index."""
        try:
            if hasattr(self.vector_store, 'get_index_info'):
                return self.vector_store.get_index_info()
            else:
                exists = await self.vector_store.index_exists()
                return {"exists": exists}
        except Exception as e:
            return {"error": str(e)}