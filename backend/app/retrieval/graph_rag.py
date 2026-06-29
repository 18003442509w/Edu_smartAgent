"""GraphRAG — Graph-enhanced Retrieval-Augmented Generation.

Enhances retrieved documents with knowledge graph context through:
1. Entity extraction from query + retrieved docs
2. Graph community detection (Leiden algorithm simplification)
3. Community summary generation via LLM
4. Context augmentation with graph-derived insights
"""

import asyncio
import json
from collections import defaultdict
from typing import Any

from app.core.config import settings
from app.core.neo4j_client import neo4j_manager


class GraphRAG:
    """Enriches standard RAG results with knowledge-graph derived insights.

    The pipeline:
    1. Extract entity mentions from query and documents
    2. Traverse graph neighbourhood around those entities
    3. Detect communities among the retrieved nodes (simplified Leiden)
    4. Generate LLM summaries of communities
    5. Return augmented results with graph context
    """

    def __init__(self) -> None:
        self._api_key = settings.deepseek_api_key
        self._base_url = settings.deepseek_base_url.rstrip("/")
        self._chat_model = settings.deepseek_chat_model

    # ------------------------------------------------------------------
    # Main enhancement pipeline
    # ------------------------------------------------------------------
    async def enhance(
        self, query: str, retrieved_docs: list[dict]
    ) -> list[dict]:
        """Enhance retrieved documents with knowledge graph context.

        Returns the same document list but with each document augmented
        with a "graph_context" field containing relevant graph insights.
        """
        if not retrieved_docs:
            return []

        # Extract entities from query and documents
        entities = await self._extract_entities(query, retrieved_docs)
        if not entities:
            return retrieved_docs

        # Get graph neighborhood
        graph_context = await self._get_graph_context(entities)

        # Detect communities
        communities = await self.community_detection(entities)

        # Generate community summaries
        community_summaries: list[str] = []
        for community in communities[:3]:  # Top 3 communities
            summary = await self.generate_community_summary(
                community, graph_context
            )
            if summary:
                community_summaries.append(summary)

        # Augment documents
        augmented: list[dict] = []
        for doc in retrieved_docs:
            new_doc = dict(doc)
            new_doc["graph_context"] = {
                "related_entities": entities[:10],
                "graph_insights": graph_context[:5],
                "communities": [
                    {"nodes": c, "summary": s}
                    for c, s in zip(communities[:3], community_summaries)
                    if s
                ],
            }
            augmented.append(new_doc)

        return augmented

    async def _extract_entities(
        self, query: str, docs: list[dict]
    ) -> list[str]:
        """Extract key entity mentions from query and documents."""
        # Combine query + doc content (limit length)
        combined = query + "\n" + "\n".join(
            d.get("content", "")[:500] for d in docs[:5]
        )
        combined = combined[:3000]

        # LLM-based extraction
        prompt = f"""从以下教育相关的文本中提取关键实体（如知识点、学科、概念、定理等）。
只返回一个JSON数组，不要输出其他内容。

示例输出：["勾股定理", "三角函数", "代数", "几何"]

文本：
{combined}
"""
        try:
            raw = await self._call_llm(prompt)
            entities = self._extract_json(raw)
            if isinstance(entities, list):
                return [str(e) for e in entities if str(e).strip()]
        except Exception:
            pass

        # Fallback: simple keyword extraction
        import re

        cn_words = re.findall(r"[一-鿿]{2,6}", query)
        return list(set(cn_words))[:20]

    async def _get_graph_context(self, entities: list[str]) -> list[dict]:
        """Query the knowledge graph for context around entities."""
        if not entities:
            return []

        loop = asyncio.get_running_loop()

        def _query():
            cypher = """
            UNWIND $entities AS e
            MATCH (kp:KnowledgePoint {name: e})
            OPTIONAL MATCH (kp)-[r]-(neighbor:KnowledgePoint)
            RETURN DISTINCT kp.name AS entity,
                   type(r) AS relationship,
                   neighbor.name AS related,
                   properties(r) AS rel_props
            LIMIT 50
            """
            with neo4j_manager.driver.session() as session:
                result = session.run(cypher, {"entities": entities})
                records: list[dict] = []
                for record in result:
                    if record["entity"]:
                        records.append({
                            "entity": record["entity"],
                            "relationship": record["relationship"],
                            "related": record["related"],
                            "rel_props": record.get("rel_props") or {},
                        })
                return records

        return await loop.run_in_executor(None, _query)

    # ------------------------------------------------------------------
    # Community detection (simplified Leiden)
    # ------------------------------------------------------------------
    async def community_detection(
        self, entities: list[str]
    ) -> list[list[str]]:
        """Detect communities among the given entities using the knowledge
        graph structure.

        Implements a simplified Louvain/Leiden-like algorithm:
        1. Build adjacency from graph edges
        2. Greedy modularity optimization
        3. Return community assignments
        """
        if len(entities) <= 2:
            return [entities] if entities else []

        # Get all edges among these entities
        loop = asyncio.get_running_loop()

        def _get_edges():
            cypher = """
            UNWIND $entities AS e1
            UNWIND $entities AS e2
            WITH e1, e2 WHERE e1 < e2
            MATCH (a:KnowledgePoint {name: e1})
            MATCH (b:KnowledgePoint {name: e2})
            OPTIONAL MATCH path = shortestPath((a)-[*1..2]-(b))
            WHERE path IS NOT NULL
            RETURN e1, e2, length(path) AS weight
            """
            with neo4j_manager.driver.session() as session:
                result = session.run(cypher, {"entities": entities})
                edges: dict[tuple[str, str], float] = {}
                for record in result:
                    e1 = record["e1"]
                    e2 = record["e2"]
                    w = record["weight"]
                    edges[(e1, e2)] = 1.0 / max(w, 1)
                return edges

        edges = await loop.run_in_executor(None, _get_edges)

        if not edges:
            # No connections — each entity is its own community
            return [[e] for e in entities]

        # Simplified community detection via label propagation
        communities: dict[str, int] = {e: i for i, e in enumerate(entities)}
        changed = True
        max_iter = 10

        while changed and max_iter > 0:
            changed = False
            max_iter -= 1

            for entity in entities:
                # Count neighbor community frequencies
                neighbor_counts: dict[int, float] = defaultdict(float)
                total_weight = 0.0

                for (e1, e2), weight in edges.items():
                    if e1 == entity and e2 in communities:
                        neighbor_counts[communities[e2]] += weight
                        total_weight += weight
                    elif e2 == entity and e1 in communities:
                        neighbor_counts[communities[e1]] += weight
                        total_weight += weight

                if total_weight == 0:
                    continue

                # Find best community
                current = communities.get(entity)
                best_comm = max(neighbor_counts, key=neighbor_counts.get)
                if best_comm != current:
                    communities[entity] = best_comm
                    changed = True

        # Group entities by community
        comm_groups: dict[int, list[str]] = defaultdict(list)
        for entity, comm_id in communities.items():
            comm_groups[comm_id].append(entity)

        return list(comm_groups.values())

    # ------------------------------------------------------------------
    # Community summary
    # ------------------------------------------------------------------
    async def generate_community_summary(
        self,
        community_nodes: list[str],
        context: str | list[dict],
    ) -> str:
        """Generate an LLM summary of a community of related knowledge points.

        Args:
            community_nodes: list of knowledge point names in the community
            context: surrounding graph context or string description

        Returns:
            A concise summary string describing the community.
        """
        if not community_nodes:
            return ""

        nodes_str = ", ".join(community_nodes)
        ctx_str = (
            json.dumps(context, ensure_ascii=False)[:2000]
            if isinstance(context, (list, dict))
            else str(context)[:2000]
        )

        prompt = f"""你是一个知识图谱分析师。以下是一个知识点社区中的相关概念。

社区概念：{nodes_str}

图谱上下文：{ctx_str}

请用2-3句话概括这个知识社区涵盖的主要主题，以及这些概念之间的关系。
只输出概括文本，不要添加标题或其他标记。
"""
        try:
            raw = await self._call_llm(prompt)
            return raw.strip()
        except Exception:
            return f"Community of {len(community_nodes)} related concepts: {nodes_str}"

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    async def _call_llm(self, prompt: str) -> str:
        import httpx

        url = f"{self._base_url}/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self._chat_model,
            "messages": [
                {
                    "role": "system",
                    "content": "你是一个精准的JSON输出引擎。只输出合法的JSON，不要添加任何解释或markdown标记。",
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.1,
            "max_tokens": 1024,
        }
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(url, json=payload, headers=headers)
            response.raise_for_status()
            data = response.json()
            return data["choices"][0]["message"]["content"]

    @staticmethod
    def _extract_json(text: str) -> Any:
        text = text.strip()
        if text.startswith("```"):
            lines = text.split("\n")
            if lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].startswith("```"):
                lines = lines[:-1]
            text = "\n".join(lines)
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            start = text.find("[")
            end = text.rfind("]")
            if start != -1 and end != -1:
                try:
                    return json.loads(text[start : end + 1])
                except json.JSONDecodeError:
                    pass
            return []
