"""ExperienceCollector — collects structured experiences from every orchestration.

Experiences flow into a Redis Stream for asynchronous downstream processing
(pattern mining, distillation, etc.).
"""

from __future__ import annotations

import json
import logging
import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional

from app.core.redis_client import redis_client

logger = logging.getLogger(__name__)

# Redis Stream key
EXPERIENCE_STREAM = "evolution:experience_stream"
MAX_STREAM_LENGTH = 100_000


class FeedbackType(str, Enum):
    """Types of user feedback."""
    THUMBS_UP = "thumbs_up"
    THUMBS_DOWN = "thumbs_down"
    REGENERATE = "regenerate"
    MODIFY = "modify"
    COPY = "copy"
    SHARE = "share"
    ABANDON = "abandon"


class TaskStatus(str, Enum):
    """Orchestration task outcome."""
    SUCCESS = "success"
    PARTIAL_SUCCESS = "partial_success"
    FAILURE = "failure"
    TIMEOUT = "timeout"
    CANCELLED = "cancelled"


@dataclass
class PerformanceMetrics:
    """Captured performance data for a single orchestration."""
    total_latency_ms: int = 0
    intent_classification_ms: int = 0
    task_planning_ms: int = 0
    agent_execution_ms: int = 0
    result_aggregation_ms: int = 0
    total_tokens: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    confidence_score: float = 0.0
    agent_count: int = 0
    tool_call_count: int = 0
    conflict_count: int = 0
    retrieval_count: int = 0


@dataclass
class ExperienceRecord:
    """A single experience captured after orchestration completes."""
    experience_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    session_id: str = ""
    user_id: Optional[int] = None
    intent: str = ""
    task_status: TaskStatus = TaskStatus.SUCCESS
    routed_agents: List[str] = field(default_factory=list)
    task_dag: Optional[Dict[str, Any]] = None
    performance: PerformanceMetrics = field(default_factory=PerformanceMetrics)
    explicit_feedback: Optional[FeedbackType] = None
    implicit_feedback: List[FeedbackType] = field(default_factory=list)
    user_comment: Optional[str] = None
    error_message: Optional[str] = None
    error_stacktrace: Optional[str] = None
    conflict_log: Optional[Dict[str, Any]] = None
    skill_ids: List[str] = field(default_factory=list)
    timestamp: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    metadata: Dict[str, Any] = field(default_factory=dict)


class ExperienceCollector:
    """Collects structured experiences and publishes them to Redis Stream.

    Usage::

        collector = ExperienceCollector()
        record = collector.start_record(session_id="abc", user_id=1, intent="答疑")
        # … orchestration happens …
        collector.finish_record(record, task_status=TaskStatus.SUCCESS)
        await collector.flush_record(record)
    """

    # ── Record lifecycle ────────────────────────────────────────────────────

    def start_record(
        self,
        session_id: str,
        user_id: Optional[int] = None,
        intent: str = "",
    ) -> ExperienceRecord:
        """Create a new experience record at the start of orchestration."""
        return ExperienceRecord(
            session_id=session_id,
            user_id=user_id,
            intent=intent,
        )

    def finish_record(
        self,
        record: ExperienceRecord,
        task_status: TaskStatus = TaskStatus.SUCCESS,
        error_message: Optional[str] = None,
        error_stacktrace: Optional[str] = None,
    ) -> None:
        """Finalize the record with outcome and errors."""
        record.task_status = task_status
        record.error_message = error_message
        record.error_stacktrace = error_stacktrace
        record.timestamp = datetime.now(timezone.utc).isoformat()

    def record_performance(
        self,
        record: ExperienceRecord,
        metrics: PerformanceMetrics,
    ) -> None:
        """Attach performance metrics to the record."""
        record.performance = metrics

    # ── Feedback recording ──────────────────────────────────────────────────

    def record_explicit_feedback(
        self,
        record: ExperienceRecord,
        feedback: FeedbackType,
        comment: Optional[str] = None,
    ) -> None:
        """Record explicit user feedback (thumbs up/down)."""
        record.explicit_feedback = feedback
        record.user_comment = comment

    def record_implicit_feedback(
        self,
        record: ExperienceRecord,
        feedback: FeedbackType,
    ) -> None:
        """Record implicit feedback signals (regeneration, modification, etc.)."""
        record.implicit_feedback.append(feedback)

    # ── Persistence ─────────────────────────────────────────────────────────

    async def flush_record(self, record: ExperienceRecord) -> str:
        """Publish the experience record to Redis Stream for async processing.

        Returns the Redis Stream entry ID.
        """
        data = self._serialize(record)
        try:
            entry_id = await redis_client.xadd(
                EXPERIENCE_STREAM,
                {"data": data},
                maxlen=MAX_STREAM_LENGTH,
                approximate=True,
            )
            logger.debug("Experience flushed: %s -> %s", record.experience_id, entry_id)
            return entry_id or ""
        except Exception as exc:
            logger.error("Failed to flush experience %s: %s", record.experience_id, exc)
            # Fallback: store as a plain list key so we don't lose data
            await redis_client.lpush(
                "evolution:experience_fallback",
                data,
            )
            await redis_client.ltrim("evolution:experience_fallback", 0, 10_000)
            return ""

    async def flush_batch(self, records: List[ExperienceRecord]) -> int:
        """Flush multiple records (pipeline for efficiency)."""
        count = 0
        for record in records:
            if await self.flush_record(record):
                count += 1
        return count

    # ── Query helpers ───────────────────────────────────────────────────────

    async def get_recent(self, count: int = 100) -> List[Dict[str, Any]]:
        """Read recent experiences from the stream (for debugging/dashboard)."""
        try:
            entries = await redis_client.xrevrange(
                EXPERIENCE_STREAM, count=count
            )
            return [self._deserialize(e[0], e[1].get(b"data", b"{}")) for e in entries]
        except Exception:
            return []

    async def get_stream_length(self) -> int:
        """Return current stream length."""
        try:
            return await redis_client.xlen(EXPERIENCE_STREAM)
        except Exception:
            return 0

    async def get_feedback_stats(
        self, window_minutes: int = 60
    ) -> Dict[str, int]:
        """Get feedback statistics for the recent window."""
        stats: Dict[str, int] = {
            "thumbs_up": 0,
            "thumbs_down": 0,
            "regenerate": 0,
            "modify": 0,
            "total": 0,
        }
        recent = await self.get_recent(count=1000)
        cutoff = datetime.now(timezone.utc)
        for entry in recent:
            ts_str = entry.get("timestamp", "")
            try:
                ts = datetime.fromisoformat(ts_str)
                if (cutoff - ts).total_seconds() > window_minutes * 60:
                    continue
            except (ValueError, TypeError):
                continue
            stats["total"] += 1
            fb = entry.get("explicit_feedback", "")
            if fb == FeedbackType.THUMBS_UP:
                stats["thumbs_up"] += 1
            elif fb == FeedbackType.THUMBS_DOWN:
                stats["thumbs_down"] += 1
            implicit = entry.get("implicit_feedback", [])
            if FeedbackType.REGENERATE in implicit:
                stats["regenerate"] += 1
            if FeedbackType.MODIFY in implicit:
                stats["modify"] += 1
        return stats

    # ── Serialization ───────────────────────────────────────────────────────

    def _serialize(self, record: ExperienceRecord) -> str:
        """Convert an ExperienceRecord to a JSON string."""
        d = asdict(record)
        # Serialize enums to their value
        d["task_status"] = record.task_status.value if isinstance(record.task_status, TaskStatus) else record.task_status
        d["explicit_feedback"] = (
            record.explicit_feedback.value
            if isinstance(record.explicit_feedback, FeedbackType)
            else record.explicit_feedback
        )
        d["implicit_feedback"] = [
            f.value if isinstance(f, FeedbackType) else f
            for f in record.implicit_feedback
        ]
        return json.dumps(d, ensure_ascii=False, default=str)

    @staticmethod
    def _deserialize(entry_id: str, raw: bytes) -> Dict[str, Any]:
        """Deserialize a stream entry back to a dict."""
        try:
            data = json.loads(raw.decode("utf-8") if isinstance(raw, bytes) else str(raw))
            data["_entry_id"] = entry_id
            return data
        except (json.JSONDecodeError, UnicodeDecodeError):
            return {"_entry_id": entry_id, "_raw": str(raw)}

    # ── Utility: aggregate experiences for mining ───────────────────────────

    async def aggregate_for_mining(
        self, min_count: int = 50
    ) -> Optional[List[Dict[str, Any]]]:
        """Collect enough experiences for a mining cycle.

        Returns None if the stream has fewer than *min_count* entries.
        """
        length = await self.get_stream_length()
        if length < min_count:
            logger.info(
                "Not enough experiences for mining (%d < %d)", length, min_count
            )
            return None

        return await self.get_recent(count=min(max(1000, length), 5000))
