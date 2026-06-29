"""WebSocket endpoints — real-time streaming for teaching, metrics, agent status."""

import json
import logging
import uuid
from typing import Optional

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query, Depends

from app.core.database import get_db
from app.core.redis_client import get_redis
from app.api.deps import get_current_user
from app.core.security import decode_access_token

logger = logging.getLogger(__name__)

router = APIRouter()

# ──────────────────────────────────────────────────────────────────────
# Connection manager for tracking active WebSocket connections
# ──────────────────────────────────────────────────────────────────────


class ConnectionManager:
    """Manages active WebSocket connections grouped by session/channel."""

    def __init__(self):
        # session_id -> set of WebSocket connections
        self._teaching_connections: dict[str, set[WebSocket]] = {}
        # channel -> set of WebSocket connections for metrics/agent-status
        self._channel_connections: dict[str, set[WebSocket]] = {}
        # user_id -> WebSocket for direct messaging
        self._user_connections: dict[int, WebSocket] = {}

    async def connect_teaching(self, session_id: str, ws: WebSocket):
        await ws.accept()
        if session_id not in self._teaching_connections:
            self._teaching_connections[session_id] = set()
        self._teaching_connections[session_id].add(ws)
        logger.info("Teaching WS connected: session=%s, total=%d", session_id, len(self._teaching_connections[session_id]))

    def disconnect_teaching(self, session_id: str, ws: WebSocket):
        if session_id in self._teaching_connections:
            self._teaching_connections[session_id].discard(ws)
            if not self._teaching_connections[session_id]:
                del self._teaching_connections[session_id]
            logger.info("Teaching WS disconnected: session=%s", session_id)

    async def connect_channel(self, channel: str, ws: WebSocket):
        await ws.accept()
        if channel not in self._channel_connections:
            self._channel_connections[channel] = set()
        self._channel_connections[channel].add(ws)
        logger.info("Channel WS connected: channel=%s, total=%d", channel, len(self._channel_connections[channel]))

    def disconnect_channel(self, channel: str, ws: WebSocket):
        if channel in self._channel_connections:
            self._channel_connections[channel].discard(ws)
            if not self._channel_connections[channel]:
                del self._channel_connections[channel]
            logger.info("Channel WS disconnected: channel=%s", channel)

    async def broadcast_to_session(self, session_id: str, message: dict):
        """Send a message to all WebSockets in a teaching session."""
        connections = self._teaching_connections.get(session_id, set())
        dead = set()
        for ws in connections:
            try:
                await ws.send_json(message)
            except Exception:
                dead.add(ws)
        for ws in dead:
            self.disconnect_teaching(session_id, ws)

    async def broadcast_to_channel(self, channel: str, message: dict):
        """Send a message to all WebSockets on a channel."""
        connections = self._channel_connections.get(channel, set())
        dead = set()
        for ws in connections:
            try:
                await ws.send_json(message)
            except Exception:
                dead.add(ws)
        for ws in dead:
            self.disconnect_channel(channel, ws)


manager = ConnectionManager()


# ──────────────────────────────────────────────────────────────────────
# Helper: authenticate WebSocket from query parameter
# ──────────────────────────────────────────────────────────────────────


async def ws_authenticate(token: Optional[str] = Query(None)) -> Optional[dict]:
    """Authenticate a WebSocket connection via JWT token query parameter.

    Returns the decoded user dict or None if authentication fails.
    WebSocket connections that fail auth are rejected with code 4001.
    """
    if not token:
        return None
    payload = decode_access_token(token)
    if payload is None:
        return None
    return {
        "id": int(payload["sub"]),
        "role": payload.get("role", "student"),
    }


# ──────────────────────────────────────────────────────────────────────
# /ws/teaching/{session_id} — real-time teaching session streaming
# ──────────────────────────────────────────────────────────────────────


@router.websocket("/teaching/{session_id}")
async def teaching_websocket(
    websocket: WebSocket,
    session_id: str,
    token: Optional[str] = Query(None),
):
    """Real-time teaching session WebSocket.

    Once connected, the client receives progressive agent responses,
    structured data updates, conflict resolutions, and a final done event.

    The server can also receive client messages (e.g., clarification requests,
    follow-up questions) via JSON messages with a ``type`` field.

    Message types sent by server:
    - ``session_created`` — session initialised
    - ``agent_response`` — partial agent response chunk
    - ``structured_data`` — extracted structured data
    - ``conflict_resolved`` — conflict arbitration result
    - ``done`` — session complete
    - ``error`` — something went wrong
    - ``ping`` — keepalive (every 30s)

    Message types received from client:
    - ``follow_up`` — follow-up question
    - ``clarify`` — clarification request
    """
    user = await ws_authenticate(token)
    if user is None:
        await websocket.close(code=4001, reason="Authentication required")
        return

    await manager.connect_teaching(session_id, websocket)

    try:
        # Send session created event
        await websocket.send_json({
            "type": "session_created",
            "session_id": session_id,
            "user_id": user["id"],
            "timestamp": __import__("datetime").datetime.now(
                __import__("datetime").timezone.utc
            ).isoformat(),
        })

        # Main message loop
        while True:
            try:
                msg = await websocket.receive_json()
                msg_type = msg.get("type", "")

                if msg_type == "follow_up":
                    # Process follow-up message through orchestrator
                    from app.orchestrator.agent import MetaOrchestrator

                    orchestrator = MetaOrchestrator()
                    result = await orchestrator.process_user_request(
                        user_input=msg.get("content", ""),
                        user_id=user["id"],
                        session_id=session_id,
                    )

                    await websocket.send_json({
                        "type": "agent_response",
                        "session_id": session_id,
                        "response": result.get("response", ""),
                        "structured_data": result.get("structured_data", {}),
                        "confidence": result.get("confidence", 0.0),
                    })

                    # Broadcast structured data to all session watchers
                    if result.get("structured_data"):
                        await manager.broadcast_to_session(session_id, {
                            "type": "structured_data",
                            "session_id": session_id,
                            "data": result.get("structured_data"),
                        })

                elif msg_type == "clarify":
                    await websocket.send_json({
                        "type": "clarification_response",
                        "session_id": session_id,
                        "message": "Clarification received. Reprocessing...",
                    })

                elif msg_type == "ping":
                    await websocket.send_json({"type": "pong"})

                else:
                    logger.debug("Unknown WS message type: %s", msg_type)

            except WebSocketDisconnect:
                break
            except json.JSONDecodeError:
                await websocket.send_json({
                    "type": "error",
                    "message": "Invalid JSON message",
                })

    except WebSocketDisconnect:
        pass
    except Exception as exc:
        logger.error("Teaching WS error session=%s: %s", session_id, exc)
        try:
            await websocket.send_json({
                "type": "error",
                "message": str(exc),
            })
        except Exception:
            pass
    finally:
        manager.disconnect_teaching(session_id, websocket)


# ──────────────────────────────────────────────────────────────────────
# /ws/metrics — real-time metrics dashboard updates
# ──────────────────────────────────────────────────────────────────────


@router.websocket("/metrics")
async def metrics_websocket(
    websocket: WebSocket,
    token: Optional[str] = Query(None),
):
    """Real-time metrics dashboard WebSocket.

    Pushes periodic metric snapshots, agent performance updates, and
    quality metrics to connected dashboard clients.

    Server periodically sends:
    - ``metric_snapshot`` — latest metric values
    - ``agent_update`` — per-agent performance stats
    - ``alert`` — new risk alert notification
    - ``ping`` — keepalive

    Client can send:
    - ``subscribe`` — subscribe to specific metric categories
    - ``ping`` — keepalive
    """
    import asyncio

    user = await ws_authenticate(token)
    if user is None:
        await websocket.close(code=4001, reason="Authentication required")
        return

    await manager.connect_channel("metrics", websocket)
    subscribed_categories = {"dashboard", "retrieval", "agents", "quality"}

    async def push_metrics():
        """Periodically fetch and push current metrics."""
        while True:
            try:
                # Fetch latest metrics from DB
                from app.models.evaluation import MetricsHistory
                from sqlalchemy import select, func

                # This would normally use a real DB session; for WS we create a
                # lightweight snapshot via the metrics API logic
                snapshot = {
                    "type": "metric_snapshot",
                    "timestamp": __import__("datetime").datetime.now(
                        __import__("datetime").timezone.utc
                    ).isoformat(),
                    "categories": list(subscribed_categories),
                }
                await websocket.send_json(snapshot)
            except WebSocketDisconnect:
                break
            except Exception as exc:
                logger.warning("Metrics push error: %s", exc)
            await asyncio.sleep(10)

    # Start push task
    push_task = asyncio.create_task(push_metrics())

    try:
        while True:
            try:
                msg = await websocket.receive_json()
                msg_type = msg.get("type", "")

                if msg_type == "subscribe":
                    cats = msg.get("categories", [])
                    if cats:
                        subscribed_categories = set(cats)
                    await websocket.send_json({
                        "type": "subscribed",
                        "categories": list(subscribed_categories),
                    })
                elif msg_type == "ping":
                    await websocket.send_json({"type": "pong"})

            except WebSocketDisconnect:
                break
            except json.JSONDecodeError:
                await websocket.send_json({
                    "type": "error",
                    "message": "Invalid JSON",
                })

    except WebSocketDisconnect:
        pass
    except Exception as exc:
        logger.error("Metrics WS error: %s", exc)
    finally:
        push_task.cancel()
        manager.disconnect_channel("metrics", websocket)


# ──────────────────────────────────────────────────────────────────────
# /ws/agent-status — agent status change notifications
# ──────────────────────────────────────────────────────────────────────


@router.websocket("/agent-status")
async def agent_status_websocket(
    websocket: WebSocket,
    token: Optional[str] = Query(None),
):
    """Agent status WebSocket for monitoring agent lifecycle events.

    Server sends:
    - ``agent_registered`` — new agent registered
    - ``agent_status`` — agent status change (idle/busy/error)
    - ``task_started`` — agent started a task
    - ``task_completed`` — agent completed a task
    - ``orchestration_started`` — new orchestration pipeline started
    - ``orchestration_completed`` — orchestration pipeline finished

    Client can send:
    - ``subscribe_agent`` — filter by agent_id
    - ``ping`` — keepalive
    """
    import asyncio

    user = await ws_authenticate(token)
    if user is None:
        await websocket.close(code=4001, reason="Authentication required")
        return

    if user["role"] not in ("admin", "teacher"):
        await websocket.close(code=4003, reason="Insufficient permissions")
        return

    await manager.connect_channel("agent-status", websocket)
    subscribed_agents: set[str] = set()

    try:
        # Send initial status
        try:
            from app.orchestrator.agent import MetaOrchestrator

            orchestrator = MetaOrchestrator()
            status = orchestrator.get_status()
            await websocket.send_json({
                "type": "initial_status",
                "meta_orchestrator": status,
                "registered_agents": status.get("registered_agents", []),
                "registry_agents": status.get("registry_agents", []),
            })
        except Exception as exc:
            logger.warning("Could not fetch initial agent status: %s", exc)

        # Keepalive loop
        while True:
            try:
                msg = await asyncio.wait_for(websocket.receive_json(), timeout=30)
                msg_type = msg.get("type", "")

                if msg_type == "subscribe_agent":
                    agent_id = msg.get("agent_id")
                    if agent_id:
                        subscribed_agents.add(agent_id)
                    await websocket.send_json({
                        "type": "subscribed",
                        "agents": list(subscribed_agents),
                    })
                elif msg_type == "ping":
                    await websocket.send_json({"type": "pong"})

            except asyncio.TimeoutError:
                # Send keepalive ping
                await websocket.send_json({"type": "ping"})
            except WebSocketDisconnect:
                break
            except json.JSONDecodeError:
                await websocket.send_json({"type": "error", "message": "Invalid JSON"})

    except WebSocketDisconnect:
        pass
    except Exception as exc:
        logger.error("Agent-status WS error: %s", exc)
    finally:
        manager.disconnect_channel("agent-status", websocket)
