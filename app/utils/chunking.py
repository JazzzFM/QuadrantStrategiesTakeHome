"""Utilities for text chunking with sentence awareness and overlap."""

import re
from typing import List, Tuple
from app.domain.entities import Chunk
from app.domain.errors import ChunkingError


def split_into_sentences(text: str) -> List[str]:
    """Split text into sentences using regex patterns."""
    # Simple sentence boundary detection
    # Handles periods, exclamation marks, question marks followed by space/end
    sentence_endings = r'[.!?]+(?:\s+|$)'
    sentences = re.split(sentence_endings, text)
    
    # Clean up and filter empty sentences
    clean_sentences = []
    for sentence in sentences:
        sentence = sentence.strip()
        if sentence:
            clean_sentences.append(sentence)
    
    return clean_sentences


def create_chunks_with_overlap(
    text: str,
    chunk_size: int,
    overlap_size: int,
    base_chunk: Chunk
) -> List[Chunk]:
    """
    Create overlapping chunks from text with sentence awareness.
    
    Args:
        text: The text to chunk
        chunk_size: Maximum characters per chunk
        overlap_size: Number of characters to overlap between chunks
        base_chunk: Base chunk to copy metadata from
        
    Returns:
        List of chunks with overlapping content
    """
    try:
        if not text or chunk_size <= 0:
            return []
        
        if len(text) <= chunk_size:
            # Text fits in one chunk
            chunk = Chunk(
                id=f"{base_chunk.id}_0",
                transcript_id=base_chunk.transcript_id,
                speaker=base_chunk.speaker,
                timestamp=base_chunk.timestamp,
                text=text
            )
            return [chunk]
        
        sentences = split_into_sentences(text)
        if not sentences:
            return []
        
        chunks = []
        chunk_index = 0
        current_chunk_sentences = []
        current_length = 0
        
        i = 0
        while i < len(sentences):
            sentence = sentences[i]
            sentence_length = len(sentence)
            
            # Check if adding this sentence would exceed chunk size
            if (current_length + sentence_length + len(current_chunk_sentences)) > chunk_size and current_chunk_sentences:
                # Create chunk from current sentences
                chunk_text = '. '.join(current_chunk_sentences) + '.'
                chunk = Chunk(
                    id=f"{base_chunk.id}_{chunk_index}",
                    transcript_id=base_chunk.transcript_id,
                    speaker=base_chunk.speaker,
                    timestamp=base_chunk.timestamp,
                    text=chunk_text
                )
                chunks.append(chunk)
                chunk_index += 1
                
                # Calculate overlap for next chunk
                overlap_sentences = []
                overlap_length = 0
                
                # Work backwards to find sentences that fit in overlap
                for j in range(len(current_chunk_sentences) - 1, -1, -1):
                    sentence_text = current_chunk_sentences[j]
                    if overlap_length + len(sentence_text) + len(overlap_sentences) <= overlap_size:
                        overlap_sentences.insert(0, sentence_text)
                        overlap_length += len(sentence_text)
                    else:
                        break
                
                # Start next chunk with overlap sentences
                current_chunk_sentences = overlap_sentences
                current_length = overlap_length
                
            # Add current sentence
            current_chunk_sentences.append(sentence)
            current_length += sentence_length
            i += 1
        
        # Create final chunk if there are remaining sentences
        if current_chunk_sentences:
            chunk_text = '. '.join(current_chunk_sentences) + '.'
            chunk = Chunk(
                id=f"{base_chunk.id}_{chunk_index}",
                transcript_id=base_chunk.transcript_id,
                speaker=base_chunk.speaker,
                timestamp=base_chunk.timestamp,
                text=chunk_text
            )
            chunks.append(chunk)
        
        return chunks
        
    except Exception as e:
        raise ChunkingError(f"Failed to chunk text: {str(e)}")


def chunk_transcript_entries(
    entries: List[Tuple[str, str, str, str]],
    chunk_size: int,
    overlap_size: int
) -> List[Chunk]:
    """
    Chunk multiple transcript entries.
    
    Args:
        entries: List of (transcript_id, timestamp, speaker, text) tuples
        chunk_size: Maximum characters per chunk
        overlap_size: Characters to overlap between chunks
        
    Returns:
        List of chunks from all entries
    """
    all_chunks = []
    
    for entry_index, entry in enumerate(entries):
        transcript_id, timestamp, speaker, text = entry
        
        base_chunk = Chunk(
            id=f"{transcript_id}_{speaker}_{entry_index}",
            transcript_id=transcript_id,
            speaker=speaker,
            timestamp=timestamp,
            text=text
        )
        
        chunks = create_chunks_with_overlap(
            text=text,
            chunk_size=chunk_size,
            overlap_size=overlap_size,
            base_chunk=base_chunk
        )
        
        all_chunks.extend(chunks)
    
    return all_chunks