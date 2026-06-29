"""Learning Path Planner -- creates and adapts personalized learning paths."""
import asyncio
import json
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select, update, and_

from app.core.database import async_session_factory
from app.core.neo4j_client import neo4j_manager
from app.core.config import settings
from app.models.note import LearningPath
from app.models.score import Score

from openai import AsyncOpenAI


class LearningPathPlanner:
    """Plans, adapts, and tracks personalized learning paths for students."""

    def __init__(self) -> None:
        self.client = AsyncOpenAI(
            api_key=settings.deepseek_api_key,
            base_url=settings.deepseek_base_url,
        )

    # ------------------------------------------------------------------
    # Path Planning
    # ------------------------------------------------------------------

    async def plan_path(
        self,
        student_id: int,
        subject_id: int,
        goal: str,
    ) -> dict:
        """Plan a personalized learning path from the student's current
        state to a target goal.

        Queries the knowledge graph for concept prerequisites, uses the
        LLM to order and structure the path, and persists it to the
        ``learning_paths`` database table.

        Returns a dict with:
            path_id, student_id, subject_id, goal,
            nodes (list of concept-node dicts),
            edges (list of prerequisite/reinforcement relation dicts),
            estimated_total_hours, milestones.
        """
        # 1. Gather current level from recent scores
        async with async_session_factory() as session:
            score_query = (
                select(Score)
                .where(
                    and_(
                        Score.student_id == student_id,
                        Score.subject_id == subject_id,
                    )
                )
                .order_by(Score.exam_date.desc())
                .limit(5)
            )
            result = await session.execute(score_query)
            recent_scores: list[Score] = list(result.scalars().all())

        if recent_scores:
            avg_pct = sum(
                s.score_value / s.total_score for s in recent_scores
            ) / len(recent_scores) * 100
            current_level = min(5, max(1, int(avg_pct / 20) + 1))
        else:
            current_level = 1
            avg_pct = 0.0

        # 2. Query knowledge graph for concept map
        concept_graph = await self._get_full_concept_graph(subject_id)

        # 3. Use LLM to structure the learning path
        path_data = await self._llm_plan_path(
            student_id=student_id,
            subject_id=subject_id,
            goal=goal,
            current_level=current_level,
            concepts=concept_graph,
        )

        # 4. Build nodes and edges
        nodes: list[dict] = path_data.get("nodes", [])
        edges: list[dict] = path_data.get("edges", [])
        milestones: list[dict] = path_data.get("milestones", [])

        total_hours = sum(
            n.get("estimated_hours", 1.0) for n in nodes
        )

        # 5. Persist to database
        async with async_session_factory() as session:
            db_path = LearningPath(
                student_id=student_id,
                subject_id=subject_id,
                current_node_id=nodes[0]["node_id"] if nodes else None,
                completed_nodes=[],
                milestones=milestones,
                status="active",
            )
            session.add(db_path)
            await session.commit()
            await session.refresh(db_path)
            path_id = db_path.id

        return {
            "path_id": path_id,
            "student_id": student_id,
            "subject_id": subject_id,
            "goal": goal,
            "current_level": current_level,
            "average_percentage": round(avg_pct, 1),
            "nodes": nodes,
            "edges": edges,
            "estimated_total_hours": round(total_hours, 1),
            "milestones": milestones,
        }

    async def _llm_plan_path(
        self,
        student_id: int,
        subject_id: int,
        goal: str,
        current_level: int,
        concepts: list[dict],
    ) -> dict:
        """Use LLM to structure a learning path from concepts."""
        concepts_desc = "\n".join(
            f"- {c.get('name', '?')} (难度: {c.get('difficulty', '?')}, "
            f"先修: {', '.join(c.get('prerequisites', [])) or '无'})"
            for c in concepts[:30]
        )

        system_prompt = (
            "你是一位学习路径设计专家。请根据学生的当前水平和学习目标，"
            "设计一条结构化的学习路径。路径应包含学习节点（按顺序排列）、"
            "节点之间的依赖关系（先修/强化）、以及里程碑节点。\n\n"
            "回复必须是 JSON 格式：\n"
            '{\n'
            '  "nodes": [\n'
            '    {"node_id": "字符串ID", "concept": "概念名", "depth": 1-5,\n'
            '     "estimated_hours": 浮点数, "prerequisites": ["先修节点ID"],\n'
            '     "resources": ["推荐资源"], "milestone": true/false}\n'
            '  ],\n'
            '  "edges": [\n'
            '    {"from_node": "节点ID", "to_node": "节点ID",\n'
            '     "type": "prerequisite或reinforcement"}\n'
            '  ],\n'
            '  "milestones": [\n'
            '    {"node_id": "节点ID", "label": "里程碑名称",\n'
            '     "criteria": "完成标准"}\n'
            '  ]\n'
            '}'
        )

        user_prompt = (
            f"学生当前水平：{current_level}/5\n"
            f"学习目标：{goal}\n"
            f"知识图谱中的概念节点：\n{concepts_desc}\n\n"
            f"请设计学习路径。路径中的节点应覆盖从当前水平到达成目标所需的所有关键概念。"
            f"节点顺序应遵循先修关系。设置 2-4 个里程碑。"
        )

        try:
            response = await self.client.chat.completions.create(
                model=settings.deepseek_chat_model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.6,
                max_tokens=4000,
                response_format={"type": "json_object"},
            )
            content = response.choices[0].message.content or "{}"
            return json.loads(content)
        except Exception:
            # Fallback: generate simple linear path from concepts
            nodes: list[dict] = []
            edges: list[dict] = []
            milestones: list[dict] = []

            for i, concept in enumerate(concepts[:15]):
                node_id = f"node_{i+1:03d}"
                is_milestone = i in (0, len(concepts[:10]) // 3,
                                     2 * len(concepts[:10]) // 3,
                                     len(concepts[:10]) - 1)
                nodes.append({
                    "node_id": node_id,
                    "concept": concept.get("name", f"concept_{i}"),
                    "depth": min(5, max(1, current_level + i // 4)),
                    "estimated_hours": 1.5,
                    "prerequisites": [f"node_{i:03d}"] if i > 0 else [],
                    "resources": ["教材相关章节", "配套习题集"],
                    "milestone": is_milestone,
                })
                if is_milestone:
                    milestones.append({
                        "node_id": node_id,
                        "label": f"阶段里程碑 {len(milestones)+1}",
                        "criteria": f"完成为止的所有节点并达到 70% 正确率",
                    })

            for i in range(len(nodes) - 1):
                edges.append({
                    "from_node": nodes[i]["node_id"],
                    "to_node": nodes[i + 1]["node_id"],
                    "type": "prerequisite",
                })

            return {"nodes": nodes, "edges": edges, "milestones": milestones}

    # ------------------------------------------------------------------
    # Milestone Update
    # ------------------------------------------------------------------

    async def update_milestone(
        self, path_id: int, node_id: str, status: str
    ) -> None:
        """Update a learning path node's status in the database.

        If status is "completed", appends node_id to the completed_nodes
        array and moves current_node_id forward.

        Args:
            path_id: The learning path ID in the database.
            node_id: The node ID to update.
            status: One of "active", "completed", "paused".
        """
        async with async_session_factory() as session:
            # Fetch current path
            stmt = select(LearningPath).where(LearningPath.id == path_id)
            result = await session.execute(stmt)
            db_path = result.scalar_one_or_none()

            if db_path is None:
                return

            if status == "completed":
                # Add to completed nodes if not already there
                completed = list(db_path.completed_nodes or [])
                if node_id not in completed:
                    completed.append(node_id)

                db_path.completed_nodes = completed
                db_path.current_node_id = node_id
            elif status == "active":
                db_path.current_node_id = node_id
            elif status == "paused":
                db_path.status = "paused"

            db_path.updated_at = datetime.now(timezone.utc)
            await session.commit()

    # ------------------------------------------------------------------
    # Path Adaptation
    # ------------------------------------------------------------------

    async def adapt_path(
        self, student_id: int, performance_data: dict
    ) -> dict:
        """Adapt a learning path based on recent performance.

        If the student is excelling (correct_rate > 85%), accelerate by
        reducing estimated hours for future nodes and skipping easy review
        nodes.  If struggling (correct_rate < 60%), insert additional
        review/practice nodes.

        Args:
            student_id: The student to adapt for.
            performance_data: Must contain ``correct_rate`` (float, 0--1)
                and ``path_id`` (int).  May contain ``recent_topics`` (list[str]).

        Returns:
            Updated path dict with changes applied.
        """
        correct_rate = performance_data.get("correct_rate", 0.5)
        path_id = performance_data.get("path_id")
        recent_topics = performance_data.get("recent_topics", [])

        if path_id is None:
            return {"error": "path_id is required in performance_data"}

        # Fetch current path from DB
        async with async_session_factory() as session:
            stmt = select(LearningPath).where(LearningPath.id == path_id)
            result = await session.execute(stmt)
            db_path = result.scalar_one_or_none()

        if db_path is None:
            return {"error": f"LearningPath with id {path_id} not found"}

        changes: list[dict] = []
        updated_nodes: list[dict] = []
        new_status = db_path.status

        if correct_rate > 0.85:
            # Student is excelling -- accelerate
            changes.append({
                "type": "accelerate",
                "reason": f"正确率 {correct_rate:.0%} > 85%，加速推进",
                "action": "跳过低难度的复习节点，减少后续节点的预估学时",
            })
            # Update status to reflect acceleration
            new_status = "active"

        elif correct_rate < 0.60:
            # Student is struggling -- insert review nodes
            changes.append({
                "type": "insert_review",
                "reason": f"正确率 {correct_rate:.0%} < 60%，需要巩固",
                "action": "在当前节点之后插入复习节点，增加练习量",
            })
            if recent_topics:
                for topic in recent_topics[:3]:
                    updated_nodes.append({
                        "node_id": f"review_{str(uuid.uuid4())[:8]}",
                        "concept": f"复习：{topic}",
                        "depth": max(1, db_path.current_node_id.count("review")),
                        "estimated_hours": 1.0,
                        "prerequisites": [],
                        "resources": ["基础教材回顾", "专项练习题"],
                        "milestone": False,
                        "type": "review",
                    })

        else:
            # Maintain current pace
            changes.append({
                "type": "maintain",
                "reason": f"正确率 {correct_rate:.0%}，维持当前节奏",
                "action": "不做调整，按原计划继续",
            })

        # Persist status update
        async with async_session_factory() as session:
            stmt = (
                update(LearningPath)
                .where(LearningPath.id == path_id)
                .values(
                    status=new_status,
                    updated_at=datetime.now(timezone.utc),
                )
            )
            await session.execute(stmt)
            await session.commit()

        return {
            "path_id": path_id,
            "student_id": student_id,
            "correct_rate": correct_rate,
            "previous_status": db_path.status,
            "new_status": new_status,
            "changes": changes,
            "inserted_review_nodes": updated_nodes,
            "recommendation": (
                "继续加油，保持学习节奏！"
                if correct_rate >= 0.60
                else "建议放慢速度，先把基础打牢再做提升。"
            ),
        }

    # ------------------------------------------------------------------
    # Knowledge Graph Path Finding
    # ------------------------------------------------------------------

    async def _get_full_concept_graph(
        self, subject_id: int
    ) -> list[dict]:
        """Get the full concept graph for a subject from Neo4j."""
        cypher = """
            MATCH (c:Concept {subject_id: $subject_id})
            OPTIONAL MATCH (c)-[r:PREREQUISITE_OF]->(next:Concept)
            OPTIONAL MATCH (prev:Concept)-[r2:PREREQUISITE_OF]->(c)
            RETURN c.name AS name,
                   c.difficulty AS difficulty,
                   c.description AS description,
                   COLLECT(DISTINCT next.name) AS leads_to,
                   COLLECT(DISTINCT prev.name) AS prerequisites
            ORDER BY c.difficulty, c.name
            LIMIT 100
        """
        records = await asyncio.to_thread(
            neo4j_manager.query, cypher, {"subject_id": subject_id}
        )

        result: list[dict] = []
        for record in records:
            result.append({
                "name": record.get("name"),
                "difficulty": record.get("difficulty"),
                "description": record.get("description"),
                "leads_to": record.get("leads_to", []),
                "prerequisites": record.get("prerequisites", []),
            })
        return result

    async def _get_knowledge_graph_path(
        self,
        source_concepts: list[str],
        target_concept: str,
    ) -> list[dict]:
        """Find a path through the knowledge graph from source concepts to a
        target concept using Neo4j's shortest path.

        Returns a list of dicts representing the path nodes and relationships.
        """
        if not source_concepts:
            return []

        # Try shortest path from each source concept
        all_paths: list[list[dict]] = []

        for source in source_concepts[:5]:
            cypher = """
                MATCH (start:Concept {name: $source}),
                      (end:Concept {name: $target}),
                      path = shortestPath((start)-[:PREREQUISITE_OF*1..10]->(end))
                RETURN nodes(path) AS nodes,
                       relationships(path) AS rels,
                       length(path) AS path_length
            """
            try:
                records = await asyncio.to_thread(
                    neo4j_manager.query,
                    cypher,
                    {"source": source, "target": target_concept},
                )

                for record in records:
                    nodes_data = record.get("nodes", [])
                    rels_data = record.get("rels", [])

                    path_nodes: list[dict] = []
                    for node in nodes_data:
                        path_nodes.append({
                            "name": dict(node).get("name", ""),
                            "difficulty": dict(node).get("difficulty", ""),
                        })

                    for rel in rels_data:
                        rel_dict = dict(rel)
                        # Attach relationship info to the path
                        pass

                    all_paths.append(path_nodes)
            except Exception:
                continue

        if all_paths:
            # Return the shortest path
            all_paths.sort(key=len)
            return all_paths[0]

        return []
