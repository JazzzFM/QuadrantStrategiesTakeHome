"""Structured logging configuration for the RAG system."""

import logging
import sys
import json
from datetime import datetime
from typing import Dict, Any
import uuid


class StructuredLogger:
    """Structured JSON logger for production monitoring."""
    
    def __init__(self, name: str = "voltura-rag"):
        self.logger = logging.getLogger(name)
        self.logger.setLevel(logging.INFO)
        
        # Remove default handlers
        self.logger.handlers.clear()
        
        # Add structured handler
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(JSONFormatter())
        self.logger.addHandler(handler)
    
    def info(self, message: str, **kwargs):
        """Log info message with context."""
        self._log(logging.INFO, message, kwargs)
    
    def warning(self, message: str, **kwargs):
        """Log warning message with context."""
        self._log(logging.WARNING, message, kwargs)
    
    def error(self, message: str, **kwargs):
        """Log error message with context."""
        self._log(logging.ERROR, message, kwargs)
    
    def _log(self, level: int, message: str, context: Dict[str, Any]):
        """Internal logging method."""
        extra = {
            'context': context,
            'request_id': context.get('request_id', str(uuid.uuid4()))
        }
        self.logger.log(level, message, extra=extra)


class JSONFormatter(logging.Formatter):
    """Custom JSON formatter for structured logs."""
    
    def format(self, record):
        log_entry = {
            'timestamp': datetime.utcnow().isoformat() + 'Z',
            'level': record.levelname,
            'message': record.getMessage(),
            'module': record.module,
            'function': record.funcName,
            'line': record.lineno
        }
        
        # Add context if available
        if hasattr(record, 'context'):
            log_entry['context'] = record.context
        
        # Add request ID if available
        if hasattr(record, 'request_id'):
            log_entry['request_id'] = record.request_id
        
        # Add exception info if present
        if record.exc_info:
            log_entry['exception'] = self.formatException(record.exc_info)
        
        return json.dumps(log_entry)


# Global logger instance
logger = StructuredLogger()


def log_rag_operation(operation: str, duration_ms: float, **context):
    """Log RAG operation with performance metrics."""
    logger.info(
        f"RAG operation completed: {operation}",
        operation=operation,
        duration_ms=duration_ms,
        **context
    )


def log_api_request(method: str, path: str, status_code: int, duration_ms: float, **context):
    """Log API request with performance metrics."""
    logger.info(
        f"API request: {method} {path}",
        method=method,
        path=path,
        status_code=status_code,
        duration_ms=duration_ms,
        **context
    )


def log_error(error: Exception, context: Dict[str, Any] = None):
    """Log error with full context."""
    logger.error(
        f"Error occurred: {str(error)}",
        error_type=type(error).__name__,
        error_message=str(error),
        **(context or {})
    )