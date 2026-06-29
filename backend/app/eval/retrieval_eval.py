"""RetrievalEvaluator — computes retrieval metrics: MRR, NDCG, Recall, Precision.

Configurable K values: 5, 10, 20 by default.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple


@dataclass
class RetrievalMetrics:
    """Container for retrieval evaluation metrics at various K cutoffs."""
    mrr: Dict[int, float] = field(default_factory=dict)       # MRR@K
    ndcg: Dict[int, float] = field(default_factory=dict)      # NDCG@K
    recall: Dict[int, float] = field(default_factory=dict)    # Recall@K
    precision: Dict[int, float] = field(default_factory=dict) # Precision@K
    num_queries: int = 0
    avg_mrr: float = 0.0
    avg_ndcg_at_10: float = 0.0
    avg_recall_at_10: float = 0.0
    avg_precision_at_10: float = 0.0


@dataclass
class QueryResult:
    """Result of a single retrieval query evaluation."""
    query_id: str = ""
    query_text: str = ""
    retrieved_ids: List[str] = field(default_factory=list)
    relevant_ids: Set[str] = field(default_factory=set)
    relevance_scores: Dict[str, float] = field(default_factory=dict)  # doc_id -> relevance (0-3)
    mrr: Dict[int, float] = field(default_factory=dict)
    ndcg: Dict[int, float] = field(default_factory=dict)
    recall: Dict[int, float] = field(default_factory=dict)
    precision: Dict[int, float] = field(default_factory=dict)


class RetrievalEvaluator:
    """Computes standard retrieval evaluation metrics.

    Usage::

        evaluator = RetrievalEvaluator()
        results = evaluator.evaluate_queries(
            queries=[
                {"query_id": "q1", "retrieved": ["d1", "d2", "d3"], "relevant": {"d1", "d3"}},
                ...
            ]
        )
        print(f"MRR@10: {results.avg_mrr:.4f}")
    """

    DEFAULT_K_VALUES: List[int] = [5, 10, 20]

    def __init__(self, k_values: Optional[List[int]] = None):
        self.k_values = k_values or self.DEFAULT_K_VALUES

    # ── Public API ──────────────────────────────────────────────────────────

    def evaluate_queries(
        self,
        queries: List[Dict[str, Any]],
    ) -> RetrievalMetrics:
        """Evaluate a batch of queries and return aggregated metrics.

        Each query dict should have:
          - query_id: str
          - retrieved: List[str]  (ranked doc IDs)
          - relevant: Set[str] | List[str]  (relevant doc IDs)
          - relevance_scores (optional): Dict[str, float] for NDCG
        """
        all_results: List[QueryResult] = []
        for q in queries:
            result = self.evaluate_single(
                query_id=str(q.get("query_id", "")),
                query_text=str(q.get("query_text", "")),
                retrieved_ids=[str(d) for d in q.get("retrieved", [])],
                relevant_ids=set(str(d) for d in q.get("relevant", [])),
                relevance_scores={
                    str(k): float(v)
                    for k, v in q.get("relevance_scores", {}).items()
                },
            )
            all_results.append(result)

        return self.aggregate(all_results)

    def evaluate_single(
        self,
        query_id: str,
        query_text: str,
        retrieved_ids: List[str],
        relevant_ids: Set[str],
        relevance_scores: Optional[Dict[str, float]] = None,
    ) -> QueryResult:
        """Compute all metrics for a single query."""
        result = QueryResult(
            query_id=query_id,
            query_text=query_text,
            retrieved_ids=retrieved_ids,
            relevant_ids=relevant_ids,
            relevance_scores=relevance_scores or {},
        )

        for k in self.k_values:
            result.mrr[k] = self._mrr_at_k(retrieved_ids, relevant_ids, k)
            result.ndcg[k] = self._ndcg_at_k(retrieved_ids, relevance_scores or {}, k)
            result.recall[k] = self._recall_at_k(retrieved_ids, relevant_ids, k)
            result.precision[k] = self._precision_at_k(retrieved_ids, relevant_ids, k)

        return result

    def aggregate(self, results: List[QueryResult]) -> RetrievalMetrics:
        """Aggregate per-query results into overall metrics."""
        if not results:
            return RetrievalMetrics(num_queries=0)

        metrics = RetrievalMetrics(num_queries=len(results))

        for k in self.k_values:
            metrics.mrr[k] = sum(r.mrr[k] for r in results) / len(results)
            metrics.ndcg[k] = sum(r.ndcg[k] for r in results) / len(results)
            metrics.recall[k] = sum(r.recall[k] for r in results) / len(results)
            metrics.precision[k] = sum(r.precision[k] for r in results) / len(results)

        metrics.avg_mrr = metrics.mrr.get(10, metrics.mrr.get(self.k_values[0], 0.0))
        metrics.avg_ndcg_at_10 = metrics.ndcg.get(10, 0.0)
        metrics.avg_recall_at_10 = metrics.recall.get(10, 0.0)
        metrics.avg_precision_at_10 = metrics.precision.get(10, 0.0)

        return metrics

    # ── Metric implementations ──────────────────────────────────────────────

    def _mrr_at_k(
        self, retrieved: List[str], relevant: Set[str], k: int
    ) -> float:
        """Mean Reciprocal Rank at K.

        MRR = 1 / rank_of_first_relevant, or 0 if none found in top-K.
        """
        for rank, doc_id in enumerate(retrieved[:k], start=1):
            if doc_id in relevant:
                return 1.0 / rank
        return 0.0

    def _recall_at_k(
        self, retrieved: List[str], relevant: Set[str], k: int
    ) -> float:
        """Recall at K.

        Recall@K = |retrieved[:k] ∩ relevant| / |relevant|
        """
        if not relevant:
            return 0.0
        top_k = set(retrieved[:k])
        return len(top_k & relevant) / len(relevant)

    def _precision_at_k(
        self, retrieved: List[str], relevant: Set[str], k: int
    ) -> float:
        """Precision at K.

        Precision@K = |retrieved[:k] ∩ relevant| / k
        """
        if k <= 0:
            return 0.0
        top_k = retrieved[:k]
        if not top_k:
            return 0.0
        return len(set(top_k) & relevant) / len(top_k)

    def _ndcg_at_k(
        self,
        retrieved: List[str],
        relevance_scores: Dict[str, float],
        k: int,
    ) -> float:
        """Normalized Discounted Cumulative Gain at K.

        NDCG@K = DCG@K / IDCG@K
        Uses 3-point relevance scale by default (0=irrelevant, 1=partial, 2=relevant, 3=highly relevant).
        """
        if not retrieved or not relevance_scores:
            return 0.0

        top_k = retrieved[:k]
        dcg = 0.0
        for rank, doc_id in enumerate(top_k, start=1):
            rel = relevance_scores.get(doc_id, 0.0)
            if rel > 0:
                dcg += (2.0 ** rel - 1.0) / math.log2(rank + 1)

        # Ideal DCG: sort all docs by relevance score descending
        all_relevant_sorted = sorted(
            relevance_scores.values(), reverse=True
        )[:k]
        idcg = 0.0
        for rank, rel in enumerate(all_relevant_sorted, start=1):
            if rel > 0:
                idcg += (2.0 ** rel - 1.0) / math.log2(rank + 1)

        return dcg / idcg if idcg > 0 else 0.0

    # ── Utility: generate per-query report ──────────────────────────────────

    def generate_report(
        self, results: List[QueryResult]
    ) -> Dict[str, Any]:
        """Generate a detailed JSON-serializable report."""
        aggregated = self.aggregate(results)

        per_query = []
        for r in results:
            per_query.append({
                "query_id": r.query_id,
                "query_text": r.query_text[:100],
                "retrieved_count": len(r.retrieved_ids),
                "relevant_count": len(r.relevant_ids),
                "mrr": {str(k): round(v, 4) for k, v in r.mrr.items()},
                "ndcg": {str(k): round(v, 4) for k, v in r.ndcg.items()},
                "recall": {str(k): round(v, 4) for k, v in r.recall.items()},
                "precision": {str(k): round(v, 4) for k, v in r.precision.items()},
            })

        return {
            "num_queries": aggregated.num_queries,
            "aggregated": {
                "mrr": {str(k): round(v, 4) for k, v in aggregated.mrr.items()},
                "ndcg": {str(k): round(v, 4) for k, v in aggregated.ndcg.items()},
                "recall": {str(k): round(v, 4) for k, v in aggregated.recall.items()},
                "precision": {str(k): round(v, 4) for k, v in aggregated.precision.items()},
                "avg_mrr": round(aggregated.avg_mrr, 4),
                "avg_ndcg_at_10": round(aggregated.avg_ndcg_at_10, 4),
                "avg_recall_at_10": round(aggregated.avg_recall_at_10, 4),
                "avg_precision_at_10": round(aggregated.avg_precision_at_10, 4),
            },
            "per_query": per_query,
        }

    # ── Convenience: load from JSON file ────────────────────────────────────
    @classmethod
    def from_jsonl(cls, path: str) -> "RetrievalMetrics":
        """Load query results from a JSONL file and evaluate."""
        import json

        queries = []
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    queries.append(json.loads(line))

        evaluator = cls()
        return evaluator.evaluate_queries(queries)
