"""RRF Fusion — Reciprocal Rank Fusion for merging multiple ranked result sets.

Implements the standard RRF formula:
    score(d) = sum_{i in retrievers} 1 / (k + rank_i(d))

where k is a constant (default 60) that smooths the rank penalty.
"""

from typing import Any


class RRFFusion:
    """Merges multiple ranked result lists using Reciprocal Rank Fusion.

    Results from different retrieval strategies (BM25, vector, graph) can
    have incomparable raw scores.  RRF converts ranks to a common scale,
    rewarding documents that appear high across multiple strategies.
    """

    # Default weights per retriever index
    DEFAULT_WEIGHTS: dict[int, float] = {
        0: 1.0,  # BM25 / lexical
        1: 1.0,  # Vector / semantic
        2: 0.5,  # Graph / structural
    }

    def __init__(
        self,
        k: int = 60,
        weights: dict[int, float] | None = None,
    ) -> None:
        """
        Args:
            k: RRF smoothing constant — higher = less penalty for low ranks
            weights: dict mapping result-set index to weight multiplier
        """
        self.k = k
        self._weights: dict[int, float] = dict(weights or self.DEFAULT_WEIGHTS)

    # ------------------------------------------------------------------
    # Fusion
    # ------------------------------------------------------------------
    def fuse(self, result_sets: list[list[dict]]) -> list[dict]:
        """Merge multiple ranked result lists using RRF.

        Each result item dict must contain at least a "doc_id" key.
        The "score" field is treated as the source rank (lower index =
        higher rank in the original list).

        Returns a single list sorted by RRF score descending.

        RRF formula:
            score(doc) = sum_i w_i / (k + rank_i(doc))
        """
        if not result_sets:
            return []

        # Determine doc_id key — check first non-empty set
        id_key = "doc_id"
        for rset in result_sets:
            if rset and "doc_id" in rset[0]:
                id_key = "doc_id"
                break
            elif rset and "id" in rset[0]:
                id_key = "id"
                break

        # Collect per-document RRF scores and metadata
        doc_scores: dict[str, float] = {}
        doc_data: dict[str, dict] = {}

        for set_idx, result_set in enumerate(result_sets):
            weight = self._weights.get(set_idx, 1.0)

            for rank, item in enumerate(result_set):
                doc_id = item.get(id_key, "")
                if not doc_id:
                    continue

                # RRF contribution for this retriever
                rrf_term = weight / (self.k + rank + 1)  # rank is 0-indexed
                doc_scores[doc_id] = doc_scores.get(doc_id, 0.0) + rrf_term

                # Keep the richest metadata across sources
                if doc_id not in doc_data:
                    doc_data[doc_id] = {
                        id_key: doc_id,
                        "contributing_retrievers": [set_idx],
                        "ranks": {set_idx: rank + 1},
                    }
                    # Copy all fields from first occurrence
                    for key, value in item.items():
                        if key not in (id_key, "score"):
                            doc_data[doc_id][key] = value
                else:
                    doc_data[doc_id]["contributing_retrievers"].append(set_idx)
                    doc_data[doc_id]["ranks"][set_idx] = rank + 1

        # Build sorted result list
        merged: list[dict] = []
        for doc_id, rrf_score in sorted(
            doc_scores.items(), key=lambda x: x[1], reverse=True
        ):
            entry = dict(doc_data[doc_id])
            entry["rrf_score"] = round(rrf_score, 6)
            merged.append(entry)

        return merged

    # ------------------------------------------------------------------
    # Weight management
    # ------------------------------------------------------------------
    def update_weights(self, new_weights: dict[int, float]) -> None:
        """Replace the retriever weight map.

        Args:
            new_weights: e.g. {0: 0.8, 1: 1.2, 2: 0.3}
        """
        self._weights = dict(new_weights)

    def get_weights(self) -> dict[int, float]:
        """Return current weight configuration."""
        return dict(self._weights)

    def set_weight(self, retriever_index: int, weight: float) -> None:
        """Set the weight for a single retriever."""
        self._weights[retriever_index] = weight

    # ------------------------------------------------------------------
    # Batch fusion
    # ------------------------------------------------------------------
    def batch_fuse(
        self,
        query_result_sets: list[list[list[dict]]],
    ) -> list[list[dict]]:
        """Fuse results for multiple queries in batch.

        Args:
            query_result_sets: list of (list of result sets per query)

        Returns:
            List of fused result lists, one per query.
        """
        return [self.fuse(result_set) for result_set in query_result_sets]
