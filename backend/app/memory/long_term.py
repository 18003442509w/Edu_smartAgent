"""L3 Long-Term Memory — PG + Neo4j + Vector, permanent storage.

Stores:
- User knowledge models (subject mastery graph, PostgreSQL)
- Knowledge point relationships (Neo4j graph)
- Refined skill prompts (evolution deposits, PostgreSQL)
- Teaching pattern library (PG with pgvector)
- Error pattern library (PG with pgvector)
"""

import asyncio
import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.neo4j_client import neo4j_manager


class LongTermMemory:
    """L3 memory: permanent long-term store spanning PostgreSQL (relational),
    Neo4j (graph), and pgvector (semantic similarity).
    """

    # ------------------------------------------------------------------
    # User knowledge models (subject mastery)
    # ------------------------------------------------------------------
    async def store_knowledge_model(
        self, user_id: int, subject_id: int, mastery_data: dict
    ) -> None:
        """Upsert a user's knowledge model for a specific subject.

        mastery_data expected keys:
          - knowledge_points: dict[str, float]  (kp_id -> mastery 0-1)
          - overall_mastery: float
          - weak_areas: list[str]
          - strong_areas: list[str]
          - last_assessed: str (ISO datetime)
        """
        db: AsyncSession
        async for db in get_db():
            now = datetime.now(timezone.utc)
            stmt = text(
                """
                INSERT INTO l3_knowledge_models
                    (user_id, subject_id, mastery_data, created_at, updated_at)
                VALUES
                    (:uid, :sid, :data, :now, :now)
                ON CONFLICT (user_id, subject_id) DO UPDATE SET
                    mastery_data = EXCLUDED.mastery_data,
                    updated_at   = EXCLUDED.updated_at
                """
            )
            await db.execute(
                stmt,
                {
                    "uid": user_id,
                    "sid": subject_id,
                    "data": json.dumps(mastery_data, ensure_ascii=False, default=str),
                    "now": now,
                },
            )
            await db.commit()
            break

    async def get_knowledge_model(
        self, user_id: int, subject_id: int
    ) -> dict | None:
        """Retrieve a user's knowledge model for a subject."""
        db: AsyncSession
        async for db in get_db():
            stmt = text(
                """
                SELECT mastery_data
                  FROM l3_knowledge_models
                 WHERE user_id    = :uid
                   AND subject_id = :sid
                """
            )
            result = await db.execute(stmt, {"uid": user_id, "sid": subject_id})
            row = result.fetchone()
            if row is None:
                return None
            return (
                json.loads(row.mastery_data)
                if isinstance(row.mastery_data, str)
                else row.mastery_data
            )
        return None

    async def get_all_knowledge_models(self, user_id: int) -> list[dict]:
        """Return all subject knowledge models for a user."""
        db: AsyncSession
        async for db in get_db():
            stmt = text(
                """
                SELECT subject_id, mastery_data, updated_at
                  FROM l3_knowledge_models
                 WHERE user_id = :uid
                 ORDER BY updated_at DESC
                """
            )
            result = await db.execute(stmt, {"uid": user_id})
            rows = result.fetchall()
            return [
                {
                    "subject_id": r.subject_id,
                    "mastery_data": (
                        json.loads(r.mastery_data)
                        if isinstance(r.mastery_data, str)
                        else r.mastery_data
                    ),
                    "updated_at": r.updated_at.isoformat(),
                }
                for r in rows
            ]
        return []

    # ------------------------------------------------------------------
    # Knowledge graph (Neo4j)
    # ------------------------------------------------------------------
    async def query_knowledge_graph(
        self, concept: str, hops: int = 1
    ) -> list[dict]:
        """Query the Neo4j knowledge graph for a concept and its neighbours
        up to `hops` depth.

        Returns a list of {concept, relationship, related_concept, distance}.
        """
        loop = asyncio.get_running_loop()

        def _query():
            cypher = f"""
            MATCH (c:KnowledgePoint {{name: $concept}})
            OPTIONAL MATCH path = (c)-[*1..{hops}]-(related)
            RETURN c.name AS concept,
                   [r IN relationships(path) | type(r)] AS rel_types,
                   related.name AS related_concept,
                   length(path) AS distance
            LIMIT 100
            """
            with neo4j_manager.driver.session() as session:
                result = session.run(cypher, {"concept": concept})
                records = []
                for record in result:
                    records.append({
                        "concept": record["concept"],
                        "rel_types": record["rel_types"],
                        "related_concept": record["related_concept"],
                        "distance": record["distance"],
                    })
                return records

        return await loop.run_in_executor(None, _query)

    async def store_knowledge_relation(
        self,
        concept_a: str,
        concept_b: str,
        relationship: str,
        properties: dict | None = None,
    ) -> None:
        """Create or update a relationship between two knowledge points."""
        loop = asyncio.get_running_loop()

        def _store():
            props_str = ""
            if properties:
                pairs = []
                for k, v in properties.items():
                    if isinstance(v, str):
                        pairs.append(f"{k}: '{v}'")
                    elif isinstance(v, (int, float)):
                        pairs.append(f"{k}: {v}")
                    else:
                        pairs.append(f"{k}: '{json.dumps(v)}'")
                props_str = "{" + ", ".join(pairs) + "}"
            cypher = f"""
            MERGE (a:KnowledgePoint {{name: $concept_a}})
            MERGE (b:KnowledgePoint {{name: $concept_b}})
            MERGE (a)-[r:{relationship}]->(b)
            SET r += {props_str if props_str else '{}'}
            RETURN a.name, type(r), b.name
            """
            with neo4j_manager.driver.session() as session:
                session.run(
                    cypher,
                    {
                        "concept_a": concept_a,
                        "concept_b": concept_b,
                    },
                )

        await loop.run_in_executor(None, _store)

    async def get_subgraph(
        self, concept_names: list[str], hops: int = 1
    ) -> dict:
        """Return the subgraph around a set of concepts as {nodes, edges}."""
        loop = asyncio.get_running_loop()

        def _get():
            cypher = f"""
            UNWIND $concepts AS cname
            MATCH (c:KnowledgePoint {{name: cname}})
            OPTIONAL MATCH path = (c)-[*1..{hops}]-(related)
            RETURN c.name AS source,
                   [r IN relationships(path) | type(r)] AS rel_types,
                   related.name AS target,
                   length(path) AS distance
            LIMIT 200
            """
            with neo4j_manager.driver.session() as session:
                result = session.run(cypher, {"concepts": concept_names})
                nodes_set: set[str] = set()
                edges: list[dict] = []
                for record in result:
                    src = record["source"]
                    tgt = record["target"]
                    if src and tgt:
                        nodes_set.add(src)
                        nodes_set.add(tgt)
                        edges.append({
                            "source": src,
                            "target": tgt,
                            "rel_types": record["rel_types"],
                            "distance": record["distance"],
                        })
                return {
                    "nodes": list(nodes_set),
                    "edges": edges,
                }

        return await loop.run_in_executor(None, _get)

    # ------------------------------------------------------------------
    # Teaching pattern library (pgvector)
    # ------------------------------------------------------------------
    async def store_teaching_pattern(self, pattern: dict) -> None:
        """Store a teaching pattern with its embedding for later retrieval.

        pattern expected keys:
          - pattern_id: str (or generated)
          - description: str
          - subject_id: int
          - grade_level: str
          - embedding: list[float]
          - effectiveness_score: float
          - usage_stats: dict
        """
        db: AsyncSession
        async for db in get_db():
            now = datetime.now(timezone.utc)
            embedding = pattern.pop("embedding", None)
            stmt = text(
                """
                INSERT INTO l3_teaching_patterns
                    (pattern_id, description, subject_id, grade_level,
                     embedding, effectiveness_score, usage_stats, created_at, updated_at)
                VALUES
                    (:pid, :desc, :sid, :grade,
                     :emb, :eff, :usage, :now, :now)
                ON CONFLICT (pattern_id) DO UPDATE SET
                    description         = EXCLUDED.description,
                    embedding           = COALESCE(EXCLUDED.embedding, l3_teaching_patterns.embedding),
                    effectiveness_score = EXCLUDED.effectiveness_score,
                    usage_stats         = EXCLUDED.usage_stats,
                    updated_at          = EXCLUDED.updated_at
                """
            )
            await db.execute(
                stmt,
                {
                    "pid": pattern.get("pattern_id", ""),
                    "desc": pattern.get("description", ""),
                    "sid": pattern.get("subject_id", 0),
                    "grade": pattern.get("grade_level", ""),
                    "emb": embedding,
                    "eff": pattern.get("effectiveness_score", 0.0),
                    "usage": json.dumps(
                        pattern.get("usage_stats", {}),
                        ensure_ascii=False,
                        default=str,
                    ),
                    "now": now,
                },
            )
            await db.commit()
            break

    async def find_similar_teaching_patterns(
        self, context_embedding: list[float], k: int = 5
    ) -> list[dict]:
        """Find top-K teaching patterns similar to the context embedding."""
        db: AsyncSession
        async for db in get_db():
            stmt = text(
                """
                SELECT pattern_id, description, subject_id, grade_level,
                       effectiveness_score, usage_stats,
                       1 - (embedding <=> :emb) AS similarity
                  FROM l3_teaching_patterns
                 WHERE embedding IS NOT NULL
                 ORDER BY embedding <=> :emb
                 LIMIT :k
                """
            )
            result = await db.execute(stmt, {"emb": context_embedding, "k": k})
            rows = result.fetchall()
            return [
                {
                    "pattern_id": r.pattern_id,
                    "description": r.description,
                    "subject_id": r.subject_id,
                    "grade_level": r.grade_level,
                    "effectiveness_score": r.effectiveness_score,
                    "usage_stats": (
                        json.loads(r.usage_stats)
                        if isinstance(r.usage_stats, str)
                        else r.usage_stats
                    ),
                    "similarity": float(r.similarity),
                }
                for r in rows
            ]
        return []

    # ------------------------------------------------------------------
    # Error pattern library (pgvector)
    # ------------------------------------------------------------------
    async def store_error_pattern(self, pattern: dict) -> None:
        """Store a student error pattern for future diagnosis.

        pattern expected keys:
          - error_id: str
          - topic: str
          - error_description: str
          - common_causes: list[str]
          - remediation: str
          - embedding: list[float]
          - severity: float
        """
        db: AsyncSession
        async for db in get_db():
            now = datetime.now(timezone.utc)
            embedding = pattern.pop("embedding", None)
            stmt = text(
                """
                INSERT INTO l3_error_patterns
                    (error_id, topic, error_description, common_causes,
                     remediation, embedding, severity, created_at, updated_at)
                VALUES
                    (:eid, :topic, :desc, :causes,
                     :remed, :emb, :sev, :now, :now)
                ON CONFLICT (error_id) DO UPDATE SET
                    topic              = EXCLUDED.topic,
                    error_description  = EXCLUDED.error_description,
                    common_causes      = EXCLUDED.common_causes,
                    remediation        = EXCLUDED.remediation,
                    embedding          = COALESCE(EXCLUDED.embedding, l3_error_patterns.embedding),
                    severity           = EXCLUDED.severity,
                    updated_at         = EXCLUDED.updated_at
                """
            )
            await db.execute(
                stmt,
                {
                    "eid": pattern.get("error_id", ""),
                    "topic": pattern.get("topic", ""),
                    "desc": pattern.get("error_description", ""),
                    "causes": json.dumps(
                        pattern.get("common_causes", []),
                        ensure_ascii=False,
                    ),
                    "remed": pattern.get("remediation", ""),
                    "emb": embedding,
                    "sev": pattern.get("severity", 0.5),
                    "now": now,
                },
            )
            await db.commit()
            break

    async def find_error_patterns(self, topic: str) -> list[dict]:
        """Return all error patterns for a given topic."""
        db: AsyncSession
        async for db in get_db():
            stmt = text(
                """
                SELECT error_id, topic, error_description, common_causes,
                       remediation, severity, created_at
                  FROM l3_error_patterns
                 WHERE topic = :topic
                 ORDER BY severity DESC, created_at DESC
                 LIMIT 50
                """
            )
            result = await db.execute(stmt, {"topic": topic})
            rows = result.fetchall()
            return [
                {
                    "error_id": r.error_id,
                    "topic": r.topic,
                    "error_description": r.error_description,
                    "common_causes": (
                        json.loads(r.common_causes)
                        if isinstance(r.common_causes, str)
                        else r.common_causes
                    ),
                    "remediation": r.remediation,
                    "severity": float(r.severity),
                    "created_at": r.created_at.isoformat(),
                }
                for r in rows
            ]
        return []

    async def find_similar_error_patterns(
        self, error_embedding: list[float], k: int = 5
    ) -> list[dict]:
        """Find top-K error patterns similar to the given error embedding."""
        db: AsyncSession
        async for db in get_db():
            stmt = text(
                """
                SELECT error_id, topic, error_description, common_causes,
                       remediation, severity,
                       1 - (embedding <=> :emb) AS similarity
                  FROM l3_error_patterns
                 WHERE embedding IS NOT NULL
                 ORDER BY embedding <=> :emb
                 LIMIT :k
                """
            )
            result = await db.execute(stmt, {"emb": error_embedding, "k": k})
            rows = result.fetchall()
            return [
                {
                    "error_id": r.error_id,
                    "topic": r.topic,
                    "error_description": r.error_description,
                    "common_causes": (
                        json.loads(r.common_causes)
                        if isinstance(r.common_causes, str)
                        else r.common_causes
                    ),
                    "remediation": r.remediation,
                    "severity": float(r.severity),
                    "similarity": float(r.similarity),
                }
                for r in rows
            ]
        return []

    # ------------------------------------------------------------------
    # Refined skill prompts (evolution deposits)
    # ------------------------------------------------------------------
    async def store_skill_prompt(
        self, skill_id: str, prompt: str, version: int
    ) -> None:
        """Store an evolved skill prompt version."""
        db: AsyncSession
        async for db in get_db():
            now = datetime.now(timezone.utc)
            stmt = text(
                """
                INSERT INTO l3_skill_prompts
                    (skill_id, prompt, version, created_at)
                VALUES
                    (:sid, :prompt, :ver, :now)
                ON CONFLICT (skill_id, version) DO NOTHING
                """
            )
            await db.execute(
                stmt,
                {
                    "sid": skill_id,
                    "prompt": prompt,
                    "ver": version,
                    "now": now,
                },
            )
            await db.commit()
            break

    async def get_skill_prompt(
        self, skill_id: str, version: int | None = None
    ) -> dict | None:
        """Get the latest (or specific version) skill prompt."""
        db: AsyncSession
        async for db in get_db():
            if version is not None:
                stmt = text(
                    """
                    SELECT skill_id, prompt, version, created_at
                      FROM l3_skill_prompts
                     WHERE skill_id = :sid
                       AND version  = :ver
                    """
                )
                result = await db.execute(
                    stmt, {"sid": skill_id, "ver": version}
                )
            else:
                stmt = text(
                    """
                    SELECT skill_id, prompt, version, created_at
                      FROM l3_skill_prompts
                     WHERE skill_id = :sid
                     ORDER BY version DESC
                     LIMIT 1
                    """
                )
                result = await db.execute(stmt, {"sid": skill_id})
            row = result.fetchone()
            if row is None:
                return None
            return {
                "skill_id": row.skill_id,
                "prompt": row.prompt,
                "version": row.version,
                "created_at": row.created_at.isoformat(),
            }
        return None
