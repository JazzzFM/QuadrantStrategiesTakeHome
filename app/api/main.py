"""FastAPI application for the Voltura Motors RAG system."""

import os
import time
import uuid
from contextlib import asynccontextmanager
from typing import Dict, Any
from fastapi import FastAPI, HTTPException, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from dotenv import load_dotenv

# Load environment variables
load_dotenv(override=True)

from app.application.rag_service import RAGService
from app.adapters.opensearch.repository import OpenSearchVectorStore
from app.adapters.chroma.repository import ChromaVectorStore
from app.adapters.embeddings.openai_client import OpenAIEmbeddingClient
from app.adapters.embeddings.sentence_transformers_client import SentenceTransformersClient
from app.adapters.llm.openai_client import OpenAILLMClient
from app.adapters.llm.ollama_client import OllamaLLMClient
from app.api.models import QuestionRequest, AnswerResponse, HealthResponse, QuoteResponse
from app.domain.errors import RAGError
from app.utils.logging import logger, log_api_request, log_error
from app.utils.metrics import metrics, record_rag_metrics


# Global RAG service instance
rag_service: RAGService = None

# Rate limiting setup
limiter = Limiter(key_func=get_remote_address)

# Middleware for request logging
async def log_requests(request: Request, call_next):
    """Middleware to log all requests with timing."""
    request_id = str(uuid.uuid4())
    request.state.request_id = request_id
    
    start_time = time.time()
    
    try:
        response = await call_next(request)
        duration_ms = (time.time() - start_time) * 1000
        
        log_api_request(
            method=request.method,
            path=str(request.url.path),
            status_code=response.status_code,
            duration_ms=duration_ms,
            request_id=request_id,
            user_agent=request.headers.get("user-agent", ""),
            remote_addr=get_remote_address(request)
        )
        
        return response
    
    except Exception as e:
        duration_ms = (time.time() - start_time) * 1000
        
        log_error(e, {
            "method": request.method,
            "path": str(request.url.path),
            "duration_ms": duration_ms,
            "request_id": request_id
        })
        
        raise


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    global rag_service
    
    # Startup
    try:
        print("🚀 Initializing RAG service...")

        vector_store_name = os.getenv("VECTOR_STORE", "chroma").lower()
        if vector_store_name == "opensearch":
            vector_store = OpenSearchVectorStore()
        elif vector_store_name == "chroma":
            vector_store = ChromaVectorStore()
        else:
            raise ValueError(f"Unsupported vector store: {vector_store_name}")
        
        # Select embedding client based on configuration
        embedding_client_name = os.getenv("EMBEDDING_CLIENT", "openai").lower()
        if embedding_client_name == "sentence-transformers":
            embedding_client = SentenceTransformersClient()
        elif embedding_client_name == "openai":
            embedding_client = OpenAIEmbeddingClient()
        else:
            raise ValueError(f"Unsupported embedding client: {embedding_client_name}")
            
        # Select LLM client based on configuration
        llm_client_name = os.getenv("LLM_CLIENT", "openai").lower()
        if llm_client_name == "ollama":
            llm_client = OllamaLLMClient()
        elif llm_client_name == "openai":
            llm_client = OpenAILLMClient()
        else:
            raise ValueError(f"Unsupported LLM client: {llm_client_name}")
        
        rag_service = RAGService(
            vector_store=vector_store,
            embedding_client=embedding_client,
            llm_client=llm_client
        )
        
        print("✅ RAG service initialized successfully")
        
    except Exception as e:
        print(f"❌ Failed to initialize RAG service: {str(e)}")
        raise
    
    yield
    
    # Shutdown
    print("🛑 Shutting down RAG service...")


app = FastAPI(
    title="Voltura Motors Focus Group RAG API",
    description="Retrieval-Augmented Generation API for analyzing focus group transcripts",
    version="1.0.0",
    lifespan=lifespan
)

# Configure middleware
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# Add trusted host middleware for security
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=["localhost", "127.0.0.1", "*.voltura-motors.com"]
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],  # Add more origins as needed
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

# Add request logging middleware
app.middleware("http")(log_requests)


def get_rag_service() -> RAGService:
    """Dependency to get the RAG service."""
    if rag_service is None:
        raise HTTPException(status_code=503, detail="RAG service not initialized")
    return rag_service


@app.get("/health", response_model=HealthResponse)
async def health_check(service: RAGService = Depends(get_rag_service)):
    """Health check endpoint."""
    try:
        index_info = await service.get_index_info()
        
        return HealthResponse(
            status="healthy",
            version="1.0.0",
            index_info=index_info
        )
        
    except Exception as e:
        return HealthResponse(
            status="unhealthy",
            version="1.0.0",
            index_info={"error": str(e)}
        )


@app.post("/ask", response_model=AnswerResponse)
@limiter.limit("10/minute")  # Rate limit: 10 requests per minute per IP
async def ask_question(
    request: Request,
    question_request: QuestionRequest,
    service: RAGService = Depends(get_rag_service)
):
    """Ask a question and get an answer with supporting quotes."""
    start_time = time.time()
    request_id = getattr(request.state, 'request_id', str(uuid.uuid4()))
    
    try:
        logger.info(
            "Processing question request",
            request_id=request_id,
            question_length=len(question_request.question),
            question_preview=question_request.question[:50] + "..." if len(question_request.question) > 50 else question_request.question
        )
        
        answer = await service.ask_question(question_request.question)
        
        # Record metrics
        duration_ms = (time.time() - start_time) * 1000
        record_rag_metrics(
            question_length=len(question_request.question),
            chunks_found=answer.meta.get('chunks_found', 0),
            quotes_count=len(answer.quotes),
            total_duration_ms=duration_ms
        )
        
        # Convert quotes to response format
        quote_responses = []
        for quote in answer.quotes:
            quote_responses.append(QuoteResponse(
                transcript_id=quote.transcript_id,
                speaker=quote.speaker,
                timestamp=quote.timestamp,
                quotation=quote.quotation
            ))
        
        logger.info(
            "Question processed successfully",
            request_id=request_id,
            duration_ms=duration_ms,
            quotes_count=len(answer.quotes)
        )
        
        return AnswerResponse(
            answer=answer.answer,
            quotes=quote_responses,
            meta={**answer.meta, "request_id": request_id}
        )
        
    except RAGError as e:
        log_error(e, {"request_id": request_id, "question": question_request.question})
        raise HTTPException(status_code=500, detail=f"RAG processing error: {str(e)}")
    except Exception as e:
        log_error(e, {"request_id": request_id, "question": question_request.question})
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@app.get("/metrics")
async def get_metrics():
    """Get system metrics for monitoring."""
    return {
        "system_metrics": metrics.get_all_metrics(),
        "timestamp": time.time()
    }


@app.get("/")
async def root():
    """Root endpoint with API information."""
    return {
        "message": "Voltura Motors Focus Group RAG API",
        "version": "1.0.0",
        "endpoints": {
            "health": "/health",
            "ask": "/ask",
            "metrics": "/metrics",
            "docs": "/docs"
        }
    }


@app.exception_handler(RAGError)
async def rag_error_handler(request, exc: RAGError):
    """Custom error handler for RAG errors."""
    return JSONResponse(
        status_code=500,
        content={"detail": f"RAG Error: {str(exc)}"}
    )


@app.exception_handler(ValueError)
async def value_error_handler(request, exc: ValueError):
    """Custom error handler for value errors."""
    return JSONResponse(
        status_code=400,
        content={"detail": f"Invalid input: {str(exc)}"}
    )


if __name__ == "__main__":
    import uvicorn
    
    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "8000"))
    
    uvicorn.run(
        "app.api.main:app",
        host=host,
        port=port,
        reload=False
    )