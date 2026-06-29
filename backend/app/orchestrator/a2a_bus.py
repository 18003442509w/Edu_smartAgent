"""A2A Communication Bus — agent-to-agent messaging over Redis Pub/Sub.

Channels (all prefixed with ``edu``):
    edu.orchestrator.{agent_id}      TaskEnvelope dispatched to a specific agent
    edu.{agent_id}.response          TaskResult returned to the orchestrator
    edu.broadcast.{event_type}       System-wide broadcast events
"""

import json
import asyncio
import logging
from typing import Callable, Awaitable, Union

from app.core.redis_client import redis_client
from app.agents.base import TaskEnvelope, TaskResult

logger = logging.getLogger(__name__)

# Handler may be sync or async — detected at invocation time.
Handler = Callable[[dict], Union[Awaitable[None], None]]


class A2ABus:
    """Agent-to-Agent communication bus using Redis Pub/Sub.

    Provides three publish methods (task dispatch, result return, system
    broadcast) and a subscription mechanism where each agent gets a
    dedicated background listener task.

    The listener subscribes to BOTH the agent's exact orchestration channel
    AND the broadcast pattern, so every agent receives broadcast events
    in addition to tasks addressed specifically to it.

    Usage::

        bus = A2ABus()

        # Agent subscribes
        async def handle_message(msg: dict) -> None:
            print(f"Got message: {msg}")

        await bus.subscribe_agent("teaching_agent_01", handle_message)

        # Orchestrator dispatches a task
        task = TaskEnvelope(intent="teaching", sub_task={...})
        await bus.publish_task("teaching_agent_01", task)

        # Agent returns result
        result = TaskResult(task_id=task.task_id, ...)
        await bus.publish_response(result)

        # Broadcast event to everyone
        await bus.broadcast_event("shutdown", {"reason": "maintenance"})
    """

    CHANNEL_PREFIX = "edu"

    def __init__(self) -> None:
        self._subscriptions: dict[str, asyncio.Task] = {}
        self._handlers: dict[str, list[Handler]] = {}

    # ------------------------------------------------------------------
    # Publish
    # ------------------------------------------------------------------

    async def publish_task(self, target_agent: str, task: TaskEnvelope) -> None:
        """Publish a TaskEnvelope to a specific agent's orchestration channel.

        The receiving agent should have previously called ``subscribe_agent``
        with the same *target_agent* identifier.

        Args:
            target_agent: The ``agent_id`` of the target agent.
            task: A fully-populated ``TaskEnvelope`` instance.
        """
        channel = f"{self.CHANNEL_PREFIX}.orchestrator.{target_agent}"
        payload = task.model_dump_json()
        await redis_client.publish(channel, payload)
        logger.debug(
            "Published task %s → channel '%s'", task.task_id, channel
        )

    async def publish_response(self, task: TaskResult) -> None:
        """Publish a TaskResult back to the orchestrator.

        The channel is derived from *task.agent_id*, so the orchestrator
        should subscribe to ``edu.{agent_id}.response`` to collect results.

        Args:
            task: A ``TaskResult`` produced by an agent after execution.
        """
        channel = f"{self.CHANNEL_PREFIX}.{task.agent_id}.response"
        payload = task.model_dump_json()
        await redis_client.publish(channel, payload)
        logger.debug(
            "Published response for task %s from agent '%s' → channel '%s'",
            task.task_id,
            task.agent_id,
            channel,
        )

    async def broadcast_event(self, event_type: str, payload: dict) -> None:
        """Broadcast a system event to **all** subscribed agents.

        Every agent that called ``subscribe_agent`` will receive this event
        through its broadcast-pattern listener.  Typical event types:

        * ``"shutdown"`` — graceful shutdown signal
        * ``"config_update"`` — configuration changed
        * ``"skill_reload"`` — re-read the skills registry
        * ``"session_start"`` / ``"session_end"`` — session lifecycle

        Args:
            event_type: Short event category string.
            payload: Arbitrary dict serialised as JSON.
        """
        channel = f"{self.CHANNEL_PREFIX}.broadcast.{event_type}"
        await redis_client.publish(channel, json.dumps(payload))
        logger.debug("Broadcast event '%s' → channel '%s'", event_type, channel)

    # ------------------------------------------------------------------
    # Subscribe
    # ------------------------------------------------------------------

    async def subscribe_agent(self, agent_id: str, handler: Handler) -> None:
        """Subscribe an agent to its task channel AND the broadcast pattern.

        Creates a background ``asyncio.Task`` that listens on:

        * ``edu.orchestrator.{agent_id}``  (exact — task dispatch)
        * ``edu.broadcast.*``             (pattern — system events)

        When a message arrives on either channel the *handler* callable is
        invoked with the parsed JSON dict.  If *handler* is a coroutine
        function it will be awaited; otherwise it is called synchronously.

        If the agent is already subscribed the previous subscription is
        torn down before the new one is created (idempotent re-subscribe).

        Args:
            agent_id: Unique agent identifier string.
            handler: Callback that receives ``dict`` — the parsed message.
        """
        # Tear down any existing subscription for this agent_id
        await self.unsubscribe_agent(agent_id)

        self._handlers[agent_id] = [handler]
        self._subscriptions[agent_id] = asyncio.create_task(
            self._listen_loop(agent_id)
        )
        logger.info("Agent '%s' subscribed to A2A bus", agent_id)

    async def unsubscribe_agent(self, agent_id: str) -> None:
        """Unsubscribe *agent_id* and cancel its background listener task.

        Safe to call when the agent is not subscribed (no-op).

        Args:
            agent_id: The agent to unsubscribe.
        """
        task = self._subscriptions.pop(agent_id, None)
        if task is not None:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass  # expected — the task was cancelled
            logger.info("Agent '%s' unsubscribed from A2A bus", agent_id)
        self._handlers.pop(agent_id, None)

    async def shutdown(self) -> None:
        """Cancel all listener tasks gracefully.

        Iterates over every active subscription, cancels the underlying
        ``asyncio.Task``, and waits for clean teardown (including Redis
        unsubscribe + connection close inside each listener's ``finally``).
        """
        agent_ids = list(self._subscriptions.keys())
        for agent_id in agent_ids:
            await self.unsubscribe_agent(agent_id)
        logger.info(
            "A2A bus shut down (%d agent(s) unsubscribed)", len(agent_ids)
        )

    # ------------------------------------------------------------------
    # Internal listener
    # ------------------------------------------------------------------

    async def _listen_loop(self, agent_id: str) -> None:
        """Background coroutine that reads messages for *agent_id*.

        Opens one PubSub connection per agent and listens on TWO channel
        subscriptions simultaneously:

        1. Exact: ``edu.orchestrator.{agent_id}``
        2. Pattern: ``edu.broadcast.*``

        Runs until cancelled.  All exceptions inside handler invocations
        are caught and logged — a single bad handler will never tear down
        the listener for other handlers.
        """
        pubsub = redis_client.pubsub()

        orchestration_channel = f"{self.CHANNEL_PREFIX}.orchestrator.{agent_id}"
        broadcast_pattern = f"{self.CHANNEL_PREFIX}.broadcast.*"

        try:
            # ---------- subscribe ----------
            await pubsub.subscribe(orchestration_channel)
            logger.debug(
                "Agent '%s' subscribed to channel '%s'",
                agent_id,
                orchestration_channel,
            )

            await pubsub.psubscribe(broadcast_pattern)
            logger.debug(
                "Agent '%s' subscribed to pattern '%s'",
                agent_id,
                broadcast_pattern,
            )

            # ---------- message loop ----------
            async for message in pubsub.listen():
                channel = message.get("channel", "")
                msg_type = message.get("type", "")

                # Only process actual data messages (skip subscription
                # confirmations like 'subscribe' / 'psubscribe').
                if msg_type not in ("message", "pmessage"):
                    continue

                data = message.get("data")
                if not data or not isinstance(data, str):
                    continue

                # Parse the JSON payload
                try:
                    parsed = json.loads(data)
                except (json.JSONDecodeError, TypeError):
                    logger.warning(
                        "Malformed JSON on channel '%s' for agent '%s'",
                        channel,
                        agent_id,
                    )
                    continue

                # Deliver to all registered handlers for this agent
                handlers = self._handlers.get(agent_id, [])
                for handler in handlers:
                    try:
                        if asyncio.iscoroutinefunction(handler):
                            await handler(parsed)  # type: ignore[arg-type]
                        else:
                            handler(parsed)
                    except Exception:
                        logger.exception(
                            "Handler for agent '%s' raised an exception "
                            "while processing message from channel '%s'",
                            agent_id,
                            channel,
                        )

        except asyncio.CancelledError:
            logger.debug("Listener for agent '%s' cancelled", agent_id)
        except Exception:
            logger.exception(
                "Listener for agent '%s' crashed unexpectedly", agent_id
            )
        finally:
            # Tear down the PubSub connection cleanly.
            # Each step is individually guarded so a failure in one
            # does not prevent the remaining cleanup.
            try:
                await pubsub.unsubscribe()
            except Exception:
                pass
            try:
                await pubsub.punsubscribe()
            except Exception:
                pass
            try:
                await pubsub.close()
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Introspection
    # ------------------------------------------------------------------

    def active_agents(self) -> list[str]:
        """Return the agent_ids that are currently subscribed."""
        return list(self._subscriptions.keys())
