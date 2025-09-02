"""Unit tests for text chunking utilities."""

import pytest
from app.utils.chunking import (
    split_into_sentences,
    create_chunks_with_overlap,
    chunk_transcript_entries
)
from app.domain.entities import Chunk


class TestSentenceSplitting:
    def test_split_basic_sentences(self):
        text = "This is sentence one. This is sentence two! Is this sentence three?"
        sentences = split_into_sentences(text)
        
        assert len(sentences) == 3
        assert sentences[0] == "This is sentence one"
        assert sentences[1] == "This is sentence two"
        assert sentences[2] == "Is this sentence three"
    
    def test_split_sentences_with_abbreviations(self):
        text = "Dr. Smith is here. He works at U.S. Corp. That's interesting."
        sentences = split_into_sentences(text)
        
        # This is a basic implementation, so it might not handle all abbreviations perfectly
        assert len(sentences) >= 2  # At least some splitting should occur
    
    def test_split_empty_text(self):
        sentences = split_into_sentences("")
        assert len(sentences) == 0
    
    def test_split_single_sentence(self):
        text = "This is just one sentence without punctuation"
        sentences = split_into_sentences(text)
        assert len(sentences) == 1
        assert sentences[0] == text


class TestChunksWithOverlap:
    def test_create_chunks_short_text(self):
        text = "Short text that fits in one chunk."
        base_chunk = Chunk(
            id="base",
            transcript_id="FG1", 
            speaker="SPEAKER",
            timestamp="00:01:00",
            text=text
        )
        
        chunks = create_chunks_with_overlap(text, chunk_size=100, overlap_size=20, base_chunk=base_chunk)
        
        assert len(chunks) == 1
        assert chunks[0].text == text
        assert chunks[0].id == "base_0"
        assert chunks[0].transcript_id == "FG1"
        assert chunks[0].speaker == "SPEAKER"
        assert chunks[0].timestamp == "00:01:00"
    
    def test_create_chunks_long_text(self):
        text = "This is sentence one. This is sentence two. This is sentence three. This is sentence four. This is sentence five."
        base_chunk = Chunk(
            id="base",
            transcript_id="FG1",
            speaker="SPEAKER", 
            timestamp="00:01:00",
            text=text
        )
        
        chunks = create_chunks_with_overlap(text, chunk_size=50, overlap_size=20, base_chunk=base_chunk)
        
        assert len(chunks) > 1
        
        # Check chunk IDs are sequential
        for i, chunk in enumerate(chunks):
            assert chunk.id == f"base_{i}"
            assert chunk.transcript_id == "FG1"
            assert chunk.speaker == "SPEAKER"
            assert chunk.timestamp == "00:01:00"
        
        # Check that chunks have reasonable length
        for chunk in chunks:
            assert len(chunk.text) <= 60  # Some tolerance for sentence boundaries
    
    def test_create_chunks_empty_text(self):
        base_chunk = Chunk(id="base", transcript_id="FG1", speaker="SPEAKER", timestamp="", text="")
        chunks = create_chunks_with_overlap("", chunk_size=100, overlap_size=20, base_chunk=base_chunk)
        
        assert len(chunks) == 0
    
    def test_create_chunks_zero_chunk_size(self):
        text = "Some text"
        base_chunk = Chunk(id="base", transcript_id="FG1", speaker="SPEAKER", timestamp="", text=text)
        chunks = create_chunks_with_overlap(text, chunk_size=0, overlap_size=20, base_chunk=base_chunk)
        
        assert len(chunks) == 0


class TestTranscriptEntryChunking:
    def test_chunk_single_entry(self):
        entries = [
            ("FG1", "00:01:00", "PARENT_A", "This is a short statement that should fit in one chunk.")
        ]
        
        chunks = chunk_transcript_entries(entries, chunk_size=100, overlap_size=20)
        
        assert len(chunks) == 1
        assert chunks[0].transcript_id == "FG1"
        assert chunks[0].speaker == "PARENT_A"
        assert chunks[0].timestamp == "00:01:00"
        assert chunks[0].text == "This is a short statement that should fit in one chunk."
        assert chunks[0].id == "FG1_PARENT_A_0_0"
    
    def test_chunk_multiple_entries(self):
        entries = [
            ("FG1", "00:01:00", "PARENT_A", "First statement from Parent A."),
            ("FG1", "00:02:00", "PARENT_B", "Response from Parent B."),
            ("FG1", "", "MODERATOR", "Question from moderator without timestamp.")
        ]
        
        chunks = chunk_transcript_entries(entries, chunk_size=100, overlap_size=20)
        
        assert len(chunks) == 3
        
        # Check that each entry produced a chunk
        transcript_ids = [chunk.transcript_id for chunk in chunks]
        speakers = [chunk.speaker for chunk in chunks] 
        timestamps = [chunk.timestamp for chunk in chunks]
        
        assert all(tid == "FG1" for tid in transcript_ids)
        assert "PARENT_A" in speakers
        assert "PARENT_B" in speakers
        assert "MODERATOR" in speakers
        assert "00:01:00" in timestamps
        assert "00:02:00" in timestamps
        assert "" in timestamps  # Empty timestamp
    
    def test_chunk_long_entry(self):
        long_text = " ".join([f"This is sentence number {i}." for i in range(20)])
        entries = [
            ("FG1", "00:01:00", "PARENT_A", long_text)
        ]
        
        chunks = chunk_transcript_entries(entries, chunk_size=100, overlap_size=20)
        
        # Should create multiple chunks for the long text
        assert len(chunks) > 1
        
        # All chunks should have same metadata
        for chunk in chunks:
            assert chunk.transcript_id == "FG1"
            assert chunk.speaker == "PARENT_A"
            assert chunk.timestamp == "00:01:00"
            assert chunk.id.startswith("FG1_PARENT_A_0_")
    
    def test_chunk_empty_entries(self):
        chunks = chunk_transcript_entries([], chunk_size=100, overlap_size=20)
        assert len(chunks) == 0