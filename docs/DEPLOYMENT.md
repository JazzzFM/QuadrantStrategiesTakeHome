# Production Deployment Guide

This guide covers deploying the Voltura Motors RAG system to production environments.

## Prerequisites

- **Python 3.9+** on target system
- **OpenSearch 2.11+** with k-NN plugin enabled
- **OpenAI API key** or alternative LLM service
- **SSL certificates** for HTTPS (recommended)
- **Domain name** and DNS configuration

## Deployment Options

### Option 1: Docker Deployment (Recommended)

#### 1. Build Production Image

```bash
# Build production image
docker build --target production -t voltura-rag:latest .

# Or build with specific version
docker build --target production -t voltura-rag:v1.0.0 .
```

#### 2. Run with Docker Compose

Create `docker-compose.prod.yml`:

```yaml
version: '3.8'

services:
  voltura-rag:
    image: voltura-rag:latest
    ports:
      - "8000:8000"
    environment:
      - OPENSEARCH_URL=${OPENSEARCH_URL}
      - OPENSEARCH_USERNAME=${OPENSEARCH_USERNAME}
      - OPENSEARCH_PASSWORD=${OPENSEARCH_PASSWORD}
      - USE_SIGV4_AUTH=${USE_SIGV4_AUTH}
      - AWS_REGION=${AWS_REGION}
      - OPENAI_API_KEY=${OPENAI_API_KEY}
      - EMBEDDING_MODEL=text-embedding-3-small
      - LLM_MODEL=gpt-4o-mini
    volumes:
      - ./data:/app/data
      - ./logs:/app/logs
    restart: unless-stopped
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/health"]
      interval: 30s
      timeout: 10s
      retries: 3
      start_period: 40s

  nginx:
    image: nginx:alpine
    ports:
      - "80:80"
      - "443:443"
    volumes:
      - ./nginx.conf:/etc/nginx/nginx.conf
      - ./ssl:/etc/nginx/ssl
    depends_on:
      - voltura-rag
    restart: unless-stopped
```

#### 3. Set Environment Variables

```bash
# Create production .env file
cp .env.example .env.prod

# Edit .env.prod with production values
OPENSEARCH_URL=https://your-opensearch-domain.region.es.amazonaws.com
USE_SIGV4_AUTH=true
AWS_REGION=us-east-1
OPENAI_API_KEY=your-production-api-key
```

#### 4. Deploy

```bash
# Start services
docker-compose -f docker-compose.prod.yml --env-file .env.prod up -d

# Initialize data (one-time setup)
docker-compose -f docker-compose.prod.yml exec voltura-rag python -m app.cli create-index
docker-compose -f docker-compose.prod.yml exec voltura-rag python -m app.cli load --data_dir data/transcripts

# Check status
docker-compose -f docker-compose.prod.yml ps
```

### Option 2: AWS ECS Deployment

#### 1. Create ECS Task Definition

```json
{
  "family": "voltura-rag",
  "networkMode": "awsvpc",
  "requiresCompatibilities": ["FARGATE"],
  "cpu": "1024",
  "memory": "2048",
  "executionRoleArn": "arn:aws:iam::ACCOUNT:role/ecsTaskExecutionRole",
  "taskRoleArn": "arn:aws:iam::ACCOUNT:role/voltura-rag-task-role",
  "containerDefinitions": [
    {
      "name": "voltura-rag",
      "image": "your-account.dkr.ecr.region.amazonaws.com/voltura-rag:latest",
      "portMappings": [
        {
          "containerPort": 8000,
          "protocol": "tcp"
        }
      ],
      "environment": [
        {"name": "OPENSEARCH_URL", "value": "https://your-domain.region.es.amazonaws.com"},
        {"name": "USE_SIGV4_AUTH", "value": "true"},
        {"name": "AWS_REGION", "value": "us-east-1"}
      ],
      "secrets": [
        {
          "name": "OPENAI_API_KEY",
          "valueFrom": "arn:aws:secretsmanager:region:account:secret:voltura-openai-key"
        }
      ],
      "healthCheck": {
        "command": ["CMD-SHELL", "curl -f http://localhost:8000/health || exit 1"],
        "interval": 30,
        "timeout": 5,
        "retries": 3,
        "startPeriod": 60
      },
      "logConfiguration": {
        "logDriver": "awslogs",
        "options": {
          "awslogs-group": "/ecs/voltura-rag",
          "awslogs-region": "us-east-1",
          "awslogs-stream-prefix": "ecs"
        }
      }
    }
  ]
}
```

#### 2. Create ECS Service

```bash
# Create ECS cluster
aws ecs create-cluster --cluster-name voltura-rag-cluster

# Register task definition
aws ecs register-task-definition --cli-input-json file://task-definition.json

# Create service
aws ecs create-service \
  --cluster voltura-rag-cluster \
  --service-name voltura-rag-service \
  --task-definition voltura-rag:1 \
  --desired-count 2 \
  --launch-type FARGATE \
  --network-configuration "awsvpcConfiguration={subnets=[subnet-12345,subnet-67890],securityGroups=[sg-12345],assignPublicIp=ENABLED}"
```

### Option 3: Kubernetes Deployment

#### 1. Create Kubernetes Manifests

```yaml
# k8s/deployment.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: voltura-rag
  labels:
    app: voltura-rag
spec:
  replicas: 3
  selector:
    matchLabels:
      app: voltura-rag
  template:
    metadata:
      labels:
        app: voltura-rag
    spec:
      containers:
      - name: voltura-rag
        image: voltura-rag:latest
        ports:
        - containerPort: 8000
        env:
        - name: OPENSEARCH_URL
          valueFrom:
            secretKeyRef:
              name: voltura-secrets
              key: opensearch-url
        - name: OPENAI_API_KEY
          valueFrom:
            secretKeyRef:
              name: voltura-secrets
              key: openai-api-key
        resources:
          requests:
            memory: "1Gi"
            cpu: "500m"
          limits:
            memory: "2Gi"
            cpu: "1"
        livenessProbe:
          httpGet:
            path: /health
            port: 8000
          initialDelaySeconds: 30
          periodSeconds: 10
        readinessProbe:
          httpGet:
            path: /health
            port: 8000
          initialDelaySeconds: 5
          periodSeconds: 5

---
apiVersion: v1
kind: Service
metadata:
  name: voltura-rag-service
spec:
  selector:
    app: voltura-rag
  ports:
    - protocol: TCP
      port: 80
      targetPort: 8000
  type: LoadBalancer
```

## Production Configuration

### OpenSearch Setup

#### AWS OpenSearch Service
```bash
# Create OpenSearch domain
aws opensearch create-domain \
  --domain-name voltura-rag \
  --opensearch-version OpenSearch_2.11 \
  --cluster-config InstanceType=t3.small.search,InstanceCount=3 \
  --ebs-options EBSEnabled=true,VolumeType=gp3,VolumeSize=20 \
  --access-policies file://opensearch-access-policy.json
```

#### Self-managed OpenSearch
```bash
# Docker deployment
docker run -d \
  --name opensearch \
  -p 9200:9200 -p 9600:9600 \
  -e "discovery.type=single-node" \
  -e OPENSEARCH_INITIAL_ADMIN_PASSWORD=YourStrongPassword123! \
  opensearchproject/opensearch:2.11.0
```

### Security Configuration

#### 1. Enable HTTPS

```nginx
# nginx.conf
server {
    listen 443 ssl http2;
    server_name your-domain.com;
    
    ssl_certificate /etc/nginx/ssl/cert.pem;
    ssl_certificate_key /etc/nginx/ssl/key.pem;
    
    location / {
        proxy_pass http://voltura-rag:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

#### 2. API Rate Limiting

Add to FastAPI app:
```python
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

@app.post("/ask")
@limiter.limit("10/minute")
async def ask_question(request: Request, ...):
    # Existing code
```

### Monitoring & Logging

#### 1. Health Checks
```bash
# Application health
curl https://your-domain.com/health

# Expected response
{
  "status": "healthy",
  "version": "1.0.0",
  "index_info": {
    "exists": true,
    "document_count": 150
  }
}
```

#### 2. Logging Configuration
```python
# Add to main.py
import logging
from pythonjsonlogger import jsonlogger

# Configure structured logging
logHandler = logging.StreamHandler()
formatter = jsonlogger.JsonFormatter()
logHandler.setFormatter(formatter)
logger = logging.getLogger()
logger.addHandler(logHandler)
logger.setLevel(logging.INFO)
```

## Data Management

### Backup Procedures
```bash
# Backup OpenSearch indices
curl -X PUT "localhost:9200/_snapshot/backup_repo/snapshot_1?wait_for_completion=true"

# Backup vector data
docker exec voltura-rag tar -czf /backup/transcripts-$(date +%Y%m%d).tar.gz /app/data/transcripts
```

### Updates & Maintenance
```bash
# Rolling update (zero-downtime)
docker-compose -f docker-compose.prod.yml pull
docker-compose -f docker-compose.prod.yml up -d --no-deps voltura-rag

# Update data
docker-compose -f docker-compose.prod.yml exec voltura-rag python -m app.cli load --data_dir data/transcripts
```

## Troubleshooting

### Common Issues

1. **OpenSearch Connection Failed**
   - Check network connectivity
   - Verify authentication credentials
   - Ensure k-NN plugin is enabled

2. **High Memory Usage**
   - Reduce CHUNK_SIZE and TOP_K
   - Implement caching
   - Scale horizontally

3. **Slow Response Times**
   - Check OpenSearch performance
   - Optimize chunk size
   - Add CDN for static content

### Performance Tuning

```bash
# Production environment variables
CHUNK_SIZE=600          # Reduce for faster processing
TOP_K=4                 # Reduce for faster retrieval
MAX_QUOTES=4            # Reduce for faster generation
UVICORN_WORKERS=4       # Scale based on CPU cores
```

## Security Checklist

- [ ] HTTPS enabled with valid certificates
- [ ] API rate limiting configured
- [ ] Environment variables secured
- [ ] Network access restricted
- [ ] Logging and monitoring enabled
- [ ] Regular security updates
- [ ] Backup and recovery tested

## Scaling Considerations

- **Horizontal Scaling**: Multiple app instances behind load balancer
- **Vertical Scaling**: Increase CPU/memory resources
- **Database Scaling**: OpenSearch cluster with multiple nodes
- **Caching**: Redis for frequent queries
- **CDN**: CloudFront for static assets