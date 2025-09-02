"""Utilities for extracting quotations from text chunks."""

import re
from typing import List, Set
from app.domain.entities import Chunk, Quote


def extract_key_terms(query: str) -> Set[str]:
    """Extract key terms from a query for quote relevance matching."""
    # Simple keyword extraction - remove common stop words and get meaningful terms
    stop_words = {
        'the', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for', 
        'of', 'with', 'by', 'is', 'are', 'was', 'were', 'be', 'been', 'being',
        'have', 'has', 'had', 'do', 'does', 'did', 'will', 'would', 'could',
        'should', 'what', 'where', 'when', 'why', 'how', 'this', 'that', 'these', 'those'
    }
    
    # Extract words, convert to lowercase, remove punctuation
    words = re.findall(r'\b\w+\b', query.lower())
    key_terms = {word for word in words if word not in stop_words and len(word) > 2}
    
    return key_terms


def split_text_into_sentences(text: str) -> List[str]:
    """Split text into individual sentences."""
    # More robust sentence splitting
    sentences = re.split(r'[.!?]+(?:\s+|$)', text)
    
    clean_sentences = []
    for sentence in sentences:
        sentence = sentence.strip()
        if sentence and len(sentence) > 10:  # Filter very short fragments
            clean_sentences.append(sentence)
    
    return clean_sentences


def calculate_sentence_relevance(sentence: str, key_terms: Set[str]) -> float:
    """Calculate relevance score for a sentence based on key terms."""
    sentence_words = set(re.findall(r'\b\w+\b', sentence.lower()))
    
    if not key_terms or not sentence_words:
        return 0.0
    
    # Calculate term overlap
    overlap = len(key_terms.intersection(sentence_words))
    relevance = overlap / len(key_terms)
    
    return relevance


def extract_quotes_from_chunks(
    chunks: List[Chunk],
    query: str,
    max_quotes: int = 6,
    min_relevance: float = 0.1
) -> List[Quote]:
    """
    Extract relevant quotes from text chunks based on query terms.
    
    Args:
        chunks: List of text chunks to extract quotes from
        query: The original query to match against
        max_quotes: Maximum number of quotes to return
        min_relevance: Minimum relevance score for a quote to be included
        
    Returns:
        List of Quote objects with highest relevance scores
    """
    key_terms = extract_key_terms(query)
    
    if not key_terms:
        # If no key terms, extract first sentence from each chunk
        quotes = []
        for chunk in chunks[:max_quotes]:
            sentences = split_text_into_sentences(chunk.text)
            if sentences:
                quote_text = sentences[0]
                if len(quote_text) > 250:
                    quote_text = quote_text[:247] + "..."
                
                quote = Quote(
                    transcript_id=chunk.transcript_id,
                    speaker=chunk.speaker,
                    timestamp=chunk.timestamp,
                    quotation=quote_text
                )
                quotes.append(quote)
        return quotes
    
    # Score and collect relevant sentences
    scored_quotes = []
    
    for chunk in chunks:
        sentences = split_text_into_sentences(chunk.text)
        
        for sentence in sentences:
            relevance = calculate_sentence_relevance(sentence, key_terms)
            
            if relevance >= min_relevance:
                # Truncate if needed
                quote_text = sentence
                if len(quote_text) > 250:
                    quote_text = quote_text[:247] + "..."
                
                quote = Quote(
                    transcript_id=chunk.transcript_id,
                    speaker=chunk.speaker,
                    timestamp=chunk.timestamp,
                    quotation=quote_text
                )
                
                scored_quotes.append((quote, relevance))
    
    # Sort by relevance score (descending) and take top quotes
    scored_quotes.sort(key=lambda x: x[1], reverse=True)
    
    # Remove duplicates and limit results
    seen_quotes = set()
    final_quotes = []
    
    for quote, score in scored_quotes:
        # Simple deduplication based on quote text
        quote_key = quote.quotation.lower().strip()
        if quote_key not in seen_quotes and len(final_quotes) < max_quotes:
            seen_quotes.add(quote_key)
            final_quotes.append(quote)
    
    return final_quotes


def ensure_minimum_quotes(
    quotes: List[Quote],
    chunks: List[Chunk],
    min_quotes: int = 2
) -> List[Quote]:
    """
    Ensure we have at least min_quotes by adding quotes from top chunks if needed.
    """
    if len(quotes) >= min_quotes:
        return quotes
    
    # Add quotes from top chunks that aren't already quoted
    used_chunks = {(q.transcript_id, q.speaker, q.timestamp) for q in quotes}
    
    for chunk in chunks:
        if len(quotes) >= min_quotes:
            break
        
        chunk_key = (chunk.transcript_id, chunk.speaker, chunk.timestamp)
        if chunk_key not in used_chunks:
            sentences = split_text_into_sentences(chunk.text)
            if sentences:
                quote_text = sentences[0]
                if len(quote_text) > 250:
                    quote_text = quote_text[:247] + "..."
                
                quote = Quote(
                    transcript_id=chunk.transcript_id,
                    speaker=chunk.speaker,
                    timestamp=chunk.timestamp,
                    quotation=quote_text
                )
                quotes.append(quote)
                used_chunks.add(chunk_key)
    
    return quotes