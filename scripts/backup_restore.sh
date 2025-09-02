#!/bin/bash

set -e

# Backup and Recovery Script for Voltura Motors RAG System
# Supports both local and AWS deployments

PROJECT_NAME="voltura-rag"
BACKUP_DIR="${BACKUP_DIR:-./backups}"
AWS_REGION="${AWS_REGION:-us-east-1}"
S3_BUCKET="${S3_BACKUP_BUCKET:-}"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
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

log_debug() {
    echo -e "${BLUE}[DEBUG]${NC} $1"
}

# Create backup directory
ensure_backup_dir() {
    mkdir -p "$BACKUP_DIR"
    log_info "Backup directory: $BACKUP_DIR"
}

# Backup transcript data
backup_transcripts() {
    local timestamp=$(date +%Y%m%d_%H%M%S)
    local backup_file="$BACKUP_DIR/transcripts_$timestamp.tar.gz"
    
    log_info "Backing up transcript data..."
    
    if [ -d "data/transcripts" ]; then
        tar -czf "$backup_file" -C data transcripts/
        log_info "Transcripts backed up to: $backup_file"
        echo "$backup_file"
    else
        log_warn "No transcript data found to backup"
        return 1
    fi
}

# Backup OpenSearch index (local)
backup_opensearch_local() {
    local timestamp=$(date +%Y%m%d_%H%M%S)
    local snapshot_name="backup_$timestamp"
    local opensearch_url="${OPENSEARCH_URL:-http://localhost:9200}"
    
    log_info "Backing up OpenSearch index (local)..."
    
    # Create snapshot repository if it doesn't exist
    curl -X PUT "$opensearch_url/_snapshot/backup_repo" \
        -H 'Content-Type: application/json' \
        -d '{
            "type": "fs",
            "settings": {
                "location": "/opt/opensearch/backup"
            }
        }' 2>/dev/null || log_warn "Could not create snapshot repository"
    
    # Create snapshot
    curl -X PUT "$opensearch_url/_snapshot/backup_repo/$snapshot_name?wait_for_completion=true" \
        -H 'Content-Type: application/json' \
        -d '{
            "indices": "*",
            "ignore_unavailable": true,
            "include_global_state": false
        }'
    
    if [ $? -eq 0 ]; then
        log_info "OpenSearch snapshot created: $snapshot_name"
        echo "$snapshot_name"
    else
        log_error "Failed to create OpenSearch snapshot"
        return 1
    fi
}

# Backup OpenSearch index (AWS)
backup_opensearch_aws() {
    local timestamp=$(date +%Y%m%d_%H%M%S)
    local snapshot_name="backup_$timestamp"
    local domain_name="${PROJECT_NAME}-opensearch"
    
    log_info "Backing up OpenSearch index (AWS)..."
    
    # Get OpenSearch endpoint
    local opensearch_endpoint=$(aws opensearch describe-domain \
        --domain-name $domain_name \
        --region $AWS_REGION \
        --query 'DomainStatus.Endpoint' \
        --output text 2>/dev/null)
    
    if [ -z "$opensearch_endpoint" ] || [ "$opensearch_endpoint" = "None" ]; then
        log_error "Could not find OpenSearch domain: $domain_name"
        return 1
    fi
    
    # Create manual snapshot (requires proper IAM permissions)
    local snapshot_repo="automated-backup-repo"
    
    # Note: In production, you would use AWS OpenSearch Service's automated snapshots
    # or set up a proper snapshot repository with S3
    log_warn "AWS OpenSearch backup requires manual configuration of snapshot repository"
    log_info "Consider using AWS OpenSearch Service automated snapshots instead"
    
    return 0
}

# Backup system configuration
backup_config() {
    local timestamp=$(date +%Y%m%d_%H%M%S)
    local config_backup="$BACKUP_DIR/config_$timestamp.tar.gz"
    
    log_info "Backing up system configuration..."
    
    # Create temporary directory for config files
    local temp_dir=$(mktemp -d)
    
    # Copy important config files
    cp -r data/ingest_map.csv "$temp_dir/" 2>/dev/null || true
    cp -r prompt_system.txt "$temp_dir/" 2>/dev/null || true
    cp -r .env.example "$temp_dir/" 2>/dev/null || true
    cp -r requirements.txt "$temp_dir/" 2>/dev/null || true
    cp -r Dockerfile "$temp_dir/" 2>/dev/null || true
    
    # Create archive
    tar -czf "$config_backup" -C "$temp_dir" .
    rm -rf "$temp_dir"
    
    log_info "Configuration backed up to: $config_backup"
    echo "$config_backup"
}

# Full system backup
backup_full() {
    log_info "Starting full system backup..."
    ensure_backup_dir
    
    local timestamp=$(date +%Y%m%d_%H%M%S)
    local manifest_file="$BACKUP_DIR/backup_manifest_$timestamp.txt"
    
    # Create backup manifest
    echo "# Voltura Motors RAG System Backup Manifest" > "$manifest_file"
    echo "# Created: $(date)" >> "$manifest_file"
    echo "# Timestamp: $timestamp" >> "$manifest_file"
    echo "" >> "$manifest_file"
    
    # Backup transcripts
    if backup_file=$(backup_transcripts); then
        echo "TRANSCRIPTS=$backup_file" >> "$manifest_file"
    fi
    
    # Backup config
    if config_file=$(backup_config); then
        echo "CONFIG=$config_file" >> "$manifest_file"
    fi
    
    # Backup OpenSearch (try AWS first, then local)
    if backup_opensearch_aws 2>/dev/null; then
        echo "OPENSEARCH=AWS_AUTOMATED" >> "$manifest_file"
    elif snapshot_name=$(backup_opensearch_local 2>/dev/null); then
        echo "OPENSEARCH_SNAPSHOT=$snapshot_name" >> "$manifest_file"
    else
        echo "OPENSEARCH=FAILED" >> "$manifest_file"
        log_warn "OpenSearch backup failed"
    fi
    
    # Upload to S3 if configured
    if [ -n "$S3_BUCKET" ]; then
        log_info "Uploading backups to S3: $S3_BUCKET"
        aws s3 sync "$BACKUP_DIR" "s3://$S3_BUCKET/backups/" --region "$AWS_REGION"
    fi
    
    log_info "Full backup completed. Manifest: $manifest_file"
    cat "$manifest_file"
}

# Restore transcripts
restore_transcripts() {
    local backup_file="$1"
    
    if [ ! -f "$backup_file" ]; then
        log_error "Backup file not found: $backup_file"
        return 1
    fi
    
    log_info "Restoring transcripts from: $backup_file"
    
    # Create backup of existing data
    if [ -d "data/transcripts" ]; then
        mv data/transcripts "data/transcripts.backup.$(date +%s)"
    fi
    
    # Extract backup
    mkdir -p data
    tar -xzf "$backup_file" -C data/
    
    log_info "Transcripts restored successfully"
}

# Restore OpenSearch snapshot
restore_opensearch() {
    local snapshot_name="$1"
    local opensearch_url="${OPENSEARCH_URL:-http://localhost:9200}"
    
    log_info "Restoring OpenSearch snapshot: $snapshot_name"
    
    # Close all indices first
    curl -X POST "$opensearch_url/_all/_close"
    
    # Restore snapshot
    curl -X POST "$opensearch_url/_snapshot/backup_repo/$snapshot_name/_restore" \
        -H 'Content-Type: application/json' \
        -d '{
            "indices": "*",
            "ignore_unavailable": true,
            "include_global_state": false,
            "rename_pattern": "(.+)",
            "rename_replacement": "restored_$1"
        }'
    
    if [ $? -eq 0 ]; then
        log_info "OpenSearch snapshot restored: $snapshot_name"
    else
        log_error "Failed to restore OpenSearch snapshot"
        return 1
    fi
}

# Restore from manifest
restore_from_manifest() {
    local manifest_file="$1"
    
    if [ ! -f "$manifest_file" ]; then
        log_error "Manifest file not found: $manifest_file"
        return 1
    fi
    
    log_info "Restoring from manifest: $manifest_file"
    
    # Read manifest
    source "$manifest_file"
    
    # Restore transcripts
    if [ -n "$TRANSCRIPTS" ] && [ -f "$TRANSCRIPTS" ]; then
        restore_transcripts "$TRANSCRIPTS"
    fi
    
    # Restore OpenSearch
    if [ -n "$OPENSEARCH_SNAPSHOT" ]; then
        restore_opensearch "$OPENSEARCH_SNAPSHOT"
    fi
    
    log_info "Restore completed from manifest"
}

# List available backups
list_backups() {
    log_info "Available backups in: $BACKUP_DIR"
    
    if [ ! -d "$BACKUP_DIR" ]; then
        log_warn "Backup directory does not exist"
        return 1
    fi
    
    echo ""
    echo "📋 Backup Manifests:"
    echo "===================="
    find "$BACKUP_DIR" -name "backup_manifest_*.txt" -type f | sort -r | while read -r manifest; do
        echo "📄 $(basename "$manifest")"
        echo "   Created: $(grep "# Created:" "$manifest" | cut -d':' -f2-)"
        echo ""
    done
    
    echo "📦 Individual Backups:"
    echo "======================"
    echo "📁 Transcripts:"
    ls -la "$BACKUP_DIR"/transcripts_*.tar.gz 2>/dev/null | tail -5 || echo "   No transcript backups found"
    
    echo ""
    echo "⚙️  Configuration:"
    ls -la "$BACKUP_DIR"/config_*.tar.gz 2>/dev/null | tail -5 || echo "   No config backups found"
}

# Health check for backup system
check_backup_health() {
    log_info "Checking backup system health..."
    
    local issues=0
    
    # Check backup directory
    if [ ! -d "$BACKUP_DIR" ] || [ ! -w "$BACKUP_DIR" ]; then
        log_error "Backup directory not writable: $BACKUP_DIR"
        ((issues++))
    fi
    
    # Check source data
    if [ ! -d "data/transcripts" ]; then
        log_warn "No transcript data to backup"
        ((issues++))
    fi
    
    # Check OpenSearch connectivity
    local opensearch_url="${OPENSEARCH_URL:-http://localhost:9200}"
    if ! curl -s "$opensearch_url/_cluster/health" > /dev/null 2>&1; then
        log_warn "Cannot connect to OpenSearch at: $opensearch_url"
        ((issues++))
    fi
    
    # Check AWS CLI if S3 backup is configured
    if [ -n "$S3_BUCKET" ]; then
        if ! aws s3 ls "s3://$S3_BUCKET/" > /dev/null 2>&1; then
            log_error "Cannot access S3 bucket: $S3_BUCKET"
            ((issues++))
        fi
    fi
    
    if [ $issues -eq 0 ]; then
        log_info "✅ Backup system health check passed"
    else
        log_warn "⚠️  Backup system health check found $issues issues"
    fi
    
    return $issues
}

# Show usage information
show_usage() {
    echo "Usage: $0 <command> [options]"
    echo ""
    echo "Commands:"
    echo "  backup-full                    - Create full system backup"
    echo "  backup-transcripts             - Backup transcript data only"
    echo "  backup-config                  - Backup configuration only"
    echo "  backup-opensearch              - Backup OpenSearch index"
    echo "  restore-transcripts <file>     - Restore transcripts from backup"
    echo "  restore-manifest <file>        - Restore from backup manifest"
    echo "  list                          - List available backups"
    echo "  health                        - Check backup system health"
    echo ""
    echo "Environment Variables:"
    echo "  BACKUP_DIR                    - Backup directory (default: ./backups)"
    echo "  OPENSEARCH_URL                - OpenSearch URL (default: http://localhost:9200)"
    echo "  S3_BACKUP_BUCKET              - S3 bucket for backup storage"
    echo "  AWS_REGION                    - AWS region (default: us-east-1)"
    echo ""
    echo "Examples:"
    echo "  $0 backup-full                 # Full backup"
    echo "  $0 restore-manifest backups/backup_manifest_20240101_120000.txt"
    echo "  BACKUP_DIR=/data/backups $0 backup-full"
    echo "  S3_BACKUP_BUCKET=my-backups $0 backup-full"
}

# Main script logic
case "${1:-help}" in
    "backup-full")
        backup_full
        ;;
    "backup-transcripts")
        ensure_backup_dir
        backup_transcripts
        ;;
    "backup-config")
        ensure_backup_dir
        backup_config
        ;;
    "backup-opensearch")
        ensure_backup_dir
        backup_opensearch_aws || backup_opensearch_local
        ;;
    "restore-transcripts")
        if [ -z "$2" ]; then
            log_error "Please specify backup file"
            show_usage
            exit 1
        fi
        restore_transcripts "$2"
        ;;
    "restore-manifest")
        if [ -z "$2" ]; then
            log_error "Please specify manifest file"
            show_usage
            exit 1
        fi
        restore_from_manifest "$2"
        ;;
    "list")
        list_backups
        ;;
    "health")
        check_backup_health
        ;;
    "help"|*)
        show_usage
        ;;
esac