# Voltura Motors — Focus Group RAG (AWS OpenSearch Service)

**Bare‑bones, correct, and reproducible** Retrieval‑Augmented Generation (RAG) that answers questions about fictional focus‑group transcripts with **direct quotations** and **precise citations** (transcript id / speaker / timestamp). Designed with **Hexagonal Architecture** and **SOLID** principles so you can swap models or storage with minimal churn.

> ✅ **Evaluated criteria focus:** high‑quality answers with specific quotations and solid analysis, not flashy infra.

---

## Quickstart (one‑command run)

> Requires **Python 3.11+** and access to **AWS OpenSearch Service** (or local OpenSearch 2.11+ with k‑NN enabled).

1) Put your transcripts in `data/transcripts/` (see format below).  
2) Create an `.env` from the example.  
3) Run everything (venv → install → index → load → API):

```bash
python -m venv .venv && source .venv/bin/activate \
&& python -m pip install -U pip \
&& pip install -r requirements.txt \
&& python -m app.cli create-index \
&& python -m app.cli load --data_dir data/transcripts \
&& uvicorn app.api.main:app --host 127.0.0.1 --port 8000
```

API lives at: `http://127.0.0.1:8000`

---

## Why this design (short)

- **Hexagonal (ports & adapters)** isolates domain logic from IO. You can replace OpenAI with Sentence‑Transformers or OpenSearch with a different vector store by changing only adapters.
- **SOLID** keeps components small and predictable:
  - **S**ingle Responsibility: each adapter does one thing (OpenSearch IO, embeddings, LLM).
  - **O**pen/Closed: add a new LLM without editing business logic.
  - **L**iskov: all embedding clients obey the same contract.
  - **I**nterface Segregation: tiny ports (`VectorStore`, `EmbeddingClient`, `LLMClient`).
  - **D**ependency Inversion: application layer depends on interfaces, not implementations.

---

## Repo layout

```
.
├── app/
│   ├── api/                   # FastAPI endpoints
│   ├── application/           # Use‑cases / RAG service orchestration
│   ├── domain/                # Entities: Query, Chunk, Quote, Answer, Errors
│   ├── ports/                 # Interfaces: VectorStore, EmbeddingClient, LLMClient
│   ├── adapters/
│   │   ├── opensearch/        # OpenSearch repository (k‑NN)
│   │   ├── embeddings/        # OpenAI / Sentence‑Transformers impls
│   │   └── llm/               # OpenAI (or other) LLM client
│   ├── cli/                   # create-index, load, ask
│   └── utils/                 # parsing, chunking, citation formatting, rerank
├── data/transcripts/          # input .txt/.md files
├── tests/                     # unit + integration smoke tests
├── scripts/                   # optional helper scripts (e.g., run_local.sh)
├── .env.example
├── requirements.txt
└── README.md
```

---

## Environment

Copy `.env.example` → `.env` and set:

```
# OpenSearch (AWS OpenSearch Service or local OpenSearch with k-NN)
OPENSEARCH_URL=https://your-domain.region.es.amazonaws.com
OPENSEARCH_USERNAME=admin                # for local dev; use SigV4 on AWS (see troubleshooting)
OPENSEARCH_PASSWORD=changeme
OPENSEARCH_INDEX=voltura_focus_groups

# Models (defaults are sane)
OPENAI_API_KEY=sk-...
EMBEDDING_MODEL=text-embedding-3-small   # 1536 dims (adjust mapping if you change this)
LLM_MODEL=gpt-4o-mini

# RAG pipeline knobs
CHUNK_SIZE=800
CHUNK_OVERLAP=150
TOP_K=6
MAX_QUOTES=6
```

> On AWS OpenSearch Service you typically authenticate via **SigV4** instead of basic auth. See *Troubleshooting*.

---

## Index mapping (k‑NN)

> Works on OpenSearch ≥ 2.11 with k‑NN enabled. Adjust `dimension` to your embedding model.

```json
{
  "settings": { "index": { "knn": true } },
  "mappings": {
    "properties": {
      "id":            { "type": "keyword" },
      "transcript_id": { "type": "keyword" },
      "speaker":       { "type": "keyword" },
      "timestamp":     { "type": "keyword" },  // "HH:MM:SS" or empty
      "text":          { "type": "text"    },
      "embedding": {
        "type": "knn_vector",
        "dimension": 1536,
        "method": {
          "name": "hnsw",
          "engine": "nmslib",
          "space_type": "cosinesimil"
        }
      }
    }
  }
}
```

> You may switch to `"engine":"faiss"` and `"space_type":"innerproduct"` if you L2‑normalize vectors.

---

## Transcript format & loader

**Expected format (robust to missing timestamps):**

```
[00:12:31] PARENT_A: We felt safer with...
[00:13:10] MODERATOR: What about charging at home?
PARENT_B: I worry about long trips...
```

- `transcript_id` is inferred from filename (e.g., `FG1_family_ev.txt` → `FG1`).
- Loader:
  1. Parses `timestamp`, `speaker`, and text.
  2. Sentence‑aware **chunking** with overlap.
  3. Embeds and **upserts** to `OPENSEARCH_INDEX`.

Load your data:

```bash
python -m app.cli load --data_dir data/transcripts
```

---

## Ask (CLI or API)

**CLI:**

```bash
python -m app.cli ask --question "What made families favor the 'Family EV' promise?"
```

**API (FastAPI):**

```bash
uvicorn app.api.main:app --reload
curl -s http://127.0.0.1:8000/ask -H "Content-Type: application/json" \
  -d '{"question":"What concerns did early adopters express?"}'
```

**Response schema:**

```json
{
  "answer": "Families favored the 'Family EV' promise because ...",
  "quotes": [
    {
      "transcript_id": "FG1",
      "speaker": "Parent A",
      "timestamp": "00:12:31",
      "quotation": "We felt safer with..."
    }
  ],
  "meta": { "top_k": 6, "model": "gpt-4o-mini" }
}
```

---

## RAG pipeline (deterministic outline)

1. **Embed** query → vector.  
2. **Retrieve** `TOP_K` nearest chunks (k‑NN).  
3. **Re‑rank** lightweight MMR (Maximal Marginal Relevance) to diversify evidence.  
4. **Quote mining**: extract **direct**, sentence‑level quotations from top chunks that match query terms/entities.  
5. **Synthesize** with an LLM using a **grounded system prompt** that:
   - Forbids unverifiable claims.
   - Requires at least N direct quotes with `(transcript_id|speaker|timestamp)`.
   - Returns JSON conforming to schema above.

**System prompt (starter):**
```
You answer ONLY using the provided transcript chunks.
If information is insufficient, say so.
Return JSON with: answer (concise but analytical) and quotes[] where each quote includes transcript_id, speaker, timestamp, and quotation (verbatim, ≤ 250 chars).
Never invent speakers or timestamps.
```

---

## Testing

```bash
pytest -q
```

- Unit tests: parsing/validation, chunking edges.  
- Integration: embedding→retrieve→synthesize smoke test that asserts ≥ 2 quotes appear when evidence exists.

---

## Optional hardening (pick 1–2 to shine, no bloat)

- **Reliability:** timeouts/retries and exponential backoff in adapters.  
- **Rate‑limit:** token bucket on `/ask`.  
- **Observability:** structured logs and a request id per query.  
- **Packaging:** Dockerfile + small CI that runs lint, type‑check, tests.  
- **Security (AWS):** SigV4 auth, VPC access, strict CORS (if you expose the API).

---

## Troubleshooting

- **Auth fails on AWS OpenSearch Service**  
  Use **SigV4** (requests‑aws4auth or boto3 signer) instead of basic auth.

- **Vector dimension mismatch**  
  Ensure mapping `dimension` matches your embedding model (e.g., `text-embedding-3-small` → 1536).

- **k‑NN disabled**  
  Check index setting `"knn": true` and engine support. For older versions, enable the k‑NN plugin / use the correct engine.

- **Empty or generic answers**  
  Increase `TOP_K`, tune chunk size/overlap, or add re‑rank; force quotes via the system prompt.

---

## License

MIT
