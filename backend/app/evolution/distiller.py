"""Distiller — distills mined patterns into actionable improvements.

Targets:
  - Skills: prompt improvements, tool definitions
  - Routing: rule updates
  - Harness: constraint threshold adjustments
  - Examples: few-shot example sets
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional

from app.evolution.pattern_miner import MiningReport, PatternCluster

logger = logging.getLogger(__name__)


class DistillationTarget(str, Enum):
    SKILLS = "skills"
    TOOLS = "tools"
    ROUTING = "routing"
    HARNESS = "harness"
    EXAMPLES = "examples"


@dataclass
class DistillationAction:
    """A single actionable improvement derived from patterns."""
    target: DistillationTarget
    action_type: str  # "update", "create", "deprecate", "adjust_threshold"
    description: str
    details: Dict[str, Any] = field(default_factory=dict)
    confidence: float = 0.0
    evidence_count: int = 0
    source_cluster_ids: List[str] = field(default_factory=list)
    requires_review: bool = True


@dataclass
class DistillationReport:
    """Report of a distillation cycle."""
    actions: List[DistillationAction] = field(default_factory=list)
    auto_applied: List[str] = field(default_factory=list)
    pending_review: List[str] = field(default_factory=list)
    distilled_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class Distiller:
    """Distills pattern mining results into concrete improvement actions.

    Each action targets a specific component (skills, tools, routing,
    harness, examples) and is either auto-applied (high confidence) or
    flagged for human review.
    """

    AUTO_APPLY_CONFIDENCE_THRESHOLD = 0.85
    HIGH_CONFIDENCE_THRESHOLD = 0.7

    def __init__(self) -> None:
        self.report = DistillationReport()

    # ── Main distillation pipeline ──────────────────────────────────────────

    def distill(self, mining_report: MiningReport) -> DistillationReport:
        """Process a MiningReport and produce improvement actions.

        Returns a DistillationReport with all generated actions.
        """
        logger.info("Starting distillation from mining report …")
        self.report = DistillationReport()

        # Distill from success patterns → reinforce what works
        for cluster in mining_report.successful_patterns:
            self._distill_success_cluster(cluster)

        # Distill from failure patterns → fix what doesn't work
        for cluster in mining_report.failure_patterns:
            self._distill_failure_cluster(cluster)

        # Distill from emerging needs → create new capabilities
        for cluster in mining_report.emerging_needs:
            self._distill_emerging_need(cluster)

        # Classify actions by review requirement
        for action in self.report.actions:
            if action.requires_review:
                self.report.pending_review.append(action.description)
            else:
                self.report.auto_applied.append(action.description)

        logger.info(
            "Distillation complete: %d actions (%d auto, %d review)",
            len(self.report.actions),
            len(self.report.auto_applied),
            len(self.report.pending_review),
        )
        return self.report

    # ── Per-cluster distillation ────────────────────────────────────────────

    def _distill_success_cluster(self, cluster: PatternCluster) -> None:
        """Derive reinforcement actions from successful patterns."""
        # High-confidence, high-frequency patterns → reinforce routing rules
        if cluster.avg_confidence >= self.HIGH_CONFIDENCE_THRESHOLD and cluster.sample_size >= 10:
            self._add_action(
                DistillationAction(
                    target=DistillationTarget.ROUTING,
                    action_type="reinforce",
                    description=(
                        f"Reinforce routing for intent '{cluster.intents[0]}' "
                        f"to agents {cluster.agent_combinations[0] if cluster.agent_combinations else 'default'} "
                        f"(confidence={cluster.avg_confidence:.2f}, n={cluster.sample_size})"
                    ),
                    details={
                        "intent": cluster.intents[0],
                        "recommended_agents": list(cluster.agent_combinations[0]) if cluster.agent_combinations else [],
                        "confidence_weight": cluster.avg_confidence,
                    },
                    confidence=cluster.avg_confidence,
                    evidence_count=cluster.sample_size,
                    source_cluster_ids=[cluster.cluster_id],
                    requires_review=cluster.avg_confidence < self.AUTO_APPLY_CONFIDENCE_THRESHOLD,
                )
            )

        # Fast, high-quality patterns → candidate for skill prompt reinforcement
        if cluster.avg_latency_ms < 5000 and cluster.avg_confidence > 0.8:
            self._add_action(
                DistillationAction(
                    target=DistillationTarget.SKILLS,
                    action_type="reinforce_prompt",
                    description=(
                        f"Skill for intent '{cluster.intents[0]}' is performing well. "
                        f"Consider using its prompt patterns as templates."
                    ),
                    details={
                        "intent": cluster.intents[0],
                        "avg_latency_ms": cluster.avg_latency_ms,
                        "avg_confidence": cluster.avg_confidence,
                    },
                    confidence=cluster.avg_confidence,
                    evidence_count=cluster.sample_size,
                    source_cluster_ids=[cluster.cluster_id],
                    requires_review=True,
                )
            )

    def _distill_failure_cluster(self, cluster: PatternCluster) -> None:
        """Derive fix actions from failure patterns."""
        # Timeout patterns → adjust harness timeout thresholds
        if any("timeout" in (e or "").lower() for e in cluster.common_errors):
            self._add_action(
                DistillationAction(
                    target=DistillationTarget.HARNESS,
                    action_type="adjust_threshold",
                    description=(
                        f"Increase timeout for intent '{cluster.intents[0]}' "
                        f"(avg latency={cluster.avg_latency_ms:.0f}ms, n={cluster.sample_size})"
                    ),
                    details={
                        "intent": cluster.intents[0],
                        "current_avg_latency_ms": cluster.avg_latency_ms,
                        "suggested_timeout_ms": int(cluster.avg_latency_ms * 1.5),
                    },
                    confidence=0.75,
                    evidence_count=cluster.sample_size,
                    source_cluster_ids=[cluster.cluster_id],
                    requires_review=False,
                )
            )

        # Token exceeded → adjust context budget or truncation strategy
        if any("token" in (e or "").lower() for e in cluster.common_errors):
            self._add_action(
                DistillationAction(
                    target=DistillationTarget.HARNESS,
                    action_type="adjust_threshold",
                    description=(
                        f"Token limit hit for intent '{cluster.intents[0]}'. "
                        f"Consider adjusting context budget or compression."
                    ),
                    details={
                        "intent": cluster.intents[0],
                        "action": "increase_context_budget or apply_aggressive_compression",
                    },
                    confidence=0.8,
                    evidence_count=cluster.sample_size,
                    source_cluster_ids=[cluster.cluster_id],
                    requires_review=True,
                )
            )

        # Routing failures → suggest routing rule changes
        is_routing_failure = any(
            w in " ".join(cluster.common_errors).lower()
            for w in ["route", "rout", "agent", "skill not found", "no agent"]
        )
        if is_routing_failure:
            self._add_action(
                DistillationAction(
                    target=DistillationTarget.ROUTING,
                    action_type="update",
                    description=(
                        f"Routing failure for intent '{cluster.intents[0]}'. "
                        f"Consider adding fallback routing rule."
                    ),
                    details={
                        "intent": cluster.intents[0],
                        "errors": cluster.common_errors,
                    },
                    confidence=0.7,
                    evidence_count=cluster.sample_size,
                    source_cluster_ids=[cluster.cluster_id],
                    requires_review=True,
                )
            )

        # Generic failure → tool refinement or error message improvement
        self._add_action(
            DistillationAction(
                target=DistillationTarget.TOOLS,
                action_type="update",
                description=(
                    f"Recurring failures for intent '{cluster.intents[0]}' "
                    f"(n={cluster.sample_size}). Review tool definitions and error handling."
                ),
                details={
                    "intent": cluster.intents[0],
                    "common_errors": cluster.common_errors[:5],
                    "sample_size": cluster.sample_size,
                },
                confidence=0.6,
                evidence_count=cluster.sample_size,
                source_cluster_ids=[cluster.cluster_id],
                requires_review=True,
            )
        )

    def _distill_emerging_need(self, cluster: PatternCluster) -> None:
        """Generate a new-skill creation suggestion from an emerging need."""
        self._add_action(
            DistillationAction(
                target=DistillationTarget.SKILLS,
                action_type="create",
                description=(
                    f"Emerging need detected: '{cluster.intents[0]}' "
                    f"(n={cluster.sample_size}, no skill coverage). "
                    f"Consider creating a new Skill."
                ),
                details={
                    "intent": cluster.intents[0],
                    "sample_size": cluster.sample_size,
                    "suggested_skill_name": f"New Skill: {cluster.intents[0]}",
                },
                confidence=0.7,
                evidence_count=cluster.sample_size,
                source_cluster_ids=[cluster.cluster_id],
                requires_review=True,
            )
        )

    # ── Helpers ─────────────────────────────────────────────────────────────

    def _add_action(self, action: DistillationAction) -> None:
        """Register a distillation action."""
        self.report.actions.append(action)
        logger.debug(
            "Distillation action: %s → %s (confidence=%.2f, review=%s)",
            action.target.value,
            action.description[:80],
            action.confidence,
            action.requires_review,
        )

    def get_pending_reviews(self) -> List[DistillationAction]:
        """Return all actions that require human review."""
        return [a for a in self.report.actions if a.requires_review]

    def get_auto_applied(self) -> List[DistillationAction]:
        """Return all actions that were auto-applied."""
        return [a for a in self.report.actions if not a.requires_review]

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the distillation report to a dict."""
        return {
            "actions": [
                {
                    "target": a.target.value,
                    "action_type": a.action_type,
                    "description": a.description,
                    "details": a.details,
                    "confidence": a.confidence,
                    "evidence_count": a.evidence_count,
                    "requires_review": a.requires_review,
                }
                for a in self.report.actions
            ],
            "auto_applied": self.report.auto_applied,
            "pending_review": self.report.pending_review,
            "distilled_at": self.report.distilled_at,
        }
