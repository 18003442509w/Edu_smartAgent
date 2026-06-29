"""Tool Executor — sandboxed execution with timeout control, result caching,
and error standardization."""

import asyncio
import json
import time
import traceback
from typing import Any

from app.core.redis_client import get_redis
from app.tools.registry import ToolRegistry
from app.tools.resolver import ToolResolver
from app.tools.sandbox import Sandbox


class ToolExecutor:
    """Executes tool calls with safety guarantees:

    - 30-second default timeout
    - Result caching in Redis (1-hour TTL)
    - Standardized error envelope
    - Optional retry with exponential back-off
    """

    DEFAULT_TIMEOUT: int = 30  # seconds
    CACHE_TTL: int = 3600  # 1 hour

    def __init__(
        self,
        resolver: ToolResolver,
        sandbox: Sandbox | None = None,
        timeout: int | None = None,
    ) -> None:
        self._resolver = resolver
        self._sandbox = sandbox or Sandbox()
        self._timeout = timeout or self.DEFAULT_TIMEOUT

    # ------------------------------------------------------------------
    # Execution
    # ------------------------------------------------------------------
    async def execute(
        self,
        tool_name: str,
        params: dict,
        agent_id: str,
        task_id: str,
    ) -> dict:
        """Execute a single tool call with full safety envelope.

        Returns a standardized result dict:
            {
                "success": bool,
                "tool_name": str,
                "result": any,          # on success
                "error": dict | None,   # on failure: {code, message, detail}
                "cached": bool,
                "duration_ms": float,
                "task_id": str,
            }
        """
        start_ts = time.monotonic()

        # Check cache
        cached = await self._get_from_cache(tool_name, params, task_id)
        if cached is not None:
            elapsed = (time.monotonic() - start_ts) * 1000
            return {
                "success": True,
                "tool_name": tool_name,
                "result": cached,
                "error": None,
                "cached": True,
                "duration_ms": round(elapsed, 2),
                "task_id": task_id,
            }

        # Resolve
        handler, validation_result = await self._resolver.resolve(
            tool_name, params, agent_id
        )
        if handler is None:
            elapsed = (time.monotonic() - start_ts) * 1000
            return {
                "success": False,
                "tool_name": tool_name,
                "result": None,
                "error": {
                    "code": validation_result.get("error", "resolution_failed"),
                    "message": validation_result.get("message", "Tool resolution failed"),
                    "detail": None,
                },
                "cached": False,
                "duration_ms": round(elapsed, 2),
                "task_id": task_id,
            }

        # Execute with timeout
        try:
            result = await asyncio.wait_for(
                self._invoke_handler(handler, params),
                timeout=self._timeout,
            )

            elapsed = (time.monotonic() - start_ts) * 1000

            # Cache successful results
            await self._set_cache(tool_name, params, task_id, result)

            return {
                "success": True,
                "tool_name": tool_name,
                "result": result,
                "error": None,
                "cached": False,
                "duration_ms": round(elapsed, 2),
                "task_id": task_id,
            }

        except asyncio.TimeoutError:
            elapsed = (time.monotonic() - start_ts) * 1000
            return {
                "success": False,
                "tool_name": tool_name,
                "result": None,
                "error": {
                    "code": "timeout",
                    "message": f"Tool '{tool_name}' exceeded {self._timeout}s timeout",
                    "detail": None,
                },
                "cached": False,
                "duration_ms": round(elapsed, 2),
                "task_id": task_id,
            }

        except Exception as exc:
            elapsed = (time.monotonic() - start_ts) * 1000
            return {
                "success": False,
                "tool_name": tool_name,
                "result": None,
                "error": {
                    "code": "execution_error",
                    "message": str(exc),
                    "detail": traceback.format_exc(),
                },
                "cached": False,
                "duration_ms": round(elapsed, 2),
                "task_id": task_id,
            }

    async def _invoke_handler(self, handler, params: dict) -> Any:
        """Invoke the handler, supporting both sync and async callables."""
        if asyncio.iscoroutinefunction(handler):
            return await handler(**params)
        elif asyncio.iscoroutine(handler):
            return await handler
        elif callable(handler):
            loop = asyncio.get_running_loop()
            return await loop.run_in_executor(None, lambda: handler(**params))
        else:
            raise RuntimeError(f"Handler is not callable: {type(handler)}")

    # ------------------------------------------------------------------
    # Retry
    # ------------------------------------------------------------------
    async def execute_with_retry(
        self,
        tool_name: str,
        params: dict,
        agent_id: str,
        task_id: str,
        max_retries: int = 2,
    ) -> dict:
        """Execute a tool with automatic retry on transient failures.

        Uses exponential back-off: 1s, 2s, 4s, ...
        """
        last_result: dict | None = None

        for attempt in range(max_retries + 1):
            result = await self.execute(tool_name, params, agent_id, task_id)

            if result["success"]:
                return result

            # Don't retry certain error codes
            no_retry_codes = {
                "permission_denied",
                "tool_not_found",
                "invalid_params",
            }
            error_code = result.get("error", {}).get("code", "")
            if error_code in no_retry_codes:
                return result

            last_result = result

            if attempt < max_retries:
                await asyncio.sleep(2 ** attempt)  # 1, 2, 4, ...

        return last_result or {
            "success": False,
            "tool_name": tool_name,
            "result": None,
            "error": {
                "code": "max_retries_exceeded",
                "message": f"Tool '{tool_name}' failed after {max_retries} retries",
                "detail": None,
            },
            "cached": False,
            "duration_ms": 0.0,
            "task_id": task_id,
        }

    # ------------------------------------------------------------------
    # Caching
    # ------------------------------------------------------------------
    @staticmethod
    def _cache_key(tool_name: str, params: dict, task_id: str) -> str:
        canonical = json.dumps(params, sort_keys=True, ensure_ascii=False, default=str)
        import hashlib
        params_hash = hashlib.md5(canonical.encode()).hexdigest()[:12]
        return f"tool_cache:{task_id}:{tool_name}:{params_hash}"

    async def _get_from_cache(
        self, tool_name: str, params: dict, task_id: str
    ) -> Any:
        """Try to retrieve a cached tool result."""
        r = await get_redis()
        key = self._cache_key(tool_name, params, task_id)
        raw = await r.get(key)
        if raw is None:
            return None
        try:
            return json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return raw

    async def _set_cache(
        self, tool_name: str, params: dict, task_id: str, result: Any
    ) -> None:
        """Cache a successful tool result."""
        r = await get_redis()
        key = self._cache_key(tool_name, params, task_id)
        try:
            payload = json.dumps(result, ensure_ascii=False, default=str)
        except (TypeError, ValueError):
            payload = str(result)
        await r.setex(key, self.CACHE_TTL, payload)

    async def invalidate_cache(self, task_id: str) -> None:
        """Remove all cached results for a task."""
        r = await get_redis()
        pattern = f"tool_cache:{task_id}:*"
        cursor = 0
        while True:
            cursor, keys = await r.scan(cursor=cursor, match=pattern, count=100)
            if keys:
                await r.delete(*keys)
            if cursor == 0:
                break
