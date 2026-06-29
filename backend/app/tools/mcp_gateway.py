"""MCP Protocol Gateway — JSON-RPC 2.0 implementation for Model Context
Protocol tools/list and tools/call.

Supports three transport modes:
- stdio: subprocess-based communication
- HTTP SSE: Server-Sent Events for streaming
- WebSocket: persistent bidirectional connection

Features session management, timeout control, and retry strategy.
"""

import asyncio
import json
import time
import uuid
from typing import Any

from app.core.config import settings


class MCPGateway:
    """Gateway that manages connections to MCP-compliant tool servers.

    Each server is identified by a name and has its own transport and
    session state.  The gateway handles discovery, invocation, and
    health-checking of MCP servers.
    """

    # Transport type constants
    TRANSPORT_STDIO = "stdio"
    TRANSPORT_SSE = "sse"
    TRANSPORT_WS = "websocket"

    DEFAULT_TIMEOUT: float = 30.0
    MAX_RETRIES: int = 3

    def __init__(self, config: dict | None = None) -> None:
        if config is None:
            config = settings.load_mcp_config()
        self._config = config or {}
        self._servers: dict[str, dict] = {}  # server_name -> {config, session, tools}
        self._initialized = False

    # ------------------------------------------------------------------
    # Server lifecycle
    # ------------------------------------------------------------------
    async def connect_server(self, server_config: dict) -> None:
        """Establish a connection to an MCP server.

        server_config:
            name: str
            transport: "stdio" | "sse" | "websocket"
            command: str (for stdio)
            args: list[str] (for stdio)
            url: str (for sse/websocket)
            headers: dict (optional)
            timeout: float (optional)
        """
        name = server_config["name"]
        transport = server_config.get("transport", self.TRANSPORT_STDIO)

        session = {
            "config": server_config,
            "transport": transport,
            "connected_at": time.time(),
            "session_id": str(uuid.uuid4()),
            "tools": [],
            "healthy": True,
        }

        if transport == self.TRANSPORT_STDIO:
            # stdio transport — spawn subprocess
            session["process"] = None  # lazily created on first call
            session["subprocess_args"] = {
                "command": server_config.get("command", ""),
                "args": server_config.get("args", []),
            }
        elif transport in (self.TRANSPORT_SSE, self.TRANSPORT_WS):
            session["url"] = server_config.get("url", "")
            session["headers"] = server_config.get("headers", {})

        self._servers[name] = session

    async def disconnect_server(self, server_name: str) -> None:
        """Disconnect from an MCP server and clean up."""
        session = self._servers.pop(server_name, None)
        if session is None:
            return

        if session.get("transport") == self.TRANSPORT_STDIO:
            proc = session.get("process")
            if proc and proc.returncode is None:
                try:
                    proc.terminate()
                    await asyncio.wait_for(proc.wait(), timeout=5)
                except (ProcessLookupError, asyncio.TimeoutError):
                    try:
                        proc.kill()
                    except Exception:
                        pass

    async def disconnect_all(self) -> None:
        """Disconnect from all MCP servers."""
        names = list(self._servers.keys())
        await asyncio.gather(
            *(self.disconnect_server(name) for name in names),
            return_exceptions=True,
        )

    # ------------------------------------------------------------------
    # Tool discovery
    # ------------------------------------------------------------------
    async def discover_tools(self, server_name: str) -> list[dict]:
        """Discover available tools from an MCP server via tools/list."""
        session = self._get_session(server_name)
        if not session:
            return []

        try:
            response = await self._send_request(
                session, "tools/list", {}
            )
        except Exception:
            session["healthy"] = False
            return []

        tools = response.get("tools", [])
        session["tools"] = tools
        session["healthy"] = True
        return tools

    async def discover_all(self) -> dict[str, list[dict]]:
        """Discover tools from all connected servers."""
        results: dict[str, list[dict]] = {}
        for name in self._servers:
            results[name] = await self.discover_tools(name)
        return results

    # ------------------------------------------------------------------
    # Tool invocation
    # ------------------------------------------------------------------
    async def call_tool(
        self, server_name: str, tool_name: str, params: dict
    ) -> dict:
        """Invoke a tool on an MCP server via tools/call.

        Returns the tool's result dict or an error envelope.
        """
        session = self._get_session(server_name)
        if not session:
            return {
                "success": False,
                "error": {
                    "code": "server_not_found",
                    "message": f"MCP server '{server_name}' is not connected",
                },
            }

        request_params = {
            "name": tool_name,
            "arguments": params,
        }

        for attempt in range(self.MAX_RETRIES):
            try:
                response = await self._send_request(
                    session,
                    "tools/call",
                    request_params,
                    timeout=self.DEFAULT_TIMEOUT,
                )
                return response
            except asyncio.TimeoutError:
                if attempt == self.MAX_RETRIES - 1:
                    return {
                        "success": False,
                        "error": {
                            "code": "timeout",
                            "message": f"MCP call '{tool_name}' timed out",
                        },
                    }
                await asyncio.sleep(2 ** attempt)
            except Exception as exc:
                if attempt == self.MAX_RETRIES - 1:
                    return {
                        "success": False,
                        "error": {
                            "code": "mcp_error",
                            "message": str(exc),
                        },
                    }
                await asyncio.sleep(2 ** attempt)

        return {
            "success": False,
            "error": {"code": "unknown", "message": "Max retries exceeded"},
        }

    # ------------------------------------------------------------------
    # JSON-RPC 2.0 messaging
    # ------------------------------------------------------------------
    async def _send_request(
        self,
        session: dict,
        method: str,
        params: dict,
        timeout: float | None = None,
    ) -> dict:
        """Send a JSON-RPC 2.0 request and return the result."""
        transport = session.get("transport", self.TRANSPORT_STDIO)
        request = {
            "jsonrpc": "2.0",
            "id": str(uuid.uuid4()),
            "method": method,
            "params": params,
        }

        if transport == self.TRANSPORT_STDIO:
            return await self._stdio_request(session, request, timeout)
        elif transport == self.TRANSPORT_SSE:
            return await self._sse_request(session, request, timeout)
        elif transport == self.TRANSPORT_WS:
            return await self._ws_request(session, request, timeout)
        else:
            raise ValueError(f"Unsupported transport: {transport}")

    async def _stdio_request(
        self, session: dict, request: dict, timeout: float | None
    ) -> dict:
        """Send request via stdio subprocess."""
        if timeout is None:
            timeout = self.DEFAULT_TIMEOUT

        proc = session.get("process")
        if proc is None or proc.returncode is not None:
            # Create new subprocess
            args = session.get("subprocess_args", {})
            cmd = [args["command"]] + args.get("args", [])
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            session["process"] = proc

        payload = json.dumps(request, ensure_ascii=False) + "\n"
        proc.stdin.write(payload.encode())
        await proc.stdin.drain()

        try:
            line = await asyncio.wait_for(
                proc.stdout.readline(), timeout=timeout
            )
        except asyncio.TimeoutError:
            raise asyncio.TimeoutError(
                f"stdio request to {session.get('config', {}).get('name', 'unknown')} timed out"
            )

        if not line:
            raise ConnectionError("MCP subprocess closed stdout")

        response = json.loads(line.decode())
        if "error" in response:
            raise RuntimeError(
                f"MCP error: {response['error'].get('message', 'Unknown')}"
            )
        return response.get("result", {})

    async def _sse_request(
        self, session: dict, request: dict, timeout: float | None
    ) -> dict:
        """Send request via HTTP SSE transport."""
        import httpx

        if timeout is None:
            timeout = self.DEFAULT_TIMEOUT

        url = session.get("url", "")
        headers = session.get("headers", {})
        headers.setdefault("Content-Type", "application/json")
        headers.setdefault("Accept", "text/event-stream")

        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(url, json=request, headers=headers)
            response.raise_for_status()
            # Parse SSE response
            body = response.text
            data = self._parse_sse(body)
            return data

    async def _ws_request(
        self, session: dict, request: dict, timeout: float | None
    ) -> dict:
        """Send request via WebSocket transport."""
        import httpx

        if timeout is None:
            timeout = self.DEFAULT_TIMEOUT

        url = session.get("url", "")
        headers = session.get("headers", {})

        async with httpx.AsyncClient(timeout=timeout) as client:
            # Use httpx for WebSocket-like HTTP upgrade
            # In production, use `websockets` library
            response = await client.post(
                url,
                json=request,
                headers=headers,
            )
            response.raise_for_status()
            data = response.json()
            return data.get("result", {})

    @staticmethod
    def _parse_sse(text: str) -> dict:
        """Parse Server-Sent Events body to extract JSON payload."""
        for line in text.split("\n"):
            line = line.strip()
            if line.startswith("data: "):
                payload = line[6:]
                try:
                    data = json.loads(payload)
                    return data.get("result", data)
                except json.JSONDecodeError:
                    return {"raw": payload}
        # Fallback: treat entire body as JSON
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return {"raw": text}

    # ------------------------------------------------------------------
    # Health check
    # ------------------------------------------------------------------
    async def health_check(self, server_name: str) -> bool:
        """Check if an MCP server is responsive."""
        session = self._get_session(server_name)
        if not session:
            return False

        try:
            response = await self._send_request(
                session,
                "ping",
                {},
                timeout=5.0,
            )
            session["healthy"] = True
            return True
        except Exception:
            session["healthy"] = False
            return False

    async def health_check_all(self) -> dict[str, bool]:
        """Check health of all connected servers."""
        results: dict[str, bool] = {}
        for name in self._servers:
            results[name] = await self.health_check(name)
        return results

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _get_session(self, server_name: str) -> dict | None:
        return self._servers.get(server_name)

    def list_servers(self) -> list[dict]:
        """Return info about all connected servers."""
        return [
            {
                "name": name,
                "transport": s.get("transport"),
                "healthy": s.get("healthy", False),
                "tool_count": len(s.get("tools", [])),
                "connected_at": s.get("connected_at"),
                "session_id": s.get("session_id"),
            }
            for name, s in self._servers.items()
        ]

    def get_server_tools(self, server_name: str) -> list[dict]:
        """Return cached tool list for a server."""
        session = self._get_session(server_name)
        if session is None:
            return []
        return session.get("tools", [])
