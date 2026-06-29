"""L2 Short-Term Memory — PostgreSQL-based with 30-day retention.

Stores:
- Session summaries
- User behavior sequences (intent flow)
- Task templates (high-frequency DAG patterns)
- Conflict arbitration records

DDL is expected to have been run by the application bootstrap; the queries
below assume the following tables exist:
  - l2_session_summaries
  - l2_intent_flow
  - l2_task_templates (with pgvector embedding column)
"""

import json
import time
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db


class ShortTermMemory:
    """L2 memory: episodic short-term store persisted in PostgreSQL.

    Default retention window: 30 days.
    """

    RETENTION_DAYS: int = 30

    # ------------------------------------------------------------------
    # Session summaries
    # ------------------------------------------------------------------
    async def save_session_summary(
        self, user_id: int, session_id: str, summary: dict
    ) -> None:
        """Insert or upsert a session summary record."""
        db: AsyncSession
        async for db in get_db():
            now = datetime.now(timezone.utc)
            stmt = text(
                """
                INSERT INTO l2_session_summaries
                    (user_id, session_id, summary, created_at, updated_at)
                VALUES
                    (:uid, :sid, :summary, :now, :now)
                ON CONFLICT (session_id) DO UPDATE SET
                    summary   = EXCLUDED.summary,
                    updated_at = EXCLUDED.updated_at
                """
            )
            await db.execute(
                stmt,
                {
                    "uid": user_id,
                    "sid": session_id,
                    "summary": json.dumps(summary, ensure_ascii=False, default=str),
                    "now": now,
                },
            )
            await db.commit()
            break  # generator yields once

    async def query_recent_sessions(
        self, user_id: int, days: int = 7
    ) -> list[dict]:
        """Return session summaries from the last N days for a user."""
        db: AsyncSession
        async for db in get_db():
            cutoff = datetime.now(timezone.utc) - timedelta(days=days)
            stmt = text(
                """
                SELECT session_id, summary, created_at
                  FROM l2_session_summaries
                 WHERE user_id    = :uid
                   AND created_at >= :cutoff
                 ORDER BY created_at DESC
                 LIMIT 50
                """
            )
            result = await db.execute(stmt, {"uid": user_id, "cutoff": cutoff})
            rows = result.fetchall()
            summaries = []
            for row in rows:
                summaries.append({
                    "session_id": row.session_id,
                    "summary": (
                        json.loads(row.summary)
                        if isinstance(row.summary, str)
                        else row.summary
                    ),
                    "created_at": row.created_at.isoformat(),
                })
            return summaries
        return []

    async def get_session_summary(
        self, session_id: str
    ) -> dict | None:
        """Retrieve a single session summary by id."""
        db: AsyncSession
        async for db in get_db():
            stmt = text(
                """
                SELECT summary FROM l2_session_summaries
                 WHERE session_id = :sid
                """
            )
            result = await db.execute(stmt, {"sid": session_id})
            row = result.fetchone()
            if row is None:
                return None
            return json.loads(row.summary) if isinstance(row.summary, str) else row.summary
        return None

    # ------------------------------------------------------------------
    # Intent flow (user behaviour sequences)
    # ------------------------------------------------------------------
    async def record_intent(
        self, user_id: int, intent: str, context: dict | None = None
    ) -> None:
        """Append a user-intent event to the intent flow log."""
        db: AsyncSession
        async for db in get_db():
            now = datetime.now(timezone.utc)
            stmt = text(
                """
                INSERT INTO l2_intent_flow (user_id, intent, context, created_at)
                VALUES (:uid, :intent, :ctx, :now)
                """
            )
            await db.execute(
                stmt,
                {
                    "uid": user_id,
                    "intent": intent,
                    "ctx": json.dumps(context or {}, ensure_ascii=False, default=str),
                    "now": now,
                },
            )
            await db.commit()
            break

    async def get_user_intent_flow(
        self, user_id: int, limit: int = 20
    ) -> list[dict]:
        """Return the most recent intent events for a user."""
        db: AsyncSession
        async for db in get_db():
            stmt = text(
                """
                SELECT intent, context, created_at
                  FROM l2_intent_flow
                 WHERE user_id = :uid
                 ORDER BY created_at DESC
                 LIMIT :lim
                """
            )
            result = await db.execute(stmt, {"uid": user_id, "lim": limit})
            rows = result.fetchall()
            return [
                {
                    "intent": r.intent,
                    "context": (
                        json.loads(r.context)
                        if isinstance(r.context, str)
                        else r.context
                    ),
                    "created_at": r.created_at.isoformat(),
                }
                for r in rows
            ]
        return []

    # ------------------------------------------------------------------
    # Task templates (high-frequency DAG patterns)
    # ------------------------------------------------------------------
    async def save_task_template(
        self, intent: str, dag: dict, success: bool
    ) -> None:
        """Store a DAG pattern as a reusable task template.

        The dag dict should include an "embedding" key (list[float]) so that
        similarity search can be performed via pgvector.
        """
        db: AsyncSession
        async for db in get_db():
            now = datetime.now(timezone.utc)
            embedding = dag.pop("embedding", None)
            stmt = text(
                """
                INSERT INTO l2_task_templates
                    (intent, dag, embedding, success, use_count, created_at)
                VALUES
                    (:intent, :dag, :embedding, :success, 1, :now)
                ON CONFLICT (intent) DO UPDATE SET
                    dag        = EXCLUDED.dag,
                    embedding  = COALESCE(EXCLUDED.embedding, l2_task_templates.embedding),
                    use_count  = l2_task_templates.use_count + 1,
                    updated_at = :now
                """
            )
            await db.execute(
                stmt,
                {
                    "intent": intent,
                    "dag": json.dumps(dag, ensure_ascii=False, default=str),
                    "embedding": embedding,
                    "success": success,
                    "now": now,
                },
            )
            await db.commit()
            break

    async def find_task_template(
        self, intent_embedding: list[float], threshold: float = 0.7
    ) -> dict | None:
        """Find a task template whose embedding cosine-similarity exceeds
        the given threshold (pgvector <=> operator)."""
        db: AsyncSession
        async for db in get_db():
            stmt = text(
                """
                SELECT intent, dag, success, use_count,
                       1 - (embedding <=> :emb) AS similarity
                  FROM l2_task_templates
                 WHERE 1 - (embedding <=> :emb) >= :threshold
                 ORDER BY similarity DESC
                 LIMIT 1
                """
            )
            result = await db.execute(
                stmt,
                {"emb": embedding, "threshold": threshold},
            )
            row = result.fetchone()
            if row is None:
                return None
            return {
                "intent": row.intent,
                "dag": json.loads(row.dag) if isinstance(row.dag, str) else row.dag,
                "success": row.success,
                "use_count": row.use_count,
                "similarity": float(row.similarity),
            }
        return None

    # ------------------------------------------------------------------
    # Conflict arbitration records
    # ------------------------------------------------------------------
    async def record_conflict(
        self,
        user_id: int,
        agent_a: str,
        agent_b: str,
        conflict_type: str,
        resolution: str,
    ) -> None:
        """Log a conflict that was arbitrated between two agents."""
        db: AsyncSession
        async for db in get_db():
            now = datetime.now(timezone.utc)
            stmt = text(
                """
                INSERT INTO l2_conflict_records
                    (user_id, agent_a, agent_b, conflict_type, resolution, created_at)
                VALUES
                    (:uid, :a, :b, :ctype, :res, :now)
                """
            )
            await db.execute(
                stmt,
                {
                    "uid": user_id,
                    "a": agent_a,
                    "b": agent_b,
                    "ctype": conflict_type,
                    "res": resolution,
                    "now": now,
                },
            )
            await db.commit()
            break

    async def get_recent_conflicts(
        self, user_id: int, limit: int = 10
    ) -> list[dict]:
        """Fetch recent conflict records for a user."""
        db: AsyncSession
        async for db in get_db():
            stmt = text(
                """
                SELECT agent_a, agent_b, conflict_type, resolution, created_at
                  FROM l2_conflict_records
                 WHERE user_id = :uid
                 ORDER BY created_at DESC
                 LIMIT :lim
                """
            )
            result = await db.execute(stmt, {"uid": user_id, "lim": limit})
            rows = result.fetchall()
            return [
                {
                    "agent_a": r.agent_a,
                    "agent_b": r.agent_b,
                    "conflict_type": r.conflict_type,
                    "resolution": r.resolution,
                    "created_at": r.created_at.isoformat(),
                }
                for r in rows
            ]
        return []

    # ------------------------------------------------------------------
    # Maintenance
    # ------------------------------------------------------------------
    async def purge_expired(self) -> int:
        """Delete records older than RETENTION_DAYS. Returns count of
        deleted rows."""
        db: AsyncSession
        async for db in get_db():
            cutoff = datetime.now(timezone.utc) - timedelta(days=self.RETENTION_DAYS)
            tables = [
                "l2_session_summaries",
                "l2_intent_flow",
                "l2_conflict_records",
            ]
            total = 0
            for table in tables:
                stmt = text(
                    f"DELETE FROM {table} WHERE created_at < :cutoff"
                )
                result = await db.execute(stmt, {"cutoff": cutoff})
                total += result.rowcount
            await db.commit()
            return total
        return 0
