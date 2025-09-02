#!/bin/bash

set -e

# AWS Deployment Script for Voltura Motors RAG System
echo "🚀 Deploying Voltura Motors RAG to AWS"
echo "======================================"

# Configuration
PROJECT_NAME="voltura-rag"
AWS_REGION=${AWS_REGION:-"us-east-1"}
ECR_REPO_URI=""
CLUSTER_NAME="${PROJECT_NAME}-cluster"
SERVICE_NAME="${PROJECT_NAME}-service"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

log_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

log_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Check prerequisites
check_prerequisites() {
    log_info "Checking prerequisites..."
    
    if ! command -v aws &> /dev/null; then
        log_error "AWS CLI is not installed"
        exit 1
    fi
    
    if ! command -v docker &> /dev/null; then
        log_error "Docker is not installed"
        exit 1
    fi
    
    # Check AWS credentials
    if ! aws sts get-caller-identity &> /dev/null; then
        log_error "AWS credentials not configured"
        exit 1
    fi
    
    AWS_ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
    ECR_REPO_URI="${AWS_ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com/${PROJECT_NAME}"
    
    log_info "Prerequisites check passed"
    log_info "AWS Account ID: $AWS_ACCOUNT_ID"
    log_info "Region: $AWS_REGION"
}

# Create ECR repository
create_ecr_repo() {
    log_info "Creating ECR repository..."
    
    if aws ecr describe-repositories --repository-names $PROJECT_NAME --region $AWS_REGION &> /dev/null; then
        log_warn "ECR repository already exists"
    else
        aws ecr create-repository \
            --repository-name $PROJECT_NAME \
            --region $AWS_REGION \
            --image-scanning-configuration scanOnPush=true \
            --encryption-configuration encryptionType=AES256
        
        log_info "ECR repository created"
    fi
}

# Build and push Docker image
build_and_push_image() {
    log_info "Building and pushing Docker image..."
    
    # Build image
    docker build --target production -t $PROJECT_NAME:latest .
    
    # Tag for ECR
    docker tag $PROJECT_NAME:latest $ECR_REPO_URI:latest
    docker tag $PROJECT_NAME:latest $ECR_REPO_URI:$(git rev-parse --short HEAD 2>/dev/null || echo "manual")
    
    # Login to ECR
    aws ecr get-login-password --region $AWS_REGION | docker login --username AWS --password-stdin $ECR_REPO_URI
    
    # Push images
    docker push $ECR_REPO_URI:latest
    docker push $ECR_REPO_URI:$(git rev-parse --short HEAD 2>/dev/null || echo "manual")
    
    log_info "Docker image pushed to ECR"
}

# Create OpenSearch domain
create_opensearch_domain() {
    local domain_name="${PROJECT_NAME}-opensearch"
    
    log_info "Creating OpenSearch domain: $domain_name"
    
    if aws opensearch describe-domain --domain-name $domain_name --region $AWS_REGION &> /dev/null; then
        log_warn "OpenSearch domain already exists"
    else
        # Create access policy
        cat > opensearch-access-policy.json << EOF
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Principal": {
        "AWS": "arn:aws:iam::${AWS_ACCOUNT_ID}:root"
      },
      "Action": "es:*",
      "Resource": "arn:aws:es:${AWS_REGION}:${AWS_ACCOUNT_ID}:domain/${domain_name}/*"
    }
  ]
}
EOF
        
        aws opensearch create-domain \
            --domain-name $domain_name \
            --opensearch-version OpenSearch_2.11 \
            --cluster-config InstanceType=t3.small.search,InstanceCount=1 \
            --ebs-options EBSEnabled=true,VolumeType=gp3,VolumeSize=20 \
            --access-policies file://opensearch-access-policy.json \
            --region $AWS_REGION
        
        log_info "OpenSearch domain creation initiated (this may take 10-15 minutes)"
        
        # Wait for domain to be active
        log_info "Waiting for OpenSearch domain to be active..."
        aws opensearch wait domain-available --domain-name $domain_name --region $AWS_REGION
        
        # Get domain endpoint
        OPENSEARCH_URL=$(aws opensearch describe-domain --domain-name $domain_name --region $AWS_REGION --query 'DomainStatus.Endpoint' --output text)
        log_info "OpenSearch domain ready at: https://$OPENSEARCH_URL"
        
        rm -f opensearch-access-policy.json
    fi
}

# Create ECS cluster
create_ecs_cluster() {
    log_info "Creating ECS cluster: $CLUSTER_NAME"
    
    if aws ecs describe-clusters --clusters $CLUSTER_NAME --region $AWS_REGION --query 'clusters[0].status' --output text | grep -q "ACTIVE" 2>/dev/null; then
        log_warn "ECS cluster already exists and is active"
    else
        aws ecs create-cluster \
            --cluster-name $CLUSTER_NAME \
            --capacity-providers FARGATE \
            --default-capacity-provider-strategy capacityProvider=FARGATE,weight=1 \
            --region $AWS_REGION
        
        log_info "ECS cluster created"
    fi
}

# Create task definition
create_task_definition() {
    log_info "Creating ECS task definition..."
    
    # Get OpenSearch URL
    local domain_name="${PROJECT_NAME}-opensearch"
    OPENSEARCH_URL=$(aws opensearch describe-domain --domain-name $domain_name --region $AWS_REGION --query 'DomainStatus.Endpoint' --output text 2>/dev/null || echo "")
    
    if [ -z "$OPENSEARCH_URL" ]; then
        log_error "OpenSearch domain not found. Please create it first."
        exit 1
    fi
    
    cat > task-definition.json << EOF
{
  "family": "${PROJECT_NAME}",
  "networkMode": "awsvpc",
  "requiresCompatibilities": ["FARGATE"],
  "cpu": "1024",
  "memory": "2048",
  "executionRoleArn": "arn:aws:iam::${AWS_ACCOUNT_ID}:role/ecsTaskExecutionRole",
  "taskRoleArn": "arn:aws:iam::${AWS_ACCOUNT_ID}:role/${PROJECT_NAME}-task-role",
  "containerDefinitions": [
    {
      "name": "${PROJECT_NAME}",
      "image": "${ECR_REPO_URI}:latest",
      "portMappings": [
        {
          "containerPort": 8000,
          "protocol": "tcp"
        }
      ],
      "environment": [
        {"name": "OPENSEARCH_URL", "value": "https://${OPENSEARCH_URL}"},
        {"name": "USE_SIGV4_AUTH", "value": "true"},
        {"name": "AWS_REGION", "value": "${AWS_REGION}"},
        {"name": "EMBEDDING_MODEL", "value": "text-embedding-3-small"},
        {"name": "LLM_MODEL", "value": "gpt-4o-mini"}
      ],
      "secrets": [
        {
          "name": "OPENAI_API_KEY",
          "valueFrom": "arn:aws:secretsmanager:${AWS_REGION}:${AWS_ACCOUNT_ID}:secret:${PROJECT_NAME}/openai-key"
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
          "awslogs-group": "/ecs/${PROJECT_NAME}",
          "awslogs-region": "${AWS_REGION}",
          "awslogs-stream-prefix": "ecs"
        }
      }
    }
  ]
}
EOF
    
    # Create log group
    aws logs create-log-group --log-group-name "/ecs/${PROJECT_NAME}" --region $AWS_REGION 2>/dev/null || true
    
    # Register task definition
    aws ecs register-task-definition \
        --cli-input-json file://task-definition.json \
        --region $AWS_REGION
    
    log_info "Task definition registered"
    rm -f task-definition.json
}

# Create ECS service
create_ecs_service() {
    log_info "Creating ECS service: $SERVICE_NAME"
    
    if aws ecs describe-services --cluster $CLUSTER_NAME --services $SERVICE_NAME --region $AWS_REGION --query 'services[0].status' --output text | grep -q "ACTIVE" 2>/dev/null; then
        log_warn "ECS service already exists"
        log_info "Updating service with latest task definition..."
        
        aws ecs update-service \
            --cluster $CLUSTER_NAME \
            --service $SERVICE_NAME \
            --task-definition $PROJECT_NAME \
            --region $AWS_REGION
    else
        # Get default VPC and subnets
        VPC_ID=$(aws ec2 describe-vpcs --filters "Name=is-default,Values=true" --query 'Vpcs[0].VpcId' --output text --region $AWS_REGION)
        SUBNET_IDS=$(aws ec2 describe-subnets --filters "Name=vpc-id,Values=$VPC_ID" --query 'Subnets[].SubnetId' --output text --region $AWS_REGION | tr '\t' ',')
        
        # Create security group
        SG_ID=$(aws ec2 create-security-group \
            --group-name "${PROJECT_NAME}-sg" \
            --description "Security group for ${PROJECT_NAME}" \
            --vpc-id $VPC_ID \
            --region $AWS_REGION \
            --query 'GroupId' --output text 2>/dev/null || \
            aws ec2 describe-security-groups \
                --filters "Name=group-name,Values=${PROJECT_NAME}-sg" \
                --query 'SecurityGroups[0].GroupId' --output text --region $AWS_REGION)
        
        # Add inbound rule for port 8000
        aws ec2 authorize-security-group-ingress \
            --group-id $SG_ID \
            --protocol tcp \
            --port 8000 \
            --cidr 0.0.0.0/0 \
            --region $AWS_REGION 2>/dev/null || true
        
        aws ecs create-service \
            --cluster $CLUSTER_NAME \
            --service-name $SERVICE_NAME \
            --task-definition $PROJECT_NAME \
            --desired-count 1 \
            --launch-type FARGATE \
            --network-configuration "awsvpcConfiguration={subnets=[$SUBNET_IDS],securityGroups=[$SG_ID],assignPublicIp=ENABLED}" \
            --region $AWS_REGION
        
        log_info "ECS service created"
    fi
}

# Initialize data
initialize_data() {
    log_info "Initializing RAG system data..."
    
    # Wait for service to be stable
    log_info "Waiting for service to be stable..."
    aws ecs wait services-stable --cluster $CLUSTER_NAME --services $SERVICE_NAME --region $AWS_REGION
    
    # Get task ARN
    TASK_ARN=$(aws ecs list-tasks --cluster $CLUSTER_NAME --service-name $SERVICE_NAME --region $AWS_REGION --query 'taskArns[0]' --output text)
    
    if [ "$TASK_ARN" != "None" ] && [ -n "$TASK_ARN" ]; then
        log_info "Executing initialization commands..."
        
        # Create index
        aws ecs execute-command \
            --cluster $CLUSTER_NAME \
            --task $TASK_ARN \
            --container $PROJECT_NAME \
            --interactive \
            --command "python -m app.cli create-index" \
            --region $AWS_REGION 2>/dev/null || log_warn "Could not create index via ECS exec"
        
        # Load data
        aws ecs execute-command \
            --cluster $CLUSTER_NAME \
            --task $TASK_ARN \
            --container $PROJECT_NAME \
            --interactive \
            --command "python -m app.cli load --data_dir data/transcripts" \
            --region $AWS_REGION 2>/dev/null || log_warn "Could not load data via ECS exec"
    else
        log_warn "No running tasks found. Please initialize data manually after deployment."
    fi
}

# Show deployment info
show_deployment_info() {
    log_info "Deployment completed!"
    echo ""
    echo "📋 Deployment Information:"
    echo "========================="
    echo "🔗 ECR Repository: $ECR_REPO_URI"
    echo "🖥️  ECS Cluster: $CLUSTER_NAME"
    echo "🚀 ECS Service: $SERVICE_NAME"
    echo "📊 OpenSearch Domain: ${PROJECT_NAME}-opensearch"
    echo ""
    
    # Get service details
    SERVICE_INFO=$(aws ecs describe-services --cluster $CLUSTER_NAME --services $SERVICE_NAME --region $AWS_REGION --query 'services[0]')
    TASK_DEF_ARN=$(echo $SERVICE_INFO | jq -r '.taskDefinition')
    
    echo "📝 Next Steps:"
    echo "=============="
    echo "1. Configure secrets in AWS Secrets Manager:"
    echo "   aws secretsmanager create-secret --name '${PROJECT_NAME}/openai-key' --secret-string 'your-openai-api-key' --region ${AWS_REGION}"
    echo ""
    echo "2. Test the API:"
    echo "   # Get task public IP and test"
    echo "   curl -X POST 'http://PUBLIC_IP:8000/ask' -H 'Content-Type: application/json' -d '{\"question\":\"What are the main concerns?\"}'"
    echo ""
    echo "3. Set up Application Load Balancer for production access"
    echo "4. Configure custom domain and SSL certificate"
}

# Main deployment flow
main() {
    check_prerequisites
    create_ecr_repo
    build_and_push_image
    create_opensearch_domain
    create_ecs_cluster
    create_task_definition
    create_ecs_service
    initialize_data
    show_deployment_info
}

# Handle script arguments
case "${1:-deploy}" in
    "deploy")
        main
        ;;
    "cleanup")
        log_info "Cleaning up AWS resources..."
        aws ecs update-service --cluster $CLUSTER_NAME --service $SERVICE_NAME --desired-count 0 --region $AWS_REGION 2>/dev/null || true
        aws ecs delete-service --cluster $CLUSTER_NAME --service $SERVICE_NAME --region $AWS_REGION 2>/dev/null || true
        aws ecs delete-cluster --cluster $CLUSTER_NAME --region $AWS_REGION 2>/dev/null || true
        aws opensearch delete-domain --domain-name "${PROJECT_NAME}-opensearch" --region $AWS_REGION 2>/dev/null || true
        log_info "Cleanup initiated"
        ;;
    *)
        echo "Usage: $0 [deploy|cleanup]"
        exit 1
        ;;
esac