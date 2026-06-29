"""Meta-Orchestrator Agent — central coordinator that extends BaseAgent."""
import asyncio
import time
import uuid
import logging
from typing import Any

from openai import AsyncOpenAI

from app.agents.base import BaseAgent, TaskEnvelope, TaskResult
from app.orchestrator.intent_classifier import IntentClassifier
from app.orchestrator.task_planner import TaskPlanner
from app.orchestrator.agent_router import AgentRouter
from app.orchestrator.result_aggregator import ResultAggregator
from app.orchestrator.conflict_arbitrator import ConflictArbitrator
from app.orchestrator.a2a_bus import A2ABus
from app.orchestrator.skills_registry import SkillsRegistry
from app.memory.working import WorkingMemory
from app.memory.short_term import ShortTermMemory
from app.core.config import settings

logger = logging.getLogger(__name__)


class MetaOrchestrator(BaseAgent):
    """Meta-Orchestrator Agent -- the central coordinator.

    Full pipeline:
    1. Classify intent
    2. Build task DAG
    3. Route to agents
    4. Dispatch tasks via A2A bus
    5. Collect results
    6. Aggregate results
    7. Detect & arbitrate conflicts
    8. Return final response
    """

    def __init__(self) -> None:
        super().__init__("meta-orchestrator", "Meta Orchestrator", "orchestration")
        self.skills_registry = SkillsRegistry()
        self.intent_classifier = IntentClassifier()
        self.task_planner = TaskPlanner()
        self.agent_router = AgentRouter(self.skills_registry)
        self.result_aggregator = ResultAggregator()
        self.conflict_arbitrator = ConflictArbitrator()
        self.a2a_bus = A2ABus()
        self.working_memory = WorkingMemory()
        self.short_term_memory = ShortTermMemory()
        self.disclosure_engine = None
        self.constraint_engine = None
        self._agents: dict[str, Any] = {}
        self.client = AsyncOpenAI(
            api_key=settings.deepseek_api_key,
            base_url=settings.deepseek_base_url,
        )

    def set_disclosure_engine(self, engine: Any) -> None:
        """Inject the disclosure engine for context management."""
        self.disclosure_engine = engine

    def set_constraint_engine(self, engine: Any) -> None:
        """Inject the constraint engine for harness checks."""
        self.constraint_engine = engine

    def register_agent(self, agent: Any) -> None:
        """Register a sub-agent for direct invocation via agent_id lookup."""
        self._agents[agent.agent_id] = agent

    def get_status(self) -> dict:
        """Extended status including all sub-agents."""
        base = super().get_status()
        base["registered_agents"] = list(self._agents.keys())
        base["registry_agents"] = self.skills_registry.get_all_agents()
        return base

    # ------------------------------------------------------------------
    # Main entry points
    # ------------------------------------------------------------------

    async def execute(self, task: TaskEnvelope) -> dict:
        """Full orchestration pipeline for a pre-constructed task envelope.

        Called by BaseAgent.receive_task() when the orchestrator itself is
        dispatched a task.  Extracts the user request from the envelope and
        delegates to :meth:`process_user_request`.
        """
        user_input: str = (
            task.sub_task.get("user_input", "")
            or task.context.get("user_message", "")
        )
        user_id: int = task.context.get("user_id", 0)
        session_id: str = task.correlation_id or str(uuid.uuid4())

        if not user_input:
            logger.warning("Empty user_input in task envelope %s", task.task_id)
            return {
                "session_id": session_id,
                "intent": "general",
                "response": "收到空请求，请提供具体的问题或指令。",
                "structured_data": {},
                "sources": [],
                "confidence": 0.0,
                "dag": {},
                "agent_results": [],
                "conflicts": [],
                "latency_ms": 0,
                "token_usage": {},
            }

        result = await self.process_user_request(
            user_input=user_input,
            user_id=user_id,
            session_id=session_id,
        )

        # Merge token usage from sub-agent results stored as dicts
        total_tokens: dict[str, int] = dict(result.get("token_usage", {}))
        for ar in result.get("agent_results", []):
            tu = ar.get("token_usage") if isinstance(ar, dict) else getattr(ar, "token_usage", None)
            if tu and isinstance(tu, dict):
                for k, v in tu.items():
                    total_tokens[k] = total_tokens.get(k, 0) + int(v)
        result["token_usage"] = total_tokens

        return result

    async def process_user_request(
        self,
        user_input: str,
        user_id: int,
        session_id: str,
    ) -> dict:
        """Entry point from the API layer.  Full pipeline with context management.

        Steps
        -----
        1.  Record intent in short-term memory.
        2.  Classify intent via ``IntentClassifier.classify()``.
        3.  Decompose compound intents via ``IntentClassifier.decompose_intent()``.
        4.  Build the task DAG via ``TaskPlanner.build_dag()``.
        5.  Detect parallel execution groups via ``TaskPlanner.detect_parallelism()``.
        6.  For each parallelism group, route every node to a capable agent and
            dispatch concurrently via ``asyncio.gather``.
        7.  Aggregate results via ``ResultAggregator.aggregate()``.
        8.  Detect pairwise conflicts and arbitrate via ``ConflictArbitrator``.
        9.  Format the final user-facing output via ``ResultAggregator.format_output()``.
        10. Save the session summary in short-term memory.
        11. Save the DAG as a successful task template (when all tasks succeeded).

        Returns
        -------
        dict
            Keys: ``session_id``, ``intent``, ``response``, ``structured_data``,
            ``sources``, ``confidence``, ``dag``, ``agent_results``, ``conflicts``,
            ``latency_ms``, ``token_usage``.
        """
        t_start = time.monotonic()
        correlation_id = session_id

        # -- Step 1: record raw intent -------------------------------------------
        try:
            await self.short_term_memory.record_intent(
                user_id=user_id,
                intent=user_input,
                context={"session_id": session_id},
            )
        except Exception:
            logger.warning("Short-term memory intent recording failed", exc_info=True)

        # -- Step 2: classify ----------------------------------------------------
        classification = await self.intent_classifier.classify(
            user_input=user_input,
            context={"user_id": user_id, "session_id": session_id},
        )
        primary_intent: str = classification.get("intent", "general")
        logger.info(
            "Intent classified: %s (confidence=%.2f)",
            primary_intent,
            classification.get("confidence", 0.0),
        )

        # -- Step 3: decompose compound intents ----------------------------------
        sub_intents: list[dict] = await self.intent_classifier.decompose_intent(
            user_input
        )

        # -- Step 4: build DAG ---------------------------------------------------
        dag: dict = await self.task_planner.build_dag(
            intent=classification,
            sub_intents=sub_intents,
        )
        logger.info(
            "DAG built: id=%s, nodes=%d, edges=%d",
            dag.get("dag_id", "?"),
            len(dag.get("nodes", [])),
            len(dag.get("edges", [])),
        )

        # -- Step 5: detect parallel execution groups ----------------------------
        parallel_groups: list[list[str]] = await self.task_planner.detect_parallelism(
            dag
        )
        logger.info(
            "Parallelism: %d wave(s) for %d total node(s)",
            len(parallel_groups),
            len(dag.get("nodes", [])),
        )

        # Build node_id -> node dict lookup
        node_by_id: dict[str, dict] = {n["node_id"]: n for n in dag.get("nodes", [])}

        # -- Step 6: route + dispatch wave by wave ------------------------------
        all_results: list[TaskResult] = []

        for wave_idx, node_id_group in enumerate(parallel_groups):
            logger.info(
                "Wave %d/%d: %d node(s)",
                wave_idx + 1,
                len(parallel_groups),
                len(node_id_group),
            )

            coros = []
            for node_id in node_id_group:
                node = node_by_id.get(node_id)
                if node is None:
                    logger.warning("Node '%s' not found in DAG -- skipping", node_id)
                    continue

                coros.append(
                    self._dispatch_single(
                        node=node,
                        correlation_id=correlation_id,
                        user_id=user_id,
                        primary_intent=primary_intent,
                        wave_idx=wave_idx,
                        user_input=user_input,
                    )
                )

            if coros:
                gathered = await asyncio.gather(*coros, return_exceptions=True)
                for item in gathered:
                    if isinstance(item, Exception):
                        logger.error("Dispatch exception: %s", item)
                        all_results.append(
                            TaskResult(
                                task_id=str(uuid.uuid4()),
                                correlation_id=correlation_id,
                                agent_id="unknown",
                                success=False,
                                result={},
                                error=str(item),
                            )
                        )
                    else:
                        all_results.append(item)

        logger.info(
            "All waves complete: %d result(s) collected (%d success, %d failed)",
            len(all_results),
            sum(1 for r in all_results if r.success),
            sum(1 for r in all_results if not r.success),
        )

        # -- Step 7: aggregate results -------------------------------------------
        aggregated = await self.result_aggregator.aggregate(all_results)

        # -- Step 8: detect & arbitrate conflicts --------------------------------
        conflict_resolutions: list[dict] = []

        # Pairwise detection on successful results.
        # detect_conflict() compares dicts key-by-key, so pass the raw result
        # dicts (not envelopes) to avoid false positives from metadata fields.
        # arbitrate() expects envelopes with agent_id/confidence metadata.
        successful = [r for r in all_results if r.success]
        for i in range(len(successful)):
            for j in range(i + 1, len(successful)):
                has_conflict = await self.conflict_arbitrator.detect_conflict(
                    result_a=successful[i].result,
                    result_b=successful[j].result,
                )
                if has_conflict:
                    resolution = await self.conflict_arbitrator.arbitrate(
                        result_a={
                            "agent_id": successful[i].agent_id,
                            "result": successful[i].result,
                            "confidence": successful[i].confidence,
                        },
                        result_b={
                            "agent_id": successful[j].agent_id,
                            "result": successful[j].result,
                            "confidence": successful[j].confidence,
                        },
                        user_id=user_id,
                    )
                    conflict_resolutions.append(resolution)

        if conflict_resolutions:
            logger.info("Resolved %d conflict(s)", len(conflict_resolutions))

        # -- Step 9: format output -----------------------------------------------
        formatted = await self.result_aggregator.format_output(
            aggregated=aggregated,
            original_intent=primary_intent,
        )

        # -- Step 10: save session summary ---------------------------------------
        try:
            await self.short_term_memory.save_session_summary(
                user_id=user_id,
                session_id=session_id,
                summary={
                    "user_input": user_input,
                    "intent": primary_intent,
                    "dag_id": dag.get("dag_id"),
                    "num_agents": len(all_results),
                    "num_successful": sum(1 for r in all_results if r.success),
                    "num_failed": sum(1 for r in all_results if not r.success),
                    "conflicts": len(conflict_resolutions),
                    "confidence": formatted.get("confidence", 0.0),
                    "timestamp": time.time(),
                },
            )
        except Exception:
            logger.warning("Failed to save session summary", exc_info=True)

        # -- Step 11: save task template (all-success only) ----------------------
        all_succeeded = all_results and all(r.success for r in all_results)
        if all_succeeded and dag.get("nodes"):
            try:
                await self.short_term_memory.save_task_template(
                    intent=primary_intent,
                    dag=dag,
                    success=True,
                )
            except Exception:
                logger.warning("Failed to save task template", exc_info=True)

        # -- Compute total latency ------------------------------------------------
        total_latency_ms = int((time.monotonic() - t_start) * 1000)

        # -- Build comprehensive response ----------------------------------------
        response = {
            "session_id": session_id,
            "intent": primary_intent,
            "response": formatted.get("response", ""),
            "structured_data": formatted.get("structured_data", {}),
            "sources": formatted.get("sources", []),
            "confidence": formatted.get("confidence", 0.0),
            "dag": dag,
            "agent_results": sorted(
                [
                    {
                        "agent_id": r.agent_id,
                        "task_id": r.task_id,
                        "success": r.success,
                        "confidence": r.confidence,
                        "latency_ms": r.latency_ms,
                        "error": r.error,
                        "token_usage": r.token_usage,
                    }
                    for r in all_results
                ],
                key=lambda x: (not x["success"], x["agent_id"]),
            ),
            "conflicts": conflict_resolutions,
            "latency_ms": total_latency_ms,
            "token_usage": {},
        }

        logger.info(
            "Request processed: intent=%s, agents=%d, success=%d, "
            "conflicts=%d, latency=%dms",
            primary_intent,
            len(all_results),
            sum(1 for r in all_results if r.success),
            len(conflict_resolutions),
            total_latency_ms,
        )
        return response

    # ------------------------------------------------------------------
    # Dispatch helpers
    # ------------------------------------------------------------------

    async def _dispatch_single(
        self,
        node: dict,
        correlation_id: str,
        user_id: int,
        primary_intent: str,
        wave_idx: int,
        user_input: str = "",
    ) -> TaskResult:
        """Route, constrain-check, and dispatch a single DAG node.

        1. Route to the best agent via ``AgentRouter.route()`` with fallback
           via ``route_with_fallback()``.
        2. Build a ``TaskEnvelope``.
        3. Check harness constraints (when available).
        4. Invoke the primary agent; fall back through alternates on failure.
        """
        # -- Routing ---------------------------------------------------------
        try:
            agent_id = await self.agent_router.route(node)
        except Exception:
            agent_id = ""

        fallback_ids: list[str] = []
        try:
            fallback_ids = await self.agent_router.route_with_fallback(node)
            if agent_id and agent_id in fallback_ids:
                fallback_ids.remove(agent_id)
        except Exception:
            pass

        # -- Build envelope --------------------------------------------------
        # Ensure the agent receives the user's actual message
        sub_task_data = dict(node)
        if user_input and "user_input" not in sub_task_data:
            sub_task_data["user_input"] = user_input
            sub_task_data["user_message"] = user_input

        envelope = TaskEnvelope(
            task_id=str(uuid.uuid4()),
            correlation_id=correlation_id,
            intent=node.get("intent", primary_intent),
            sub_task=sub_task_data,
            skills=node.get("skills", []),
            context={
                "user_id": user_id,
                "session_id": correlation_id,
                "primary_intent": primary_intent,
                "user_message": user_input,
                "wave_idx": wave_idx,
            },
            priority=node.get("priority", 3),
        )

        # -- Constraint check ------------------------------------------------
        if self.constraint_engine is not None:
            ok, msg = await self._check_constraints(node)
            if not ok:
                logger.warning(
                    "Constraint check failed for node %s: %s",
                    node.get("node_id", "?"),
                    msg,
                )
                return TaskResult(
                    task_id=envelope.task_id,
                    correlation_id=correlation_id,
                    agent_id=agent_id or "unknown",
                    success=False,
                    result={},
                    error=f"Constraint check failed: {msg}",
                )

        # -- Primary attempt -------------------------------------------------
        if agent_id:
            result = await self._call_agent_directly(agent_id, envelope)
            if result.success:
                return result
            logger.info(
                "Primary agent '%s' failed for node %s -- trying fallbacks",
                agent_id,
                node.get("node_id", "?"),
            )
        else:
            result = TaskResult(
                task_id=envelope.task_id,
                correlation_id=correlation_id,
                agent_id="unknown",
                success=False,
                result={},
                error="No agent routed for this task",
            )

        # -- Fallback attempts -----------------------------------------------
        for fb_id in fallback_ids[:3]:  # at most 3 fallbacks
            fb_result = await self._call_agent_directly(fb_id, envelope)
            if fb_result.success:
                return fb_result
            result = fb_result  # keep last failure for reporting

        return result

    async def _call_agent_directly(
        self,
        agent_id: str,
        task: TaskEnvelope,
    ) -> TaskResult:
        """Directly invoke a registered agent by ID.

        Looks up the agent in the internal ``_agents`` dict first, then falls
        back to the ``SkillsRegistry``.  Returns a failed ``TaskResult`` when
        the agent is not found.
        """
        agent = self._agents.get(agent_id)

        if agent is None:
            try:
                agent = await self.skills_registry.get_agent(agent_id)
            except Exception:
                agent = None

        if agent is None:
            logger.warning("Agent '%s' not found for task %s", agent_id, task.task_id)
            return TaskResult(
                task_id=task.task_id,
                correlation_id=task.correlation_id,
                agent_id=agent_id,
                success=False,
                result={},
                error=f"Agent '{agent_id}' is not registered",
                confidence=0.0,
            )

        try:
            result = await agent.receive_task(task)
            logger.debug(
                "Agent '%s' completed task %s: success=%s, latency=%dms",
                agent_id,
                task.task_id,
                result.success,
                result.latency_ms,
            )
            return result
        except Exception as exc:
            logger.error(
                "Agent '%s' threw exception for task %s: %s",
                agent_id,
                task.task_id,
                exc,
            )
            return TaskResult(
                task_id=task.task_id,
                correlation_id=task.correlation_id,
                agent_id=agent_id,
                success=False,
                result={},
                error=str(exc),
            )

    async def _check_constraints(self, task: dict) -> tuple[bool, str]:
        """Check harness constraints before executing a DAG node.

        Returns ``(True, "")`` when no constraint engine is configured or
        when all checks pass.
        """
        if self.constraint_engine is None:
            return True, ""

        try:
            intent = task.get("intent", "general")
            ok, msg = self.constraint_engine.check_agent_constraint(
                agent_id=self.agent_id,
                constraint_name="allowed_intents",
                value=intent,
            )
            if not ok:
                return False, msg

            priority = task.get("priority", 3)
            ok, msg = self.constraint_engine.check_data_constraint(
                constraint_name="max_priority",
                value=priority,
            )
            if not ok:
                return False, msg

            return True, ""
        except Exception as exc:
            logger.warning("Constraint check raised: %s -- allowing", exc)
            return True, ""

    async def _dispatch_and_collect(
        self,
        task_nodes: list[dict],
        correlation_id: str,
        user_id: int,
    ) -> list[TaskResult]:
        """Dispatch a group of parallel tasks and collect their results.

        Builds a coroutine per node (route + build envelope + direct call)
        and gathers all of them concurrently.
        """
        if not task_nodes:
            return []

        coros = []
        for node in task_nodes:
            coros.append(
                self._dispatch_single(
                    node=node,
                    correlation_id=correlation_id,
                    user_id=user_id,
                    primary_intent=node.get("intent", "general"),
                    wave_idx=0,
                )
            )

        gathered = await asyncio.gather(*coros, return_exceptions=True)

        results: list[TaskResult] = []
        for i, item in enumerate(gathered):
            if isinstance(item, Exception):
                logger.error("Dispatch exception for node %d: %s", i, item)
                results.append(
                    TaskResult(
                        task_id=str(uuid.uuid4()),
                        correlation_id=correlation_id,
                        agent_id="unknown",
                        success=False,
                        result={},
                        error=str(item),
                    )
                )
            else:
                results.append(item)

        return results
