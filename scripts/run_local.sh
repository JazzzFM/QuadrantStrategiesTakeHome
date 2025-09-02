#!/bin/bash

set -e  # Exit on any error

echo "🚀 Voltura Motors RAG System - One-Command Setup"
echo "=================================================="

# Check if Python 3.9+ is available
if ! command -v python3 &> /dev/null; then
    echo "❌ Python 3 is required but not installed"
    exit 1
fi

PYTHON_VERSION=$(python3 -c 'import sys; print(".".join(map(str, sys.version_info[:2])))')
REQUIRED_VERSION="3.9"

if ! python3 -c "import sys; exit(0 if sys.version_info >= (3, 9) else 1)" 2>/dev/null; then
    echo "❌ Python 3.9+ is required. You have Python $PYTHON_VERSION"
    exit 1
fi

echo "✅ Python $PYTHON_VERSION detected"

# Check if .env exists
if [ ! -f ".env" ]; then
    echo "❌ .env file not found. Please copy .env.example to .env and configure it"
    echo "   cp .env.example .env"
    echo "   # Then edit .env with your OpenSearch URL and OpenAI API key"
    exit 1
fi

echo "✅ .env file found"

# Create virtual environment if it doesn't exist
if [ ! -d ".venv" ]; then
    echo "📦 Creating virtual environment..."
    python3 -m venv .venv
fi

# Activate virtual environment
source .venv/bin/activate

echo "✅ Virtual environment activated"

# Upgrade pip
echo "📦 Upgrading pip..."
python -m pip install --upgrade pip

# Install requirements
echo "📦 Installing requirements..."
pip install -r requirements.txt

echo "✅ Requirements installed"

# Extract transcripts if needed
if [ ! -d "data/transcripts" ] || [ -z "$(ls -A data/transcripts 2>/dev/null)" ]; then
    echo "📄 Extracting transcripts from DOCX files..."
    python scripts/extract_docx.py
fi

echo "✅ Transcripts ready"

# Create OpenSearch index
echo "🔧 Creating OpenSearch index..."
python -m app.cli create-index

echo "✅ Index created"

# Load data
echo "📊 Loading transcript data..."
python -m app.cli load --data_dir data/transcripts

echo "✅ Data loaded"

# Check health before starting server
echo "🏥 Checking system health..."
python -c "
import asyncio
import os
from app.application.rag_service import RAGService
from app.adapters.opensearch.repository import OpenSearchVectorStore
from app.adapters.embeddings.openai_client import OpenAIEmbeddingClient
from app.adapters.llm.openai_client import OpenAILLMClient

async def health_check():
    try:
        vector_store = OpenSearchVectorStore()
        embedding_client = OpenAIEmbeddingClient()
        llm_client = OpenAILLMClient()
        
        rag_service = RAGService(vector_store, embedding_client, llm_client)
        info = await rag_service.get_index_info()
        
        if info.get('exists') and info.get('document_count', 0) > 0:
            print('✅ Health check passed - {} documents indexed'.format(info.get('document_count')))
            return True
        else:
            print('❌ Health check failed - no documents found')
            return False
    except Exception as e:
        print(f'❌ Health check failed: {str(e)}')
        return False

result = asyncio.run(health_check())
exit(0 if result else 1)
"

if [ $? -ne 0 ]; then
    echo "❌ Health check failed. Please check your configuration."
    exit 1
fi

# Start the API server
echo "🚀 Starting API server..."
echo "   API will be available at: http://127.0.0.1:8000"
echo "   Interactive docs at: http://127.0.0.1:8000/docs"
echo "   Press Ctrl+C to stop"
echo ""

# Start server with auto-reload disabled for production-like behavior
uvicorn app.api.main:app --host 127.0.0.1 --port 8000 --reload