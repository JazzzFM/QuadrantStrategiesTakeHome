"""OpenAI LLM client implementation."""

import os
import json
from typing import List, Dict, Any
from pathlib import Path
from openai import AsyncOpenAI

from app.ports.llm_client import LLMClient
from app.domain.entities import Chunk
from app.domain.errors import LLMError


class OpenAILLMClient(LLMClient):
    """OpenAI implementation of LLMClient port."""
    
    def __init__(self):
        api_key = os.getenv('OPENAI_API_KEY')
        if not api_key:
            raise ValueError("OPENAI_API_KEY environment variable is required")
        
        self.client = AsyncOpenAI(api_key=api_key)
        self.model = os.getenv('LLM_MODEL', 'gpt-4o-mini')
        self.system_prompt = self._load_system_prompt()
    
    def _load_system_prompt(self) -> str:
        """Load system prompt from file or use default."""
        prompt_file = os.getenv('SYSTEM_PROMPT_FILE', 'prompt_system.txt')
        
        # Try to find prompt file in project root
        project_root = Path(__file__).parent.parent.parent.parent
        prompt_path = project_root / prompt_file
        
        if prompt_path.exists():
            try:
                with open(prompt_path, 'r', encoding='utf-8') as f:
                    return f.read().strip()
            except Exception as e:
                print(f"Warning: Failed to load system prompt from {prompt_path}: {e}")
        
        # Fallback to default prompt
        return self._get_default_system_prompt()
    
    def _get_default_system_prompt(self) -> str:
        """Get default system prompt if file is not available."""
        return """You are an expert analyst of focus group transcripts for Voltura Motors, an electric vehicle company.

Your task is to analyze focus group transcript excerpts and provide insightful answers to questions about participant opinions, concerns, and preferences regarding electric vehicles.

CRITICAL REQUIREMENTS:
1. You MUST answer ONLY using the provided transcript chunks - never invent or assume information
2. If information is insufficient, clearly state so
3. Return a JSON object with exactly this structure:
   {
     "answer": "Your concise but analytical response (2-4 sentences)",
     "quotes": [
       {
         "transcript_id": "exact transcript ID from the data",
         "speaker": "exact speaker name from the data", 
         "timestamp": "exact timestamp from the data (or empty string)",
         "quotation": "exact verbatim quote, max 250 characters"
       }
     ]
   }

4. Include 2-6 direct quotes that best support your answer
5. Each quote must be verbatim from the provided text with exact attribution
6. Never invent speakers, timestamps, or quotations
7. If you can't find relevant quotes, use an empty quotes array
8. Focus on actionable insights about participant sentiments and motivations

Remember: Accuracy and verifiability are more important than having many quotes."""
    
    async def generate_answer(
        self,
        question: str,
        context_chunks: List[Chunk],
        max_quotes: int = 6
    ) -> Dict[str, Any]:
        """Generate an answer with quotes based on context chunks."""
        try:
            if not context_chunks:
                return {
                    "answer": "I don't have enough information to answer this question based on the available transcript data.",
                    "quotes": []
                }
            
            # Use loaded system prompt
            system_prompt = self.system_prompt
            
            # Create context from chunks
            context = self._format_context(context_chunks)
            
            # Create user prompt
            user_prompt = f"""Question: {question}

Context from focus group transcripts:
{context}

Please provide a JSON response with your analysis."""
            
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=0.1,  # Low temperature for consistency
                max_tokens=1500,
                response_format={"type": "json_object"}
            )
            
            if not response.choices:
                raise LLMError("No response choices returned from OpenAI")
            
            content = response.choices[0].message.content
            if not content:
                raise LLMError("Empty response content from OpenAI")
            
            # Parse JSON response
            try:
                result = json.loads(content)
            except json.JSONDecodeError as e:
                raise LLMError(f"Failed to parse JSON response: {str(e)}")
            
            # Validate response structure
            if "answer" not in result:
                raise LLMError("Response missing 'answer' field")
            
            if "quotes" not in result:
                result["quotes"] = []
            
            # Validate quotes structure
            validated_quotes = []
            for quote in result.get("quotes", []):
                if self._validate_quote(quote):
                    validated_quotes.append(quote)
            
            result["quotes"] = validated_quotes[:max_quotes]  # Limit quotes
            
            return result
            
        except Exception as e:
            raise LLMError(f"Failed to generate answer: {str(e)}")
    
    def get_model_name(self) -> str:
        """Return the name of the model being used."""
        return self.model
    
    
    def _format_context(self, chunks: List[Chunk]) -> str:
        """Format context chunks for the LLM prompt."""
        context_parts = []
        
        for i, chunk in enumerate(chunks):
            timestamp_part = f"[{chunk.timestamp}] " if chunk.timestamp else ""
            context_parts.append(
                f"--- Chunk {i+1} ---\n"
                f"Transcript: {chunk.transcript_id}\n"
                f"Content: {timestamp_part}{chunk.speaker}: {chunk.text}\n"
            )
        
        return "\n".join(context_parts)
    
    def _validate_quote(self, quote: Dict[str, Any]) -> bool:
        """Validate that a quote has the required fields."""
        required_fields = ["transcript_id", "speaker", "timestamp", "quotation"]
        
        for field in required_fields:
            if field not in quote:
                return False
            
            # Check that values are strings
            if not isinstance(quote[field], str):
                return False
        
        # Check quotation length
        if len(quote["quotation"]) > 250:
            quote["quotation"] = quote["quotation"][:247] + "..."
        
        return True