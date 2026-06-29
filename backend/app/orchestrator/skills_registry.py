"""Skills Registry — manages the skills_registry.yaml contract between the
Meta-Orchestrator and sub-agents (Teaching, Notetaking, Analytics).

The registry is the single source of truth for:
  - which skills exist
  - which agent owns each skill
  - what capabilities each skill provides
  - what intents each skill can satisfy
  - parameter schemas for structured invocation

Internal inverted indexes enable O(1) lookups by capability and intent.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Any

import yaml

from app.core.config import settings

logger = logging.getLogger(__name__)

# Lightweight agent-info type used by the backward-compat async API.
from collections import namedtuple as _namedtuple
_AgentInfo = _namedtuple("_AgentInfo", ["agent_id", "agent_name", "domain", "skills"])

# ---------------------------------------------------------------------------
# Default skill definitions shipped with the system (bootstrapping)
# ---------------------------------------------------------------------------

DEFAULT_SKILLS: list[dict[str, Any]] = [
    # ── Teaching Agent ────────────────────────────────────────────────
    {
        "skill_id": "knowledge_diagnosis",
        "name": "知识点诊断",
        "description": (
            "对学生当前知识掌握情况进行多维度诊断，识别知识薄弱点、"
            "概念误解和认知盲区，生成诊断报告与可视化知识图谱。"
        ),
        "agent_id": "teaching-agent",
        "capabilities": [
            "knowledge_assessment",
            "gap_detection",
            "diagnostic_reasoning",
            "knowledge_graph_generation",
        ],
        "intents": ["diagnose_knowledge", "assess_student", "identify_gaps"],
        "params_schema": {
            "type": "object",
            "properties": {
                "student_id": {"type": "string", "description": "学生唯一标识"},
                "subject": {"type": "string", "description": "学科名称"},
                "scope": {
                    "type": "string",
                    "enum": ["chapter", "unit", "semester", "full"],
                    "description": "诊断范围",
                },
                "depth": {
                    "type": "string",
                    "enum": ["basic", "standard", "deep"],
                    "default": "standard",
                },
            },
            "required": ["student_id", "subject"],
        },
        "priority": 10,
        "enabled": True,
        "timeout_sec": 30,
        "retry_count": 2,
        "tags": ["diagnosis", "teaching", "assessment"],
    },
    {
        "skill_id": "adaptive_tutoring",
        "name": "自适应辅导",
        "description": (
            "基于学生当前水平和学习风格，动态调整教学策略和内容呈现方式，"
            "提供个性化辅导会话。支持苏格拉底式提问、脚手架式引导等模式。"
        ),
        "agent_id": "teaching-agent",
        "capabilities": [
            "adaptive_instruction",
            "scaffolding",
            "socratic_dialogue",
            "personalized_content",
        ],
        "intents": ["tutor_student", "explain_concept", "guide_learning"],
        "params_schema": {
            "type": "object",
            "properties": {
                "student_id": {"type": "string"},
                "topic": {"type": "string", "description": "教学主题"},
                "style": {
                    "type": "string",
                    "enum": ["socratic", "scaffolded", "direct", "inquiry"],
                    "default": "scaffolded",
                },
                "difficulty_level": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 10,
                    "default": 5,
                },
                "session_context": {
                    "type": "object",
                    "description": "对话历史与当前上下文",
                },
            },
            "required": ["student_id", "topic"],
        },
        "priority": 9,
        "enabled": True,
        "timeout_sec": 60,
        "retry_count": 1,
        "tags": ["tutoring", "teaching", "adaptive"],
    },
    {
        "skill_id": "exercise_generation",
        "name": "习题生成",
        "description": (
            "根据知识点、难度等级和题型要求自动生成高质量习题，"
            "支持选择题、填空题、解答题等多种题型，并提供详细解析。"
        ),
        "agent_id": "teaching-agent",
        "capabilities": [
            "question_generation",
            "difficulty_calibration",
            "answer_verification",
            "explanation_generation",
        ],
        "intents": ["generate_exercises", "create_quiz", "practice_problems"],
        "params_schema": {
            "type": "object",
            "properties": {
                "knowledge_points": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "目标知识点列表",
                },
                "question_types": {
                    "type": "array",
                    "items": {
                        "type": "string",
                        "enum": [
                            "multiple_choice",
                            "fill_blank",
                            "short_answer",
                            "essay",
                            "true_false",
                            "matching",
                        ],
                    },
                    "default": ["multiple_choice"],
                },
                "count": {"type": "integer", "minimum": 1, "maximum": 50, "default": 5},
                "difficulty_range": {
                    "type": "object",
                    "properties": {
                        "min": {"type": "integer", "minimum": 1, "maximum": 10},
                        "max": {"type": "integer", "minimum": 1, "maximum": 10},
                    },
                    "default": {"min": 3, "max": 7},
                },
                "include_explanations": {"type": "boolean", "default": True},
            },
            "required": ["knowledge_points"],
        },
        "priority": 8,
        "enabled": True,
        "timeout_sec": 45,
        "retry_count": 2,
        "tags": ["exercises", "generation", "teaching"],
    },
    {
        "skill_id": "learning_path_planning",
        "name": "学习路径规划",
        "description": (
            "基于学生当前水平、学习目标和时间约束，规划个性化学习路径，"
            "推荐学习资源、安排学习顺序并预估完成时间。"
        ),
        "agent_id": "teaching-agent",
        "capabilities": [
            "curriculum_planning",
            "resource_recommendation",
            "progress_tracking",
            "path_optimization",
        ],
        "intents": ["plan_learning_path", "recommend_resources", "set_goals"],
        "params_schema": {
            "type": "object",
            "properties": {
                "student_id": {"type": "string"},
                "target_goals": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "学习目标描述列表",
                },
                "timeframe_days": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 365,
                    "default": 30,
                },
                "preferred_styles": {
                    "type": "array",
                    "items": {"type": "string"},
                    "default": ["visual", "interactive"],
                },
                "constraints": {
                    "type": "object",
                    "description": "时间、资源等约束条件",
                },
            },
            "required": ["student_id", "target_goals"],
        },
        "priority": 8,
        "enabled": True,
        "timeout_sec": 30,
        "retry_count": 1,
        "tags": ["planning", "learning_path", "teaching"],
    },
    # ── Notetaking Agent ──────────────────────────────────────────────
    {
        "skill_id": "doc_parsing",
        "name": "文档解析",
        "description": (
            "解析多种格式的教育文档（PDF、PPT、Word、Markdown），提取结构化内容，"
            "识别标题层级、表格、公式、图表等元素。"
        ),
        "agent_id": "notetaking-agent",
        "capabilities": [
            "document_parsing",
            "structure_extraction",
            "multimodal_content",
            "format_conversion",
        ],
        "intents": ["parse_document", "extract_content", "convert_format"],
        "params_schema": {
            "type": "object",
            "properties": {
                "document_url": {"type": "string", "format": "uri"},
                "document_type": {
                    "type": "string",
                    "enum": ["pdf", "pptx", "docx", "markdown", "txt", "html"],
                },
                "extract_options": {
                    "type": "object",
                    "properties": {
                        "tables": {"type": "boolean", "default": True},
                        "formulas": {"type": "boolean", "default": True},
                        "images": {"type": "boolean", "default": True},
                        "metadata": {"type": "boolean", "default": True},
                    },
                },
                "language": {"type": "string", "default": "zh"},
            },
            "required": ["document_url"],
        },
        "priority": 9,
        "enabled": True,
        "timeout_sec": 60,
        "retry_count": 2,
        "tags": ["parsing", "documents", "notetaking"],
    },
    {
        "skill_id": "note_structuring",
        "name": "笔记结构化",
        "description": (
            "将原始笔记内容或文档提取结果组织为结构化笔记，自动生成大纲、"
            "提取关键概念、建立概念间关联，支持多种笔记模板。"
        ),
        "agent_id": "notetaking-agent",
        "capabilities": [
            "note_organization",
            "outline_generation",
            "concept_linking",
            "template_application",
        ],
        "intents": ["structure_notes", "organize_content", "create_outline"],
        "params_schema": {
            "type": "object",
            "properties": {
                "content": {"type": "string", "description": "原始笔记内容"},
                "template": {
                    "type": "string",
                    "enum": [
                        "cornell",
                        "outline",
                        "mind_map",
                        "concept_map",
                        "summary",
                        "qa_format",
                    ],
                    "default": "outline",
                },
                "subject": {"type": "string"},
                "extract_keywords": {"type": "boolean", "default": True},
                "max_depth": {"type": "integer", "minimum": 1, "maximum": 5, "default": 3},
            },
            "required": ["content"],
        },
        "priority": 8,
        "enabled": True,
        "timeout_sec": 30,
        "retry_count": 1,
        "tags": ["structuring", "notes", "organization"],
    },
    {
        "skill_id": "review_generation",
        "name": "复习资料生成",
        "description": (
            "基于结构化笔记和知识点关联，自动生成复习资料，包括知识点总结、"
            "思维导图、记忆卡片、模拟测试等。"
        ),
        "agent_id": "notetaking-agent",
        "capabilities": [
            "summary_generation",
            "flashcard_creation",
            "mindmap_generation",
            "quiz_generation",
        ],
        "intents": ["generate_review", "create_flashcards", "summarize_notes"],
        "params_schema": {
            "type": "object",
            "properties": {
                "note_ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "笔记ID列表",
                },
                "review_types": {
                    "type": "array",
                    "items": {
                        "type": "string",
                        "enum": ["summary", "mindmap", "flashcards", "quiz", "cheatsheet"],
                    },
                    "default": ["summary", "flashcards"],
                },
                "focus_areas": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "重点关注的领域",
                },
                "language": {"type": "string", "default": "zh"},
            },
            "required": ["note_ids"],
        },
        "priority": 7,
        "enabled": True,
        "timeout_sec": 45,
        "retry_count": 1,
        "tags": ["review", "generation", "notes"],
    },
    {
        "skill_id": "knowledge_retrieval",
        "name": "知识检索",
        "description": (
            "从笔记库、知识图谱和外部资源中检索相关知识，支持语义搜索、"
            "关键词搜索和混合检索，返回排序后的相关结果。"
        ),
        "agent_id": "notetaking-agent",
        "capabilities": [
            "semantic_search",
            "keyword_search",
            "hybrid_retrieval",
            "cross_referencing",
        ],
        "intents": ["search_knowledge", "find_related", "retrieve_notes"],
        "params_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "检索查询"},
                "search_type": {
                    "type": "string",
                    "enum": ["semantic", "keyword", "hybrid"],
                    "default": "hybrid",
                },
                "top_k": {"type": "integer", "minimum": 1, "maximum": 100, "default": 10},
                "filters": {
                    "type": "object",
                    "description": "按学科、日期、标签等过滤",
                },
                "include_graph": {"type": "boolean", "default": True},
            },
            "required": ["query"],
        },
        "priority": 9,
        "enabled": True,
        "timeout_sec": 15,
        "retry_count": 3,
        "tags": ["retrieval", "search", "knowledge"],
    },
    # ── Analytics Agent ───────────────────────────────────────────────
    {
        "skill_id": "performance_analysis",
        "name": "学情分析",
        "description": (
            "对学生的学习行为、成绩数据和参与度进行综合分析，"
            "生成多维度学情报告，追踪学习进展与趋势。"
        ),
        "agent_id": "analytics-agent",
        "capabilities": [
            "performance_metrics",
            "trend_analysis",
            "comparative_analysis",
            "behavioral_analytics",
        ],
        "intents": ["analyze_performance", "track_progress", "evaluate_student"],
        "params_schema": {
            "type": "object",
            "properties": {
                "student_id": {"type": "string"},
                "time_range": {
                    "type": "object",
                    "properties": {
                        "start": {"type": "string", "format": "date"},
                        "end": {"type": "string", "format": "date"},
                    },
                },
                "metrics": {
                    "type": "array",
                    "items": {
                        "type": "string",
                        "enum": [
                            "score_trend",
                            "time_on_task",
                            "completion_rate",
                            "accuracy",
                            "engagement",
                            "progress_velocity",
                        ],
                    },
                    "default": ["score_trend", "accuracy", "progress_velocity"],
                },
                "benchmark_group": {"type": "string", "description": "对比参照组"},
            },
            "required": ["student_id"],
        },
        "priority": 9,
        "enabled": True,
        "timeout_sec": 30,
        "retry_count": 1,
        "tags": ["analytics", "performance", "assessment"],
    },
    {
        "skill_id": "weakness_detection",
        "name": "薄弱点检测",
        "description": (
            "基于多维数据自动识别学生的知识薄弱点和技能短板，"
            "分析错误模式，定位根本原因并给出改进建议。"
        ),
        "agent_id": "analytics-agent",
        "capabilities": [
            "weakness_identification",
            "error_pattern_analysis",
            "root_cause_analysis",
            "remedial_recommendation",
        ],
        "intents": ["detect_weaknesses", "analyze_errors", "identify_gaps"],
        "params_schema": {
            "type": "object",
            "properties": {
                "student_id": {"type": "string"},
                "subject": {"type": "string"},
                "analysis_depth": {
                    "type": "string",
                    "enum": ["quick", "standard", "comprehensive"],
                    "default": "standard",
                },
                "include_recommendations": {"type": "boolean", "default": True},
                "min_confidence": {
                    "type": "number",
                    "minimum": 0.0,
                    "maximum": 1.0,
                    "default": 0.6,
                },
            },
            "required": ["student_id"],
        },
        "priority": 8,
        "enabled": True,
        "timeout_sec": 30,
        "retry_count": 1,
        "tags": ["weakness", "detection", "analytics"],
    },
    {
        "skill_id": "growth_reporting",
        "name": "成长报告",
        "description": (
            "生成学生阶段性成长报告，包含学习里程回顾、能力雷达图、"
            "进步亮点、待提升领域和个性化发展建议。"
        ),
        "agent_id": "analytics-agent",
        "capabilities": [
            "report_generation",
            "growth_visualization",
            "milestone_tracking",
            "personalized_feedback",
        ],
        "intents": ["generate_report", "track_growth", "visualize_progress"],
        "params_schema": {
            "type": "object",
            "properties": {
                "student_id": {"type": "string"},
                "report_type": {
                    "type": "string",
                    "enum": ["weekly", "monthly", "semester", "annual", "custom"],
                    "default": "monthly",
                },
                "time_range": {
                    "type": "object",
                    "properties": {
                        "start": {"type": "string", "format": "date"},
                        "end": {"type": "string", "format": "date"},
                    },
                },
                "sections": {
                    "type": "array",
                    "items": {
                        "type": "string",
                        "enum": [
                            "overview",
                            "academic_performance",
                            "skill_radar",
                            "highlights",
                            "improvements",
                            "recommendations",
                            "goals_progress",
                        ],
                    },
                    "default": [
                        "overview",
                        "academic_performance",
                        "skill_radar",
                        "recommendations",
                    ],
                },
                "format": {
                    "type": "string",
                    "enum": ["json", "pdf", "html"],
                    "default": "json",
                },
            },
            "required": ["student_id"],
        },
        "priority": 7,
        "enabled": True,
        "timeout_sec": 45,
        "retry_count": 1,
        "tags": ["reporting", "growth", "analytics"],
    },
    {
        "skill_id": "early_warning",
        "name": "早期预警",
        "description": (
            "基于学习行为、成绩趋势和参与度等多维指标，构建预警模型，"
            "及时发现学习困难、辍学风险或心理异常信号，触发干预流程。"
        ),
        "agent_id": "analytics-agent",
        "capabilities": [
            "risk_prediction",
            "anomaly_detection",
            "alert_generation",
            "intervention_trigger",
        ],
        "intents": ["detect_risk", "trigger_alert", "predict_outcome"],
        "params_schema": {
            "type": "object",
            "properties": {
                "student_id": {"type": "string"},
                "risk_types": {
                    "type": "array",
                    "items": {
                        "type": "string",
                        "enum": [
                            "academic_decline",
                            "disengagement",
                            "dropout",
                            "emotional_distress",
                            "attendance",
                        ],
                    },
                    "default": ["academic_decline", "disengagement"],
                },
                "sensitivity": {
                    "type": "string",
                    "enum": ["low", "medium", "high"],
                    "default": "medium",
                },
                "notification_channels": {
                    "type": "array",
                    "items": {"type": "string"},
                    "default": ["dashboard"],
                },
            },
            "required": ["student_id"],
        },
        "priority": 10,
        "enabled": True,
        "timeout_sec": 20,
        "retry_count": 2,
        "tags": ["early_warning", "risk", "intervention"],
    },
]


class SkillsRegistry:
    """Central skills registry that manages the contract between the
    Meta-Orchestrator and all sub-agents.

    The registry is backed by a YAML configuration file and maintains
    in-memory inverted indexes for fast capability and intent lookups.
    """

    def __init__(
        self,
        config_path: str | None = None,
        load_defaults: bool = True,
    ) -> None:
        """Initialize the skills registry.

        Parameters
        ----------
        config_path:
            Path to the skills_registry.yaml file.  If ``None``, reads
            ``settings.skills_registry_path`` from the application config.
        load_defaults:
            When ``True`` (the default), the built-in DEFAULT_SKILLS are
            registered automatically as a bootstrap.  Set to ``False``
            when loading purely from a YAML file.
        """
        # skill_id -> skill definition dict
        self._skills: dict[str, dict[str, Any]] = {}

        # Inverted indexes for O(1) lookups
        # capability -> set of skill_ids
        self._capability_index: dict[str, set[str]] = {}
        # intent -> set of skill_ids
        self._intent_index: dict[str, set[str]] = {}

        # agent_id -> set of skill_ids (derived index, kept in sync)
        self._agent_index: dict[str, set[str]] = {}

        self._config_path: str = config_path or settings.skills_registry_path
        self._lock = asyncio.Lock()

        if load_defaults:
            self._register_defaults()

    # ------------------------------------------------------------------
    # Index management (internal)
    # ------------------------------------------------------------------

    def _update_indexes_for_skill(
        self, skill_id: str, skill_def: dict[str, Any]
    ) -> None:
        """Insert a single skill into all internal indexes."""
        for cap in skill_def.get("capabilities", []):
            self._capability_index.setdefault(cap, set()).add(skill_id)

        for intent in skill_def.get("intents", []):
            self._intent_index.setdefault(intent, set()).add(skill_id)

        agent_id: str = skill_def.get("agent_id", "unknown")
        self._agent_index.setdefault(agent_id, set()).add(skill_id)

    def _remove_from_indexes(self, skill_id: str, skill_def: dict[str, Any]) -> None:
        """Remove a single skill from all internal indexes."""
        for cap in skill_def.get("capabilities", []):
            cap_set = self._capability_index.get(cap)
            if cap_set is not None:
                cap_set.discard(skill_id)
                if not cap_set:
                    del self._capability_index[cap]

        for intent in skill_def.get("intents", []):
            intent_set = self._intent_index.get(intent)
            if intent_set is not None:
                intent_set.discard(skill_id)
                if not intent_set:
                    del self._intent_index[intent]

        agent_id: str = skill_def.get("agent_id", "unknown")
        agent_set = self._agent_index.get(agent_id)
        if agent_set is not None:
            agent_set.discard(skill_id)
            if not agent_set:
                del self._agent_index[agent_id]

    def _build_capability_index(self) -> dict[str, set[str]]:
        """Rebuild the capability -> {skill_ids} inverted index from scratch
        using all currently registered skills."""
        index: dict[str, set[str]] = {}
        for skill_id, skill_def in self._skills.items():
            for cap in skill_def.get("capabilities", []):
                index.setdefault(cap, set()).add(skill_id)
        self._capability_index = index
        return self._capability_index

    def _build_intent_index(self) -> dict[str, set[str]]:
        """Rebuild the intent -> {skill_ids} inverted index from scratch
        using all currently registered skills."""
        index: dict[str, set[str]] = {}
        for skill_id, skill_def in self._skills.items():
            for intent in skill_def.get("intents", []):
                index.setdefault(intent, set()).add(skill_id)
        self._intent_index = index
        return self._intent_index

    def _rebuild_agent_index(self) -> dict[str, set[str]]:
        """Rebuild the agent_id -> {skill_ids} index from scratch."""
        index: dict[str, set[str]] = {}
        for skill_id, skill_def in self._skills.items():
            agent_id: str = skill_def.get("agent_id", "unknown")
            index.setdefault(agent_id, set()).add(skill_id)
        self._agent_index = index
        return self._agent_index

    def _rebuild_all_indexes(self) -> None:
        """Rebuild every internal index from the current skill dictionary."""
        self._build_capability_index()
        self._build_intent_index()
        self._rebuild_agent_index()

    # ------------------------------------------------------------------
    # Loading
    # ------------------------------------------------------------------

    def load_from_yaml(self, path: str | None = None) -> int:
        """Load skill definitions from a YAML configuration file.

        Existing skills with the same ``skill_id`` are overwritten; skills
        not present in the file are left untouched.  Internal indexes are
        incrementally updated.

        Returns the number of skills loaded.
        """
        file_path = Path(path or self._config_path)
        if not file_path.exists():
            logger.warning(
                "Skills registry YAML not found at %s, skipping load",
                file_path,
            )
            return 0

        raw = file_path.read_text(encoding="utf-8")
        data = yaml.safe_load(raw)

        if data is None:
            logger.warning("Skills registry YAML at %s is empty", file_path)
            return 0

        # Support both top-level list and {"skills": [...]} formats
        if isinstance(data, list):
            skill_list = data
        elif isinstance(data, dict):
            skill_list = data.get("skills", [])
        else:
            logger.error("Unexpected YAML structure in %s: %s", file_path, type(data))
            return 0

        count = 0
        for entry in skill_list:
            if not isinstance(entry, dict):
                logger.warning("Skipping non-dict entry in skills YAML: %s", entry)
                continue
            skill_id = entry.get("skill_id")
            if not skill_id:
                logger.warning("Skipping entry without skill_id: %s", entry)
                continue
            self.register(skill_id, dict(entry))
            count += 1

        logger.info(
            "Loaded %d skill(s) from %s (total skills: %d)",
            count,
            file_path,
            len(self._skills),
        )
        return count

    async def load_from_yaml_async(self, path: str | None = None) -> int:
        """Async wrapper around :meth:`load_from_yaml` that runs the blocking
        I/O in a thread executor so callers do not block the event loop."""
        async with self._lock:
            return await asyncio.to_thread(self.load_from_yaml, path)

    # ------------------------------------------------------------------
    # Registration
    # ------------------------------------------------------------------

    def _register_defaults(self) -> None:
        """Register the built-in default skills for teaching, notetaking,
        and analytics agents.  Safe to call multiple times; existing
        entries with the same ``skill_id`` are overwritten."""
        for skill_def in DEFAULT_SKILLS:
            self.register(skill_def["skill_id"], skill_def)
        logger.info(
            "Registered %d default skill(s) across %d agent(s)",
            len(DEFAULT_SKILLS),
            len(self._agent_index),
        )

    def register(self, skill_id: str, skill_def: dict[str, Any]) -> None:
        """Register (or update) a single skill definition.

        Required fields in *skill_def*:
          - ``skill_id`` (str)
          - ``name`` (str)
          - ``agent_id`` (str)
          - ``capabilities`` (list[str])
          - ``intents`` (list[str])

        When updating an existing skill, the old entry is removed from
        indexes first so stale data is cleaned up.
        """
        if not skill_id:
            raise ValueError("skill_id must be a non-empty string")

        required_fields = ["name", "agent_id"]
        for field in required_fields:
            if field not in skill_def:
                raise ValueError(
                    f"Skill '{skill_id}' is missing required field '{field}'"
                )

        # Populate defaults for optional fields
        skill_def.setdefault("capabilities", [])
        skill_def.setdefault("intents", [])
        skill_def.setdefault("enabled", True)
        skill_def.setdefault("priority", 5)
        skill_def.setdefault("description", "")
        skill_def.setdefault("params_schema", {"type": "object", "properties": {}})
        skill_def.setdefault("timeout_sec", 30)
        skill_def.setdefault("retry_count", 1)
        skill_def.setdefault("tags", [])
        skill_def["skill_id"] = skill_id

        # Remove old entry from indexes if updating
        old = self._skills.get(skill_id)
        if old is not None:
            self._remove_from_indexes(skill_id, old)

        self._skills[skill_id] = skill_def
        self._update_indexes_for_skill(skill_id, skill_def)

        logger.debug(
            "Registered skill '%s' (agent=%s)", skill_id, skill_def["agent_id"]
        )

    def unregister(self, skill_id: str) -> bool:
        """Remove a skill from the registry.

        Returns ``True`` if the skill existed and was removed, ``False``
        if it was not found.
        """
        skill_def = self._skills.pop(skill_id, None)
        if skill_def is None:
            return False
        self._remove_from_indexes(skill_id, skill_def)
        logger.debug("Unregistered skill '%s'", skill_id)
        return True

    # ------------------------------------------------------------------
    # Lookup
    # ------------------------------------------------------------------

    def get_skill(self, skill_id: str) -> dict[str, Any] | None:
        """Retrieve a skill definition by ID, or ``None`` if not found."""
        return self._skills.get(skill_id)

    def list_for_agent(self, agent_id: str) -> list[dict[str, Any]]:
        """Return all skills owned by *agent_id*, sorted by priority
        (highest first)."""
        skill_ids = self._agent_index.get(agent_id, set())
        skills = [
            self._skills[sid]
            for sid in skill_ids
            if sid in self._skills and self._skills[sid].get("enabled", True)
        ]
        skills.sort(key=lambda s: s.get("priority", 0), reverse=True)
        return skills

    def list_for_intent(self, intent: str) -> list[dict[str, Any]]:
        """Return all skills whose ``intents`` list includes *intent*,
        sorted by priority (highest first)."""
        skill_ids = self._intent_index.get(intent, set())
        skills = [
            self._skills[sid]
            for sid in skill_ids
            if sid in self._skills and self._skills[sid].get("enabled", True)
        ]
        skills.sort(key=lambda s: s.get("priority", 0), reverse=True)
        return skills

    def match_skills(
        self, required_capabilities: list[str]
    ) -> list[dict[str, Any]]:
        """Find agents that possess *required_capabilities*, returning results
        ranked by a capability match score.

        Each result dict contains::

            {
                "agent_id": str,
                "skills": [list of matching skill dicts],
                "matched_capabilities": [list of matched capabilities],
                "match_score": float (0.0 - 1.0),
                "total_priority": int (sum of matching skill priorities),
            }

        The match score for an agent is a weighted combination of:
          - the Jaccard-like ratio of matched to required capabilities (70%)
          - the average priority of matching skills normalized to [0,1] (30%)
        """
        if not required_capabilities:
            return []

        required_set = set(required_capabilities)
        agent_results: dict[str, dict[str, Any]] = {}

        for cap in required_capabilities:
            matching_skill_ids = self._capability_index.get(cap, set())
            for sid in matching_skill_ids:
                skill = self._skills.get(sid)
                if skill is None or not skill.get("enabled", True):
                    continue
                agent_id: str = skill.get("agent_id", "unknown")

                if agent_id not in agent_results:
                    agent_results[agent_id] = {
                        "agent_id": agent_id,
                        "skills": [],
                        "matched_capabilities": set(),
                        "skill_ids_seen": set(),
                    }

                entry = agent_results[agent_id]
                entry["matched_capabilities"].add(cap)

                if sid not in entry["skill_ids_seen"]:
                    entry["skill_ids_seen"].add(sid)
                    entry["skills"].append(skill)

        # Convert sets to lists and compute scores
        results: list[dict[str, Any]] = []
        for agent_id, entry in agent_results.items():
            matched = entry["matched_capabilities"]
            match_ratio = len(matched) / len(required_set)
            priority_sum = sum(s.get("priority", 5) for s in entry["skills"])
            avg_priority = priority_sum / max(len(entry["skills"]), 1)
            normalized_priority = min(avg_priority / 10.0, 1.0)
            match_score = round(0.7 * match_ratio + 0.3 * normalized_priority, 4)

            results.append({
                "agent_id": agent_id,
                "skills": sorted(
                    entry["skills"],
                    key=lambda s: s.get("priority", 0),
                    reverse=True,
                ),
                "matched_capabilities": sorted(matched),
                "match_score": match_score,
                "total_priority": priority_sum,
            })

        results.sort(
            key=lambda r: (r["match_score"], r["total_priority"]), reverse=True
        )
        return results

    def get_all_agents(self) -> list[str]:
        """Return a sorted list of unique agent IDs registered in the system."""
        return sorted(self._agent_index.keys())

    def get_agent_skills_summary(self, agent_id: str) -> dict[str, Any]:
        """Return a summary of an agent's registered skills, including counts
        and capability coverage."""
        skills = self.list_for_agent(agent_id)
        all_caps: set[str] = set()
        all_intents: set[str] = set()
        for s in skills:
            all_caps.update(s.get("capabilities", []))
            all_intents.update(s.get("intents", []))
        return {
            "agent_id": agent_id,
            "skill_count": len(skills),
            "enabled_count": sum(1 for s in skills if s.get("enabled", True)),
            "total_capabilities": len(all_caps),
            "total_intents": len(all_intents),
            "capabilities": sorted(all_caps),
            "intents": sorted(all_intents),
            "skills": [s["skill_id"] for s in skills],
        }

    # ------------------------------------------------------------------
    # Capability & Intent lookup helpers
    # ------------------------------------------------------------------

    def get_capabilities(self) -> list[str]:
        """Return a sorted list of all unique capabilities in the registry."""
        return sorted(self._capability_index.keys())

    def get_intents(self) -> list[str]:
        """Return a sorted list of all unique intents in the registry."""
        return sorted(self._intent_index.keys())

    def get_skills_by_capability(self, capability: str) -> list[dict[str, Any]]:
        """Return all skills that provide *capability*."""
        skill_ids = self._capability_index.get(capability, set())
        return [self._skills[sid] for sid in skill_ids if sid in self._skills]

    # ------------------------------------------------------------------
    # Serialization
    # ------------------------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        """Export the full registry as a dictionary suitable for YAML or JSON
        serialization."""
        return {
            "version": "1.0",
            "generated_by": "SkillsRegistry",
            "agent_count": len(self._agent_index),
            "skill_count": len(self._skills),
            "agents": sorted(self._agent_index.keys()),
            "capabilities": sorted(self._capability_index.keys()),
            "intents": sorted(self._intent_index.keys()),
            "skills": [self._skills[sid] for sid in sorted(self._skills.keys())],
        }

    def to_yaml(self, path: str | None = None) -> str:
        """Serialize the registry to a YAML string.

        If *path* is provided, the YAML is also written to that file.
        Returns the YAML string.
        """
        data = self.to_dict()
        yaml_str = yaml.dump(
            data, allow_unicode=True, default_flow_style=False, sort_keys=False
        )
        if path:
            Path(path).write_text(yaml_str, encoding="utf-8")
        return yaml_str

    async def to_yaml_async(self, path: str | None = None) -> str:
        """Async wrapper around :meth:`to_yaml`."""
        return await asyncio.to_thread(self.to_yaml, path)

    # ------------------------------------------------------------------
    # Management
    # ------------------------------------------------------------------

    def count(self) -> int:
        """Return the total number of registered skills."""
        return len(self._skills)

    def count_enabled(self) -> int:
        """Return the count of enabled skills."""
        return sum(1 for s in self._skills.values() if s.get("enabled", True))

    def enable_skill(self, skill_id: str) -> bool:
        """Enable a skill.  Returns ``False`` if the skill was not found."""
        skill = self._skills.get(skill_id)
        if skill is None:
            return False
        skill["enabled"] = True
        return True

    def disable_skill(self, skill_id: str) -> bool:
        """Disable a skill.  Returns ``False`` if the skill was not found."""
        skill = self._skills.get(skill_id)
        if skill is None:
            return False
        skill["enabled"] = False
        return True

    def clear(self) -> None:
        """Remove all skills and reset all indexes."""
        self._skills.clear()
        self._capability_index.clear()
        self._intent_index.clear()
        self._agent_index.clear()
        logger.info("Skills registry cleared")

    def reload(self, path: str | None = None) -> int:
        """Clear the registry, re-register defaults, and reload from YAML.

        Returns the number of skills loaded from YAML (excluding defaults).
        """
        self.clear()
        self._register_defaults()
        return self.load_from_yaml(path)

    async def reload_async(self, path: str | None = None) -> int:
        """Async wrapper around :meth:`reload`."""
        async with self._lock:
            return await asyncio.to_thread(self.reload, path)

    # ------------------------------------------------------------------
    # Backward-compatibility async API (used by existing AgentRouter)
    # ------------------------------------------------------------------

    async def list_agent_ids(self) -> list[str]:
        """Async backward-compat wrapper.

        Returns all unique agent IDs currently registered.  This mirrors
        the original ``SkillsRegistry`` API used by ``AgentRouter``.
        """
        return self.get_all_agents()

    async def get_agent(self, agent_id: str) -> _AgentInfo | None:
        """Async backward-compat wrapper.

        Returns a lightweight agent-info object compatible with the
        original ``SkillsRegistry`` API consumed by ``AgentRouter``.
        The returned object has attributes ``agent_id``, ``agent_name``,
        ``domain``, and ``skills``.

        Returns ``None`` when *agent_id* is unknown.
        """
        if agent_id not in self._agent_index:
            return None
        skills = self.list_for_agent(agent_id)
        domain = self._infer_agent_domain(agent_id)
        return _AgentInfo(
            agent_id=agent_id,
            agent_name=agent_id.replace("-", " ").title(),
            domain=domain,
            skills=skills,
        )

    async def get_capabilities(self, agent_id: str) -> list[str]:
        """Async backward-compat wrapper.

        Returns a sorted, deduplicated list of capability strings across
        all skills owned by *agent_id*.
        """
        caps: set[str] = set()
        for skill in self.list_for_agent(agent_id):
            caps.update(skill.get("capabilities", []))
        return sorted(caps)

    @staticmethod
    def _infer_agent_domain(agent_id: str) -> str:
        """Infer the domain label from an agent ID.

        Used by :meth:`get_agent` to populate the ``domain`` attribute
        expected by ``AgentRouter``.
        """
        _DOMAIN_MAP: dict[str, str] = {
            "teaching-agent": "teaching",
            "notetaking-agent": "notetaking",
            "analytics-agent": "analytics",
        }
        return _DOMAIN_MAP.get(agent_id, "cross_domain")

    # ------------------------------------------------------------------
    # Dunder helpers
    # ------------------------------------------------------------------

    def __len__(self) -> int:
        return len(self._skills)

    def __contains__(self, skill_id: str) -> bool:
        return skill_id in self._skills

    def __repr__(self) -> str:
        return (
            f"<SkillsRegistry skills={len(self._skills)} "
            f"agents={len(self._agent_index)} "
            f"capabilities={len(self._capability_index)}>"
        )
