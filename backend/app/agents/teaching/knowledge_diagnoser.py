"""Knowledge Diagnoser -- assesses student knowledge level and identifies gaps."""
import asyncio
from typing import Any

from sqlalchemy import select, func, desc, and_
from sqlalchemy.sql import text

from app.core.database import async_session_factory
from app.core.neo4j_client import neo4j_manager
from app.core.config import settings
from app.models.score import Score, ScoreDetail

from openai import AsyncOpenAI


class KnowledgeDiagnoser:
    """Diagnoses student knowledge level, gaps, and builds a comprehensive profile."""

    def __init__(self) -> None:
        self.client = AsyncOpenAI(
            api_key=settings.deepseek_api_key,
            base_url=settings.deepseek_base_url,
        )

    # ------------------------------------------------------------------
    # Level Assessment
    # ------------------------------------------------------------------

    async def assess_level(
        self, student_id: int, subject_id: int, topic: str = ""
    ) -> dict:
        """Assess student current level for a topic.

        Queries the scores table for the student's recent performance
        in the given subject, computes a time-weighted average score
        percentage, and maps it to a 1--5 level scale.

        Returns a dict with keys:
            level (int), topic (str), confidence (float),
            evidence (list of score record dicts).
        """
        async with async_session_factory() as session:
            query = (
                select(Score)
                .where(
                    and_(
                        Score.student_id == student_id,
                        Score.subject_id == subject_id,
                    )
                )
                .order_by(desc(Score.exam_date))
                .limit(10)
            )
            result = await session.execute(query)
            scores: list[Score] = list(result.scalars().all())

        if not scores:
            return {
                "level": 1,
                "topic": topic or f"subject_{subject_id}",
                "confidence": 0.3,
                "evidence": [],
                "note": "No historical scores found; defaulting to level 1.",
            }

        # Compute time-weighted average: most recent scores have higher weight.
        # Weights decay linearly: the most recent (index 0) gets weight = len,
        # the oldest gets weight = 1.
        total_weight = 0.0
        weighted_sum = 0.0
        evidence: list[dict] = []

        n = len(scores)
        for i, score in enumerate(scores):
            weight = n - i  # most recent = n, oldest = 1
            pct = (score.score_value / score.total_score) * 100.0 if score.total_score > 0 else 0.0
            weighted_sum += pct * weight
            total_weight += weight
            evidence.append({
                "score_id": score.id,
                "exam_type": score.exam_type,
                "score_value": score.score_value,
                "total_score": score.total_score,
                "percentage": round(pct, 1),
                "exam_date": score.exam_date.isoformat(),
                "term": score.term,
                "weight": weight,
            })

        avg_pct = weighted_sum / total_weight if total_weight > 0 else 0.0

        # Map percentage to 1--5 level
        if avg_pct >= 90:
            level = 5
        elif avg_pct >= 75:
            level = 4
        elif avg_pct >= 55:
            level = 3
        elif avg_pct >= 35:
            level = 2
        else:
            level = 1

        # Confidence scales with the number of evidence points
        confidence = min(0.95, 0.4 + 0.06 * n)

        return {
            "level": level,
            "topic": topic or f"subject_{subject_id}",
            "average_percentage": round(avg_pct, 1),
            "confidence": round(confidence, 2),
            "evidence_count": n,
            "evidence": evidence,
        }

    # ------------------------------------------------------------------
    # Gap Analysis
    # ------------------------------------------------------------------

    async def gap_analysis(
        self, student_id: int, subject_id: int
    ) -> list[dict]:
        """Analyze knowledge gaps from ScoreDetail error patterns.

        Joins score_details with scores for this student and subject,
        filters to incorrect answers only, groups by topic_tag, and
        classifies weakness severity.

        Returns a list of dicts, each with:
            topic (str), error_count (int), error_patterns (list[str]),
            weakness_level (str), recommended_action (str).
        """
        async with async_session_factory() as session:
            query = (
                select(ScoreDetail)
                .join(Score, ScoreDetail.score_id == Score.id)
                .where(
                    and_(
                        Score.student_id == student_id,
                        Score.subject_id == subject_id,
                        ScoreDetail.is_correct == False,  # noqa: E712
                    )
                )
                .order_by(ScoreDetail.topic_tag)
            )
            result = await session.execute(query)
            details: list[ScoreDetail] = list(result.scalars().all())

        if not details:
            return []

        # Group by topic_tag
        topic_map: dict[str, list[ScoreDetail]] = {}
        for d in details:
            tag = d.topic_tag or "未分类"
            topic_map.setdefault(tag, []).append(d)

        gaps: list[dict] = []
        for topic, items in topic_map.items():
            error_count = len(items)

            # Collect distinct error patterns (skip None)
            patterns: list[str] = []
            for it in items:
                if it.error_pattern and it.error_pattern not in patterns:
                    patterns.append(it.error_pattern)

            # Determine weakness level based on error count relative to all errors
            error_rate = error_count / len(details) if details else 0
            if error_rate > 0.35:
                weakness_level = "high"
            elif error_rate > 0.15:
                weakness_level = "medium"
            else:
                weakness_level = "low"

            # Generate recommended action based on weakness level
            if weakness_level == "high":
                recommended_action = (
                    f"重点复习「{topic}」基础知识，建议从教材和基础习题入手，"
                    f"配合教师一对一辅导。常见错误模式：{'、'.join(patterns[:3]) if patterns else '待分析'}"
                )
            elif weakness_level == "medium":
                recommended_action = (
                    f"针对「{topic}」进行专项练习，重点关注薄弱环节，"
                    f"建议完成 5-10 道中等难度习题。"
                )
            else:
                recommended_action = (
                    f"「{topic}」掌握情况尚可，建议做 2-3 道巩固练习即可。"
                )

            gaps.append({
                "topic": topic,
                "error_count": error_count,
                "error_rate": round(error_rate, 3),
                "error_patterns": patterns,
                "weakness_level": weakness_level,
                "recommended_action": recommended_action,
            })

        # Sort by severity desc
        gaps.sort(key=lambda g: g["error_count"], reverse=True)
        return gaps

    # ------------------------------------------------------------------
    # Profile Generation
    # ------------------------------------------------------------------

    async def generate_profile(
        self, student_id: int, subject_id: int
    ) -> dict:
        """Generate a comprehensive knowledge profile.

        Combines level assessment, gap analysis, and Neo4j knowledge
        graph data.  Uses the LLM to produce a synthesized summary with
        strengths, weaknesses, and actionable recommendations.

        Returns a dict with:
            student_id, subject_id, overall_level, strengths, weaknesses,
            gaps, recommendations, knowledge_graph_summary.
        """
        # Run independent queries in parallel
        level_result, gaps, concept_data = await asyncio.gather(
            self.assess_level(student_id, subject_id),
            self.gap_analysis(student_id, subject_id),
            self._query_knowledge_graph(subject_id, []),
        )

        # Derive strengths and weaknesses from gap analysis
        strengths = [
            {"topic": g["topic"], "detail": "低错误率，掌握较好"}
            for g in gaps
            if g["weakness_level"] == "low"
        ]
        weaknesses = [
            {
                "topic": g["topic"],
                "error_count": g["error_count"],
                "patterns": g["error_patterns"],
            }
            for g in gaps
            if g["weakness_level"] in ("medium", "high")
        ]

        # Use LLM to synthesize recommendations
        recommendations = await self._llm_synthesize_recommendations(
            student_id=student_id,
            subject_id=subject_id,
            level=level_result["level"],
            weaknesses=weaknesses,
            concept_data=concept_data,
        )

        return {
            "student_id": student_id,
            "subject_id": subject_id,
            "overall_level": level_result["level"],
            "average_percentage": level_result.get("average_percentage", 0),
            "confidence": level_result.get("confidence", 0.5),
            "strengths": strengths,
            "weaknesses": weaknesses,
            "gaps": gaps,
            "recommendations": recommendations,
            "knowledge_graph_concepts": concept_data,
            "evidence_count": level_result.get("evidence_count", 0),
        }

    # ------------------------------------------------------------------
    # LLM Synthesis
    # ------------------------------------------------------------------

    async def _llm_synthesize_recommendations(
        self,
        student_id: int,
        subject_id: int,
        level: int,
        weaknesses: list[dict],
        concept_data: list[dict],
    ) -> list[dict]:
        """Use LLM to generate personalized study recommendations."""
        weaknesses_desc = "\n".join(
            f"- {w['topic']}: {w['error_count']} 次错误, 模式: {', '.join(w.get('patterns', []))}"
            for w in weaknesses[:5]
        ) if weaknesses else "无明显薄弱环节"

        concepts_desc = ", ".join(
            c.get("name", "?") for c in concept_data[:10]
        ) if concept_data else "暂无知识图谱数据"

        system_prompt = (
            "你是一位资深教育诊断专家。根据学生的知识水平评估结果和薄弱点分析，"
            "生成 3--5 条具体、可操作的学习建议。每条建议包含：优先级（high/medium/low）、"
            "类别（复习/练习/拓展/辅导）、具体行动。使用中文回复。"
        )

        user_prompt = (
            f"学生 {student_id}，学科 {subject_id}，当前水平 {level}/5。\n"
            f"薄弱点：\n{weaknesses_desc}\n"
            f"知识图谱概念：{concepts_desc}\n\n"
            f"请生成 JSON 格式的学习建议列表，格式："
            f'{{"recommendations": [{{"priority": "high", "category": "复习", '
            f'"action": "..."}}]}}'
        )

        try:
            response = await self.client.chat.completions.create(
                model=settings.deepseek_chat_model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.7,
                max_tokens=800,
                response_format={"type": "json_object"},
            )
            import json
            content = response.choices[0].message.content or "{}"
            parsed = json.loads(content)
            return parsed.get("recommendations", [])
        except Exception:
            # Fallback to rule-based recommendations
            recs: list[dict] = []
            if weaknesses:
                top = weaknesses[0]
                recs.append({
                    "priority": "high",
                    "category": "复习",
                    "action": f"重点复习「{top['topic']}」的基础概念和典型例题",
                })
            if level < 3:
                recs.append({
                    "priority": "high",
                    "category": "练习",
                    "action": "每天完成 5 道基础题，巩固核心知识点",
                })
            elif level >= 4:
                recs.append({
                    "priority": "medium",
                    "category": "拓展",
                    "action": "尝试综合应用题和竞赛题型，拓展思维深度",
                })
            recs.append({
                "priority": "low",
                "category": "辅导",
                "action": "定期与教师沟通学习进度，调整学习计划",
            })
            return recs

    # ------------------------------------------------------------------
    # Knowledge Graph Query
    # ------------------------------------------------------------------

    async def _query_knowledge_graph(
        self, subject_id: int, concepts: list[str]
    ) -> list[dict]:
        """Query Neo4j for concept nodes and their prerequisite relationships.

        If concepts list is empty, returns all concepts for the subject.
        Otherwise filters by the given concept names.
        """
        if not concepts:
            cypher = """
                MATCH (c:Concept {subject_id: $subject_id})
                OPTIONAL MATCH (c)-[r:PREREQUISITE_OF]->(next:Concept)
                OPTIONAL MATCH (prev:Concept)-[r2:PREREQUISITE_OF]->(c)
                RETURN c.name AS name, c.difficulty AS difficulty,
                       COLLECT(DISTINCT next.name) AS leads_to,
                       COLLECT(DISTINCT prev.name) AS prerequisites
                LIMIT 50
            """
            params_dict: dict[str, Any] = {"subject_id": subject_id}
        else:
            cypher = """
                MATCH (c:Concept)
                WHERE c.name IN $concepts
                OPTIONAL MATCH (c)-[r:PREREQUISITE_OF]->(next:Concept)
                OPTIONAL MATCH (prev:Concept)-[r2:PREREQUISITE_OF]->(c)
                RETURN c.name AS name, c.difficulty AS difficulty,
                       COLLECT(DISTINCT next.name) AS leads_to,
                       COLLECT(DISTINCT prev.name) AS prerequisites
                LIMIT 50
            """
            params_dict = {"concepts": concepts}

        # neo4j_manager.query is synchronous; run in thread to avoid blocking
        records = await asyncio.to_thread(
            neo4j_manager.query, cypher, params_dict
        )

        result: list[dict] = []
        for record in records:
            result.append({
                "name": record.get("name"),
                "difficulty": record.get("difficulty"),
                "leads_to": record.get("leads_to", []),
                "prerequisites": record.get("prerequisites", []),
            })
        return result
