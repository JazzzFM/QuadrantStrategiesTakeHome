"""Unit tests for quote extraction utilities."""

import pytest
from app.utils.quotes import (
    extract_key_terms,
    split_text_into_sentences,
    calculate_sentence_relevance,
    extract_quotes_from_chunks,
    ensure_minimum_quotes
)
from app.domain.entities import Chunk, Quote


class TestKeyTermExtraction:
    def test_extract_key_terms_basic(self):
        query = "What are the main concerns about electric vehicles?"
        terms = extract_key_terms(query)
        
        assert "main" in terms
        assert "concerns" in terms
        assert "electric" in terms
        assert "vehicles" in terms
        # Stop words should be excluded
        assert "the" not in terms
        assert "are" not in terms
        assert "about" not in terms
    
    def test_extract_key_terms_empty_query(self):
        terms = extract_key_terms("")
        assert len(terms) == 0
    
    def test_extract_key_terms_only_stop_words(self):
        query = "what is the and or but"
        terms = extract_key_terms(query)
        assert len(terms) == 0
    
    def test_extract_key_terms_with_punctuation(self):
        query = "How do families feel about range anxiety?"
        terms = extract_key_terms(query)
        
        assert "families" in terms
        assert "feel" in terms
        assert "range" in terms
        assert "anxiety" in terms


class TestSentenceSplitting:
    def test_split_text_basic(self):
        text = "This is the first sentence. This is the second sentence! Is this the third?"
        sentences = split_text_into_sentences(text)
        
        assert len(sentences) == 3
        assert sentences[0] == "This is the first sentence"
        assert sentences[1] == "This is the second sentence"
        assert sentences[2] == "Is this the third"
    
    def test_split_text_filters_short_sentences(self):
        text = "Long sentence here. Short. Another long sentence here."
        sentences = split_text_into_sentences(text)
        
        # Should filter out very short fragments
        assert "Short" not in sentences
        assert len(sentences) == 2
    
    def test_split_empty_text(self):
        sentences = split_text_into_sentences("")
        assert len(sentences) == 0


class TestSentenceRelevance:
    def test_calculate_relevance_perfect_match(self):
        sentence = "Electric vehicles have range anxiety issues"
        key_terms = {"electric", "vehicles", "range", "anxiety"}
        
        relevance = calculate_sentence_relevance(sentence, key_terms)
        assert relevance == 1.0  # All terms present
    
    def test_calculate_relevance_partial_match(self):
        sentence = "Electric vehicles are becoming popular"
        key_terms = {"electric", "vehicles", "range", "anxiety"}
        
        relevance = calculate_sentence_relevance(sentence, key_terms)
        assert relevance == 0.5  # 2 out of 4 terms present
    
    def test_calculate_relevance_no_match(self):
        sentence = "This is completely unrelated content"
        key_terms = {"electric", "vehicles", "range", "anxiety"}
        
        relevance = calculate_sentence_relevance(sentence, key_terms)
        assert relevance == 0.0
    
    def test_calculate_relevance_empty_terms(self):
        sentence = "Any sentence content here"
        key_terms = set()
        
        relevance = calculate_sentence_relevance(sentence, key_terms)
        assert relevance == 0.0


class TestQuoteExtraction:
    def create_sample_chunks(self):
        return [
            Chunk(
                id="chunk1",
                transcript_id="FG1",
                speaker="PARENT_A",
                timestamp="00:01:00",
                text="Electric vehicles have range anxiety issues. I worry about long trips with my family."
            ),
            Chunk(
                id="chunk2", 
                transcript_id="FG1",
                speaker="PARENT_B",
                timestamp="00:02:00",
                text="The charging infrastructure is not ready. We need more charging stations everywhere."
            ),
            Chunk(
                id="chunk3",
                transcript_id="FG2",
                speaker="MODERATOR",
                timestamp="00:03:00",
                text="What about the cost of electric vehicles? Are they affordable for average families?"
            )
        ]
    
    def test_extract_quotes_with_relevant_query(self):
        chunks = self.create_sample_chunks()
        query = "What are the main concerns about electric vehicles and range anxiety?"
        
        quotes = extract_quotes_from_chunks(chunks, query, max_quotes=3)
        
        assert len(quotes) > 0
        assert all(isinstance(quote, Quote) for quote in quotes)
        
        # Check that quotes have proper attribution
        for quote in quotes:
            assert quote.transcript_id in ["FG1", "FG2"]
            assert quote.speaker in ["PARENT_A", "PARENT_B", "MODERATOR"]
            assert len(quote.quotation) <= 250
    
    def test_extract_quotes_no_key_terms(self):
        chunks = self.create_sample_chunks()
        query = "what is the and"  # Only stop words
        
        quotes = extract_quotes_from_chunks(chunks, query, max_quotes=3)
        
        # Should extract first sentence from each chunk when no key terms
        assert len(quotes) == 3
        assert quotes[0].quotation == "Electric vehicles have range anxiety issues."
    
    def test_extract_quotes_respects_max_quotes(self):
        chunks = self.create_sample_chunks() * 3  # 9 chunks total
        query = "electric vehicles"
        
        quotes = extract_quotes_from_chunks(chunks, query, max_quotes=2)
        
        assert len(quotes) <= 2
    
    def test_extract_quotes_truncates_long_quotes(self):
        long_text = "This is a very long sentence " * 20  # Much longer than 250 chars
        chunks = [
            Chunk(
                id="chunk1",
                transcript_id="FG1",
                speaker="PARENT_A",
                timestamp="00:01:00",
                text=long_text
            )
        ]
        
        quotes = extract_quotes_from_chunks(chunks, "long sentence", max_quotes=1)
        
        assert len(quotes) == 1
        assert len(quotes[0].quotation) <= 250
        assert quotes[0].quotation.endswith("...")
    
    def test_extract_quotes_empty_chunks(self):
        quotes = extract_quotes_from_chunks([], "any query", max_quotes=5)
        assert len(quotes) == 0


class TestEnsureMinimumQuotes:
    def test_ensure_minimum_quotes_sufficient(self):
        quotes = [
            Quote("FG1", "PARENT_A", "00:01:00", "First quote"),
            Quote("FG1", "PARENT_B", "00:02:00", "Second quote"),
            Quote("FG2", "PARENT_C", "00:03:00", "Third quote")
        ]
        chunks = []  # Empty chunks since we have enough quotes
        
        result = ensure_minimum_quotes(quotes, chunks, min_quotes=2)
        
        assert len(result) == 3  # Should return original quotes unchanged
        assert result == quotes
    
    def test_ensure_minimum_quotes_insufficient(self):
        quotes = [
            Quote("FG1", "PARENT_A", "00:01:00", "Only one quote")
        ]
        chunks = [
            Chunk("chunk1", "FG1", "PARENT_B", "00:02:00", "Additional quote from different speaker."),
            Chunk("chunk2", "FG2", "PARENT_C", "00:03:00", "Another quote from different transcript.")
        ]
        
        result = ensure_minimum_quotes(quotes, chunks, min_quotes=2)
        
        assert len(result) >= 2
        assert result[0] == quotes[0]  # Original quote preserved
        # Additional quotes should be added from chunks
    
    def test_ensure_minimum_quotes_avoids_duplicates(self):
        quotes = [
            Quote("FG1", "PARENT_A", "00:01:00", "Existing quote")
        ]
        chunks = [
            Chunk("chunk1", "FG1", "PARENT_A", "00:01:00", "Existing quote"),  # Same as existing
            Chunk("chunk2", "FG1", "PARENT_B", "00:02:00", "Different quote from different speaker.")
        ]
        
        result = ensure_minimum_quotes(quotes, chunks, min_quotes=2)
        
        assert len(result) >= 2
        # Should not duplicate the existing quote from same speaker/timestamp
    
    def test_ensure_minimum_quotes_empty_inputs(self):
        result = ensure_minimum_quotes([], [], min_quotes=2)
        assert len(result) == 0