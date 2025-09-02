"""Utilities for re-ranking search results using MMR (Maximal Marginal Relevance)."""

import numpy as np
from typing import List
from app.domain.entities import SearchResult


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    """Calculate cosine similarity between two vectors."""
    dot_product = np.dot(a, b)
    norm_a = np.linalg.norm(a)
    norm_b = np.linalg.norm(b)
    
    if norm_a == 0 or norm_b == 0:
        return 0.0
    
    return dot_product / (norm_a * norm_b)


def mmr_rerank(
    search_results: List[SearchResult],
    query_embedding: np.ndarray,
    lambda_param: float = 0.5,
    top_k: int = None
) -> List[SearchResult]:
    """
    Re-rank search results using Maximal Marginal Relevance (MMR).
    
    MMR balances relevance to the query with diversity among results.
    
    Args:
        search_results: Initial search results from vector store
        query_embedding: The original query embedding
        lambda_param: Balance between relevance (1.0) and diversity (0.0)
        top_k: Number of results to return (default: all)
        
    Returns:
        Re-ranked search results
    """
    if not search_results:
        return []
    
    if top_k is None:
        top_k = len(search_results)
    
    top_k = min(top_k, len(search_results))
    
    # Extract embeddings and calculate similarities to query
    candidates = search_results.copy()
    selected = []
    
    while len(selected) < top_k and candidates:
        if not selected:
            # First selection: most relevant to query
            best_idx = 0
            best_score = candidates[0].score
            
            for i, result in enumerate(candidates):
                if result.score > best_score:
                    best_score = result.score
                    best_idx = i
        else:
            # Subsequent selections: balance relevance and diversity
            best_idx = 0
            best_mmr_score = float('-inf')
            
            for i, candidate in enumerate(candidates):
                if candidate.chunk.embedding is None:
                    continue
                
                # Relevance to query (use original search score)
                relevance = candidate.score
                
                # Maximum similarity to already selected items (diversity penalty)
                max_sim = 0.0
                for selected_result in selected:
                    if selected_result.chunk.embedding is not None:
                        sim = cosine_similarity(
                            candidate.chunk.embedding,
                            selected_result.chunk.embedding
                        )
                        max_sim = max(max_sim, sim)
                
                # MMR score: balance relevance and diversity
                mmr_score = lambda_param * relevance - (1 - lambda_param) * max_sim
                
                if mmr_score > best_mmr_score:
                    best_mmr_score = mmr_score
                    best_idx = i
        
        # Move best candidate to selected
        selected.append(candidates.pop(best_idx))
    
    return selected