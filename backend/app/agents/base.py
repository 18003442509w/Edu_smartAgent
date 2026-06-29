"""BaseAgent — all agents inherit from this."""
import time
import uuid
from abc import ABC, abstractmethod
from typing import Optional
from pydantic import BaseModel, Field


class TaskEnvelope(BaseModel):
    """Task payload dispatched to an agent by the orchestrator."""
    task_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    correlation_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    intent: str
    sub_task: dict
    skills: list[str] = Field(default_factory=list)
    context: dict = Field(default_factory=dict)
    priority: int = 3


class TaskResult(BaseModel):
    """Result envelope returned by an agent after executing a task."""
    task_id: str
    correlation_id: str
    agent_id: str
    success: bool
    result: dict = Field(default_factory=dict)
    confidence: float = 0.8
    latency_ms: int = 0
    token_usage: dict = Field(default_factory=dict)
    error: Optional[str] = None


class BaseAgent(ABC):
    """Abstract base for all agents.

    Each agent has a unique ID, a human-readable name, a domain designation,
    registered skills (callables keyed by skill_id), and tool definitions
    (OpenAI-style function-calling schemas).  Subclasses implement ``execute``
    to perform the actual work.
    """

    def __init__(self, agent_id: str, agent_name: str, domain: str):
        self.agent_id = agent_id
        self.agent_name = agent_name
        self.domain = domain
        self.skills: dict[str, callable] = {}
        self.tools: list[dict] = []
        self._task_count: int = 0

    # ------------------------------------------------------------------
    # Skill & tool registration
    # ------------------------------------------------------------------

    def register_skill(self, skill_id: str, handler: callable) -> None:
        """Register a callable skill that this agent can invoke."""
        self.skills[skill_id] = handler

    def register_tools(self, tools: list[dict]) -> None:
        """Register tool definitions (OpenAI function-calling schema)."""
        self.tools = tools

    def get_tool_definitions(self) -> list[dict]:
        """Return all registered tool definitions."""
        return self.tools

    # ------------------------------------------------------------------
    # Task lifecycle
    # ------------------------------------------------------------------

    async def receive_task(self, task: TaskEnvelope) -> TaskResult:
        """Receive a task, execute it, and return a TaskResult.

        - Tracks elapsed wall-clock time for ``latency_ms``.
        - Auto-generates ``task_id`` if the envelope's field is empty.
        - Catches any exception and returns a failed TaskResult instead of
          letting the exception propagate, so the orchestrator always gets a
          well-formed result envelope.
        """
        self._task_count += 1

        # Ensure every task has an id – generate one if the dispatcher didn't.
        if not task.task_id:
            task.task_id = str(uuid.uuid4())
        if not task.correlation_id:
            task.correlation_id = str(uuid.uuid4())

        start_time = time.perf_counter()

        try:
            result = await self.execute(task)
            latency_ms = int((time.perf_counter() - start_time) * 1000)
            return TaskResult(
                task_id=task.task_id,
                correlation_id=task.correlation_id,
                agent_id=self.agent_id,
                success=True,
                result=result,
                confidence=result.get("confidence", 0.8),
                latency_ms=latency_ms,
            )
        except Exception as exc:
            latency_ms = int((time.perf_counter() - start_time) * 1000)
            return TaskResult(
                task_id=task.task_id,
                correlation_id=task.correlation_id,
                agent_id=self.agent_id,
                success=False,
                result={},
                latency_ms=latency_ms,
                error=str(exc),
            )

    @abstractmethod
    async def execute(self, task: TaskEnvelope) -> dict:
        """Execute the task and return a result dict.

        Subclasses must implement the domain-specific logic here.
        """
        ...

    # ------------------------------------------------------------------
    # Skill invocation
    # ------------------------------------------------------------------

    async def invoke_skill(self, skill_id: str, params: dict) -> dict:
        """Invoke a previously-registered skill by its id.

        Raises ``ValueError`` if the skill is not registered.
        """
        handler = self.skills.get(skill_id)
        if handler is None:
            raise ValueError(
                f"Skill '{skill_id}' is not registered on agent '{self.agent_id}'."
            )
        return await handler(params)

    # ------------------------------------------------------------------
    # Observability
    # ------------------------------------------------------------------

    def get_status(self) -> dict:
        """Return a snapshot of the agent's current state."""
        return {
            "agent_id": self.agent_id,
            "agent_name": self.agent_name,
            "domain": self.domain,
            "skills": list(self.skills.keys()),
            "tools": [t.get("function", {}).get("name", "unknown") for t in self.tools],
            "task_count": self._task_count,
        }

    def __repr__(self) -> str:
        return (
            f"<{self.__class__.__name__}("
            f"agent_id={self.agent_id!r}, "
            f"domain={self.domain!r}, "
            f"tasks={self._task_count}, "
            f"skills={len(self.skills)}"
            f")>"
        )
