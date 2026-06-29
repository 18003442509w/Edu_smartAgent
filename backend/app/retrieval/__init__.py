"""Hybrid Retrieval Pipeline — multi-strategy document retrieval.

Components:
- bm25_search: lexical (sparse) retrieval via BM25
- vector_search: semantic (dense) retrieval via embeddings
- graph_search: knowledge-graph traversal retrieval
- rrf_fusion: Reciprocal Rank Fusion merging
- reranker: cross-encoder re-ranking
- graph_rag: GraphRAG enhancement (community detection + summarization)
"""

from app.retrieval.bm25_search import BM25Search
from app.retrieval.vector_search import VectorSearch
from app.retrieval.graph_search import GraphSearch
from app.retrieval.rrf_fusion import RRFFusion
from app.retrieval.reranker import Reranker
from app.retrieval.graph_rag import GraphRAG

__all__ = [
    "BM25Search",
    "VectorSearch",
    "GraphSearch",
    "RRFFusion",
    "Reranker",
    "GraphRAG",
]
