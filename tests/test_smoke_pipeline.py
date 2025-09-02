"""Smoke tests for the complete RAG pipeline."""

import pytest
import asyncio
import os
import tempfile
from pathlib import Path
from unittest.mock import AsyncMock, Mock
import numpy as np

from app.application.rag_service import RAGService
from app.domain.entities import Chunk, SearchResult, Answer, Quote
from app.ports.vector_store import VectorStore
from app.ports.embedding_client import EmbeddingClient  
from app.ports.llm_client import LLMClient
from app.utils.parsers import parse_transcript_file
from app.utils.chunking import chunk_transcript_entries


# Mock implementations for testing
class MockEmbeddingClient(EmbeddingClient):
    """Mock embedding client that returns predictable embeddings."""
    
    def __init__(self, dimension=384):
        self.dimension = dimension
    
    async def embed_text(self, text: str) -> np.ndarray:
        # Return a simple embedding based on text hash for consistency
        hash_val = hash(text) % 1000
        embedding = np.full(self.dimension, hash_val / 1000, dtype=np.float32)
        return embedding
    
    async def embed_batch(self, texts):
        embeddings = []
        for text in texts:
            embedding = await self.embed_text(text)
            embeddings.append(embedding)
        return embeddings
    
    def get_dimension(self) -> int:
        return self.dimension


class MockVectorStore(VectorStore):
    """Mock vector store that stores chunks in memory."""
    
    def __init__(self):
        self.chunks = {}
        self.index_exists_flag = False
        self.dimension = None
    
    async def create_index(self, dimension: int) -> None:
        self.dimension = dimension
        self.index_exists_flag = True
    
    async def upsert_chunks(self, chunks) -> None:
        for chunk in chunks:
            self.chunks[chunk.id] = chunk
    
    async def search(self, query_vector: np.ndarray, top_k: int = 10):
        if not self.chunks:
            return []
        
        # Simple similarity calculation for testing
        results = []
        for chunk in self.chunks.values():
            if chunk.embedding is not None:
                # Calculate similarity (using dot product for simplicity)
                similarity = np.dot(query_vector, chunk.embedding) / (
                    np.linalg.norm(query_vector) * np.linalg.norm(chunk.embedding)
                )
                results.append(SearchResult(chunk=chunk, score=float(similarity)))
        
        # Sort by score and return top_k
        results.sort(key=lambda x: x.score, reverse=True)
        return results[:top_k]
    
    async def delete_index(self) -> None:
        self.chunks.clear()
        self.index_exists_flag = False
    
    async def index_exists(self) -> bool:
        return self.index_exists_flag


class MockLLMClient(LLMClient):
    """Mock LLM client that returns structured test responses."""
    
    def __init__(self):
        self.model_name = "mock-llm"
    
    async def generate_answer(self, question: str, context_chunks, max_quotes: int = 6):
        # Generate a mock response with quotes from context
        quotes = []
        
        for i, chunk in enumerate(context_chunks[:max_quotes]):
            # Extract first sentence as quote
            sentences = chunk.text.split('.')
            if sentences and sentences[0].strip():
                quotation = sentences[0].strip()
                if len(quotation) > 250:
                    quotation = quotation[:247] + "..."
                
                quotes.append({
                    "transcript_id": chunk.transcript_id,
                    "speaker": chunk.speaker,
                    "timestamp": chunk.timestamp,
                    "quotation": quotation
                })
        
        return {
            "answer": f"Based on the analysis of {len(context_chunks)} transcript chunks, participants expressed various concerns about the topic.",
            "quotes": quotes
        }
    
    def get_model_name(self) -> str:
        return self.model_name


@pytest.fixture
def sample_transcript_content():
    """Sample transcript content for testing."""
    return """[00:01:00] PARENT_A: I'm really concerned about the range of electric vehicles. What if we run out of battery on a long trip?
[00:02:00] PARENT_B: The charging infrastructure is definitely not ready. We need more charging stations everywhere.
[00:03:00] MODERATOR: What about the cost? Are electric vehicles affordable for your family?
[00:04:00] PARENT_A: The upfront cost is too high, but I heard the maintenance is cheaper.
[00:05:00] PARENT_C: Safety is my main concern. How do electric cars perform in accidents?"""


@pytest.fixture
def rag_service():
    """Create a RAG service with mock components."""
    vector_store = MockVectorStore()
    embedding_client = MockEmbeddingClient()
    llm_client = MockLLMClient()
    
    return RAGService(vector_store, embedding_client, llm_client)


class TestRAGPipelineSmoke:
    """Smoke tests for the complete RAG pipeline."""
    
    def test_transcript_parsing_and_chunking(self, sample_transcript_content):
        """Test that transcript parsing and chunking work together."""
        # Create temporary file
        with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as f:
            f.write(sample_transcript_content)
            f.flush()
            
            try:
                # Parse transcript
                entries = parse_transcript_file(f.name)
                assert len(entries) == 5
                
                # Check parsing results
                assert entries[0][2] == "PARENT_A"  # speaker
                assert entries[0][1] == "00:01:00"  # timestamp
                assert "range of electric vehicles" in entries[0][3]  # text
                
                # Create chunks
                chunks = chunk_transcript_entries(entries, chunk_size=100, overlap_size=20)
                assert len(chunks) >= 5  # Should create at least one chunk per entry
                
                # Verify chunk properties
                for chunk in chunks:
                    assert chunk.transcript_id
                    assert chunk.speaker
                    assert chunk.text
                    assert len(chunk.text) > 0
                
            finally:
                os.unlink(f.name)
    
    @pytest.mark.asyncio
    async def test_complete_rag_pipeline(self, rag_service, sample_transcript_content):
        """Test the complete RAG pipeline from data loading to question answering."""
        
        # Step 1: Create index
        await rag_service.create_index()
        
        # Step 2: Parse and prepare data
        with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as f:
            f.write(sample_transcript_content)
            f.flush()
            
            try:
                entries = parse_transcript_file(f.name)
                chunks = chunk_transcript_entries(entries, chunk_size=200, overlap_size=50)
                
                # Step 3: Load documents
                await rag_service.load_documents(chunks)
                
                # Verify documents are loaded
                index_info = await rag_service.get_index_info()
                assert index_info.get("exists", False)
                
                # Step 4: Ask a question
                question = "What are the main concerns about electric vehicles?"
                answer = await rag_service.ask_question(question)
                
                # Verify response structure
                assert isinstance(answer, Answer)
                assert answer.answer
                assert isinstance(answer.quotes, list)
                assert isinstance(answer.meta, dict)
                
                # Verify minimum quotes requirement
                assert len(answer.quotes) >= 2, f"Expected at least 2 quotes, got {len(answer.quotes)}"
                
                # Verify quote structure
                for quote in answer.quotes:
                    assert isinstance(quote, Quote)
                    assert quote.transcript_id
                    assert quote.speaker
                    assert quote.quotation
                    assert len(quote.quotation) <= 250
                
                # Verify metadata
                assert "model" in answer.meta
                assert "chunks_found" in answer.meta
                
            finally:
                os.unlink(f.name)
    
    @pytest.mark.asyncio
    async def test_pipeline_handles_empty_data(self, rag_service):
        """Test that pipeline handles empty data gracefully."""
        
        await rag_service.create_index()
        
        # Ask question with no data loaded
        answer = await rag_service.ask_question("What are the concerns?")
        
        assert isinstance(answer, Answer)
        assert "don't have" in answer.answer.lower() or "no" in answer.answer.lower()
        assert len(answer.quotes) == 0
    
    @pytest.mark.asyncio  
    async def test_pipeline_handles_irrelevant_question(self, rag_service, sample_transcript_content):
        """Test pipeline behavior with irrelevant questions."""
        
        await rag_service.create_index()
        
        # Load some data
        with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as f:
            f.write(sample_transcript_content)
            f.flush()
            
            try:
                entries = parse_transcript_file(f.name)
                chunks = chunk_transcript_entries(entries, chunk_size=200, overlap_size=50)
                await rag_service.load_documents(chunks)
                
                # Ask completely irrelevant question
                answer = await rag_service.ask_question("What is the weather like in Paris?")
                
                assert isinstance(answer, Answer)
                # Should still return a response, even if it indicates lack of relevant info
                assert answer.answer
                
            finally:
                os.unlink(f.name)
    
    @pytest.mark.asyncio
    async def test_pipeline_performance_with_multiple_chunks(self, rag_service):
        """Test pipeline with larger dataset."""
        
        await rag_service.create_index()
        
        # Create multiple chunks with different content
        chunks = []
        topics = [
            "range anxiety and charging concerns",
            "cost and affordability issues", 
            "safety and reliability worries",
            "environmental benefits discussion",
            "charging infrastructure problems"
        ]
        
        for i, topic in enumerate(topics):
            for j in range(3):  # 3 chunks per topic
                chunk = Chunk(
                    id=f"chunk_{i}_{j}",
                    transcript_id=f"FG{i+1}",
                    speaker=f"PARTICIPANT_{chr(65+j)}",
                    timestamp=f"00:0{i}:{j*10:02d}",
                    text=f"This is a statement about {topic}. " * 3
                )
                chunks.append(chunk)
        
        # Load all chunks
        await rag_service.load_documents(chunks)
        
        # Ask questions about different topics
        questions = [
            "What concerns do participants have about range?",
            "How do people feel about the cost?",
            "Are there safety concerns mentioned?"
        ]
        
        for question in questions:
            answer = await rag_service.ask_question(question)
            
            assert isinstance(answer, Answer)
            assert answer.answer
            assert len(answer.quotes) >= 2  # Should find relevant quotes
            
            # Verify quote attribution
            for quote in answer.quotes:
                assert quote.transcript_id.startswith("FG")
                assert quote.speaker.startswith("PARTICIPANT_")


@pytest.mark.asyncio
async def test_index_operations(rag_service):
    """Test index creation and deletion operations."""
    
    # Initially index should not exist
    assert not await rag_service.vector_store.index_exists()
    
    # Create index
    await rag_service.create_index()
    assert await rag_service.vector_store.index_exists()
    
    # Delete index
    await rag_service.delete_index()
    assert not await rag_service.vector_store.index_exists()