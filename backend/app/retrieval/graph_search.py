"""Graph Search — Neo4j-based knowledge graph traversal retrieval.

Navigates entity relationships in the knowledge graph to retrieve
semantically related concepts and their neighborhoods.
"""

import asyncio
from typing import Any

from app.core.neo4j_client import neo4j_manager


class GraphSearch:
    """Retrieval via knowledge graph traversal in Neo4j.

    Given a set of entity names, explores the graph neighbourhood up to a
    configurable hop distance and returns discovered nodes and edges.
    """

    def __init__(self) -> None:
        pass

    # ------------------------------------------------------------------
    # Search
    # ------------------------------------------------------------------
    async def search(
        self, entities: list[str], hops: int = 1
    ) -> list[dict]:
        """Search the knowledge graph starting from named entities.

        Returns related concepts with relationship types and distances.
        """
        if not entities:
            return []

        loop = asyncio.get_running_loop()

        def _search():
            cypher = f"""
            UNWIND $entities AS entity_name
            MATCH (start:KnowledgePoint {{name: entity_name}})
            OPTIONAL MATCH path = (start)-[*1..{hops}]-(neighbor:KnowledgePoint)
            WHERE neighbor.name <> start.name
            RETURN DISTINCT
                   start.name AS source,
                   neighbor.name AS target,
                   [r IN relationships(path) | type(r)] AS rel_types,
                   length(path) AS distance
            ORDER BY distance, source
            LIMIT 50
            """
            with neo4j_manager.driver.session() as session:
                result = session.run(cypher, {"entities": entities})
                records: list[dict] = []
                for record in result:
                    records.append({
                        "source": record["source"],
                        "target": record["target"],
                        "rel_types": record["rel_types"],
                        "distance": record["distance"],
                    })
                return records

        return await loop.run_in_executor(None, _search)

    # ------------------------------------------------------------------
    # Subgraph
    # ------------------------------------------------------------------
    async def get_subgraph(
        self,
        node_ids: list[str],
        relationship_types: list[str] | None = None,
    ) -> dict:
        """Retrieve the subgraph around a set of nodes.

        Args:
            node_ids: list of KnowledgePoint.name values
            relationship_types: optional filter on edge types

        Returns:
            {"nodes": [{"name": str, "properties": dict}],
             "edges": [{"source": str, "target": str, "type": str}]}
        """
        if not node_ids:
            return {"nodes": [], "edges": []}

        loop = asyncio.get_running_loop()

        def _get():
            rel_filter = ""
            if relationship_types:
                types_list = "|".join(relationship_types)
                rel_filter = f"WHERE ALL(r IN relationships(path) WHERE type(r) IN ['{types_list}'])"
                rel_filter = rel_filter.replace("['", "[''").replace("']", "'']")
                # Simpler approach:
                rel_filter = f"WHERE ALL(r IN relationships(path) WHERE type(r) =~ '{types_list.replace('|', '|')}')"

            # Actually simpler — filter per relationship
            cypher = f"""
            UNWIND $node_ids AS node_name
            MATCH (n:KnowledgePoint {{name: node_name}})
            OPTIONAL MATCH (n)-[r]-(m:KnowledgePoint)
            WHERE m.name <> n.name
            {"AND type(r) IN $rel_types" if relationship_types else ""}
            RETURN DISTINCT n.name AS source,
                   m.name AS target,
                   type(r) AS rel_type,
                   properties(r) AS rel_props,
                   properties(n) AS source_props,
                   properties(m) AS target_props
            LIMIT 100
            """
            params: dict = {"node_ids": node_ids}
            if relationship_types:
                params["rel_types"] = relationship_types

            with neo4j_manager.driver.session() as session:
                result = session.run(cypher, params)
                nodes_set: dict[str, dict] = {}
                edges: list[dict] = []

                for record in result:
                    src = record["source"]
                    tgt = record["target"]
                    if src:
                        if src not in nodes_set:
                            nodes_set[src] = record.get("source_props") or {"name": src}
                    if tgt:
                        if tgt not in nodes_set:
                            nodes_set[tgt] = record.get("target_props") or {"name": tgt}
                    if src and tgt:
                        edges.append({
                            "source": src,
                            "target": tgt,
                            "type": record["rel_type"],
                            "properties": record.get("rel_props") or {},
                        })

                return {
                    "nodes": [{"name": k, **v} if isinstance(v, dict) else {"name": k} for k, v in nodes_set.items()],
                    "edges": edges,
                }

        return await loop.run_in_executor(None, _get)

    # ------------------------------------------------------------------
    # Entity resolution
    # ------------------------------------------------------------------
    async def resolve_entity(self, name: str) -> dict | None:
        """Look up a knowledge point by name, returning its properties."""
        loop = asyncio.get_running_loop()

        def _resolve():
            with neo4j_manager.driver.session() as session:
                result = session.run(
                    "MATCH (kp:KnowledgePoint {name: $name}) RETURN properties(kp) AS props",
                    {"name": name},
                )
                record = result.single()
                if record:
                    return record["props"]
                return None

        return await loop.run_in_executor(None, _resolve)

    async def find_path(
        self, source: str, target: str, max_hops: int = 4
    ) -> list[dict] | None:
        """Find the shortest path between two knowledge points."""
        loop = asyncio.get_running_loop()

        def _find():
            cypher = f"""
            MATCH (start:KnowledgePoint {{name: $source}}),
                  (end:KnowledgePoint {{name: $target}})
            MATCH path = shortestPath((start)-[*1..{max_hops}]-(end))
            RETURN [n IN nodes(path) | n.name] AS node_names,
                   [r IN relationships(path) | type(r)] AS rel_types,
                   length(path) AS distance
            """
            with neo4j_manager.driver.session() as session:
                result = session.run(
                    cypher,
                    {"source": source, "target": target},
                )
                record = result.single()
                if record:
                    path_nodes = record["node_names"]
                    path_rels = record["rel_types"]
                    steps: list[dict] = []
                    for i in range(len(path_nodes)):
                        steps.append({"node": path_nodes[i]})
                        if i < len(path_rels):
                            steps.append({"relationship": path_rels[i]})
                    return steps
                return None

        return await loop.run_in_executor(None, _find)
