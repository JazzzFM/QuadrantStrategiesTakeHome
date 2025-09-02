# Configuración Óptima para el Proyecto RAG

## 🎯 Configuración Recomendada (Completamente Local)

Para obtener el mejor rendimiento y funcionalidad completa sin dependencias externas:

### Stack Recomendado:
- **Vector Store**: ChromaDB (local, sin configuración)  
- **Embeddings**: Sentence Transformers (offline)
- **LLM**: Ollama con modelo liviano (offline)

### Configuración `.env` Óptima:

```bash
# Vector Store - ChromaDB (local y rápido)
VECTOR_STORE=chroma
CHROMA_COLLECTION=voltura_focus_groups

# Embeddings - Sentence Transformers (offline)
EMBEDDING_CLIENT=sentence-transformers
EMBEDDING_MODEL=all-MiniLM-L6-v2  # 384 dims, rápido y buena calidad

# LLM - Ollama (local)
LLM_CLIENT=ollama
LLM_MODEL=qwen2.5:1.5b  # Modelo rápido y ligero
OLLAMA_BASE_URL=http://localhost:11434

# RAG Pipeline - Configuración optimizada
CHUNK_SIZE=800
CHUNK_OVERLAP=150
TOP_K=6
MAX_QUOTES=6
```

## 📋 Setup Paso a Paso

### 1. Instalar Ollama
```bash
# Ya tienes Ollama instalado, descargar modelo recomendado:
ollama pull qwen2.5:1.5b  # ~1GB, rápido y eficiente
```

### 2. Setup del Proyecto
```bash
# Clonar y configurar
cp .env.example .env
# Editar .env con la configuración de arriba

# Instalar dependencias
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Configurar datos y vector store
python -m app.cli create-index
python -m app.cli load --data-dir data/transcripts
```

### 3. Verificar Funcionamiento
```bash
# Test CLI
python -m app.cli ask --question "What concerns did early adopters express?"

# Test API
uvicorn app.api.main:app --host 127.0.0.1 --port 8000
curl http://127.0.0.1:8000/health
```

## 🚀 Opciones por Rendimiento

### Para Desarrollo Rápido (Recomendado):
- **Modelo**: `qwen2.5:1.5b` - Balance perfecto velocidad/calidad
- **Tiempo respuesta**: ~3-10 segundos
- **Memoria**: ~2GB RAM
- **Calidad**: Buena para testing y desarrollo

### Para Máxima Calidad:
- **Modelo**: `llama3.2:3b` - Mejor calidad de respuestas
- **Tiempo respuesta**: ~10-30 segundos  
- **Memoria**: ~4GB RAM
- **Calidad**: Excelente para demos

### Para Máxima Velocidad:
- **Modelo**: `deepseek-r1:1.5b` - Más rápido disponible
- **Tiempo respuesta**: ~2-5 segundos
- **Memoria**: ~1.5GB RAM
- **Calidad**: Suficiente para pruebas rápidas

## ✅ Verificación del Sistema

### Health Check Completo:
```bash
# 1. ChromaDB funcionando
ls -la chroma_db/  # Debe existir y tener archivos

# 2. Ollama funcionando  
curl -s http://localhost:11434/api/tags | grep qwen2.5:1.5b

# 3. Pipeline completo
python -m app.cli ask --question "Test question"

# 4. API funcionando
curl http://127.0.0.1:8000/health
```

### Métricas de Rendimiento Esperadas:
- **Indexing**: 359 chunks en ~30 segundos
- **Vector Search**: <1 segundo para TOP_K=6  
- **LLM Generation**: 3-10 segundos (qwen2.5:1.5b)
- **Memoria Total**: ~2-3GB RAM

## 🐳 Docker (Alternativa)

Para deployment limpio:

```bash
# Configurar docker-compose para desarrollo
docker compose up -d

# Verificar
curl http://localhost:8000/health

# Cargar datos
docker compose exec voltura-rag python -m app.cli load --data-dir data/transcripts
```

## 🔧 Troubleshooting

### Problema: Ollama lento
**Solución**: Cambiar a modelo más liviano
```bash
# En .env cambiar:
LLM_MODEL=deepseek-r1:1.5b
```

### Problema: Error de permisos ChromaDB
**Solución**: Verificar permisos directorio
```bash
chmod -R 755 ./chroma_db
```

### Problema: Embeddings lentos
**Solución**: Usar modelo más pequeño
```bash
# En .env cambiar:
EMBEDDING_MODEL=all-MiniLM-L6-v2  # Más rápido que all-mpnet-base-v2
```

## 📊 Comparación de Configuraciones

| Configuración | Velocidad | Calidad | Memoria | Offline |
|---------------|-----------|---------|---------|---------|
| **Local (Recomendado)** | ⭐⭐⭐⭐ | ⭐⭐⭐⭐ | 2GB | ✅ |
| OpenAI + OpenSearch | ⭐⭐⭐⭐⭐ | ⭐⭐⭐⭐⭐ | 512MB | ❌ |
| Docker Local | ⭐⭐⭐ | ⭐⭐⭐⭐ | 3GB | ✅ |

La configuración local recomendada ofrece el mejor balance entre velocidad, calidad y simplicidad para desarrollo y testing.