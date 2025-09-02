"""Domain entities for the Voltura Motors Focus Group RAG system."""

from dataclasses import dataclass
from typing import List, Optional
import numpy as np


@dataclass
class Query:
    """Represents a user query to the RAG system."""
    text: str
    embedding: Optional[np.ndarray] = None


@dataclass
class Chunk:
    """Represents a chunk of transcript text with metadata."""
    id: str
    transcript_id: str
    speaker: str
    timestamp: str  # Format: "HH:MM:SS" or empty string
    text: str
    embedding: Optional[np.ndarray] = None


@dataclass
class Quote:
    """Represents a direct quotation from a transcript with full attribution."""
    transcript_id: str
    speaker: str
    timestamp: str  # Format: "HH:MM:SS" or empty string
    quotation: str  # Direct quote, max 250 characters
    
    def __post_init__(self):
        """Validate quote length."""
        if len(self.quotation) > 250:
            self.quotation = self.quotation[:247] + "..."


@dataclass
class Answer:
    """Represents a complete RAG response with answer and supporting quotes."""
    answer: str
    quotes: List[Quote]
    meta: dict
    
    def to_dict(self) -> dict:
        """Convert to dictionary for JSON serialization."""
        return {
            "answer": self.answer,
            "quotes": [
                {
                    "transcript_id": quote.transcript_id,
                    "speaker": quote.speaker,
                    "timestamp": quote.timestamp,
                    "quotation": quote.quotation
                }
                for quote in self.quotes
            ],
            "meta": self.meta
        }


@dataclass 
class SearchResult:
    """Represents a search result with relevance score."""
    chunk: Chunk
    score: float