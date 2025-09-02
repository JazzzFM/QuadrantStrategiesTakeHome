#!/bin/bash

# Health Monitoring Script for Voltura Motors RAG System
# Performs comprehensive health checks and sends alerts

set -e

# Configuration
PROJECT_NAME="voltura-rag"
API_URL="${API_URL:-http://localhost:8000}"
OPENSEARCH_URL="${OPENSEARCH_URL:-http://localhost:9200}"
ALERT_EMAIL="${ALERT_EMAIL:-}"
ALERT_WEBHOOK="${ALERT_WEBHOOK:-}"
LOG_FILE="${LOG_FILE:-./logs/health_check.log}"
MAX_RESPONSE_TIME_MS="${MAX_RESPONSE_TIME_MS:-5000}"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Logging functions
log_with_timestamp() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $1" | tee -a "$LOG_FILE"
}

log_info() {
    log_with_timestamp "INFO: $1"
    echo -e "${GREEN}[INFO]${NC} $1"
}

log_warn() {
    log_with_timestamp "WARN: $1"
    echo -e "${YELLOW}[WARN]${NC} $1"
}

log_error() {
    log_with_timestamp "ERROR: $1"
    echo -e "${RED}[ERROR]${NC} $1"
}

log_success() {
    log_with_timestamp "SUCCESS: $1"
    echo -e "${GREEN}[✅]${NC} $1"
}

log_failure() {
    log_with_timestamp "FAILURE: $1"
    echo -e "${RED}[❌]${NC} $1"
}

# Health check results
HEALTH_STATUS="HEALTHY"
HEALTH_ISSUES=()
HEALTH_WARNINGS=()

# Record health issue
record_issue() {
    HEALTH_ISSUES+=("$1")
    HEALTH_STATUS="UNHEALTHY"
}

# Record health warning
record_warning() {
    HEALTH_WARNINGS+=("$1")
    if [ "$HEALTH_STATUS" = "HEALTHY" ]; then
        HEALTH_STATUS="WARNING"
    fi
}

# Check API health endpoint
check_api_health() {
    log_info "Checking API health endpoint..."
    
    local start_time=$(date +%s%N)
    local http_code
    local response
    
    # Make request with timeout
    response=$(curl -s -w "%{http_code}" -m 10 "$API_URL/health" --connect-timeout 5) 2>/dev/null || {
        record_issue "API health endpoint not responding"
        return 1
    }
    
    local end_time=$(date +%s%N)
    local response_time_ms=$(( (end_time - start_time) / 1000000 ))
    
    # Extract HTTP code (last 3 characters)
    http_code="${response: -3}"
    response_body="${response%???}"
    
    # Check HTTP status
    if [ "$http_code" != "200" ]; then
        record_issue "API health endpoint returned HTTP $http_code"
        return 1
    fi
    
    # Check response time
    if [ $response_time_ms -gt $MAX_RESPONSE_TIME_MS ]; then
        record_warning "API response time slow: ${response_time_ms}ms (max: ${MAX_RESPONSE_TIME_MS}ms)"
    fi
    
    # Parse JSON response
    if echo "$response_body" | grep -q '"status":"healthy"'; then
        log_success "API health check passed (${response_time_ms}ms)"
    else
        record_issue "API health status is not healthy"
        return 1
    fi
    
    # Check index info in response
    if echo "$response_body" | grep -q '"exists":true'; then
        log_success "OpenSearch index exists and accessible"
    else
        record_warning "OpenSearch index may not exist or be accessible"
    fi
}

# Check OpenSearch cluster health
check_opensearch_health() {
    log_info "Checking OpenSearch cluster health..."
    
    local response
    response=$(curl -s -m 10 "$OPENSEARCH_URL/_cluster/health" 2>/dev/null) || {
        record_issue "OpenSearch cluster not responding"
        return 1
    }
    
    # Check cluster status
    local status=$(echo "$response" | grep -o '"status":"[^"]*"' | cut -d'"' -f4)
    
    case "$status" in
        "green")
            log_success "OpenSearch cluster status: GREEN"
            ;;
        "yellow")
            record_warning "OpenSearch cluster status: YELLOW"
            ;;
        "red")
            record_issue "OpenSearch cluster status: RED"
            ;;
        *)
            record_issue "OpenSearch cluster status unknown: $status"
            ;;
    esac
    
    # Check node count
    local node_count=$(echo "$response" | grep -o '"number_of_nodes":[0-9]*' | cut -d':' -f2)
    if [ -n "$node_count" ] && [ "$node_count" -gt 0 ]; then
        log_success "OpenSearch nodes active: $node_count"
    else
        record_issue "No active OpenSearch nodes found"
    fi
}

# Test RAG functionality
test_rag_functionality() {
    log_info "Testing RAG functionality..."
    
    local test_question="What are the main concerns about electric vehicles?"
    local start_time=$(date +%s%N)
    
    local response=$(curl -s -X POST "$API_URL/ask" \
        -H "Content-Type: application/json" \
        -d "{\"question\":\"$test_question\"}" \
        -m 30 2>/dev/null) || {
        record_issue "RAG functionality test failed - API not responding"
        return 1
    }
    
    local end_time=$(date +%s%N)
    local response_time_ms=$(( (end_time - start_time) / 1000000 ))
    
    # Check if response contains expected structure
    if echo "$response" | grep -q '"answer"' && echo "$response" | grep -q '"quotes"'; then
        log_success "RAG functionality test passed (${response_time_ms}ms)"
        
        # Check quote quality
        local quote_count=$(echo "$response" | grep -o '"quotation"' | wc -l)
        if [ "$quote_count" -ge 2 ]; then
            log_success "RAG returned $quote_count quotes (meeting minimum requirement)"
        else
            record_warning "RAG returned only $quote_count quotes (minimum: 2)"
        fi
    else
        record_issue "RAG functionality test failed - invalid response format"
        return 1
    fi
}

# Check system resources
check_system_resources() {
    log_info "Checking system resources..."
    
    # Check disk space
    local disk_usage=$(df / | awk 'NR==2 {print $5}' | sed 's/%//')
    if [ "$disk_usage" -gt 90 ]; then
        record_issue "Disk usage critical: ${disk_usage}%"
    elif [ "$disk_usage" -gt 80 ]; then
        record_warning "Disk usage high: ${disk_usage}%"
    else
        log_success "Disk usage normal: ${disk_usage}%"
    fi
    
    # Check memory (if available)
    if command -v free >/dev/null 2>&1; then
        local mem_usage=$(free | awk 'NR==2{printf "%.0f", $3*100/($3+$7)}')
        if [ "$mem_usage" -gt 90 ]; then
            record_warning "Memory usage high: ${mem_usage}%"
        else
            log_success "Memory usage normal: ${mem_usage}%"
        fi
    fi
    
    # Check if running in Docker
    if [ -f /.dockerenv ]; then
        log_info "Running in Docker container"
        
        # Check if we can access Docker stats (if docker.sock is mounted)
        if [ -S /var/run/docker.sock ]; then
            local container_stats=$(docker stats --no-stream --format "table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}" 2>/dev/null | grep -E "(voltura|rag)" || true)
            if [ -n "$container_stats" ]; then
                log_info "Container stats available"
            fi
        fi
    fi
}

# Check log files for errors
check_logs_for_errors() {
    log_info "Checking recent logs for errors..."
    
    local log_dirs=("./logs" "/app/logs" "/var/log/app")
    local error_count=0
    
    for log_dir in "${log_dirs[@]}"; do
        if [ -d "$log_dir" ]; then
            # Look for errors in the last hour
            local recent_errors=$(find "$log_dir" -name "*.log" -mmin -60 -exec grep -l "ERROR\|CRITICAL\|FATAL" {} \; 2>/dev/null | wc -l)
            if [ "$recent_errors" -gt 0 ]; then
                error_count=$((error_count + recent_errors))
            fi
        fi
    done
    
    if [ $error_count -gt 10 ]; then
        record_issue "High error count in recent logs: $error_count"
    elif [ $error_count -gt 5 ]; then
        record_warning "Moderate error count in recent logs: $error_count"
    else
        log_success "Log error count normal: $error_count"
    fi
}

# Check external dependencies
check_external_dependencies() {
    log_info "Checking external dependencies..."
    
    # Check OpenAI API connectivity (without using API key)
    if curl -s -m 10 "https://api.openai.com" >/dev/null 2>&1; then
        log_success "OpenAI API endpoint reachable"
    else
        record_warning "OpenAI API endpoint not reachable"
    fi
    
    # Check DNS resolution
    if nslookup google.com >/dev/null 2>&1; then
        log_success "DNS resolution working"
    else
        record_warning "DNS resolution issues detected"
    fi
}

# Send alert
send_alert() {
    local subject="$1"
    local message="$2"
    local severity="${3:-INFO}"
    
    log_info "Sending alert: $subject"
    
    # Email alert
    if [ -n "$ALERT_EMAIL" ] && command -v mail >/dev/null 2>&1; then
        echo "$message" | mail -s "[$severity] $PROJECT_NAME: $subject" "$ALERT_EMAIL"
    fi
    
    # Webhook alert (Slack, Discord, etc.)
    if [ -n "$ALERT_WEBHOOK" ]; then
        local payload=$(cat <<EOF
{
    "text": "[$severity] $PROJECT_NAME: $subject",
    "blocks": [
        {
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": "*$subject*\\n$message"
            }
        }
    ]
}
EOF
)
        curl -s -X POST "$ALERT_WEBHOOK" \
            -H "Content-Type: application/json" \
            -d "$payload" >/dev/null 2>&1 || true
    fi
}

# Generate health report
generate_health_report() {
    local timestamp=$(date '+%Y-%m-%d %H:%M:%S')
    
    echo "🏥 Voltura Motors RAG System Health Report"
    echo "=========================================="
    echo "Timestamp: $timestamp"
    echo "Overall Status: $HEALTH_STATUS"
    echo ""
    
    if [ ${#HEALTH_ISSUES[@]} -gt 0 ]; then
        echo "❌ Critical Issues:"
        for issue in "${HEALTH_ISSUES[@]}"; do
            echo "  - $issue"
        done
        echo ""
    fi
    
    if [ ${#HEALTH_WARNINGS[@]} -gt 0 ]; then
        echo "⚠️  Warnings:"
        for warning in "${HEALTH_WARNINGS[@]}"; do
            echo "  - $warning"
        done
        echo ""
    fi
    
    if [ ${#HEALTH_ISSUES[@]} -eq 0 ] && [ ${#HEALTH_WARNINGS[@]} -eq 0 ]; then
        echo "✅ All systems operational"
        echo ""
    fi
    
    echo "🔍 Checks Performed:"
    echo "  - API Health Endpoint"
    echo "  - OpenSearch Cluster Health"
    echo "  - RAG Functionality Test"
    echo "  - System Resource Usage"
    echo "  - Log Error Analysis"
    echo "  - External Dependencies"
    echo ""
}

# Main health check routine
run_health_check() {
    log_info "Starting health check for $PROJECT_NAME"
    
    # Ensure log directory exists
    mkdir -p "$(dirname "$LOG_FILE")"
    
    # Run all health checks
    check_api_health || true
    check_opensearch_health || true
    test_rag_functionality || true
    check_system_resources || true
    check_logs_for_errors || true
    check_external_dependencies || true
    
    # Generate report
    local report=$(generate_health_report)
    echo "$report"
    echo "$report" >> "$LOG_FILE"
    
    # Send alerts if necessary
    if [ ${#HEALTH_ISSUES[@]} -gt 0 ]; then
        send_alert "CRITICAL: System Health Issues Detected" "$report" "CRITICAL"
        log_error "Health check completed with critical issues"
        exit 1
    elif [ ${#HEALTH_WARNINGS[@]} -gt 0 ]; then
        send_alert "WARNING: System Health Warnings" "$report" "WARNING"
        log_warn "Health check completed with warnings"
        exit 2
    else
        log_success "Health check completed - all systems operational"
        exit 0
    fi
}

# Show usage
show_usage() {
    echo "Usage: $0 [options]"
    echo ""
    echo "Options:"
    echo "  --api-url URL          API endpoint URL (default: http://localhost:8000)"
    echo "  --opensearch-url URL   OpenSearch endpoint URL (default: http://localhost:9200)"
    echo "  --max-response-time MS Maximum acceptable response time in milliseconds"
    echo "  --alert-email EMAIL    Email address for alerts"
    echo "  --alert-webhook URL    Webhook URL for alerts (Slack, Discord, etc.)"
    echo "  --log-file PATH        Log file path (default: ./logs/health_check.log)"
    echo "  --help                 Show this help message"
    echo ""
    echo "Environment Variables:"
    echo "  API_URL                Same as --api-url"
    echo "  OPENSEARCH_URL         Same as --opensearch-url"
    echo "  ALERT_EMAIL            Same as --alert-email"
    echo "  ALERT_WEBHOOK          Same as --alert-webhook"
    echo "  MAX_RESPONSE_TIME_MS   Same as --max-response-time"
    echo ""
    echo "Examples:"
    echo "  $0                                    # Basic health check"
    echo "  $0 --alert-email admin@company.com   # With email alerts"
    echo "  $0 --api-url https://api.domain.com  # Custom API URL"
}

# Parse command line arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --api-url)
            API_URL="$2"
            shift 2
            ;;
        --opensearch-url)
            OPENSEARCH_URL="$2"
            shift 2
            ;;
        --max-response-time)
            MAX_RESPONSE_TIME_MS="$2"
            shift 2
            ;;
        --alert-email)
            ALERT_EMAIL="$2"
            shift 2
            ;;
        --alert-webhook)
            ALERT_WEBHOOK="$2"
            shift 2
            ;;
        --log-file)
            LOG_FILE="$2"
            shift 2
            ;;
        --help)
            show_usage
            exit 0
            ;;
        *)
            echo "Unknown option: $1"
            show_usage
            exit 1
            ;;
    esac
done

# Run the health check
run_health_check