"""PromptOptimizer — version-controls prompts, runs A/B tests, and tracks performance.

Features:
  - Version prompts in a ``prompt_library`` table
  - A/B test new prompts against old ones
  - Track per-version performance metrics
  - Rollback capability
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional

from app.core.redis_client import redis_client

logger = logging.getLogger(__name__)


class PromptStatus(str, Enum):
    DRAFT = "draft"
    TESTING = "testing"
    ACTIVE = "active"
    DEPRECATED = "deprecated"
    ROLLED_BACK = "rolled_back"


@dataclass
class PromptVersion:
    """A versioned prompt template."""
    prompt_id: str = ""          # Unique identifier (e.g., "teaching_explain")
    version: int = 1
    template: str = ""           # The actual prompt template with {placeholders}
    description: str = ""
    author: str = "auto"
    status: PromptStatus = PromptStatus.DRAFT
    parent_version: Optional[int] = None  # Version this was derived from
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def content_hash(self) -> str:
        """SHA-256 hash of the template for quick comparison."""
        return hashlib.sha256(self.template.encode("utf-8")).hexdigest()[:16]


@dataclass
class PromptMetrics:
    """Performance metrics for a specific prompt version."""
    prompt_id: str = ""
    version: int = 1
    total_calls: int = 0
    success_count: int = 0
    failure_count: int = 0
    avg_latency_ms: float = 0.0
    avg_confidence: float = 0.0
    avg_user_rating: float = 0.0  # 1-5 scale
    thumbs_up: int = 0
    thumbs_down: int = 0
    token_efficiency: float = 0.0  # useful_output_tokens / total_tokens
    period_start: str = ""
    period_end: str = ""


class PromptOptimizer:
    """Manages prompt versions, A/B testing, and performance tracking.

    Uses Redis as the prompt version store with PostgreSQL as the durable
    backing store (via async DB sessions).
    """

    PROMPT_PREFIX = "evolution:prompt:"      # prompt versions
    METRICS_PREFIX = "evolution:prompt_metrics:"  # per-version metrics
    ACTIVE_PREFIX = "evolution:prompt_active:"   # active version pointer
    AB_PREFIX = "evolution:ab:"                 # A/B test configs

    def __init__(self) -> None:
        pass

    # ── Version management ──────────────────────────────────────────────────

    async def create_version(
        self,
        prompt_id: str,
        template: str,
        description: str = "",
        author: str = "auto",
        parent_version: Optional[int] = None,
    ) -> PromptVersion:
        """Create a new prompt version.

        Auto-increments the version number for the given prompt_id.
        """
        current = await self.get_latest_version(prompt_id)
        next_version = (current + 1) if current else 1

        version = PromptVersion(
            prompt_id=prompt_id,
            version=next_version,
            template=template,
            description=description,
            author=author,
            status=PromptStatus.DRAFT,
            parent_version=parent_version,
        )

        key = f"{self.PROMPT_PREFIX}{prompt_id}:v{next_version}"
        await redis_client.set(key, json.dumps(self._version_to_dict(version), ensure_ascii=False))

        # Update the "latest" pointer
        await redis_client.set(f"{self.PROMPT_PREFIX}{prompt_id}:latest", next_version)

        logger.info("Created prompt %s v%d", prompt_id, next_version)
        return version

    async def get_version(self, prompt_id: str, version: int) -> Optional[PromptVersion]:
        """Retrieve a specific prompt version."""
        key = f"{self.PROMPT_PREFIX}{prompt_id}:v{version}"
        data = await redis_client.get(key)
        if not data:
            return None
        return self._dict_to_version(json.loads(data) if isinstance(data, str) else {})

    async def get_latest_version(self, prompt_id: str) -> Optional[int]:
        """Get the latest version number for a prompt."""
        ver = await redis_client.get(f"{self.PROMPT_PREFIX}{prompt_id}:latest")
        return int(ver) if ver else None

    async def get_active_prompt(self, prompt_id: str) -> Optional[PromptVersion]:
        """Get the currently active (production) prompt version."""
        active_key = f"{self.ACTIVE_PREFIX}{prompt_id}"
        active_ver = await redis_client.get(active_key)
        if active_ver:
            return await self.get_version(prompt_id, int(active_ver))
        # Fallback: latest version
        latest = await self.get_latest_version(prompt_id)
        if latest:
            return await self.get_version(prompt_id, latest)
        return None

    async def activate_version(self, prompt_id: str, version: int) -> bool:
        """Promote a version to ACTIVE (production)."""
        ver = await self.get_version(prompt_id, version)
        if not ver:
            logger.error("Cannot activate nonexistent version %s v%d", prompt_id, version)
            return False

        # Mark old active as deprecated
        old_active = await self.get_active_prompt(prompt_id)
        if old_active and old_active.version != version:
            old_key = f"{self.PROMPT_PREFIX}{prompt_id}:v{old_active.version}"
            old_active.status = PromptStatus.DEPRECATED
            await redis_client.set(old_key, json.dumps(self._version_to_dict(old_active), ensure_ascii=False))

        # Activate new version
        ver.status = PromptStatus.ACTIVE
        ver.updated_at = datetime.now(timezone.utc).isoformat()
        ver_key = f"{self.PROMPT_PREFIX}{prompt_id}:v{version}"
        await redis_client.set(ver_key, json.dumps(self._version_to_dict(ver), ensure_ascii=False))
        await redis_client.set(f"{self.ACTIVE_PREFIX}{prompt_id}", version)

        logger.info("Activated prompt %s v%d", prompt_id, version)
        return True

    async def rollback(self, prompt_id: str, to_version: int) -> bool:
        """Rollback to a previous version."""
        target = await self.get_version(prompt_id, to_version)
        if not target:
            logger.error("Rollback target %s v%d not found", prompt_id, to_version)
            return False

        current_active = await self.get_active_prompt(prompt_id)
        if current_active:
            current_active.status = PromptStatus.ROLLED_BACK
            cur_key = f"{self.PROMPT_PREFIX}{prompt_id}:v{current_active.version}"
            await redis_client.set(cur_key, json.dumps(self._version_to_dict(current_active), ensure_ascii=False))

        target.status = PromptStatus.ACTIVE
        target.updated_at = datetime.now(timezone.utc).isoformat()
        tgt_key = f"{self.PROMPT_PREFIX}{prompt_id}:v{to_version}"
        await redis_client.set(tgt_key, json.dumps(self._version_to_dict(target), ensure_ascii=False))
        await redis_client.set(f"{self.ACTIVE_PREFIX}{prompt_id}", to_version)

        logger.warning("Rolled back prompt %s from v%d to v%d", prompt_id, current_active.version if current_active else 0, to_version)
        return True

    async def list_versions(self, prompt_id: str) -> List[Dict[str, Any]]:
        """List all versions for a prompt."""
        keys = []
        cursor = 0
        pattern = f"{self.PROMPT_PREFIX}{prompt_id}:v*"
        while True:
            cursor, batch = await redis_client.scan(cursor, match=pattern, count=100)
            keys.extend(batch)
            if cursor == 0:
                break

        versions = []
        for key in keys:
            data = await redis_client.get(key)
            if data:
                versions.append(json.loads(data) if isinstance(data, str) else {})
        versions.sort(key=lambda v: v.get("version", 0))
        return versions

    # ── Performance tracking ────────────────────────────────────────────────

    async def record_call(
        self,
        prompt_id: str,
        version: int,
        success: bool,
        latency_ms: int,
        confidence: float = 0.0,
        user_rating: float = 0.0,
        feedback: str = "",
        token_usage: Optional[Dict[str, int]] = None,
    ) -> None:
        """Record a single call to a prompt version for metrics tracking."""
        metrics_key = f"{self.METRICS_PREFIX}{prompt_id}:v{version}"
        existing = await redis_client.get(metrics_key)
        metrics = (
            json.loads(existing)
            if existing
            else self._metrics_to_dict(PromptMetrics(prompt_id=prompt_id, version=version))
        )

        metrics["total_calls"] = metrics.get("total_calls", 0) + 1
        if success:
            metrics["success_count"] = metrics.get("success_count", 0) + 1
        else:
            metrics["failure_count"] = metrics.get("failure_count", 0) + 1

        n = metrics["total_calls"]
        # Running average for latency
        metrics["avg_latency_ms"] = (
            (metrics.get("avg_latency_ms", 0) * (n - 1) + latency_ms) / n
        )
        # Running average for confidence
        metrics["avg_confidence"] = (
            (metrics.get("avg_confidence", 0) * (n - 1) + confidence) / n
        )

        if user_rating > 0:
            metrics["avg_user_rating"] = (
                (metrics.get("avg_user_rating", 0) * (n - 1) + user_rating) / n
            )

        if feedback == "thumbs_up":
            metrics["thumbs_up"] = metrics.get("thumbs_up", 0) + 1
        elif feedback == "thumbs_down":
            metrics["thumbs_down"] = metrics.get("thumbs_down", 0) + 1

        if token_usage:
            useful = token_usage.get("completion_tokens", 0)
            total = token_usage.get("total_tokens", 1)
            new_eff = useful / total if total > 0 else 0.0
            metrics["token_efficiency"] = (
                (metrics.get("token_efficiency", 0) * (n - 1) + new_eff) / n
            )

        await redis_client.set(metrics_key, json.dumps(metrics))
        await redis_client.expire(metrics_key, 30 * 24 * 3600)  # 30 day TTL

    async def get_metrics(self, prompt_id: str, version: int) -> PromptMetrics:
        """Retrieve metrics for a specific prompt version."""
        metrics_key = f"{self.METRICS_PREFIX}{prompt_id}:v{version}"
        data = await redis_client.get(metrics_key)
        if not data:
            return PromptMetrics(prompt_id=prompt_id, version=version)
        d = json.loads(data) if isinstance(data, str) else {}
        return self._dict_to_metrics(d)

    async def compare_versions(
        self, prompt_id: str, version_a: int, version_b: int
    ) -> Dict[str, Any]:
        """Compare metrics between two versions. Returns a diff dict."""
        ma = await self.get_metrics(prompt_id, version_a)
        mb = await self.get_metrics(prompt_id, version_b)

        def delta(new: float, old: float) -> float:
            return ((new - old) / old * 100) if old != 0 else 0.0

        return {
            "prompt_id": prompt_id,
            "version_a": version_a,
            "version_b": version_b,
            "total_calls_a": ma.total_calls,
            "total_calls_b": mb.total_calls,
            "success_rate_a": ma.success_count / max(ma.total_calls, 1),
            "success_rate_b": mb.success_count / max(mb.total_calls, 1),
            "success_rate_delta_pct": delta(
                mb.success_count / max(mb.total_calls, 1),
                ma.success_count / max(ma.total_calls, 1),
            ),
            "avg_latency_delta_pct": delta(mb.avg_latency_ms, ma.avg_latency_ms),
            "avg_confidence_delta_pct": delta(mb.avg_confidence, ma.avg_confidence),
            "thumbs_up_ratio_a": ma.thumbs_up / max(ma.total_calls, 1),
            "thumbs_up_ratio_b": mb.thumbs_up / max(mb.total_calls, 1),
            "token_efficiency_delta_pct": delta(mb.token_efficiency, ma.token_efficiency),
        }

    # ── A/B test management ─────────────────────────────────────────────────

    async def start_ab_test(
        self,
        prompt_id: str,
        version_a: int,  # control
        version_b: int,  # treatment
        traffic_split: float = 0.5,
        min_sample_size: int = 100,
    ) -> str:
        """Configure an A/B test between two prompt versions.

        Returns the A/B test ID.
        """
        test_id = f"ab_{prompt_id}_{version_a}_vs_{version_b}"
        config = {
            "test_id": test_id,
            "prompt_id": prompt_id,
            "version_a": version_a,
            "version_b": version_b,
            "traffic_split": traffic_split,  # fraction routed to version_b
            "min_sample_size": min_sample_size,
            "started_at": datetime.now(timezone.utc).isoformat(),
            "status": "running",
        }
        await redis_client.set(f"{self.AB_PREFIX}{test_id}", json.dumps(config))
        await redis_client.expire(f"{self.AB_PREFIX}{test_id}", 7 * 24 * 3600)

        # Mark both versions as TESTING
        for ver in [version_a, version_b]:
            v = await self.get_version(prompt_id, ver)
            if v:
                v.status = PromptStatus.TESTING
                v_key = f"{self.PROMPT_PREFIX}{prompt_id}:v{ver}"
                await redis_client.set(v_key, json.dumps(self._version_to_dict(v), ensure_ascii=False))

        logger.info("Started A/B test %s (split=%.2f)", test_id, traffic_split)
        return test_id

    async def get_ab_test(self, test_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve A/B test configuration."""
        data = await redis_client.get(f"{self.AB_PREFIX}{test_id}")
        if not data:
            return None
        return json.loads(data) if isinstance(data, str) else {}

    async def conclude_ab_test(self, test_id: str) -> Dict[str, Any]:
        """Conclude an A/B test and recommend a winner.

        Promotes the winning version to ACTIVE if it meets the significance threshold.
        """
        config = await self.get_ab_test(test_id)
        if not config:
            return {"status": "not_found", "test_id": test_id}

        prompt_id = config["prompt_id"]
        va = config["version_a"]
        vb = config["version_b"]

        comparison = await self.compare_versions(prompt_id, va, vb)

        # Decision logic
        success_a = comparison["success_rate_a"]
        success_b = comparison["success_rate_b"]
        latency_improvement = -comparison["avg_latency_delta_pct"]  # negative = faster

        # Simple winner determination (production would use proper statistical tests)
        score_a = success_a * 0.5 + (1.0 - comparison["thumbs_up_ratio_a"]) * 0.3
        score_b = success_b * 0.5 + (1.0 - comparison["thumbs_up_ratio_b"]) * 0.3
        # Penalize higher latency
        score_a -= (comparison["avg_latency_delta_pct"] / 100) * 0.2
        score_b += (comparison["avg_latency_delta_pct"] / 100) * 0.2

        winner = vb if score_b > score_a else va
        winner_score = max(score_a, score_b)
        margin = abs(score_b - score_a)

        result = {
            "test_id": test_id,
            "winner": winner,
            "margin": round(margin, 4),
            "comparison": comparison,
            "status": "completed",
        }

        if margin > 0.05 and config.get("status") == "running":
            # Clear winner — promote
            await self.activate_version(prompt_id, winner)
            result["action"] = f"Promoted version {winner} to ACTIVE"
        else:
            result["action"] = "No clear winner — human review recommended"

        config["status"] = "completed"
        config["result"] = result
        await redis_client.set(
            f"{self.AB_PREFIX}{test_id}",
            json.dumps(config, default=str),
        )

        logger.info("Concluded A/B test %s: winner=v%d, margin=%.4f", test_id, winner, margin)
        return result

    # ── Serialization helpers ───────────────────────────────────────────────

    def _version_to_dict(self, v: PromptVersion) -> Dict[str, Any]:
        return {
            "prompt_id": v.prompt_id,
            "version": v.version,
            "template": v.template,
            "description": v.description,
            "author": v.author,
            "status": v.status.value if isinstance(v.status, PromptStatus) else v.status,
            "parent_version": v.parent_version,
            "created_at": v.created_at,
            "updated_at": v.updated_at,
            "metadata": v.metadata,
            "content_hash": v.content_hash,
        }

    @staticmethod
    def _dict_to_version(d: Dict[str, Any]) -> PromptVersion:
        return PromptVersion(
            prompt_id=d.get("prompt_id", ""),
            version=d.get("version", 1),
            template=d.get("template", ""),
            description=d.get("description", ""),
            author=d.get("author", "unknown"),
            status=PromptStatus(d.get("status", "draft")),
            parent_version=d.get("parent_version"),
            created_at=d.get("created_at", ""),
            updated_at=d.get("updated_at", ""),
            metadata=d.get("metadata", {}),
        )

    @staticmethod
    def _metrics_to_dict(m: PromptMetrics) -> Dict[str, Any]:
        return {
            "prompt_id": m.prompt_id,
            "version": m.version,
            "total_calls": m.total_calls,
            "success_count": m.success_count,
            "failure_count": m.failure_count,
            "avg_latency_ms": m.avg_latency_ms,
            "avg_confidence": m.avg_confidence,
            "avg_user_rating": m.avg_user_rating,
            "thumbs_up": m.thumbs_up,
            "thumbs_down": m.thumbs_down,
            "token_efficiency": m.token_efficiency,
            "period_start": m.period_start,
            "period_end": m.period_end,
        }

    @staticmethod
    def _dict_to_metrics(d: Dict[str, Any]) -> PromptMetrics:
        return PromptMetrics(
            prompt_id=d.get("prompt_id", ""),
            version=d.get("version", 1),
            total_calls=d.get("total_calls", 0),
            success_count=d.get("success_count", 0),
            failure_count=d.get("failure_count", 0),
            avg_latency_ms=d.get("avg_latency_ms", 0.0),
            avg_confidence=d.get("avg_confidence", 0.0),
            avg_user_rating=d.get("avg_user_rating", 0.0),
            thumbs_up=d.get("thumbs_up", 0),
            thumbs_down=d.get("thumbs_down", 0),
            token_efficiency=d.get("token_efficiency", 0.0),
        )
