# Multi-stage build for Voltura Motors RAG System
FROM python:3.11-slim AS base

# Set environment variables
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
ENV PIP_NO_CACHE_DIR=1
ENV PIP_DISABLE_PIP_VERSION_CHECK=1

# Create non-root user
RUN groupadd -r appgroup && useradd -r -g appgroup appuser

# Install system dependencies
RUN apt-get update && apt-get install -y \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Development stage
FROM base AS development

# Install additional development dependencies
RUN pip install --no-cache-dir \
    pytest-asyncio \
    pytest-cov \
    ruff \
    mypy \
    bandit

# Copy source code
COPY . .

# Change ownership to non-root user
RUN chown -R appuser:appgroup /app
USER appuser

# Run tests by default in development
CMD ["pytest", "-v"]

# Production stage
FROM base AS production

# Copy only necessary files
COPY app/ ./app/
COPY data/ ./data/
COPY scripts/ ./scripts/
COPY prompt_system.txt .
COPY .env.example .

# Create directories
RUN mkdir -p data/transcripts logs

# Change ownership to non-root user
RUN chown -R appuser:appgroup /app
USER appuser

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

# Expose port
EXPOSE 8000

# Default command
CMD ["uvicorn", "app.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]

# CLI stage - for running CLI commands
FROM production AS cli

# Override entrypoint for CLI usage
ENTRYPOINT ["python", "-m", "app.cli"]

# Default CLI command
CMD ["--help"]
