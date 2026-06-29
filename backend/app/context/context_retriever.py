"""Context Retriever — on-demand retrieval from memory layers.

Fetches relevant context from working, short-term, and long-term memory
using semantic similarity (cosine > 0.7 threshold) and graph traversal.
"""

import json
from typing import Any

from app.core.config import settings


class ContextRetriever:
    """Retrieves task-relevant context from the memory hierarchy.

    Uses embedding-based semantic similarity where available, with
    text-overlap fallback.  Designed to be called by the DisclosureEngine
    when building progressive-disclosure layers.
    """

    def __init__(self) -> None:
        self._api_key = settings.deepseek_api_key
        self._base_url = settings.deepseek_base_url.rstrip("/")
        self._embedding_model = settings.deepseek_embedding_model

    # ------------------------------------------------------------------
    # Working memory retrieval
    # ------------------------------------------------------------------
    async def retrieve_from_working(
        self, task: dict, session_id: str
    ) -> list[dict]:
        """Retrieve relevant items from L1 Working Memory.

        Returns the current task state and recent skill history.
        """
        from app.memory.working import WorkingMemory

        wm = WorkingMemory()
        task_id = task.get("task_id", "")

        items: list[dict] = []

        # Get current task state
        if task_id:
            state = await wm.get_task_state(task_id)
            if state:
                items.append({"type": "task_state", "data": state})

            # Get recent skill invocations
            skill_history = await wm.get_skill_history(task_id, limit=5)
            if skill_history:
                items.append({"type": "skill_history", "data": skill_history})

            # Get completed DAG node results
            intermediates = await wm.get_all_intermediates(task_id)
            if intermediates:
                # Summarize intermediate results to save context space
                summary = {
                    node_id: str(result)[:150]
                    for node_id, result in list(intermediates.items())[:5]
                }
                items.append({"type": "dag_progress", "data": summary})

        # Get user preferences if user_id present
        user_id = task.get("user_id")
        if user_id:
            prefs = await wm.get_preferences(user_id)
            if prefs:
                items.append({"type": "user_preferences", "data": prefs})

        return items

    # ------------------------------------------------------------------
    # Short-term memory retrieval
    # ------------------------------------------------------------------
    async def retrieve_from_short_term(
        self, task: dict, user_id: int
    ) -> list[dict]:
        """Retrieve relevant items from L2 Short-Term Memory.

        Returns recent session summaries and intent flow matching the task.
        """
        from app.memory.short_term import ShortTermMemory

        stm = ShortTermMemory()
        items: list[dict] = []

        # Get recent session summaries
        recent_sessions = await stm.query_recent_sessions(user_id, days=7)
        if recent_sessions:
            items.append({
                "type": "recent_sessions",
                "data": recent_sessions[:3],
            })

        # Get user intent flow
        intent_flow = await stm.get_user_intent_flow(user_id, limit=10)
        if intent_flow:
            items.append({
                "type": "intent_flow",
                "data": intent_flow[:5],
            })

        # Try to find a matching task template
        task_embedding = await self._get_task_embedding(task)
        if task_embedding:
            template = await stm.find_task_template(task_embedding)
            if template:
                items.append({
                    "type": "task_template",
                    "data": template,
                })

        return items

    # ------------------------------------------------------------------
    # Long-term memory retrieval
    # ------------------------------------------------------------------
    async def retrieve_from_long_term(
        self, task: dict, user_id: int
    ) -> list[dict]:
        """Retrieve relevant items from L3 Long-Term Memory.

        Returns knowledge models, teaching patterns, and error patterns.
        """
        from app.memory.long_term import LongTermMemory

        ltm = LongTermMemory()
        items: list[dict] = []

        subject_id = task.get("subject_id", task.get("subject"))
        if subject_id and isinstance(subject_id, int):
            # Get user's knowledge model for this subject
            knowledge_model = await ltm.get_knowledge_model(
                user_id, subject_id
            )
            if knowledge_model:
                items.append({
                    "type": "knowledge_model",
                    "data": knowledge_model,
                })

        # Find relevant teaching patterns
        task_embedding = await self._get_task_embedding(task)
        if task_embedding:
            patterns = await ltm.find_similar_teaching_patterns(
                task_embedding, k=3
            )
            if patterns:
                items.append({
                    "type": "teaching_patterns",
                    "data": patterns,
                })

        # Find related error patterns
        topic = task.get("topic", task.get("intent", ""))
        if topic:
            error_patterns = await ltm.find_error_patterns(topic)
            if error_patterns:
                items.append({
                    "type": "error_patterns",
                    "data": error_patterns[:3],
                })

        return items

    # ------------------------------------------------------------------
    # Knowledge graph retrieval
    # ------------------------------------------------------------------
    async def retrieve_knowledge_subgraph(
        self, entities: list[str], hops: int = 1
    ) -> dict:
        """Retrieve a subgraph from the knowledge graph around given entities.

        Returns {nodes: list[dict], edges: list[dict]}.
        """
        from app.retrieval.graph_search import GraphSearch

        gs = GraphSearch()
        return await gs.get_subgraph(entities, hops=hops)

    # ------------------------------------------------------------------
    # Semantic filtering
    # ------------------------------------------------------------------
    async def filter_by_similarity(
        self,
        query_text: str,
        candidates: list[dict],
        threshold: float = 0.7,
    ) -> list[dict]:
        """Filter candidates by semantic similarity to the query.

        Uses embedding cosine similarity with threshold of 0.7.
        """
        if not candidates:
            return []

        # Get query embedding
        query_emb = await self._get_embedding(query_text)

        filtered: list[dict] = []
        for candidate in candidates:
            cand_text = candidate.get("content", json.dumps(candidate, ensure_ascii=False, default=str))
            cand_emb = await self._get_embedding(cand_text)

            similarity = self._cosine_similarity(query_emb, cand_emb)
            if similarity >= threshold:
                enriched = dict(candidate)
                enriched["_similarity"] = round(similarity, 4)
                filtered.append(enriched)

        filtered.sort(key=lambda x: x["_similarity"], reverse=True)
        return filtered

    # ------------------------------------------------------------------
    # Embedding helpers
    # ------------------------------------------------------------------
    async def _get_embedding(self, text: str) -> list[float]:
        """Get embedding vector for a text string."""
        import hashlib
        import httpx

        text_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
        cache_key = f"ctx_retrieve_emb:{text_hash}"

        # Try cache
        from app.core.redis_client import get_redis

        r = await get_redis()
        cached = await r.get(cache_key)
        if cached:
            return json.loads(cached)

        # Compute
        url = f"{self._base_url}/v1/embeddings"
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        payload = {"model": self._embedding_model, "input": text}

        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(url, json=payload, headers=headers)
            response.raise_for_status()
            data = response.json()
            embedding = data["data"][0]["embedding"]

        # Cache for 1 hour
        await r.setex(cache_key, 3600, json.dumps(embedding))
        return embedding

    async def _get_task_embedding(self, task: dict) -> list[float] | None:
        """Get embedding for a task's intent + description."""
        intent = task.get("intent", "")
        description = task.get("description", "")
        combined = f"{intent}: {description}".strip()
        if not combined:
            return None
        return await self._get_embedding(combined)

    @staticmethod
    def _cosine_similarity(a: list[float], b: list[float]) -> float:
        """Compute cosine similarity between two vectors."""
        if not a or not b or len(a) != len(b):
            return 0.0

        dot = sum(x * y for x, y in zip(a, b))
        norm_a = sum(x * x for x in a) ** 0.5
        norm_b = sum(y * y for y in b) ** 0.5

        if norm_a == 0.0 or norm_b == 0.0:
            return 0.0

        return dot / (norm_a * norm_b)
