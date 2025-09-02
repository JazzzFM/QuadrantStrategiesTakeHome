"""Ollama LLM client implementation."""

import os
import json
import httpx
from typing import Dict, Any, Optional
import asyncio

from app.ports.llm_client import LLMClient
from app.domain.entities import Query, Answer, Quote
from app.domain.errors import LLMError


class OllamaLLMClient(LLMClient):
    """Ollama local LLM implementation of LLMClient port."""
    
    def __init__(self, base_url: str = None, model: str = None):
        self.base_url = base_url or os.getenv('OLLAMA_BASE_URL', 'http://localhost:11434')
        self.model = model or os.getenv('LLM_MODEL', 'llama3.2:3b')
        self.timeout = 120.0
        
    async def generate_answer(self, question: str, context_chunks: list, max_quotes: int = 6) -> dict:
        """Generate an answer using Ollama."""
        try:
            # Build context from chunks
            context_text = "\n\n".join([
                f"[{chunk.transcript_id}|{chunk.speaker}|{chunk.timestamp}] {chunk.text}"
                for chunk in context_chunks
            ])
            
            # Create the prompt
            system_prompt = """You are a helpful assistant that analyzes focus group transcripts. 
You must ONLY use information from the provided transcript chunks to answer questions.
Always include direct quotes with proper attribution in your response.
Format your response as JSON with 'answer' and 'quotes' fields.
Each quote should have: transcript_id, speaker, timestamp, and quotation (max 250 chars).
Never invent information not present in the transcripts."""

            user_prompt = f"""Question: {question}

Context from transcripts:
{context_text}

Provide a comprehensive answer based ONLY on the transcript information above. Include relevant quotes."""

            # Make request to Ollama
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    f"{self.base_url}/api/generate",
                    json={
                        "model": self.model,
                        "prompt": f"{system_prompt}\n\n{user_prompt}",
                        "stream": False,
                        "options": {
                            "temperature": 0.1,  # Low temperature for more consistent responses
                            "top_p": 0.9,
                            "max_tokens": 1000
                        }
                    }
                )
                
                if response.status_code != 200:
                    raise LLMError(f"Ollama API error: {response.status_code} - {response.text}")
                
                result = response.json()
                generated_text = result.get('response', '')
                
                if not generated_text.strip():
                    raise LLMError("Ollama returned empty response")
                
                # Try to parse as JSON, fallback to text parsing
                try:
                    parsed_response = json.loads(generated_text)
                    answer_text = parsed_response.get('answer', generated_text)
                    quotes_data = parsed_response.get('quotes', [])
                except json.JSONDecodeError:
                    # Fallback: extract answer and try to find quotes
                    answer_text = generated_text
                    quotes_data = self._extract_quotes_from_text(generated_text, context_chunks)
                
                # Convert quotes to dict format
                quotes = []
                for quote_data in quotes_data:
                    if isinstance(quote_data, dict):
                        quote_dict = {
                            'transcript_id': quote_data.get('transcript_id', ''),
                            'speaker': quote_data.get('speaker', ''),
                            'timestamp': quote_data.get('timestamp', ''),
                            'quotation': quote_data.get('quotation', '')[:250]  # Limit length
                        }
                        quotes.append(quote_dict)
                
                # If no quotes parsed, extract some from context
                if not quotes and context_chunks:
                    quotes = self._create_fallback_quotes_dict(context_chunks[:min(max_quotes, 3)])
                
                return {
                    "answer": answer_text,
                    "quotes": quotes,
                    "meta": {
                        "model": self.model,
                        "chunks_used": len(context_chunks),
                        "source": "ollama"
                    }
                }
                
        except httpx.TimeoutException:
            raise LLMError(f"Ollama request timeout after {self.timeout}s")
        except httpx.RequestError as e:
            raise LLMError(f"Ollama connection error: {str(e)}")
        except Exception as e:
            raise LLMError(f"Ollama generation failed: {str(e)}")
    
    def _extract_quotes_from_text(self, text: str, context_chunks: list) -> list:
        """Extract quotes from generated text (fallback method)."""
        quotes = []
        for chunk in context_chunks[:3]:  # Use first 3 chunks as quotes
            # Extract first sentence as quote
            sentences = chunk.text.split('.')
            if sentences and sentences[0].strip():
                quotation = sentences[0].strip()[:250]
                quotes.append({
                    'transcript_id': chunk.transcript_id,
                    'speaker': chunk.speaker,
                    'timestamp': chunk.timestamp,
                    'quotation': quotation
                })
        return quotes
    
    def _create_fallback_quotes_dict(self, chunks: list) -> list:
        """Create fallback quotes from chunks as dict format."""
        quotes = []
        for chunk in chunks:
            # Use first sentence or first 200 chars
            text = chunk.text.strip()
            if '.' in text:
                quotation = text.split('.')[0].strip()
            else:
                quotation = text[:200].strip()
            
            if quotation:
                quote_dict = {
                    'transcript_id': chunk.transcript_id,
                    'speaker': chunk.speaker,
                    'timestamp': chunk.timestamp,
                    'quotation': quotation
                }
                quotes.append(quote_dict)
        
        return quotes
    
    async def test_connection(self) -> bool:
        """Test if Ollama is available."""
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(f"{self.base_url}/api/tags")
                return response.status_code == 200
        except:
            return False
    
    def get_model_name(self) -> str:
        """Return the model name being used."""
        return self.model