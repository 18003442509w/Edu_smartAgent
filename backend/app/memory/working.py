"""L1 Working Memory — Redis-based with 30-minute TTL.

Stores:
- Cross-turn task state
- Skills call history (last 10 invocations)
- Intermediate results cache (DAG completed nodes)
- User preference snapshots
"""

import json
import time
from typing import Any

from app.core.redis_client import get_redis


class WorkingMemory:
    """L1 memory: short-lived working store for cross-turn context.

    All keys expire after 30 minutes (1800 seconds) by default.
    """

    DEFAULT_TTL: int = 1800  # 30 minutes

    # ------------------------------------------------------------------
    # Key helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _task_key(task_id: str) -> str:
        return f"l1:task:{task_id}"

    @staticmethod
    def _skill_history_key(task_id: str) -> str:
        return f"l1:skill_history:{task_id}"

    @staticmethod
    def _cache_key(task_id: str, node_id: str) -> str:
        return f"l1:cache:{task_id}:{node_id}"

    @staticmethod
    def _pref_key(user_id: int) -> str:
        return f"l1:prefs:{user_id}"

    # ------------------------------------------------------------------
    # Task state
    # ------------------------------------------------------------------
    async def save_task_state(self, task_id: str, state: dict) -> None:
        """Persist cross-turn task state (DAG progress, current node, etc.)."""
        r = await get_redis()
        key = self._task_key(task_id)
        state["_updated_at"] = time.time()
        payload = json.dumps(state, ensure_ascii=False, default=str)
        await r.setex(key, self.DEFAULT_TTL, payload)

    async def get_task_state(self, task_id: str) -> dict:
        """Retrieve the stored task state, or an empty dict if missing."""
        r = await get_redis()
        key = self._task_key(task_id)
        raw = await r.get(key)
        if raw is None:
            return {}
        return json.loads(raw)

    async def update_task_state(self, task_id: str, updates: dict) -> dict:
        """Merge partial updates into the existing task state."""
        current = await self.get_task_state(task_id)
        current.update(updates)
        await self.save_task_state(task_id, current)
        return current

    async def clear_task(self, task_id: str) -> None:
        """Remove all working-memory data for a task."""
        r = await get_redis()
        pattern = f"l1:*:{task_id}*"
        cursor = 0
        while True:
            cursor, keys = await r.scan(cursor=cursor, match=pattern, count=100)
            if keys:
                await r.delete(*keys)
            if cursor == 0:
                break

    # ------------------------------------------------------------------
    # Skill history
    # ------------------------------------------------------------------
    async def push_skill_history(self, task_id: str, skill_invocation: dict) -> None:
        """Record a skill invocation, keeping at most the last 10 entries."""
        r = await get_redis()
        key = self._skill_history_key(task_id)
        skill_invocation["_ts"] = time.time()
        payload = json.dumps(skill_invocation, ensure_ascii=False, default=str)
        await r.rpush(key, payload)
        # Trim to last 10
        current_len = await r.llen(key)
        if current_len > 10:
            await r.ltrim(key, current_len - 10, -1)
        await r.expire(key, self.DEFAULT_TTL)

    async def get_skill_history(
        self, task_id: str, limit: int = 10
    ) -> list[dict]:
        """Return the most recent N skill invocations for a task."""
        r = await get_redis()
        key = self._skill_history_key(task_id)
        start = max(0, -limit)
        items = await r.lrange(key, start, -1)
        return [json.loads(item) for item in items]

    # ------------------------------------------------------------------
    # Intermediate result cache (DAG node outputs)
    # ------------------------------------------------------------------
    async def cache_intermediate_result(
        self, task_id: str, node_id: str, result: dict
    ) -> None:
        """Store the output of a completed DAG node so downstream nodes
        can reuse it without re-execution."""
        r = await get_redis()
        key = self._cache_key(task_id, node_id)
        entry = {
            "node_id": node_id,
            "result": result,
            "cached_at": time.time(),
        }
        payload = json.dumps(entry, ensure_ascii=False, default=str)
        await r.setex(key, self.DEFAULT_TTL, payload)

    async def get_intermediate_result(
        self, task_id: str, node_id: str
    ) -> dict | None:
        """Retrieve a cached DAG-node result, or None."""
        r = await get_redis()
        key = self._cache_key(task_id, node_id)
        raw = await r.get(key)
        if raw is None:
            return None
        return json.loads(raw)

    async def get_all_intermediates(self, task_id: str) -> dict[str, dict]:
        """Return all cached intermediate results for a task keyed by node_id."""
        r = await get_redis()
        pattern = self._cache_key(task_id, "*")
        cursor = 0
        results: dict[str, dict] = {}
        while True:
            cursor, keys = await r.scan(cursor=cursor, match=pattern, count=100)
            for key in keys:
                raw = await r.get(key)
                if raw:
                    data = json.loads(raw)
                    node_id = data.get("node_id", "")
                    if node_id:
                        results[node_id] = data["result"]
            if cursor == 0:
                break
        return results

    # ------------------------------------------------------------------
    # User preference snapshots
    # ------------------------------------------------------------------
    async def save_preferences(self, user_id: int, preferences: dict) -> None:
        """Store a snapshot of user preferences (language, subject, pace, etc.)."""
        r = await get_redis()
        key = self._pref_key(user_id)
        preferences["_updated_at"] = time.time()
        payload = json.dumps(preferences, ensure_ascii=False, default=str)
        await r.setex(key, self.DEFAULT_TTL, payload)

    async def get_preferences(self, user_id: int) -> dict:
        """Retrieve the cached user preference snapshot."""
        r = await get_redis()
        key = self._pref_key(user_id)
        raw = await r.get(key)
        if raw is None:
            return {}
        return json.loads(raw)
