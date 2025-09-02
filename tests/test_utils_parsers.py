"""Unit tests for transcript parsing utilities."""

import pytest
from pathlib import Path
import tempfile
import os

from app.utils.parsers import (
    extract_transcript_id,
    parse_transcript_line,
    normalize_speaker,
    parse_transcript_file,
    create_chunk_from_parsed_entry
)
from app.domain.entities import Chunk


class TestTranscriptIdExtraction:
    def test_extract_id_with_underscore(self):
        assert extract_transcript_id("FG1_family_ev.txt") == "FG1"
    
    def test_extract_id_without_underscore(self):
        assert extract_transcript_id("MAGA.txt") == "MAGA"
    
    def test_extract_id_with_path(self):
        assert extract_transcript_id("/path/to/FG2_liberals.txt") == "FG2"
    
    def test_extract_id_no_extension(self):
        assert extract_transcript_id("FG3_moms") == "FG3"


class TestSpeakerNormalization:
    def test_normalize_standard_speakers(self):
        assert normalize_speaker("Parent A") == "PARENT_A"
        assert normalize_speaker("Mom B") == "MOM_B"
        assert normalize_speaker("Moderator") == "MODERATOR"
    
    def test_normalize_case_insensitive(self):
        assert normalize_speaker("parent a") == "PARENT_A"
        assert normalize_speaker("PARENT A") == "PARENT_A"
    
    def test_normalize_with_spaces(self):
        assert normalize_speaker("Participant C") == "PARTICIPANT_C"
    
    def test_normalize_unknown_speaker(self):
        assert normalize_speaker("Unknown Speaker") == "UNKNOWN_SPEAKER"
        assert normalize_speaker("John Doe") == "JOHN_DOE"


class TestTranscriptLineParsing:
    def test_parse_line_with_timestamp_and_speaker(self):
        line = "[00:12:31] PARENT_A: We felt safer with the electric vehicle."
        timestamp, speaker, text = parse_transcript_line(line)
        
        assert timestamp == "00:12:31"
        assert speaker == "PARENT_A"
        assert text == "We felt safer with the electric vehicle."
    
    def test_parse_line_without_timestamp(self):
        line = "PARENT_B: I worry about long trips with kids."
        timestamp, speaker, text = parse_transcript_line(line)
        
        assert timestamp == ""
        assert speaker == "PARENT_B"
        assert text == "I worry about long trips with kids."
    
    def test_parse_line_speaker_normalization(self):
        line = "Parent A: This is a test statement."
        timestamp, speaker, text = parse_transcript_line(line)
        
        assert timestamp == ""
        assert speaker == "PARENT_A"
        assert text == "This is a test statement."
    
    def test_parse_line_continuation_text(self):
        line = "This is continuation text without speaker."
        timestamp, speaker, text = parse_transcript_line(line)
        
        assert timestamp is None
        assert speaker is None
        assert text == "This is continuation text without speaker."
    
    def test_parse_empty_line(self):
        line = ""
        timestamp, speaker, text = parse_transcript_line(line)
        
        assert timestamp is None
        assert speaker is None
        assert text == ""
    
    def test_parse_line_malformed_timestamp(self):
        line = "[25:75:99] SPEAKER: Bad timestamp format."
        timestamp, speaker, text = parse_transcript_line(line)
        
        # Should still parse if it matches the pattern
        assert timestamp == "25:75:99"
        assert speaker == "SPEAKER"
        assert text == "Bad timestamp format."


class TestTranscriptFileParsing:
    def test_parse_transcript_file_basic(self):
        content = """[00:01:00] PARENT_A: First statement.
[00:02:00] PARENT_B: Second statement.
PARENT_A: Continuation without timestamp.
"""
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as f:
            f.write(content)
            f.flush()
            
            try:
                entries = parse_transcript_file(f.name)
                
                assert len(entries) == 3
                
                # First entry
                assert entries[0][0] == Path(f.name).stem  # transcript_id
                assert entries[0][1] == "00:01:00"  # timestamp
                assert entries[0][2] == "PARENT_A"  # speaker
                assert entries[0][3] == "First statement."  # text
                
                # Second entry
                assert entries[1][1] == "00:02:00"
                assert entries[1][2] == "PARENT_B"
                assert entries[1][3] == "Second statement."
                
                # Third entry (no timestamp)
                assert entries[2][1] == ""
                assert entries[2][2] == "PARENT_A"
                assert entries[2][3] == "Continuation without timestamp."
                
            finally:
                os.unlink(f.name)
    
    def test_parse_nonexistent_file(self):
        with pytest.raises(Exception):  # Should raise ParseError but we'll catch any exception
            parse_transcript_file("/nonexistent/file.txt")
    
    def test_parse_file_with_continuation_lines(self):
        content = """[00:01:00] PARENT_A: This is the first part.
This is a continuation of the first statement.
[00:02:00] PARENT_B: This is a new statement.
Another continuation line.
"""
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as f:
            f.write(content)
            f.flush()
            
            try:
                entries = parse_transcript_file(f.name)
                
                assert len(entries) == 2
                
                # First entry should include continuation
                assert "This is the first part. This is a continuation" in entries[0][3]
                
                # Second entry should include its continuation  
                assert "This is a new statement. Another continuation line." in entries[1][3]
                
            finally:
                os.unlink(f.name)


class TestChunkCreation:
    def test_create_chunk_from_parsed_entry(self):
        entry = ("FG1", "00:12:31", "PARENT_A", "This is a test statement.")
        chunk_id = "test_chunk_1"
        
        chunk = create_chunk_from_parsed_entry(entry, chunk_id)
        
        assert isinstance(chunk, Chunk)
        assert chunk.id == "test_chunk_1"
        assert chunk.transcript_id == "FG1"
        assert chunk.speaker == "PARENT_A"
        assert chunk.timestamp == "00:12:31"
        assert chunk.text == "This is a test statement."
        assert chunk.embedding is None  # Should be None initially