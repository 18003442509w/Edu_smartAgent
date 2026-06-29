"""Agent Router — matches tasks to agents based on capability matrix."""
import json
from typing import Optional

from app.orchestrator.skills_registry import SkillsRegistry
from app.agents.base import TaskEnvelope
from app.core.redis_client import get_redis

# ---------------------------------------------------------------------------
# Default maximum concurrent tasks per agent.  May be overridden per agent
# via a Redis key ``l1:agent_max_concurrent:{agent_id}``.
# ---------------------------------------------------------------------------
_DEFAULT_MAX_CONCURRENT = 10

# ---------------------------------------------------------------------------
# Weight coefficients for the composite routing score.
# ---------------------------------------------------------------------------
_W_CAPABILITY = 0.6
_W_LOAD = 0.3
_W_DOMAIN = 0.1

# ---------------------------------------------------------------------------
# Intent → domain mapping table.
# ---------------------------------------------------------------------------
_INTENT_DOMAIN_MAP: dict[str, str] = {
    "teaching": "teaching",
    "notetaking": "notetaking",
    "note": "notetaking",
    "analytics": "analytics",
    "analysis": "analytics",
    "scores": "analytics",
    "score": "analytics",
    "evaluation": "teaching",
    "users": "cross_domain",
    "user": "cross_domain",
    "admin": "cross_domain",
    "report": "analytics",
    "query": "cross_domain",
    "chat": "cross_domain",
}


class AgentRouter:
    """Matches task nodes to the best-capable agent.

    Scoring formula (per agent)
    ---------------------------
        score = capability_match * 0.6 + (1.0 - load_factor) * 0.3 + domain_match * 0.1

    * **capability_match** — Jaccard similarity between required and agent capabilities.
    * **load_factor** — active_tasks / max_concurrent (capped at 1.0).
    * **domain_match** — 1.0 if the agent's domain matches the inferred task domain, else 0.0.
    """

    def __init__(self, skills_registry: SkillsRegistry) -> None:
        self.registry = skills_registry
        self._load_tracker: dict[str, float] = {}  # agent_id -> load factor (0.0–1.0)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def route(self, task_node: dict) -> str:
        """Match task to the best agent and return its ``agent_id``.

        If no agent is registered, raises ``RuntimeError``.
        """
        agent_ids = await self.registry.list_agent_ids()
        if not agent_ids:
            raise RuntimeError("No agents registered in the skills registry.")

        required_caps = self._extract_required_caps(task_node)
        task_intent = task_node.get("intent", "")
        task_domain = self._infer_domain(task_intent)

        best_id: str = ""
        best_score: float = -1.0

        for agent_id in agent_ids:
            agent = await self.registry.get_agent(agent_id)
            if agent is None:
                continue

            agent_caps = await self.registry.get_capabilities(agent_id)
            cap_score = self._compute_capability_match(required_caps, agent_caps)

            load = await self.check_load(agent_id)

            domain_match = 1.0 if agent.domain.lower() == task_domain.lower() else 0.0

            score = (
                cap_score * _W_CAPABILITY
                + (1.0 - load) * _W_LOAD
                + domain_match * _W_DOMAIN
            )

            if score > best_score:
                best_score = score
                best_id = agent_id

        return best_id

    async def route_with_fallback(self, task_node: dict) -> list[str]:
        """Return all agent ids ordered by match score (descending).

        The first element is the primary choice; the rest are fallbacks.
        """
        agent_ids = await self.registry.list_agent_ids()
        if not agent_ids:
            return []

        required_caps = self._extract_required_caps(task_node)
        task_intent = task_node.get("intent", "")
        task_domain = self._infer_domain(task_intent)

        scored: list[tuple[str, float]] = []
        for agent_id in agent_ids:
            agent = await self.registry.get_agent(agent_id)
            if agent is None:
                continue

            agent_caps = await self.registry.get_capabilities(agent_id)
            cap_score = self._compute_capability_match(required_caps, agent_caps)
            load = await self.check_load(agent_id)
            domain_match = 1.0 if agent.domain.lower() == task_domain.lower() else 0.0

            score = (
                cap_score * _W_CAPABILITY
                + (1.0 - load) * _W_LOAD
                + domain_match * _W_DOMAIN
            )
            scored.append((agent_id, score))

        scored.sort(key=lambda x: x[1], reverse=True)
        return [agent_id for agent_id, _ in scored]

    async def check_load(self, agent_id: str) -> float:
        """Return the current load factor (0.0–1.0) for *agent_id*.

        Reads from Redis key ``l1:agent_load:{agent_id}``.  The load factor is
        ``active_tasks / max_concurrent``.  Returns ``0.0`` when Redis is
        unavailable or the key is missing.
        """
        try:
            redis = await get_redis()
            active_raw = await redis.get(f"l1:agent_load:{agent_id}")
            active = int(active_raw) if active_raw is not None else 0

            max_raw = await redis.get(f"l1:agent_max_concurrent:{agent_id}")
            max_concurrent = int(max_raw) if max_raw is not None else _DEFAULT_MAX_CONCURRENT
            if max_concurrent <= 0:
                max_concurrent = _DEFAULT_MAX_CONCURRENT

            load = min(1.0, max(0.0, active / max_concurrent))
            self._load_tracker[agent_id] = load
            return load
        except Exception:
            # Redis unavailable — fall back to in-memory tracker.
            return self._load_tracker.get(agent_id, 0.0)

    async def get_routing_decision(self, task: TaskEnvelope) -> dict:
        """Produce a full routing decision with reasoning.

        Returns
        -------
        dict
            ``{"agent_id": str, "fallbacks": [...], "capability_match": float,
               "load": float, "reasoning": str}``
        """
        # Convert TaskEnvelope to a dict that route() can consume.
        task_node: dict = {
            "node_id": task.task_id,
            "intent": task.intent,
            "skills": task.skills,
            "task": task.sub_task,
            "priority": task.priority,
        }

        agent_ids = await self.registry.list_agent_ids()
        if not agent_ids:
            return {
                "agent_id": "",
                "fallbacks": [],
                "capability_match": 0.0,
                "load": 0.0,
                "reasoning": "No agents registered in the skills registry.",
            }

        required_caps = self._extract_required_caps(task_node)
        task_domain = self._infer_domain(task.intent)

        scored: list[dict] = []
        for agent_id in agent_ids:
            agent = await self.registry.get_agent(agent_id)
            if agent is None:
                continue

            agent_caps = await self.registry.get_capabilities(agent_id)
            cap_score = self._compute_capability_match(required_caps, agent_caps)
            load = await self.check_load(agent_id)
            domain_match = 1.0 if agent.domain.lower() == task_domain.lower() else 0.0

            score = (
                cap_score * _W_CAPABILITY
                + (1.0 - load) * _W_LOAD
                + domain_match * _W_DOMAIN
            )
            scored.append({
                "agent_id": agent_id,
                "score": score,
                "capability_match": cap_score,
                "load": load,
                "domain_match": domain_match,
                "agent_name": agent.agent_name,
                "domain": agent.domain,
            })

        scored.sort(key=lambda x: x["score"], reverse=True)
        best = scored[0]

        # Build reasoning.
        reasoning_parts = [
            f"Task intent '{task.intent}' mapped to domain '{task_domain}'.",
            f"Required capabilities: {required_caps or '(none)'}.",
            f"Top agent: {best['agent_name']} ({best['agent_id']}) with "
            f"capability match {best['capability_match']:.2f}, "
            f"load {best['load']:.2f}, "
            f"domain {'match' if best['domain_match'] > 0 else 'mismatch'}.",
        ]

        if len(scored) > 1:
            runner_up = scored[1]
            reasoning_parts.append(
                f"Runner-up: {runner_up['agent_name']} ({runner_up['agent_id']}) "
                f"with score {runner_up['score']:.3f}."
            )

        return {
            "agent_id": best["agent_id"],
            "fallbacks": [s["agent_id"] for s in scored[1:]],
            "capability_match": best["capability_match"],
            "load": best["load"],
            "reasoning": " ".join(reasoning_parts),
        }

    async def update_load(self, agent_id: str, delta: int) -> None:
        """Atomically increment or decrement the active task counter in Redis.

        Parameters
        ----------
        agent_id : str
            The agent whose counter should be adjusted.
        delta : int
            Positive to increment (task assigned), negative to decrement
            (task completed).
        """
        try:
            redis = await get_redis()
            key = f"l1:agent_load:{agent_id}"
            if delta > 0:
                await redis.incrby(key, delta)
            elif delta < 0:
                # Decrement but never go below 0.
                current = int(await redis.get(key) or 0)
                new_val = max(0, current + delta)
                await redis.set(key, new_val)
            # Refresh in-memory cache.
            await self.check_load(agent_id)
        except Exception:
            # Fallback to in-memory tracking.
            current = self._load_tracker.get(agent_id, 0.0)
            max_c = _DEFAULT_MAX_CONCURRENT
            new_active = max(0.0, current * max_c + delta)
            self._load_tracker[agent_id] = min(1.0, new_active / max_c)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _compute_capability_match(
        self, required_caps: list[str], agent_caps: list[str]
    ) -> float:
        """Compute Jaccard-like similarity between required and agent capabilities.

        * If **required_caps** is empty, returns 0.5 (neutral — no opinion).
        * Otherwise returns ``|intersection| / |union|``.
        """
        if not required_caps:
            return 0.5

        req_set = set(required_caps)
        agent_set = set(agent_caps)

        intersection = req_set & agent_set
        union = req_set | agent_set

        if not union:
            return 0.0

        return len(intersection) / len(union)

    def _infer_domain(self, intent: str) -> str:
        """Infer the target domain from an intent string.

        Uses a static mapping table; falls back to ``"cross_domain"`` when the
        intent is unrecognised.
        """
        if not intent:
            return "cross_domain"
        key = intent.strip().lower()
        return _INTENT_DOMAIN_MAP.get(key, "cross_domain")

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _extract_required_caps(task_node: dict) -> list[str]:
        """Extract the list of required capability strings from a task node.

        Looks at ``skills`` (list of skill ids) and also derives a domain
        capability tag from the intent.
        """
        caps: list[str] = list(task_node.get("skills", []))
        intent = (task_node.get("intent") or "").lower()
        if intent:
            caps.append(f"intent:{intent}")
        return caps
