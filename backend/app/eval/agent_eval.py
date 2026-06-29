"""AgentEvaluator — evaluates agent performance across multiple dimensions.

Metrics:
  - Task success rate
  - First-turn resolution rate
  - Average latency breakdown (intent → task → agent → aggregation)
  - Conflict rate
  - Agent utilization distribution
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple


@dataclass
class AgentPerformanceMetrics:
    """Aggregated agent performance metrics."""
    # Success rates
    task_success_rate: float = 0.0
    first_turn_resolution_rate: float = 0.0
    partial_success_rate: float = 0.0
    failure_rate: float = 0.0

    # Latency breakdown (ms)
    avg_total_latency_ms: float = 0.0
    avg_intent_latency_ms: float = 0.0
    avg_task_planning_latency_ms: float = 0.0
    avg_agent_execution_latency_ms: float = 0.0
    avg_aggregation_latency_ms: float = 0.0

    # Conflict metrics
    conflict_rate: float = 0.0
    avg_conflicts_per_session: float = 0.0

    # Utilization
    agent_utilization: Dict[str, float] = field(default_factory=dict)  # agent -> fraction of sessions
    avg_agents_per_session: float = 0.0
    avg_tools_per_session: float = 0.0

    # Volume
    total_sessions: int = 0
    total_tasks: int = 0

    # Breakdown by intent
    per_intent_metrics: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class SessionMetrics:
    """Per-session metrics extracted from OrchestrationLog."""
    session_id: str = ""
    intent: str = ""
    success: bool = False
    first_turn_resolved: bool = False
    total_latency_ms: int = 0
    intent_latency_ms: int = 0
    task_planning_latency_ms: int = 0
    agent_execution_latency_ms: int = 0
    aggregation_latency_ms: int = 0
    conflict_count: int = 0
    agents_involved: List[str] = field(default_factory=list)
    tool_call_count: int = 0


class AgentEvaluator:
    """Evaluates agent orchestration performance from session logs.

    Usage::

        evaluator = AgentEvaluator()
        sessions = [
            {"session_id": "s1", "intent": "答疑", "success": True, ...},
            ...
        ]
        metrics = evaluator.evaluate(sessions)
    """

    def __init__(self):
        pass

    # ── Public API ──────────────────────────────────────────────────────────

    def evaluate(self, sessions: List[Dict[str, Any]]) -> AgentPerformanceMetrics:
        """Compute aggregate agent performance metrics from session data.

        Each session dict should contain:
          - session_id, intent, success (bool)
          - latency_ms or performance dict with breakdown
          - routed_agents (list)
          - conflict_log (for conflict count)
          - tool_call_count (optional)
        """
        parsed: List[SessionMetrics] = []
        for s in sessions:
            parsed.append(self._parse_session(s))

        return self._aggregate(parsed)

    def evaluate_from_db(
        self,
        orchestration_logs: List[Any],  # List of OrchestrationLog ORM objects
    ) -> AgentPerformanceMetrics:
        """Evaluate directly from OrchestrationLog ORM objects."""
        sessions = []
        for log in orchestration_logs:
            sessions.append({
                "session_id": log.session_id,
                "intent": log.intent or "unknown",
                "success": log.success,
                "routed_agents": log.routed_agents or [],
                "latency_ms": log.latency_ms or 0,
                "token_usage": log.token_usage or {},
                "conflict_log": log.conflict_log or {},
            })
        return self.evaluate(sessions)

    # ── Parsing ─────────────────────────────────────────────────────────────

    def _parse_session(self, session: Dict[str, Any]) -> SessionMetrics:
        """Parse a raw session dict into structured SessionMetrics."""
        perf = session.get("performance", {})
        conflict = session.get("conflict_log", {})

        return SessionMetrics(
            session_id=str(session.get("session_id", "")),
            intent=str(session.get("intent", "unknown")),
            success=bool(session.get("success", False)),
            first_turn_resolved=bool(session.get("first_turn_resolved", session.get("success", False))),
            total_latency_ms=int(session.get("latency_ms", perf.get("total_latency_ms", 0)) or 0),
            intent_latency_ms=int(perf.get("intent_classification_ms", 0) or 0),
            task_planning_latency_ms=int(perf.get("task_planning_ms", 0) or 0),
            agent_execution_latency_ms=int(perf.get("agent_execution_ms", 0) or 0),
            aggregation_latency_ms=int(perf.get("result_aggregation_ms", 0) or 0),
            conflict_count=(
                len(conflict.get("conflicts", []))
                if isinstance(conflict, dict)
                else 0
            ),
            agents_involved=[
                str(a) for a in session.get("routed_agents", [])
            ],
            tool_call_count=int(session.get("tool_call_count", perf.get("tool_call_count", 0)) or 0),
        )

    # ── Aggregation ─────────────────────────────────────────────────────────

    def _aggregate(self, sessions: List[SessionMetrics]) -> AgentPerformanceMetrics:
        """Aggregate session-level metrics."""
        if not sessions:
            return AgentPerformanceMetrics()

        n = len(sessions)
        metrics = AgentPerformanceMetrics(total_sessions=n)

        # Success rates
        successes = sum(1 for s in sessions if s.success)
        first_turns = sum(1 for s in sessions if s.first_turn_resolved)
        partials = sum(1 for s in sessions if not s.success and s.agents_involved)
        metrics.task_success_rate = successes / n
        metrics.first_turn_resolution_rate = first_turns / n
        metrics.partial_success_rate = partials / n
        metrics.failure_rate = 1.0 - metrics.task_success_rate

        # Latency breakdown
        metrics.avg_total_latency_ms = sum(s.total_latency_ms for s in sessions) / n
        metrics.avg_intent_latency_ms = sum(s.intent_latency_ms for s in sessions) / n
        metrics.avg_task_planning_latency_ms = sum(s.task_planning_latency_ms for s in sessions) / n
        metrics.avg_agent_execution_latency_ms = sum(s.agent_execution_latency_ms for s in sessions) / n
        metrics.avg_aggregation_latency_ms = sum(s.aggregation_latency_ms for s in sessions) / n

        # Conflict
        sessions_with_conflicts = sum(1 for s in sessions if s.conflict_count > 0)
        metrics.conflict_rate = sessions_with_conflicts / n
        metrics.avg_conflicts_per_session = sum(s.conflict_count for s in sessions) / n

        # Utilization
        agent_counts: Dict[str, int] = defaultdict(int)
        total_agents = 0
        total_tools = 0
        for s in sessions:
            for agent in s.agents_involved:
                agent_counts[agent] += 1
            total_agents += len(s.agents_involved)
            total_tools += s.tool_call_count

        metrics.agent_utilization = {
            agent: count / n for agent, count in agent_counts.items()
        }
        metrics.avg_agents_per_session = total_agents / n
        metrics.avg_tools_per_session = total_tools / n
        metrics.total_tasks = sum(1 for s in sessions if s.agents_involved)

        # Per-intent breakdown
        intent_groups: Dict[str, List[SessionMetrics]] = defaultdict(list)
        for s in sessions:
            intent_groups[s.intent].append(s)

        per_intent = []
        for intent, group in sorted(intent_groups.items(), key=lambda x: -len(x[1])):
            gn = len(group)
            per_intent.append({
                "intent": intent,
                "count": gn,
                "success_rate": sum(1 for s in group if s.success) / gn if gn > 0 else 0,
                "avg_latency_ms": sum(s.total_latency_ms for s in group) / gn if gn > 0 else 0,
                "first_turn_rate": sum(1 for s in group if s.first_turn_resolved) / gn if gn > 0 else 0,
            })
        metrics.per_intent_metrics = per_intent

        return metrics

    # ── Report generation ───────────────────────────────────────────────────

    def generate_report(self, metrics: AgentPerformanceMetrics) -> Dict[str, Any]:
        """Generate a JSON-serializable report."""
        return {
            "total_sessions": metrics.total_sessions,
            "total_tasks": metrics.total_tasks,
            "success_rates": {
                "task_success_rate": round(metrics.task_success_rate, 4),
                "first_turn_resolution_rate": round(metrics.first_turn_resolution_rate, 4),
                "partial_success_rate": round(metrics.partial_success_rate, 4),
                "failure_rate": round(metrics.failure_rate, 4),
            },
            "latency_breakdown_ms": {
                "avg_total": round(metrics.avg_total_latency_ms, 1),
                "avg_intent": round(metrics.avg_intent_latency_ms, 1),
                "avg_task_planning": round(metrics.avg_task_planning_latency_ms, 1),
                "avg_agent_execution": round(metrics.avg_agent_execution_latency_ms, 1),
                "avg_aggregation": round(metrics.avg_aggregation_latency_ms, 1),
            },
            "conflict_metrics": {
                "conflict_rate": round(metrics.conflict_rate, 4),
                "avg_conflicts_per_session": round(metrics.avg_conflicts_per_session, 2),
            },
            "utilization": {
                "agent_utilization": {
                    k: round(v, 4) for k, v in metrics.agent_utilization.items()
                },
                "avg_agents_per_session": round(metrics.avg_agents_per_session, 2),
                "avg_tools_per_session": round(metrics.avg_tools_per_session, 2),
            },
            "per_intent": metrics.per_intent_metrics,
        }
