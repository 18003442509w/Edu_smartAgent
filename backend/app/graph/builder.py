"""KnowledgeGraphBuilder — builds the Neo4j knowledge graph from PostgreSQL data.

Supports full rebuild and incremental (delta) updates.  Each build phase is
idempotent (uses MERGE) so it is safe to re-run.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import async_session_factory
from app.core.neo4j_client import neo4j_manager
from app.graph.schema import KnowledgeGraphSchema
from app.graph.queries import CypherQueries
from app.models.user import User, UserRole, Subject, ClassEnrollment
from app.models.score import Score, ScoreDetail
from app.models.note import Note

logger = logging.getLogger(__name__)


@dataclass
class GraphBuildStats:
    """Statistics collected during a graph build."""
    subjects_created: int = 0
    chapters_created: int = 0
    knowledge_points_created: int = 0
    students_created: int = 0
    notes_created: int = 0
    error_patterns_created: int = 0
    relationships_created: int = 0
    errors: List[str] = field(default_factory=list)
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None


class KnowledgeGraphBuilder:
    """Orchestrates building and maintaining the Neo4j educational knowledge graph.

    Usage::

        builder = KnowledgeGraphBuilder()
        stats = await builder.build_full()
        # Or for incremental updates:
        stats = await builder.build_incremental(since=last_run)
    """

    def __init__(self) -> None:
        self.schema = KnowledgeGraphSchema()
        self.queries = CypherQueries()

    # ── Public API ──────────────────────────────────────────────────────────

    async def build_full(self) -> GraphBuildStats:
        """Rebuild the entire knowledge graph from scratch.

        This clears the existing graph and re-imports all data.
        """
        stats = GraphBuildStats(started_at=datetime.now(timezone.utc))
        logger.info("Starting full knowledge graph build …")

        try:
            neo4j_manager.query(*self.queries.clear_graph())
            logger.info("Graph cleared.")

            await self._ensure_indexes_and_constraints()

            async with async_session_factory() as db:
                await self._build_subjects(db, stats)
                await self._build_students(db, stats)
                await self._build_notes(db, stats)
                await self._build_mastery_from_scores(db, stats)
                await self._build_error_patterns(db, stats)

            stats.finished_at = datetime.now(timezone.utc)
            duration = (stats.finished_at - stats.started_at).total_seconds()
            logger.info(
                "Full build complete in %.1f s — %s",
                duration,
                self._summarize(stats),
            )
        except Exception as exc:
            logger.exception("Full graph build failed: %s", exc)
            stats.errors.append(str(exc))

        return stats

    async def build_incremental(self, since: datetime) -> GraphBuildStats:
        """Apply incremental updates for records modified after *since*."""
        stats = GraphBuildStats(started_at=datetime.now(timezone.utc))
        logger.info("Starting incremental graph build since %s …", since)

        try:
            async with async_session_factory() as db:
                await self._upsert_subjects_since(db, since, stats)
                await self._upsert_students_since(db, since, stats)
                await self._upsert_notes_since(db, since, stats)
                await self._upsert_scores_since(db, since, stats)
                # Error patterns always recompute for affected students
                await self._build_error_patterns(db, stats)

            stats.finished_at = datetime.now(timezone.utc)
            logger.info("Incremental build complete — %s", self._summarize(stats))
        except Exception as exc:
            logger.exception("Incremental build failed: %s", exc)
            stats.errors.append(str(exc))

        return stats

    # ── Index & constraint helpers ──────────────────────────────────────────

    async def _ensure_indexes_and_constraints(self) -> None:
        """Create all required Neo4j indexes and uniqueness constraints."""
        for cypher, params in self.queries.create_constraints():
            neo4j_manager.query(cypher, params)
        for cypher, params in self.queries.create_indexes():
            neo4j_manager.query(cypher, params)
        logger.info("Indexes and constraints ensured.")

    # ── Subject / Chapter / KnowledgePoint hierarchy ────────────────────────

    async def _build_subjects(self, db: AsyncSession, stats: GraphBuildStats) -> None:
        """Import subjects and their default chapter hierarchies."""
        result = await db.execute(
            select(Subject).where(Subject.code.in_(self.schema.SUBJECT_HIERARCHY.keys()))
        )
        subjects = result.scalars().all()

        for subj in subjects:
            self._upsert_subject_node(subj)
            stats.subjects_created += 1

            chapters = self.schema.SUBJECT_HIERARCHY.get(subj.name, [])
            for idx, chapter_name in enumerate(chapters):
                chapter_id = f"ch_{subj.id}_{idx}"
                chapter_props = {
                    "id": chapter_id,
                    "name": chapter_name,
                    "order": idx,
                    "subject_id": subj.id,
                }
                neo4j_manager.query(*self.queries.create_node("Chapter", chapter_props))
                neo4j_manager.query(*self.queries.create_relationship(
                    "Subject", subj.id, "Chapter", chapter_id, "CONTAINS",
                    {"order": idx, "weight": 1.0},
                ))
                stats.chapters_created += 1
                stats.relationships_created += 1

                # Create placeholder knowledge points for each chapter
                for kp_idx, kp_name in enumerate(self._default_kps_for_chapter(subj.name, chapter_name)):
                    kp_id = f"kp_{subj.id}_{idx}_{kp_idx}"
                    kp_props = {
                        "id": kp_id,
                        "name": kp_name,
                        "description": f"{subj.name} - {chapter_name} - {kp_name}",
                        "difficulty": "intermediate",
                        "subject_id": subj.id,
                        "chapter_id": chapter_id,
                        "bloom_level": "understand",
                        "embedding": None,
                        "order": kp_idx,
                    }
                    neo4j_manager.query(*self.queries.create_node("KnowledgePoint", kp_props))
                    neo4j_manager.query(*self.queries.create_relationship(
                        "Chapter", chapter_id, "KnowledgePoint", kp_id, "CONTAINS",
                        {"order": kp_idx, "weight": 1.0},
                    ))
                    stats.knowledge_points_created += 1
                    stats.relationships_created += 1

    async def _upsert_subjects_since(
        self, db: AsyncSession, since: datetime, stats: GraphBuildStats
    ) -> None:
        """Incremental subject upsert (handles new/modified subjects)."""
        result = await db.execute(
            select(Subject).where(Subject.updated_at >= since)  # type: ignore[attr-defined]
        )
        for subj in result.scalars().all():
            self._upsert_subject_node(subj)
            stats.subjects_created += 1

    def _upsert_subject_node(self, subj: Subject) -> None:
        props = {
            "id": subj.id,
            "name": subj.name,
            "code": subj.code,
            "category": subj.category,
        }
        neo4j_manager.query(*self.queries.create_node("Subject", props))

    # ── Student nodes ──────────────────────────────────────────────────────

    async def _build_students(self, db: AsyncSession, stats: GraphBuildStats) -> None:
        """Create Student nodes and STUDIES relationships."""
        result = await db.execute(
            select(User).where(User.role == UserRole.student, User.is_deleted == False)
        )
        students = result.scalars().all()

        for stu in students:
            self._upsert_student_node(stu, db, stats)

    async def _upsert_students_since(
        self, db: AsyncSession, since: datetime, stats: GraphBuildStats
    ) -> None:
        """Incremental student upsert."""
        result = await db.execute(
            select(User).where(
                User.role == UserRole.student,
                User.is_deleted == False,
                User.updated_at >= since,
            )
        )
        for stu in result.scalars().all():
            self._upsert_student_node(stu, db, stats)

    def _upsert_student_node(
        self, stu: User, db: AsyncSession, stats: GraphBuildStats
    ) -> None:
        """Create/update a single Student node and link to enrolled subjects."""
        # Determine class_id from enrollment
        class_id: Optional[int] = None
        # We need to run a sync-friendly lookup; defer to caller's session.
        enrollment_result = None
        # We cannot do async inside a sync method; instead use the already-loaded
        # enrollments relationship.
        if stu.enrollments:
            class_id = stu.enrollments[0].class_id if stu.enrollments else None

        props = {
            "id": stu.id,
            "name": stu.real_name,
            "grade": 0,  # Will be populated from class in a real scenario
            "class_id": class_id,
        }
        neo4j_manager.query(*self.queries.create_node("Student", props))
        stats.students_created += 1

        # Link to subjects via scores (deferred to mastery step)

    # ── Notes ───────────────────────────────────────────────────────────────

    async def _build_notes(self, db: AsyncSession, stats: GraphBuildStats) -> None:
        """Import all notes as Note nodes."""
        result = await db.execute(select(Note))
        notes = result.scalars().all()
        for note in notes:
            self._upsert_note_node(note)
            stats.notes_created += 1

    async def _upsert_notes_since(
        self, db: AsyncSession, since: datetime, stats: GraphBuildStats
    ) -> None:
        result = await db.execute(
            select(Note).where(Note.updated_at >= since)
        )
        for note in result.scalars().all():
            self._upsert_note_node(note)
            stats.notes_created += 1

    def _upsert_note_node(self, note: Note) -> None:
        props = {
            "id": note.id,
            "title": note.title,
            "created_by": note.user_id,
            "subject_id": note.subject_id,
            "tags": note.tags or [],
            "embedding": None,  # Embeddings updated separately
        }
        neo4j_manager.query(*self.queries.create_node("Note", props))

    # ── Mastery from scores ────────────────────────────────────────────────

    async def _build_mastery_from_scores(
        self, db: AsyncSession, stats: GraphBuildStats
    ) -> None:
        """Derive mastery edges from Score and ScoreDetail records."""
        result = await db.execute(
            select(Score).options(
                select(Score).joinedload(Score.details)  # type: ignore[arg-type]
            )
        )
        scores = result.unique().scalars().all()

        # Group by (student_id, subject_id) and compute per-KP accuracy
        mastery_map: Dict[tuple, Dict[str, List[float]]] = {}
        for sc in scores:
            key = (sc.student_id, sc.subject_id)
            if key not in mastery_map:
                mastery_map[key] = {}
            for detail in sc.details:
                tag = detail.topic_tag or f"unknown_{detail.question_number}"
                mastery_map[key].setdefault(tag, []).append(
                    1.0 if detail.is_correct else 0.0
                )

        for (student_id, subject_id), tag_scores in mastery_map.items():
            for tag, correct_list in tag_scores.items():
                avg_score = sum(correct_list) / len(correct_list) if correct_list else 0.0
                kp_id = f"kp_by_tag_{subject_id}_{tag}"
                neo4j_manager.query(*self.queries.set_mastery(
                    student_id, kp_id, avg_score
                ))
                stats.relationships_created += 1

    async def _upsert_scores_since(
        self, db: AsyncSession, since: datetime, stats: GraphBuildStats
    ) -> None:
        """Recompute mastery only for scores updated since the given time."""
        result = await db.execute(
            select(Score)
            .where(Score.updated_at >= since)
            .options(select(Score).joinedload(Score.details))  # type: ignore[arg-type]
        )
        scores = result.unique().scalars().all()
        for sc in scores:
            for detail in sc.details:
                tag = detail.topic_tag or f"unknown_{detail.question_number}"
                kp_id = f"kp_by_tag_{sc.subject_id}_{tag}"
                # Simplified: recalculate average from all details of this score
                correct = 1.0 if detail.is_correct else 0.0
                neo4j_manager.query(*self.queries.set_mastery(
                    sc.student_id, kp_id, correct
                ))
                stats.relationships_created += 1

    # ── Error patterns ──────────────────────────────────────────────────────

    async def _build_error_patterns(
        self, db: AsyncSession, stats: GraphBuildStats
    ) -> None:
        """Detect and persist error patterns from ScoreDetail records."""
        result = await db.execute(
            select(ScoreDetail).where(
                ScoreDetail.is_correct == False,
                ScoreDetail.error_pattern.isnot(None),
            )
        )
        details = result.scalars().all()

        pattern_idx = 0
        seen_patterns: Dict[str, str] = {}  # pattern_name -> ep_id

        for detail in details:
            ep_name = detail.error_pattern or "unspecified_error"
            topic = detail.topic_tag or "unknown"

            if ep_name not in seen_patterns:
                ep_id = f"ep_{pattern_idx}"
                pattern_idx += 1
                seen_patterns[ep_name] = ep_id
                ep_props = {
                    "id": ep_id,
                    "kp_id": f"kp_by_tag_{topic}",
                    "pattern_name": ep_name,
                    "description": f"Error pattern: {ep_name} in topic {topic}",
                    "frequency": 1,
                    "examples": [detail.student_answer or ""],
                }
                neo4j_manager.query(*self.queries.create_node("ErrorPattern", ep_props))
                stats.error_patterns_created += 1
            else:
                ep_id = seen_patterns[ep_name]
                # Increment frequency
                neo4j_manager.query(
                    "MATCH (ep:ErrorPattern {id: $ep_id}) "
                    "SET ep.frequency = COALESCE(ep.frequency, 0) + 1, "
                    "ep.examples = COALESCE(ep.examples, []) + [$example]",
                    {"ep_id": ep_id, "example": detail.student_answer or ""},
                )

            # Link to KnowledgePoint
            kp_id = f"kp_by_tag_{topic}"
            neo4j_manager.query(*self.queries.create_relationship(
                "ErrorPattern", ep_id, "KnowledgePoint", kp_id, "BELONGS_TO",
                {"diagnostic_weight": 1.0},
            ))

            # Link student to error pattern (student_id comes from score)
            # We need the parent score to get student_id
            score_result = await db.execute(
                select(Score).where(Score.id == detail.score_id)
            )
            score = score_result.scalar_one_or_none()
            if score:
                neo4j_manager.query(*self.queries.create_relationship(
                    "Student", score.student_id, "ErrorPattern", ep_id,
                    "HAS_ERROR_PATTERN",
                    {"occurrence_count": 1, "first_seen": "timestamp()", "last_seen": "timestamp()"},
                ))
                stats.relationships_created += 1

    # ── Prerequisite chain builder ──────────────────────────────────────────

    def build_prerequisite_chain(
        self,
        kps: List[Dict[str, Any]],
    ) -> None:
        """Create PREREQUISITE relationships between knowledge points.

        *kps* is a list of dicts with keys: id, prerequisites (list of kp_ids),
        strength, required_mastery.
        """
        for kp in kps:
            for prereq_id in kp.get("prerequisites", []):
                neo4j_manager.query(*self.queries.create_relationship(
                    "KnowledgePoint", kp["id"],
                    "KnowledgePoint", prereq_id,
                    "PREREQUISITE",
                    {
                        "strength": kp.get("strength", 0.8),
                        "required_mastery": kp.get("required_mastery", 0.7),
                    },
                ))

    # ── Embedding update ────────────────────────────────────────────────────

    def update_kp_embeddings(self, embeddings: Dict[str, List[float]]) -> None:
        """Batch-update knowledge-point embeddings.

        *embeddings* is a mapping of kp_id -> embedding vector.
        """
        for kp_id, vec in embeddings.items():
            neo4j_manager.query(
                "MATCH (kp:KnowledgePoint {id: $kp_id}) "
                "SET kp.embedding = $embedding "
                "RETURN kp",
                {"kp_id": kp_id, "embedding": vec},
            )

    def update_note_embeddings(self, embeddings: Dict[int, List[float]]) -> None:
        """Batch-update note embeddings.

        *embeddings* is a mapping of note_id (int) -> embedding vector.
        """
        for note_id, vec in embeddings.items():
            neo4j_manager.query(
                "MATCH (n:Note {id: $note_id}) "
                "SET n.embedding = $embedding "
                "RETURN n",
                {"note_id": note_id, "embedding": vec},
            )

    # ── Helpers ─────────────────────────────────────────────────────────────

    @staticmethod
    def _default_kps_for_chapter(subject_name: str, chapter_name: str) -> List[str]:
        """Return default knowledge point names for a given subject/chapter.

        In production this would come from a curriculum database; here we
        provide sensible defaults for the demo subjects.
        """
        mapping: Dict[str, Dict[str, List[str]]] = {
            "数学": {
                "代数": ["代数式", "方程与不等式", "函数概念", "数列"],
                "几何": ["平面几何基础", "三角形", "圆", "立体几何"],
                "统计与概率": ["数据收集与描述", "概率初步", "统计推断"],
                "函数与分析": ["一次函数", "二次函数", "指数与对数", "三角函数"],
                "数与运算": ["实数", "整式运算", "分式运算", "根式运算"],
            },
            "语文": {
                "基础知识": ["字音字形", "词语运用", "病句修改", "修辞手法"],
                "阅读理解": ["现代文阅读", "文言文阅读", "诗歌鉴赏", "名著导读"],
                "写作表达": ["记叙文写作", "议论文写作", "说明文写作", "应用文写作"],
                "古诗文": ["唐诗鉴赏", "宋词鉴赏", "古文选读", "名句默写"],
                "语言运用": ["口语交际", "综合性学习", "信息提取"],
            },
            "英语": {
                "词汇": ["核心词汇", "词根词缀", "短语搭配"],
                "语法": ["时态语态", "从句结构", "非谓语动词", "虚拟语气"],
                "阅读理解": ["主旨大意", "细节理解", "推理判断", "词义猜测"],
                "听力": ["短对话理解", "长对话理解", "独白理解"],
                "写作": ["应用文写作", "读后续写", "概要写作"],
                "口语": ["情景对话", "话题表达", "朗读"],
            },
        }
        default_kps = ["基础概念", "核心方法", "典型应用", "易错辨析"]
        return mapping.get(subject_name, {}).get(chapter_name, default_kps)

    @staticmethod
    def _summarize(stats: GraphBuildStats) -> str:
        """Return a human-readable summary of build stats."""
        parts = [
            f"subjects={stats.subjects_created}",
            f"chapters={stats.chapters_created}",
            f"kps={stats.knowledge_points_created}",
            f"students={stats.students_created}",
            f"notes={stats.notes_created}",
            f"error_patterns={stats.error_patterns_created}",
            f"relationships={stats.relationships_created}",
        ]
        if stats.errors:
            parts.append(f"errors={len(stats.errors)}")
        return ", ".join(parts)
