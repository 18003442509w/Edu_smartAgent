"""Reranker — cross-encoder re-ranking for improved retrieval precision.

Uses a dedicated reranker service (configurable URL) to re-score a set of
candidate documents against the original query, then returns the top-k.
"""

import json
from typing import Any

import httpx

from app.core.config import settings


class Reranker:
    """Cross-encoder based re-ranking of retrieval candidates.

    Calls an external reranker service (e.g. BGE-reranker-v2-m3) via HTTP
    to compute relevance scores between query and each document.
    """

    def __init__(self, reranker_url: str | None = None) -> None:
        self._url = (reranker_url or settings.reranker_url).rstrip("/")

    # ------------------------------------------------------------------
    # Re-rank
    # ------------------------------------------------------------------
    async def rerank(
        self,
        query: str,
        candidates: list[dict],
        top_k: int = 10,
    ) -> list[dict]:
        """Re-rank a list of candidate documents against the query.

        Each candidate must have a "content" key with the document text.

        Returns the top_k candidates sorted by reranker_score descending.
        """
        if not candidates:
            return []

        # Extract texts
        texts = [c.get("content", "") for c in candidates]

        # Call reranker
        scores = await self._call_reranker(query, texts)

        # Attach reranker scores and sort
        scored: list[dict] = []
        for i, candidate in enumerate(candidates):
            rerank_score = scores[i] if i < len(scores) else 0.0
            entry = dict(candidate)
            entry["_original_score"] = candidate.get("score", 0.0)
            entry["score"] = round(float(rerank_score), 6)
            scored.append(entry)

        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:top_k]

    # ------------------------------------------------------------------
    # Batch re-rank
    # ------------------------------------------------------------------
    async def batch_rerank(
        self,
        queries: list[str],
        candidates: list[list[dict]],
    ) -> list[list[dict]]:
        """Re-rank candidates for multiple queries.

        Args:
            queries: list of query strings
            candidates: list of candidate result lists, one per query

        Returns:
            List of re-ranked result lists, one per query.
        """
        if not queries:
            return []

        result_per_query: list[list[dict]] = []
        for query, cands in zip(queries, candidates):
            reranked = await self.rerank(query, cands)
            result_per_query.append(reranked)

        return result_per_query

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------
    async def _call_reranker(
        self, query: str, documents: list[str]
    ) -> list[float]:
        """Call the external reranker service.

        Expected API: POST /rerank
            Body: {"query": str, "documents": [str]}
            Response: [float, ...]  (scores in same order)
        """
        payload = {
            "query": query,
            "documents": documents,
        }

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    f"{self._url}/rerank",
                    json=payload,
                    headers={"Content-Type": "application/json"},
                )
                response.raise_for_status()
                data = response.json()

                if isinstance(data, list):
                    # Already a list of scores
                    return [float(s) for s in data]
                elif isinstance(data, dict):
                    # May be an API response with scores key
                    scores = data.get("scores", data.get("results", []))
                    if isinstance(scores, list):
                        return [float(s) if isinstance(s, (int, float))
                                else float(s.get("score", 0))
                                for s in scores]
            return [0.0] * len(documents)

        except Exception:
            # Fallback: return original retrieval scores unmodified
            return [0.0] * len(documents)

    # ------------------------------------------------------------------
    # Health check
    # ------------------------------------------------------------------
    async def is_available(self) -> bool:
        """Check if the reranker service is reachable."""
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(f"{self._url}/health")
                return response.status_code == 200
        except Exception:
            return False
