"""ContextEvaluator — evaluates context efficiency across the memory pipeline.

Metrics:
  - Context hit rate (injected context actually used by the LLM)
  - Token hit rate (useful tokens / total injected tokens)
  - Compression ratio (L0 → L1 → L2)
  - Cache hit rate (Redis L0 / L1 cache)
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


@dataclass
class ContextEfficiencyMetrics:
    """Aggregated context efficiency metrics."""
    total_sessions: int = 0

    # Context hit rate
    context_hit_rate: float = 0.0          # Fraction of injected context actually cited/referenced
    avg_injected_contexts: float = 0.0
    avg_used_contexts: float = 0.0

    # Token efficiency
    token_hit_rate: float = 0.0            # Useful tokens / total injected tokens
    avg_total_tokens_injected: float = 0.0
    avg_useful_tokens: float = 0.0
    avg_wasted_tokens: float = 0.0

    # Compression ratios
    l0_to_l1_ratio: float = 0.0            # L1 size / L0 size
    l1_to_l2_ratio: float = 0.0            # L2 size / L1 size
    overall_compression: float = 0.0        # L2 size / L0 size
    avg_l0_tokens: float = 0.0
    avg_l1_tokens: float = 0.0
    avg_l2_tokens: float = 0.0

    # Cache efficiency
    l0_cache_hit_rate: float = 0.0         # Redis L0 hits / total lookups
    l1_cache_hit_rate: float = 0.0         # Redis L1 hits / total lookups
    total_cache_lookups: int = 0
    l0_hits: int = 0
    l1_hits: int = 0


@dataclass
class SessionContextStats:
    """Per-session context statistics."""
    session_id: str = ""
    contexts_injected: int = 0
    contexts_used: int = 0
    tokens_injected: int = 0
    tokens_useful: int = 0
    l0_tokens: int = 0
    l1_tokens: int = 0
    l2_tokens: int = 0
    cache_lookups: int = 0
    l0_cache_hits: int = 0
    l1_cache_hits: int = 0


class ContextEvaluator:
    """Evaluates the efficiency of the context management pipeline.

    Works by comparing what was injected into the context window against
    what was actually used by the model (via citation analysis).

    Usage::

        evaluator = ContextEvaluator()
        sessions = [
            {"session_id": "s1", "contexts_injected": 5, "contexts_used": 3, ...},
        ]
        metrics = evaluator.evaluate(sessions)
    """

    def __init__(self):
        pass

    # ── Public API ──────────────────────────────────────────────────────────

    def evaluate(
        self,
        sessions: List[Dict[str, Any]],
    ) -> ContextEfficiencyMetrics:
        """Evaluate context efficiency across sessions.

        Each session dict should contain:
          - session_id, contexts_injected, contexts_used
          - tokens_injected, tokens_useful (or token_usage breakdown)
          - l0_tokens, l1_tokens, l2_tokens (optional)
          - cache_lookups, l0_cache_hits, l1_cache_hits (optional)
        """
        parsed: List[SessionContextStats] = []
        for s in sessions:
            parsed.append(self._parse_session(s))

        return self._aggregate(parsed)

    def evaluate_with_retrieved_info(
        self,
        sessions: List[Dict[str, Any]],
        retrieved_contexts: List[Dict[str, Any]],
    ) -> ContextEfficiencyMetrics:
        """Evaluate with explicit information about retrieved and used contexts.

        retrieved_contexts items should have:
          - session_id, contexts (list of context dicts with id and tokens)
          - used_context_ids (list of actually cited context IDs)
        """
        merged = []
        for session in sessions:
            sid = session.get("session_id", "")
            matching_retrieved = [
                r for r in retrieved_contexts
                if r.get("session_id") == sid
            ]

            context_stats = {
                "contexts_injected": len(matching_retrieved[0].get("contexts", [])) if matching_retrieved else 0,
                "contexts_used": len(matching_retrieved[0].get("used_context_ids", [])) if matching_retrieved else 0,
            }
            merged.append({**session, **context_stats})

        return self.evaluate(merged)

    # ── Parsing ─────────────────────────────────────────────────────────────

    def _parse_session(self, s: Dict[str, Any]) -> SessionContextStats:
        """Parse a raw session dict into structured stats."""
        token_usage = s.get("token_usage", {})

        return SessionContextStats(
            session_id=str(s.get("session_id", "")),
            contexts_injected=int(s.get("contexts_injected", 0) or 0),
            contexts_used=int(s.get("contexts_used", 0) or 0),
            tokens_injected=int(s.get("tokens_injected", token_usage.get("prompt_tokens", 0)) or 0),
            tokens_useful=int(s.get("tokens_useful", token_usage.get("useful_tokens", 0)) or 0),
            l0_tokens=int(s.get("l0_tokens", 0) or 0),
            l1_tokens=int(s.get("l1_tokens", 0) or 0),
            l2_tokens=int(s.get("l2_tokens", 0) or 0),
            cache_lookups=int(s.get("cache_lookups", 0) or 0),
            l0_cache_hits=int(s.get("l0_cache_hits", 0) or 0),
            l1_cache_hits=int(s.get("l1_cache_hits", 0) or 0),
        )

    # ── Aggregation ─────────────────────────────────────────────────────────

    def _aggregate(
        self, stats: List[SessionContextStats]
    ) -> ContextEfficiencyMetrics:
        """Aggregate per-session context stats."""
        if not stats:
            return ContextEfficiencyMetrics()

        n = len(stats)
        metrics = ContextEfficiencyMetrics(total_sessions=n)

        # Context hit rate
        total_injected_contexts = sum(s.contexts_injected for s in stats)
        total_used_contexts = sum(s.contexts_used for s in stats)
        metrics.context_hit_rate = (
            total_used_contexts / total_injected_contexts
            if total_injected_contexts > 0
            else 0.0
        )
        metrics.avg_injected_contexts = total_injected_contexts / n
        metrics.avg_used_contexts = total_used_contexts / n

        # Token efficiency
        total_tokens_injected = sum(s.tokens_injected for s in stats)
        total_useful_tokens = sum(s.tokens_useful for s in stats)
        metrics.token_hit_rate = (
            total_useful_tokens / total_tokens_injected
            if total_tokens_injected > 0
            else 0.0
        )
        metrics.avg_total_tokens_injected = total_tokens_injected / n
        metrics.avg_useful_tokens = total_useful_tokens / n
        metrics.avg_wasted_tokens = (
            (total_tokens_injected - total_useful_tokens) / n
        )

        # Compression ratios (average across sessions)
        sessions_with_l0 = [s for s in stats if s.l0_tokens > 0]
        if sessions_with_l0:
            l0_sum = sum(s.l0_tokens for s in sessions_with_l0)
            l1_sum = sum(s.l1_tokens for s in sessions_with_l0)
            l2_sum = sum(s.l2_tokens for s in sessions_with_l0)
            sn = len(sessions_with_l0)

            metrics.avg_l0_tokens = l0_sum / sn
            metrics.avg_l1_tokens = l1_sum / sn
            metrics.avg_l2_tokens = l2_sum / sn
            metrics.l0_to_l1_ratio = l1_sum / l0_sum if l0_sum > 0 else 0.0
            metrics.l1_to_l2_ratio = l2_sum / l1_sum if l1_sum > 0 else 0.0
            metrics.overall_compression = l2_sum / l0_sum if l0_sum > 0 else 0.0

        # Cache efficiency
        total_lookups = sum(s.cache_lookups for s in stats)
        l0_hits = sum(s.l0_cache_hits for s in stats)
        l1_hits = sum(s.l1_cache_hits for s in stats)

        metrics.total_cache_lookups = total_lookups
        metrics.l0_hits = l0_hits
        metrics.l1_hits = l1_hits
        metrics.l0_cache_hit_rate = l0_hits / total_lookups if total_lookups > 0 else 0.0
        metrics.l1_cache_hit_rate = (l1_hits / (total_lookups - l0_hits)) if (total_lookups - l0_hits) > 0 else 0.0

        return metrics

    # ── Cache monitoring ────────────────────────────────────────────────────

    async def get_cache_stats(self) -> Dict[str, Any]:
        """Query Redis for current cache statistics."""
        from app.core.redis_client import redis_client

        try:
            l0_keys = await redis_client.dbsize()  # Approximate
            # Use INFO command for memory stats
            info = await redis_client.info("stats")
            hits = info.get("keyspace_hits", 0)
            misses = info.get("keyspace_misses", 0)
            total = hits + misses

            return {
                "total_keys": l0_keys,
                "cache_hits": hits,
                "cache_misses": misses,
                "hit_rate": hits / total if total > 0 else 0.0,
                "memory_used_bytes": info.get("used_memory", 0),
            }
        except Exception as exc:
            logger.error("Failed to get cache stats: %s", exc)
            return {"error": str(exc)}

    # ── Report generation ───────────────────────────────────────────────────

    def generate_report(
        self, metrics: ContextEfficiencyMetrics
    ) -> Dict[str, Any]:
        """Generate a JSON-serializable context efficiency report."""
        return {
            "total_sessions": metrics.total_sessions,
            "context_hit": {
                "context_hit_rate": round(metrics.context_hit_rate, 4),
                "avg_injected_contexts": round(metrics.avg_injected_contexts, 1),
                "avg_used_contexts": round(metrics.avg_used_contexts, 1),
            },
            "token_efficiency": {
                "token_hit_rate": round(metrics.token_hit_rate, 4),
                "avg_total_tokens_injected": round(metrics.avg_total_tokens_injected, 0),
                "avg_useful_tokens": round(metrics.avg_useful_tokens, 0),
                "avg_wasted_tokens": round(metrics.avg_wasted_tokens, 0),
            },
            "compression": {
                "l0_to_l1_ratio": round(metrics.l0_to_l1_ratio, 4),
                "l1_to_l2_ratio": round(metrics.l1_to_l2_ratio, 4),
                "overall_compression": round(metrics.overall_compression, 4),
                "avg_l0_tokens": round(metrics.avg_l0_tokens, 0),
                "avg_l1_tokens": round(metrics.avg_l1_tokens, 0),
                "avg_l2_tokens": round(metrics.avg_l2_tokens, 0),
            },
            "cache": {
                "l0_cache_hit_rate": round(metrics.l0_cache_hit_rate, 4),
                "l1_cache_hit_rate": round(metrics.l1_cache_hit_rate, 4),
                "total_cache_lookups": metrics.total_cache_lookups,
                "l0_hits": metrics.l0_hits,
                "l1_hits": metrics.l1_hits,
            },
        }
