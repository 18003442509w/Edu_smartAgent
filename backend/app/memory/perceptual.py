"""L0 Perceptual Memory — Redis-based with 60-second TTL.

Stores:
- Current session context window
- Agent chain intermediate states
- Tool call result cache
- A2A (agent-to-agent) temporary message queue
"""

import json
import time
from typing import Any

from app.core.redis_client import get_redis


class PerceptualMemory:
    """L0 memory: transient, high-speed perceptual (cognitive) store.

    All keys expire after 60 seconds by default.  Suitable for data that is
    only relevant within a single interaction turn.
    """

    DEFAULT_TTL: int = 60  # seconds

    # ------------------------------------------------------------------
    # Session helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _session_key(session_id: str) -> str:
        return f"l0:session:{session_id}"

    @staticmethod
    def _tool_results_key(session_id: str) -> str:
        return f"l0:tool_results:{session_id}"

    @staticmethod
    def _a2a_queue_key(session_id: str) -> str:
        return f"l0:a2a_queue:{session_id}"

    @staticmethod
    def _chain_state_key(session_id: str, step: int) -> str:
        return f"l0:chain:{session_id}:step:{step}"

    # ------------------------------------------------------------------
    # Session context
    # ------------------------------------------------------------------
    async def store_session(self, session_id: str, data: dict) -> None:
        """Store the current session context window."""
        r = await get_redis()
        key = self._session_key(session_id)
        payload = json.dumps(data, ensure_ascii=False, default=str)
        await r.setex(key, self.DEFAULT_TTL, payload)

    async def get_session(self, session_id: str) -> dict:
        """Retrieve the current session context window."""
        r = await get_redis()
        key = self._session_key(session_id)
        raw = await r.get(key)
        if raw is None:
            return {}
        return json.loads(raw)

    async def clear_session(self, session_id: str) -> None:
        """Remove a session and all related perceptual data."""
        r = await get_redis()
        pattern = f"l0:*:{session_id}*"
        cursor = 0
        while True:
            cursor, keys = await r.scan(cursor=cursor, match=pattern, count=100)
            if keys:
                await r.delete(*keys)
            if cursor == 0:
                break

    # ------------------------------------------------------------------
    # Chain intermediate states
    # ------------------------------------------------------------------
    async def store_chain_state(
        self, session_id: str, step: int, state: dict
    ) -> None:
        """Persist an intermediate state produced by one agent in a chain."""
        r = await get_redis()
        key = self._chain_state_key(session_id, step)
        payload = json.dumps(state, ensure_ascii=False, default=str)
        await r.setex(key, self.DEFAULT_TTL, payload)

    async def get_chain_state(self, session_id: str, step: int) -> dict:
        """Retrieve a specific intermediate chain state."""
        r = await get_redis()
        key = self._chain_state_key(session_id, step)
        raw = await r.get(key)
        if raw is None:
            return {}
        return json.loads(raw)

    async def get_all_chain_states(self, session_id: str) -> list[dict]:
        """Return all chain states for a session, ordered by step."""
        r = await get_redis()
        pattern = self._chain_state_key(session_id, "*")
        cursor = 0
        results: list[dict] = []
        while True:
            cursor, keys = await r.scan(cursor=cursor, match=pattern, count=100)
            for key in keys:
                raw = await r.get(key)
                if raw:
                    results.append(json.loads(raw))
            if cursor == 0:
                break
        results.sort(key=lambda x: x.get("step", 0))
        return results

    # ------------------------------------------------------------------
    # Tool result cache
    # ------------------------------------------------------------------
    async def push_tool_result(
        self, session_id: str, tool_name: str, result: dict
    ) -> None:
        """Append a tool-call result to the session's result list."""
        r = await get_redis()
        key = self._tool_results_key(session_id)
        entry = {
            "tool_name": tool_name,
            "result": result,
            "ts": time.time(),
        }
        payload = json.dumps(entry, ensure_ascii=False, default=str)
        await r.rpush(key, payload)
        await r.expire(key, self.DEFAULT_TTL)

    async def get_tool_results(self, session_id: str) -> list[dict]:
        """Return all cached tool results for a session."""
        r = await get_redis()
        key = self._tool_results_key(session_id)
        items = await r.lrange(key, 0, -1)
        return [json.loads(item) for item in items]

    # ------------------------------------------------------------------
    # A2A message queue
    # ------------------------------------------------------------------
    async def push_a2a_message(self, session_id: str, message: dict) -> None:
        """Push an agent-to-agent message onto the temporary queue."""
        r = await get_redis()
        key = self._a2a_queue_key(session_id)
        payload = json.dumps(message, ensure_ascii=False, default=str)
        await r.rpush(key, payload)
        await r.expire(key, self.DEFAULT_TTL)

    async def pop_a2a_message(self, session_id: str) -> dict | None:
        """Pop the next A2A message from the queue (FIFO)."""
        r = await get_redis()
        key = self._a2a_queue_key(session_id)
        raw = await r.lpop(key)
        if raw is None:
            return None
        return json.loads(raw)

    async def get_a2a_queue_length(self, session_id: str) -> int:
        """Return the number of pending A2A messages."""
        r = await get_redis()
        key = self._a2a_queue_key(session_id)
        return await r.llen(key)
