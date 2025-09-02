"""CLI entry point for the Voltura Motors RAG system."""

import asyncio
import os
import sys
from pathlib import Path
from typing import Optional
import typer
from dotenv import load_dotenv

# Load environment variables
load_dotenv(override=True)

# Add the project root to Python path for imports
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from app.application.rag_service import RAGService
from app.adapters.opensearch.repository import OpenSearchVectorStore
from app.adapters.chroma.repository import ChromaVectorStore
from app.adapters.embeddings.openai_client import OpenAIEmbeddingClient
from app.adapters.embeddings.sentence_transformers_client import SentenceTransformersClient
from app.adapters.llm.openai_client import OpenAILLMClient
from app.adapters.llm.ollama_client import OllamaLLMClient
from app.utils.parsers import parse_transcript_file
from app.utils.chunking import chunk_transcript_entries

app = typer.Typer(help="Voltura Motors Focus Group RAG CLI")


def create_rag_service() -> RAGService:
    """Create a RAG service with configured adapters."""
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
    
    return RAGService(
        vector_store=vector_store,
        embedding_client=embedding_client,
        llm_client=llm_client
    )


@app.command()
def create_index():
    """Create the OpenSearch vector index."""
    async def _create_index():
        try:
            rag_service = create_rag_service()
            await rag_service.create_index()
            print("✅ Vector index created successfully")
        except Exception as e:
            print(f"❌ Failed to create index: {str(e)}")
            sys.exit(1)
    
    asyncio.run(_create_index())


@app.command()
def delete_index():
    """Delete the OpenSearch vector index."""
    async def _delete_index():
        try:
            rag_service = create_rag_service()
            await rag_service.delete_index()
            print("✅ Vector index deleted successfully")
        except Exception as e:
            print(f"❌ Failed to delete index: {str(e)}")
            sys.exit(1)
    
    asyncio.run(_delete_index())


@app.command()
def index_info():
    """Get information about the current index."""
    async def _index_info():
        try:
            rag_service = create_rag_service()
            info = await rag_service.get_index_info()
            
            if info.get("exists"):
                print("📊 Index Information:")
                print(f"  - Document count: {info.get('document_count', 'Unknown')}")
                print(f"  - Size: {info.get('size_bytes', 'Unknown')} bytes")
                
                mapping = info.get('mapping', {})
                if 'properties' in mapping and 'embedding' in mapping['properties']:
                    dimension = mapping['properties']['embedding'].get('dimension', 'Unknown')
                    print(f"  - Vector dimension: {dimension}")
            else:
                print("❌ Index does not exist")
                if "error" in info:
                    print(f"  Error: {info['error']}")
                    
        except Exception as e:
            print(f"❌ Failed to get index info: {str(e)}")
            sys.exit(1)
    
    asyncio.run(_index_info())


@app.command()
def load(
    data_dir: str = typer.Option(..., help="Directory containing transcript files"),
    chunk_size: Optional[int] = typer.Option(None, help="Override chunk size"),
    chunk_overlap: Optional[int] = typer.Option(None, help="Override chunk overlap")
):
    """Load transcript files into the vector store."""
    async def _load():
        try:
            data_path = Path(data_dir)
            if not data_path.exists():
                print(f"❌ Data directory not found: {data_dir}")
                sys.exit(1)
            
            # Get configuration
            chunk_size_val = chunk_size or int(os.getenv('CHUNK_SIZE', '800'))
            chunk_overlap_val = chunk_overlap or int(os.getenv('CHUNK_OVERLAP', '150'))
            
            print(f"📁 Loading transcripts from: {data_dir}")
            print(f"⚙️  Chunk size: {chunk_size_val}, overlap: {chunk_overlap_val}")
            
            rag_service = create_rag_service()
            
            # Find all transcript files
            transcript_files = []
            for ext in ['*.txt', '*.md']:
                transcript_files.extend(data_path.glob(ext))
            
            if not transcript_files:
                print(f"❌ No transcript files found in {data_dir}")
                sys.exit(1)
            
            print(f"📄 Found {len(transcript_files)} transcript files")
            
            all_chunks = []
            
            for file_path in transcript_files:
                print(f"📖 Processing: {file_path.name}")
                
                try:
                    # Parse transcript file
                    entries = parse_transcript_file(str(file_path))
                    print(f"  - Parsed {len(entries)} entries")
                    
                    # Create chunks
                    chunks = chunk_transcript_entries(
                        entries=entries,
                        chunk_size=chunk_size_val,
                        overlap_size=chunk_overlap_val
                    )
                    print(f"  - Created {len(chunks)} chunks")
                    
                    all_chunks.extend(chunks)
                    
                except Exception as e:
                    print(f"  ❌ Error processing {file_path.name}: {str(e)}")
                    continue
            
            if not all_chunks:
                print("❌ No chunks created from transcript files")
                sys.exit(1)
            
            print(f"📊 Total chunks to load: {len(all_chunks)}")
            
            # Load into vector store
            print("🔄 Loading chunks into vector store...")
            await rag_service.load_documents(all_chunks)
            
            print("✅ Successfully loaded all transcripts")
            
        except Exception as e:
            print(f"❌ Failed to load transcripts: {str(e)}")
            sys.exit(1)
    
    asyncio.run(_load())


@app.command()
def ask(question: str = typer.Option(..., help="Question to ask")):
    """Ask a question and get an answer with quotes."""
    async def _ask():
        try:
            print(f"❓ Question: {question}")
            print("🔍 Searching for relevant information...")
            
            rag_service = create_rag_service()
            answer = await rag_service.ask_question(question)
            
            print("\n📝 Answer:")
            print(f"  {answer.answer}")
            
            print(f"\n📋 Supporting Quotes ({len(answer.quotes)}):")
            for i, quote in enumerate(answer.quotes, 1):
                timestamp_part = f"[{quote.timestamp}] " if quote.timestamp else ""
                print(f"  {i}. {timestamp_part}{quote.speaker} ({quote.transcript_id}):")
                print(f"     \"{quote.quotation}\"")
            
            print(f"\n📊 Metadata:")
            for key, value in answer.meta.items():
                print(f"  - {key}: {value}")
                
        except Exception as e:
            print(f"❌ Failed to process question: {str(e)}")
            sys.exit(1)
    
    asyncio.run(_ask())


if __name__ == "__main__":
    app()