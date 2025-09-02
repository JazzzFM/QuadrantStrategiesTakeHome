"""Metrics collection and monitoring utilities."""

import time
from functools import wraps
from typing import Dict, List, Optional
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass
class MetricEntry:
    """Single metric entry with timestamp."""
    value: float
    timestamp: datetime
    labels: Dict[str, str] = None


class MetricsCollector:
    """In-memory metrics collector for monitoring RAG system performance."""
    
    def __init__(self, retention_minutes: int = 60):
        self.metrics = defaultdict(lambda: deque())
        self.retention_period = timedelta(minutes=retention_minutes)
    
    def record(self, metric_name: str, value: float, labels: Dict[str, str] = None):
        """Record a metric value."""
        entry = MetricEntry(
            value=value,
            timestamp=datetime.utcnow(),
            labels=labels or {}
        )
        
        self.metrics[metric_name].append(entry)
        self._cleanup_old_metrics(metric_name)
    
    def increment(self, metric_name: str, labels: Dict[str, str] = None):
        """Increment a counter metric."""
        self.record(metric_name, 1.0, labels)
    
    def get_metric_summary(self, metric_name: str, minutes: int = 5) -> Dict:
        """Get summary statistics for a metric over the last N minutes."""
        cutoff_time = datetime.utcnow() - timedelta(minutes=minutes)
        values = [
            entry.value for entry in self.metrics[metric_name]
            if entry.timestamp >= cutoff_time
        ]
        
        if not values:
            return {"count": 0}
        
        return {
            "count": len(values),
            "sum": sum(values),
            "avg": sum(values) / len(values),
            "min": min(values),
            "max": max(values)
        }
    
    def get_all_metrics(self) -> Dict[str, Dict]:
        """Get summary of all metrics."""
        return {
            metric_name: self.get_metric_summary(metric_name)
            for metric_name in self.metrics.keys()
        }
    
    def _cleanup_old_metrics(self, metric_name: str):
        """Remove metrics older than retention period."""
        cutoff_time = datetime.utcnow() - self.retention_period
        metric_queue = self.metrics[metric_name]
        
        while metric_queue and metric_queue[0].timestamp < cutoff_time:
            metric_queue.popleft()


# Global metrics collector
metrics = MetricsCollector()


def timed_operation(metric_name: str, labels: Dict[str, str] = None):
    """Decorator to time operations and record metrics."""
    def decorator(func):
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            start_time = time.time()
            try:
                result = await func(*args, **kwargs)
                success_labels = {**(labels or {}), "status": "success"}
                metrics.record(f"{metric_name}_duration_ms", 
                             (time.time() - start_time) * 1000, 
                             success_labels)
                metrics.increment(f"{metric_name}_total", success_labels)
                return result
            except Exception as e:
                error_labels = {**(labels or {}), "status": "error", "error_type": type(e).__name__}
                metrics.record(f"{metric_name}_duration_ms", 
                             (time.time() - start_time) * 1000, 
                             error_labels)
                metrics.increment(f"{metric_name}_total", error_labels)
                raise
        
        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            start_time = time.time()
            try:
                result = func(*args, **kwargs)
                success_labels = {**(labels or {}), "status": "success"}
                metrics.record(f"{metric_name}_duration_ms", 
                             (time.time() - start_time) * 1000, 
                             success_labels)
                metrics.increment(f"{metric_name}_total", success_labels)
                return result
            except Exception as e:
                error_labels = {**(labels or {}), "status": "error", "error_type": type(e).__name__}
                metrics.record(f"{metric_name}_duration_ms", 
                             (time.time() - start_time) * 1000, 
                             error_labels)
                metrics.increment(f"{metric_name}_total", error_labels)
                raise
        
        # Return appropriate wrapper based on whether function is async
        import asyncio
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        else:
            return sync_wrapper
    
    return decorator


def record_rag_metrics(question_length: int, chunks_found: int, quotes_count: int, 
                      total_duration_ms: float):
    """Record comprehensive RAG operation metrics."""
    metrics.record("rag_question_length", question_length)
    metrics.record("rag_chunks_found", chunks_found)
    metrics.record("rag_quotes_count", quotes_count)
    metrics.record("rag_total_duration_ms", total_duration_ms)
    metrics.increment("rag_requests_total")


def record_embedding_metrics(text_count: int, total_tokens: int, duration_ms: float):
    """Record embedding operation metrics."""
    metrics.record("embedding_text_count", text_count)
    metrics.record("embedding_tokens_total", total_tokens)
    metrics.record("embedding_duration_ms", duration_ms)
    metrics.increment("embedding_requests_total")


def record_search_metrics(query_vector_dim: int, results_count: int, duration_ms: float):
    """Record vector search metrics."""
    metrics.record("search_vector_dimension", query_vector_dim)
    metrics.record("search_results_count", results_count)
    metrics.record("search_duration_ms", duration_ms)
    metrics.increment("search_requests_total")