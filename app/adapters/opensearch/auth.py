"""Authentication utilities for OpenSearch connections."""

import os
from typing import Optional, Dict, Any
import boto3
from requests_aws4auth import AWS4Auth
from opensearchpy import OpenSearch, RequestsHttpConnection


def create_opensearch_client() -> OpenSearch:
    """Create OpenSearch client with appropriate authentication."""
    opensearch_url = os.getenv('OPENSEARCH_URL')
    if not opensearch_url:
        raise ValueError("OPENSEARCH_URL environment variable is required")
    
    use_sigv4 = os.getenv('USE_SIGV4_AUTH', 'false').lower() == 'true'
    
    if use_sigv4:
        return _create_sigv4_client(opensearch_url)
    else:
        return _create_basic_auth_client(opensearch_url)


def _create_sigv4_client(opensearch_url: str) -> OpenSearch:
    """Create OpenSearch client with AWS SigV4 authentication."""
    region = os.getenv('AWS_REGION', 'us-east-1')
    service = 'es'
    
    # Get AWS credentials
    credentials = boto3.Session().get_credentials()
    if not credentials:
        raise ValueError("AWS credentials not found. Configure using AWS CLI or environment variables.")
    
    awsauth = AWS4Auth(
        credentials.access_key,
        credentials.secret_key,
        region,
        service,
        session_token=credentials.token
    )
    
    # Extract host from URL
    host = opensearch_url.replace('https://', '').replace('http://', '')
    
    return OpenSearch(
        hosts=[{'host': host, 'port': 443}],
        http_auth=awsauth,
        use_ssl=True,
        verify_certs=True,
        connection_class=RequestsHttpConnection
    )


def _create_basic_auth_client(opensearch_url: str) -> OpenSearch:
    """Create OpenSearch client with basic authentication."""
    username = os.getenv('OPENSEARCH_USERNAME', 'admin')
    password = os.getenv('OPENSEARCH_PASSWORD', 'admin')
    
    # Extract host from URL
    if opensearch_url.startswith('https://'):
        host = opensearch_url.replace('https://', '')
        use_ssl = True
        port = 443
    elif opensearch_url.startswith('http://'):
        host = opensearch_url.replace('http://', '')
        use_ssl = False  
        port = 80
    else:
        # Default to localhost for development
        host = opensearch_url
        use_ssl = False
        port = 9200
    
    # Handle port in URL
    if ':' in host:
        host, port_str = host.split(':')
        port = int(port_str)
    
    return OpenSearch(
        hosts=[{'host': host, 'port': port}],
        http_auth=(username, password),
        use_ssl=use_ssl,
        verify_certs=False,  # For local development
        ssl_show_warn=False
    )