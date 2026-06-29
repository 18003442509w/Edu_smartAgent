"""PatternMiner — Celery task that periodically mines patterns from experiences.

Runs daily (or on-demand) to:
  1. Cluster successful task patterns → what works
  2. Cluster failure patterns → what doesn't work
  3. Detect emerging needs (high-frequency requests with no Skill coverage)
  4. Store findings to LongTermMemory for later distillation.
"""

from __future__ import annotations

import json
import logging
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

from app.core.celery_app import celery_app
from app.core.redis_client import redis_client
from app.core.database import async_session_factory
from app.evolution.experience_collector import ExperienceCollector

logger = logging.getLogger(__name__)


@dataclass
class PatternCluster:
    """A cluster of similar experiences."""
    cluster_id: str = ""
    label: str = ""  # "successful", "failing", "emerging_need"
    intents: List[str] = field(default_factory=list)
    agent_combinations: List[Tuple[str, ...]] = field(default_factory=list)
    common_errors: List[str] = field(default_factory=list)
    avg_latency_ms: float = 0.0
    avg_confidence: float = 0.0
    sample_size: int = 0
    representative_examples: List[Dict[str, Any]] = field(default_factory=list)
    keywords: List[str] = field(default_factory=list)
    mined_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


@dataclass
class MiningReport:
    """Aggregate report from a mining cycle."""
    successful_patterns: List[PatternCluster] = field(default_factory=list)
    failure_patterns: List[PatternCluster] = field(default_factory=list)
    emerging_needs: List[PatternCluster] = field(default_factory=list)
    total_experiences_analyzed: int = 0
    mined_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class PatternMiner:
    """Mines patterns from collected experience data.

    This is the analytical core of the self-evolution loop.  It is designed
    to be invoked both as a Celery periodic task and programmatically.
    """

    MIN_EXPERIENCES = 50  # Minimum experiences before mining runs
    MIN_CLUSTER_SIZE = 5   # Minimum experiences to form a cluster
    CLUSTER_KEY = "evolution:mining_report:latest"

    def __init__(self) -> None:
        self.collector = ExperienceCollector()

    # ── Celery task entry point ─────────────────────────────────────────────

    @staticmethod
    @celery_app.task(name="evolution.mine_patterns", bind=True)
    def mine_patterns_task(self, min_experiences: int = 50) -> Dict[str, Any]:
        """Celery task wrapper for daily pattern mining."""
        miner = PatternMiner()
        return miner.mine(min_experiences=min_experiences)

    # ── Mining logic ────────────────────────────────────────────────────────

    def mine(self, min_experiences: int = 50) -> Dict[str, Any]:
        """Execute a full mining cycle.

        Returns a dict representation of the MiningReport.
        """
        logger.info("Starting pattern mining cycle …")

        experiences = self._fetch_experiences(min_experiences)
        if experiences is None:
            return {"status": "insufficient_data", "count": 0}

        report = MiningReport(total_experiences_analyzed=len(experiences))

        # Split into success and failure buckets
        successes = [e for e in experiences if e.get("task_status") == "success"]
        failures = [e for e in experiences if e.get("task_status") in ("failure", "timeout", "partial_success")]

        # Cluster successful patterns
        report.successful_patterns = self._cluster_successes(successes)

        # Cluster failure patterns
        report.failure_patterns = self._cluster_failures(failures)

        # Detect emerging needs
        report.emerging_needs = self._detect_emerging_needs(experiences)

        # Persist report
        self._save_report(report)

        logger.info(
            "Mining complete: %d successes, %d failures, %d emerging needs",
            len(report.successful_patterns),
            len(report.failure_patterns),
            len(report.emerging_needs),
        )

        return self._report_to_dict(report)

    # ── Success clustering ──────────────────────────────────────────────────

    def _cluster_successes(self, successes: List[Dict[str, Any]]) -> List[PatternCluster]:
        """Cluster successful experiences by intent + agent combination."""
        if len(successes) < self.MIN_CLUSTER_SIZE:
            return []

        clusters: Dict[str, PatternCluster] = {}

        for exp in successes:
            intent = exp.get("intent", "unknown")
            agents = tuple(sorted(exp.get("routed_agents", [])))
            key = f"{intent}|{agents}"

            if key not in clusters:
                clusters[key] = PatternCluster(
                    cluster_id=f"success_{len(clusters)}",
                    label="successful",
                    intents=[intent],
                    agent_combinations=[agents],
                    avg_confidence=0.0,
                    avg_latency_ms=0.0,
                )

            cl = clusters[key]
            cl.sample_size += 1
            perf = exp.get("performance", {})
            cl.avg_confidence += perf.get("confidence_score", 0) or 0
            cl.avg_latency_ms += perf.get("total_latency_ms", 0) or 0

            if len(cl.representative_examples) < 3:
                cl.representative_examples.append({
                    "session_id": exp.get("session_id"),
                    "intent": intent,
                    "confidence": perf.get("confidence_score"),
                })

        # Average the accumulated metrics
        for cl in clusters.values():
            if cl.sample_size > 0:
                cl.avg_confidence /= cl.sample_size
                cl.avg_latency_ms /= cl.sample_size

        # Filter to significant clusters and sort by sample_size
        result = [c for c in clusters.values() if c.sample_size >= self.MIN_CLUSTER_SIZE]
        result.sort(key=lambda c: c.sample_size, reverse=True)
        return result[:10]  # Top 10

    # ── Failure clustering ──────────────────────────────────────────────────

    def _cluster_failures(self, failures: List[Dict[str, Any]]) -> List[PatternCluster]:
        """Cluster failures by error message and intent."""
        if len(failures) < self.MIN_CLUSTER_SIZE:
            return []

        clusters: Dict[str, PatternCluster] = {}

        for exp in failures:
            intent = exp.get("intent", "unknown")
            error = exp.get("error_message", "unknown_error")
            # Simple keyword extraction from error messages
            error_key = self._extract_error_key(error)

            key = f"{intent}|{error_key}"
            if key not in clusters:
                clusters[key] = PatternCluster(
                    cluster_id=f"failure_{len(clusters)}",
                    label="failing",
                    intents=[intent],
                    common_errors=[error],
                )

            cl = clusters[key]
            cl.sample_size += 1
            if error not in cl.common_errors and len(cl.common_errors) < 5:
                cl.common_errors.append(error)

            perf = exp.get("performance", {})
            cl.avg_latency_ms += perf.get("total_latency_ms", 0) or 0

        for cl in clusters.values():
            if cl.sample_size > 0:
                cl.avg_latency_ms /= cl.sample_size

        result = [c for c in clusters.values() if c.sample_size >= self.MIN_CLUSTER_SIZE]
        result.sort(key=lambda c: c.sample_size, reverse=True)
        return result[:10]

    # ── Emerging need detection ─────────────────────────────────────────────

    def _detect_emerging_needs(
        self, experiences: List[Dict[str, Any]]
    ) -> List[PatternCluster]:
        """Detect intents that occur frequently but have no Skill coverage.

        This signals a gap in the skill registry that may need a new Skill.
        """
        intent_counter: Counter = Counter()
        intent_with_skills: Counter = Counter()

        for exp in experiences:
            intent = exp.get("intent", "")
            if not intent:
                continue
            intent_counter[intent] += 1
            skill_ids = exp.get("skill_ids", [])
            if skill_ids:
                intent_with_skills[intent] += 1

        emerging = []
        for intent, total in intent_counter.most_common(20):
            if total < self.MIN_CLUSTER_SIZE:
                continue
            covered = intent_with_skills.get(intent, 0)
            coverage_ratio = covered / total if total > 0 else 1.0

            # If less than 50% of occurrences have skill coverage, it's an emerging need
            if coverage_ratio < 0.5:
                emerging.append(PatternCluster(
                    cluster_id=f"emerging_{len(emerging)}",
                    label="emerging_need",
                    intents=[intent],
                    sample_size=total,
                    keywords=[intent],
                ))

        return emerging[:5]

    # ── Helpers ─────────────────────────────────────────────────────────────

    def _fetch_experiences(
        self, min_experiences: int
    ) -> Optional[List[Dict[str, Any]]]:
        """Fetch experiences from Redis for mining.

        Returns None if insufficient data is available.
        """
        experiences = self.collector.get_recent(count=5000)
        # get_recent is async but we're in a sync context (Celery task).
        # For production, refactor to use asyncio.run or make Celery async.
        import asyncio
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                # We're inside an async context
                import concurrent.futures
                future = asyncio.run_coroutine_threadsafe(
                    self.collector.get_recent(count=5000), loop
                )
                experiences = future.result(timeout=30)
            else:
                experiences = asyncio.run(self.collector.get_recent(count=5000))
        except RuntimeError:
            experiences = asyncio.run(self.collector.get_recent(count=5000))

        if not experiences or len(experiences) < min_experiences:
            logger.info(
                "Insufficient experiences for mining: %d < %d",
                len(experiences) if experiences else 0,
                min_experiences,
            )
            return None

        return experiences

    def _extract_error_key(self, error_message: str) -> str:
        """Extract a short keyword key from an error message for clustering."""
        error_lower = error_message.lower()
        for key in [
            "timeout", "connection", "rate limit", "unauthorized",
            "not found", "validation", "parse error", "token exceeded",
            "context length", "recursion", "conflict",
        ]:
            if key in error_lower:
                return key.replace(" ", "_")
        # Take first 3 words
        words = error_message.split()[:3]
        return "_".join(words) if words else "unknown"

    def _save_report(self, report: MiningReport) -> None:
        """Persist the mining report to Redis for later retrieval."""
        import asyncio

        async def _save():
            await redis_client.set(
                self.CLUSTER_KEY,
                json.dumps(self._report_to_dict(report), ensure_ascii=False, default=str),
            )
            await redis_client.expire(self.CLUSTER_KEY, 7 * 24 * 3600)  # TTL 7 days

        try:
            asyncio.run(_save())
        except RuntimeError:
            # In case event loop is already running
            import concurrent.futures
            try:
                loop = asyncio.get_event_loop()
                future = asyncio.run_coroutine_threadsafe(_save(), loop)
                future.result(timeout=5)
            except Exception:
                logger.warning("Could not save mining report to Redis.")

    def _report_to_dict(self, report: MiningReport) -> Dict[str, Any]:
        """Serialize MiningReport to a JSON-safe dict."""
        return {
            "successful_patterns": [
                {
                    "cluster_id": c.cluster_id,
                    "label": c.label,
                    "intents": c.intents,
                    "agent_combinations": [
                        list(a) for a in c.agent_combinations
                    ],
                    "avg_latency_ms": c.avg_latency_ms,
                    "avg_confidence": c.avg_confidence,
                    "sample_size": c.sample_size,
                    "keywords": c.keywords,
                }
                for c in report.successful_patterns
            ],
            "failure_patterns": [
                {
                    "cluster_id": c.cluster_id,
                    "label": c.label,
                    "intents": c.intents,
                    "common_errors": c.common_errors,
                    "avg_latency_ms": c.avg_latency_ms,
                    "sample_size": c.sample_size,
                }
                for c in report.failure_patterns
            ],
            "emerging_needs": [
                {
                    "cluster_id": c.cluster_id,
                    "label": c.label,
                    "intents": c.intents,
                    "sample_size": c.sample_size,
                    "keywords": c.keywords,
                }
                for c in report.emerging_needs
            ],
            "total_experiences_analyzed": report.total_experiences_analyzed,
            "mined_at": report.mined_at,
        }
