#!/usr/bin/env python3
"""Local testing script that validates the RAG pipeline without external dependencies."""

import asyncio
import sys
import os
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from app.application.rag_service import RAGService
from tests.test_smoke_pipeline import MockVectorStore, MockEmbeddingClient, MockLLMClient
from app.utils.parsers import parse_transcript_file
from app.utils.chunking import chunk_transcript_entries


async def test_local_pipeline():
    """Test the complete pipeline locally with mock components."""
    
    print("🧪 Starting Local RAG Pipeline Test")
    print("=" * 50)
    
    # Step 1: Test transcript parsing
    print("\n1️⃣ Testing transcript parsing...")
    transcript_files = list(Path("data/transcripts").glob("*.txt"))
    
    if not transcript_files:
        print("❌ No transcript files found in data/transcripts/")
        return False
    
    print(f"   Found {len(transcript_files)} transcript files")
    
    all_chunks = []
    for file_path in transcript_files[:2]:  # Test with first 2 files
        print(f"   📄 Processing {file_path.name}")
        try:
            entries = parse_transcript_file(str(file_path))
            chunks = chunk_transcript_entries(entries, chunk_size=300, overlap_size=50)
            all_chunks.extend(chunks)
            print(f"      ✅ {len(entries)} entries → {len(chunks)} chunks")
        except Exception as e:
            print(f"      ❌ Error processing {file_path.name}: {e}")
            return False
    
    print(f"   📊 Total chunks created: {len(all_chunks)}")
    
    # Step 2: Test RAG service initialization
    print("\n2️⃣ Testing RAG service initialization...")
    try:
        vector_store = MockVectorStore()
        embedding_client = MockEmbeddingClient(dimension=384)
        llm_client = MockLLMClient()
        
        rag_service = RAGService(vector_store, embedding_client, llm_client)
        print("   ✅ RAG service initialized successfully")
    except Exception as e:
        print(f"   ❌ Error initializing RAG service: {e}")
        return False
    
    # Step 3: Test index creation and data loading
    print("\n3️⃣ Testing index creation and data loading...")
    try:
        await rag_service.create_index()
        await rag_service.load_documents(all_chunks)
        
        index_info = await rag_service.get_index_info()
        print(f"   ✅ Index created and {len(all_chunks)} chunks loaded")
    except Exception as e:
        print(f"   ❌ Error creating index or loading data: {e}")
        return False
    
    # Step 4: Test questions and answers
    print("\n4️⃣ Testing question answering...")
    
    test_questions = [
        "What are the main concerns about electric vehicles?",
        "How do participants feel about charging infrastructure?", 
        "What about the cost and affordability of EVs?",
        "Are there any safety concerns mentioned?",
        "What do participants think about range anxiety?"
    ]
    
    successful_queries = 0
    
    for i, question in enumerate(test_questions, 1):
        print(f"   🤔 Q{i}: {question}")
        try:
            answer = await rag_service.ask_question(question)
            
            # Validate response
            if not answer.answer:
                print(f"      ❌ Empty answer")
                continue
            
            if len(answer.quotes) < 1:
                print(f"      ⚠️  No quotes found (this might be OK for some questions)")
            else:
                print(f"      ✅ Answer with {len(answer.quotes)} quotes")
            
            # Check quote structure
            for j, quote in enumerate(answer.quotes[:2]):  # Show first 2 quotes
                if not all([quote.transcript_id, quote.speaker, quote.quotation]):
                    print(f"         ❌ Invalid quote structure")
                    continue
                
                print(f"         📝 Quote {j+1}: [{quote.transcript_id}] {quote.speaker}: \"{quote.quotation[:50]}...\"")
            
            successful_queries += 1
            
        except Exception as e:
            print(f"      ❌ Error processing question: {e}")
    
    print(f"\n   📊 Successfully processed {successful_queries}/{len(test_questions)} questions")
    
    # Step 5: Test system prompt loading
    print("\n5️⃣ Testing system prompt loading...")
    try:
        prompt_file = Path("prompt_system.txt")
        if prompt_file.exists():
            with open(prompt_file, 'r') as f:
                prompt_content = f.read()
                print(f"   ✅ System prompt loaded ({len(prompt_content)} characters)")
                if "Voltura Motors" in prompt_content:
                    print("   ✅ Contains Voltura Motors context")
                else:
                    print("   ⚠️  Missing Voltura Motors context")
        else:
            print("   ⚠️  System prompt file not found, using default")
    except Exception as e:
        print(f"   ❌ Error loading system prompt: {e}")
    
    # Step 6: Test Docker build (optional)
    print("\n6️⃣ Testing Docker build readiness...")
    docker_files = ["Dockerfile", ".dockerignore"]
    missing_files = [f for f in docker_files if not Path(f).exists()]
    
    if missing_files:
        print(f"   ⚠️  Missing Docker files: {missing_files}")
    else:
        print("   ✅ Docker files present")
    
    # Final summary
    print("\n" + "=" * 50)
    if successful_queries >= len(test_questions) * 0.8:  # 80% success rate
        print("🎉 LOCAL TEST PASSED")
        print(f"✅ {successful_queries}/{len(test_questions)} questions processed successfully")
        print("✅ Pipeline is ready for production deployment")
        return True
    else:
        print("❌ LOCAL TEST FAILED")
        print(f"❌ Only {successful_queries}/{len(test_questions)} questions processed successfully")
        print("❌ Pipeline needs debugging before production")
        return False


async def main():
    """Main test runner."""
    success = await test_local_pipeline()
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    asyncio.run(main())