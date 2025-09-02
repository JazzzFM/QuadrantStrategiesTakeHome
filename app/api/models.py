"""Pydantic models for the API."""

from typing import List, Dict, Any
from pydantic import BaseModel, Field


class QuestionRequest(BaseModel):
    """Request model for asking a question."""
    question: str = Field(..., description="The question to ask", min_length=1, max_length=1000)


class QuoteResponse(BaseModel):
    """Response model for a quote."""
    transcript_id: str = Field(..., description="ID of the source transcript")
    speaker: str = Field(..., description="Name of the speaker")
    timestamp: str = Field(..., description="Timestamp in HH:MM:SS format or empty string")
    quotation: str = Field(..., description="Direct quotation, max 250 characters")


class AnswerResponse(BaseModel):
    """Response model for an answer with quotes."""
    answer: str = Field(..., description="The generated answer")
    quotes: List[QuoteResponse] = Field(..., description="Supporting quotations")
    meta: Dict[str, Any] = Field(..., description="Metadata about the response")


class HealthResponse(BaseModel):
    """Health check response."""
    status: str = Field(..., description="Health status")
    version: str = Field(..., description="API version")
    index_info: Dict[str, Any] = Field(..., description="Vector index information")