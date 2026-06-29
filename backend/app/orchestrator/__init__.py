"""Orchestrator package — full orchestration layer for the Smart Education
Multi-Agent System.

Exports
-------
- **MetaOrchestrator** — top-level coordinator that runs the full pipeline:
  classify intent -> plan tasks -> route to agents -> execute via A2A bus ->
  aggregate results -> arbitrate conflicts -> return final response.

- **SkillsRegistry** — YAML-backed registry of agent skills, capabilities,
  and intents with inverted indexes for fast O(1) lookups.

- **A2ABus** — Redis Pub/Sub based agent-to-agent messaging bus with
  per-agent listener tasks.

- **IntentClassifier** — DeepSeek-powered intent classification with
  keyword fallback and compound-intent decomposition.

- **TaskPlanner** — builds, prioritises, and optimises DAG-based
  execution plans from classified intents.

- **AgentRouter** — matches task nodes to the best-capable agent using
  a composite scoring formula (capability + load + domain).

- **ResultAggregator** — merges multi-agent results via confidence-weighted
  merge, ranking, or majority-vote strategies.

- **ConflictArbitrator** — 3-level escalation (confidence gap, LLM judge,
  human escalation) for resolving contradictory agent outputs.
"""

from app.orchestrator.agent import MetaOrchestrator
from app.orchestrator.skills_registry import SkillsRegistry
from app.orchestrator.a2a_bus import A2ABus
from app.orchestrator.intent_classifier import IntentClassifier
from app.orchestrator.task_planner import TaskPlanner
from app.orchestrator.agent_router import AgentRouter
from app.orchestrator.result_aggregator import ResultAggregator
from app.orchestrator.conflict_arbitrator import ConflictArbitrator

__all__ = [
    "MetaOrchestrator",
    "SkillsRegistry",
    "A2ABus",
    "IntentClassifier",
    "TaskPlanner",
    "AgentRouter",
    "ResultAggregator",
    "ConflictArbitrator",
]
