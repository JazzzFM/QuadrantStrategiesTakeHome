"""Unit tests for domain entities."""

import pytest
import numpy as np
from app.domain.entities import Query, Chunk, Quote, Answer, SearchResult


class TestQuery:
    def test_query_creation(self):
        query = Query(text="What are the main concerns?")
        
        assert query.text == "What are the main concerns?"
        assert query.embedding is None
    
    def test_query_with_embedding(self):
        embedding = np.array([1.0, 2.0, 3.0])
        query = Query(text="Test query", embedding=embedding)
        
        assert query.text == "Test query"
        assert np.array_equal(query.embedding, embedding)


class TestChunk:
    def test_chunk_creation(self):
        chunk = Chunk(
            id="chunk_1",
            transcript_id="FG1",
            speaker="PARENT_A",
            timestamp="00:12:31",
            text="This is a test chunk."
        )
        
        assert chunk.id == "chunk_1"
        assert chunk.transcript_id == "FG1"
        assert chunk.speaker == "PARENT_A"
        assert chunk.timestamp == "00:12:31"
        assert chunk.text == "This is a test chunk."
        assert chunk.embedding is None
    
    def test_chunk_with_embedding(self):
        embedding = np.array([0.1, 0.2, 0.3])
        chunk = Chunk(
            id="chunk_1",
            transcript_id="FG1",
            speaker="PARENT_A",
            timestamp="00:12:31",
            text="This is a test chunk.",
            embedding=embedding
        )
        
        assert np.array_equal(chunk.embedding, embedding)
    
    def test_chunk_empty_timestamp(self):
        chunk = Chunk(
            id="chunk_1",
            transcript_id="FG1",
            speaker="PARENT_A",
            timestamp="",  # Empty timestamp
            text="This chunk has no timestamp."
        )
        
        assert chunk.timestamp == ""


class TestQuote:
    def test_quote_creation(self):
        quote = Quote(
            transcript_id="FG1",
            speaker="PARENT_A",
            timestamp="00:12:31",
            quotation="This is a direct quote."
        )
        
        assert quote.transcript_id == "FG1"
        assert quote.speaker == "PARENT_A"
        assert quote.timestamp == "00:12:31"
        assert quote.quotation == "This is a direct quote."
    
    def test_quote_truncation_on_creation(self):
        long_quote = "This is a very long quote that exceeds 250 characters. " * 10
        quote = Quote(
            transcript_id="FG1",
            speaker="PARENT_A",
            timestamp="00:12:31",
            quotation=long_quote
        )
        
        assert len(quote.quotation) == 250
        assert quote.quotation.endswith("...")
    
    def test_quote_no_truncation_needed(self):
        short_quote = "This is a short quote."
        quote = Quote(
            transcript_id="FG1",
            speaker="PARENT_A",
            timestamp="00:12:31",
            quotation=short_quote
        )
        
        assert quote.quotation == short_quote  # Should remain unchanged
    
    def test_quote_empty_timestamp(self):
        quote = Quote(
            transcript_id="FG1",
            speaker="PARENT_A",
            timestamp="",  # Empty timestamp
            quotation="Quote without timestamp."
        )
        
        assert quote.timestamp == ""


class TestAnswer:
    def test_answer_creation(self):
        quotes = [
            Quote("FG1", "PARENT_A", "00:01:00", "First quote."),
            Quote("FG1", "PARENT_B", "00:02:00", "Second quote.")
        ]
        meta = {"model": "gpt-4o-mini", "top_k": 5}
        
        answer = Answer(
            answer="This is the analysis of the focus group data.",
            quotes=quotes,
            meta=meta
        )
        
        assert answer.answer == "This is the analysis of the focus group data."
        assert len(answer.quotes) == 2
        assert answer.meta["model"] == "gpt-4o-mini"
        assert answer.meta["top_k"] == 5
    
    def test_answer_to_dict(self):
        quotes = [
            Quote("FG1", "PARENT_A", "00:01:00", "First quote."),
            Quote("FG2", "PARENT_B", "", "Second quote without timestamp.")
        ]
        meta = {"model": "test-model", "chunks_found": 3}
        
        answer = Answer(
            answer="Test analysis",
            quotes=quotes,
            meta=meta
        )
        
        result_dict = answer.to_dict()
        
        # Check structure
        assert "answer" in result_dict
        assert "quotes" in result_dict
        assert "meta" in result_dict
        
        # Check content
        assert result_dict["answer"] == "Test analysis"
        assert len(result_dict["quotes"]) == 2
        assert result_dict["meta"] == meta
        
        # Check quote format
        quote_dict = result_dict["quotes"][0]
        assert "transcript_id" in quote_dict
        assert "speaker" in quote_dict
        assert "timestamp" in quote_dict
        assert "quotation" in quote_dict
        
        assert quote_dict["transcript_id"] == "FG1"
        assert quote_dict["speaker"] == "PARENT_A"
        assert quote_dict["timestamp"] == "00:01:00"
        assert quote_dict["quotation"] == "First quote."
    
    def test_answer_empty_quotes(self):
        answer = Answer(
            answer="Analysis with no supporting quotes.",
            quotes=[],
            meta={"model": "test-model"}
        )
        
        result_dict = answer.to_dict()
        assert len(result_dict["quotes"]) == 0


class TestSearchResult:
    def test_search_result_creation(self):
        chunk = Chunk(
            id="chunk_1",
            transcript_id="FG1",
            speaker="PARENT_A", 
            timestamp="00:12:31",
            text="This is a test chunk."
        )
        
        search_result = SearchResult(chunk=chunk, score=0.85)
        
        assert search_result.chunk == chunk
        assert search_result.score == 0.85
    
    def test_search_result_comparison(self):
        chunk1 = Chunk("1", "FG1", "SPEAKER", "", "text1")
        chunk2 = Chunk("2", "FG1", "SPEAKER", "", "text2")
        
        result1 = SearchResult(chunk=chunk1, score=0.9)
        result2 = SearchResult(chunk=chunk2, score=0.7)
        
        # Higher scores should be considered "better" for sorting
        assert result1.score > result2.score