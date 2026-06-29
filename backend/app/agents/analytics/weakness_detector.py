"""Weakness Detector — error pattern mining, weakness clustering, prerequisite tracing."""
from collections import Counter, defaultdict
from typing import Optional
from sqlalchemy import text
from app.core.database import get_db
from app.core.neo4j_client import neo4j_manager
from openai import AsyncOpenAI
from app.core.config import settings


class WeaknessDetector:
    """Detects knowledge weaknesses through error patterns, clustering, and concept tracing."""

    def __init__(self):
        self.client = AsyncOpenAI(api_key=settings.deepseek_api_key, base_url=settings.deepseek_base_url)

    # ------------------------------------------------------------------
    # Error Pattern Mining
    # ------------------------------------------------------------------

    async def error_pattern_mining(self, score_details: list[dict]) -> list[dict]:
        """Mine error patterns from score detail records.

        Groups errors by topic_tag, computes error rates, and collects the most
        common error_pattern values per topic.  For the top 5 weakest topics
        (by error rate), an LLM call suggests a focus area.

        Returns a list of topic weakness summaries, sorted by error_count descending.
        """
        if not score_details:
            return []

        # Group by topic_tag (treat None / empty as "未分类")
        topic_buckets: dict[str, list[dict]] = defaultdict(list)
        for d in score_details:
            tag = d.get("topic_tag", "") or "未分类"
            topic_buckets[tag].append(d)

        results: list[dict] = []

        for topic, details in topic_buckets.items():
            total = len(details)
            errors = [d for d in details if not d.get("is_correct", True)]
            error_count = len(errors)
            error_rate = round(error_count / total, 3) if total > 0 else 0.0

            # Common error patterns (top 3 by frequency)
            pattern_counter: Counter = Counter()
            for e in errors:
                pat = e.get("error_pattern", "")
                if pat:
                    pattern_counter[pat] += 1
            common_errors = pattern_counter.most_common(3)
            common_error_list = [
                {"pattern": p, "count": c} for p, c in common_errors
            ]

            results.append({
                "topic": topic,
                "total_questions": total,
                "error_count": error_count,
                "error_rate": error_rate,
                "common_errors": common_error_list,
                "suggested_focus": "",  # filled by LLM for top-5 weakest
            })

        # Sort by error count descending
        results.sort(key=lambda r: r["error_count"], reverse=True)

        # Use LLM for the top 5 weakest topics (by error_rate among those with errors)
        weak_topics = [r for r in results if r["error_count"] > 0]
        weak_topics.sort(key=lambda r: r["error_rate"], reverse=True)
        top_5 = weak_topics[:5]

        for topic_info in top_5:
            suggested = await self._generate_focus_suggestion(topic_info)
            topic_info["suggested_focus"] = suggested

        return results

    # ------------------------------------------------------------------
    # Weakness Clustering
    # ------------------------------------------------------------------

    async def weakness_cluster(self, students: list[int], subject_id: int) -> list[dict]:
        """Cluster students by shared weaknesses.

        Fetches error topics for each student.  Builds a topic co-occurrence
        map and groups students that share >2 weak topics into clusters.

        Returns a list of cluster summaries, each with:
          cluster_name, student_count, shared_weaknesses, student_ids.
        """
        if not students:
            return []

        # Fetch weak topics per student
        student_topics: dict[int, set[str]] = {}
        for sid in students:
            errors = await self._fetch_student_errors(sid, subject_id)
            topics: set[str] = set()
            for e in errors:
                tag = e.get("topic_tag", "")
                if tag:
                    topics.add(tag)
            if topics:
                student_topics[sid] = topics

        if not student_topics:
            return []

        # Simple clustering: group students that share >2 weak topics
        # Build co-occurrence: topic -> set of students weak in that topic
        topic_to_students: dict[str, set[int]] = defaultdict(set)
        for sid, topics in student_topics.items():
            for t in topics:
                topic_to_students[t].add(sid)

        # Greedy cluster formation
        visited: set[int] = set()
        clusters: list[dict] = []

        for sid, topics in student_topics.items():
            if sid in visited:
                continue
            cluster_students: set[int] = {sid}
            cluster_topics: set[str] = set(topics)

            # Find all students sharing >2 topics with current cluster
            changed = True
            while changed:
                changed = False
                for other_sid, other_topics in student_topics.items():
                    if other_sid in visited or other_sid in cluster_students:
                        continue
                    common = cluster_topics & other_topics
                    if len(common) >= 2:
                        cluster_students.add(other_sid)
                        cluster_topics |= other_topics
                        changed = True

            visited.update(cluster_students)

            if len(cluster_students) >= 2:
                # Rank shared weaknesses by how many students in the cluster have them
                weakness_counts: Counter = Counter()
                for csid in cluster_students:
                    for t in student_topics.get(csid, set()):
                        weakness_counts[t] += 1

                shared_weaknesses = [
                    {"topic": t, "student_count": c}
                    for t, c in weakness_counts.most_common()
                ]

                clusters.append({
                    "cluster_name": f"弱项集群-{shared_weaknesses[0]['topic'] if shared_weaknesses else '综合'}",
                    "student_count": len(cluster_students),
                    "shared_weaknesses": shared_weaknesses,
                    "student_ids": sorted(list(cluster_students)),
                })

        # Sort clusters by size descending
        clusters.sort(key=lambda c: c["student_count"], reverse=True)

        # If no multi-student clusters found, create singleton entries
        remaining = set(students) - visited
        for sid in remaining:
            if sid in student_topics:
                ts = student_topics[sid]
                clusters.append({
                    "cluster_name": f"待关注学生-{sid}",
                    "student_count": 1,
                    "shared_weaknesses": [{"topic": t, "student_count": 1} for t in ts],
                    "student_ids": [sid],
                })

        return clusters

    # ------------------------------------------------------------------
    # Prerequisite Tracing
    # ------------------------------------------------------------------

    async def prerequisite_trace(self, concept: str, knowledge_graph_data: Optional[dict] = None) -> list[str]:
        """Trace prerequisite chain for a concept using a knowledge graph.

        If ``knowledge_graph_data`` is provided with ``nodes`` and ``edges``,
        performs a BFS backward from the target concept through prerequisite
        edges to discover the full prerequisite chain.

        Otherwise, falls back to an LLM call that lists prerequisites for the
        given concept in logical teaching order.

        Returns an ordered list of prerequisite concept names (closest to target first).
        """
        if knowledge_graph_data and knowledge_graph_data.get("nodes") and knowledge_graph_data.get("edges"):
            return self._bfs_prerequisites(knowledge_graph_data, concept)
        return await self._llm_prerequisites(concept)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _fetch_student_errors(self, student_id: int, subject_id: int) -> list[dict]:
        """Fetch error records for a specific student+subject from score_details."""
        async for db in get_db():
            stmt = text("""
                SELECT sd.topic_tag, sd.is_correct, sd.error_pattern, sd.question_number
                FROM score_details sd
                JOIN scores s ON sd.score_id = s.id
                WHERE s.student_id = :sid AND s.subject_id = :subid AND sd.is_correct = false
                ORDER BY s.exam_date DESC
            """)
            result = await db.execute(stmt, {"sid": student_id, "subid": subject_id})
            rows = result.fetchall()
            return [
                {
                    "topic_tag": r.topic_tag,
                    "is_correct": r.is_correct,
                    "error_pattern": r.error_pattern,
                    "question_number": r.question_number,
                }
                for r in rows
            ]
        return []

    async def _generate_focus_suggestion(self, topic_info: dict) -> str:
        """Use LLM to generate a concise learning-focus suggestion for a weak topic."""
        prompt = (
            f"学生在以下知识点表现薄弱：\n"
            f"- 知识点：{topic_info['topic']}\n"
            f"- 错误率：{topic_info['error_rate']:.0%}\n"
            f"- 常见错误模式：{topic_info['common_errors']}\n\n"
            f"请用一句话（不超过50字）给出针对性的学习建议，重点放在这个知识点的核心概念复习上。"
        )
        try:
            resp = await self.client.chat.completions.create(
                model=settings.deepseek_chat_model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.5,
                max_tokens=120,
            )
            content = resp.choices[0].message.content
            return content.strip() if content else ""
        except Exception:
            return f"建议重点复习「{topic_info['topic']}」相关概念，加强练习。\n常见错误：{', '.join(p['pattern'] for p in topic_info['common_errors'])}"

    def _bfs_prerequisites(self, kg_data: dict, target: str) -> list[str]:
        """BFS backward from target concept through prerequisite edges.

        Expects kg_data with:
          nodes: list of {"id": str, "label": str}
          edges: list of {"source": str, "target": str, "type": str}
        Prerequisite edges are identified by type containing "prereq" or "requires".
        """
        nodes = kg_data.get("nodes", [])
        edges = kg_data.get("edges", [])

        # Build adjacency: target -> list of sources that are prerequisites
        prereq_map: dict[str, list[str]] = defaultdict(list)
        for e in edges:
            src = e.get("source", "")
            tgt = e.get("target", "")
            etype = e.get("type", "").lower()
            if "prereq" in etype or "requires" in etype:
                # source is the prerequisite, target depends on source
                prereq_map[tgt].append(src)

        # Build node id -> label lookup
        id_to_label: dict[str, str] = {}
        for n in nodes:
            nid = n.get("id", "")
            id_to_label[nid] = n.get("label", nid)

        # BFS from target backward
        visited: set[str] = set()
        queue: list[str] = [target]
        prerequisites: list[str] = []

        while queue:
            current = queue.pop(0)
            for prereq in prereq_map.get(current, []):
                if prereq not in visited:
                    visited.add(prereq)
                    label = id_to_label.get(prereq, prereq)
                    prerequisites.append(label)
                    queue.append(prereq)

        # Also try Neo4j if no prereq edges found from dict
        if not prerequisites:
            try:
                cypher = """
                    MATCH (c:Concept {name: $concept})-[r:PREREQUISITE_OF|REQUIRES*1..5]->(prereq:Concept)
                    RETURN prereq.name AS name
                    ORDER BY length(r) ASC
                """
                records = neo4j_manager.query(cypher, {"concept": target})
                for rec in records:
                    name = rec.get("name", "")
                    if name and name not in visited:
                        visited.add(name)
                        prerequisites.append(name)
            except Exception:
                pass  # Neo4j fallback is best-effort

        return prerequisites

    async def _llm_prerequisites(self, concept: str) -> list[str]:
        """Fallback: ask LLM to list prerequisites for a concept."""
        prompt = (
            f"请列出学习「{concept}」之前通常需要掌握的 3-8 个前置概念，"
            f"按学习顺序从基础到进阶排列。每行一个概念，只输出概念名称，不要编号不要解释。"
        )
        try:
            resp = await self.client.chat.completions.create(
                model=settings.deepseek_chat_model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3,
                max_tokens=300,
            )
            content = resp.choices[0].message.content
            if content:
                lines = [line.strip() for line in content.splitlines() if line.strip()]
                # Filter out numbered prefixes and empty lines
                cleaned: list[str] = []
                for line in lines:
                    # Remove leading digits, dots, dashes
                    import re
                    line = re.sub(r'^[\d\.\-\、\*\s]+', '', line).strip()
                    if line and len(line) < 80:
                        cleaned.append(line)
                return cleaned
        except Exception:
            pass
        return []
