"""Knowledge graph schema — node labels, relationship types, and property definitions."""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import ClassVar, Dict, List, Set, Tuple


@dataclass
class KnowledgeGraphSchema:
    """Defines the full knowledge graph ontology for the Smart Education system."""

    NODE_LABELS: ClassVar[Set[str]] = {
        "Subject",
        "Chapter",
        "KnowledgePoint",
        "QuestionType",
        "Misconception",
        "Student",
        "LearningNode",
        "Note",
        "ErrorPattern",
    }

    # Map from label -> list of required property keys
    NODE_PROPERTIES: ClassVar[Dict[str, List[str]]] = {
        "Subject": ["id", "name", "code", "category"],
        "Chapter": ["id", "name", "order", "subject_id"],
        "KnowledgePoint": [
            "id",
            "name",
            "description",
            "difficulty",
            "subject_id",
            "chapter_id",
            "bloom_level",
            "embedding",
        ],
        "QuestionType": ["id", "name", "category", "typical_difficulty"],
        "Misconception": ["id", "name", "description", "correction"],
        "Student": ["id", "name", "grade", "class_id"],
        "LearningNode": ["id", "student_id", "kp_id", "status", "mastery_score", "last_updated"],
        "Note": ["id", "title", "created_by", "subject_id", "tags", "embedding"],
        "ErrorPattern": ["id", "kp_id", "pattern_name", "description", "frequency", "examples"],
    }

    RELATIONSHIPS: ClassVar[Dict[str, Tuple[str, ...]]] = {
        "CONTAINS": ("Subject->Chapter", "Chapter->KnowledgePoint"),
        "PREREQUISITE": ("KnowledgePoint->KnowledgePoint",),
        "APPLIED_IN": ("KnowledgePoint->QuestionType",),
        "MISCONCEIVED_AS": ("KnowledgePoint->Misconception",),
        "STUDIES": ("Student->Subject",),
        "MASTERED": ("Student->KnowledgePoint",),
        "STRUGGLING": ("Student->KnowledgePoint",),
        "LEARNING_PATH": ("Student->LearningNode",),
        "HAS_ERROR_PATTERN": ("Student->ErrorPattern",),
        "COVERS": ("Note->KnowledgePoint",),
        "REFERENCES": ("Note->ExternalResource",),
        "LINKED_TO": ("Note->Note",),
        "CREATED_BY": ("Note->User",),
        "BELONGS_TO": ("ErrorPattern->KnowledgePoint",),
        "CO_OCCURS_WITH": ("ErrorPattern->ErrorPattern",),
    }

    # Relationship properties (non-negotiable for the data model)
    RELATIONSHIP_PROPERTIES: ClassVar[Dict[str, List[str]]] = {
        "CONTAINS": ["order", "weight"],
        "PREREQUISITE": ["strength", "required_mastery"],
        "APPLIED_IN": ["frequency", "relevance_score"],
        "MISCONCEIVED_AS": ["confidence", "source"],
        "STUDIES": ["enrollment_date", "status"],
        "MASTERED": ["score", "last_assessed", "evidence_count"],
        "STRUGGLING": ["score", "last_assessed", "attempts", "error_rate"],
        "LEARNING_PATH": ["order", "status", "completed_at"],
        "HAS_ERROR_PATTERN": ["occurrence_count", "first_seen", "last_seen"],
        "COVERS": ["relevance", "depth"],
        "REFERENCES": ["citation_url", "title"],
        "LINKED_TO": ["similarity_score", "link_type"],
        "CREATED_BY": ["created_at"],
        "BELONGS_TO": ["diagnostic_weight"],
        "CO_OCCURS_WITH": ["co_occurrence_count", "correlation_strength"],
    }

    # Pre-defined subject hierarchy
    SUBJECT_HIERARCHY: ClassVar[Dict[str, List[str]]] = {
        "语文": [
            "基础知识",
            "阅读理解",
            "写作表达",
            "古诗文",
            "语言运用",
        ],
        "数学": [
            "代数",
            "几何",
            "统计与概率",
            "函数与分析",
            "数与运算",
        ],
        "英语": [
            "词汇",
            "语法",
            "阅读理解",
            "听力",
            "写作",
            "口语",
        ],
        "物理": [
            "力学",
            "热学",
            "电磁学",
            "光学",
            "近代物理",
        ],
        "化学": [
            "物质结构",
            "化学反应",
            "元素化合物",
            "有机化学",
            "化学计算",
        ],
        "生物": [
            "细胞",
            "遗传与进化",
            "稳态与环境",
            "生物技术",
            "生态学",
        ],
    }

    # Bloom's taxonomy levels for knowledge points
    BLOOM_LEVELS: ClassVar[List[str]] = [
        "remember",
        "understand",
        "apply",
        "analyze",
        "evaluate",
        "create",
    ]

    # Difficulty scale
    DIFFICULTY_LEVELS: ClassVar[List[str]] = [
        "elementary",
        "basic",
        "intermediate",
        "advanced",
        "olympiad",
    ]

    # Mastery thresholds
    MASTERY_THRESHOLDS: ClassVar[Dict[str, float]] = {
        "struggling": 0.0,
        "developing": 0.4,
        "proficient": 0.7,
        "mastered": 0.85,
        "expert": 0.95,
    }

    # Error pattern categories
    ERROR_CATEGORIES: ClassVar[List[str]] = [
        "conceptual_misunderstanding",
        "calculation_error",
        "procedural_error",
        "reading_comprehension",
        "careless_mistake",
        "missing_prerequisite",
        "misapplication",
    ]

    @classmethod
    def get_relationship_labels(cls) -> Set[str]:
        """Return all relationship type labels."""
        return set(cls.RELATIONSHIPS.keys())

    @classmethod
    def get_node_labels(cls) -> Set[str]:
        """Return all node labels."""
        return cls.NODE_LABELS

    @classmethod
    def validate_label(cls, label: str) -> bool:
        """Check if a node label is valid."""
        return label in cls.NODE_LABELS

    @classmethod
    def validate_relationship(cls, rel_type: str, source_label: str, target_label: str) -> bool:
        """Check if <source>-[rel]-><target> is a valid pattern."""
        if rel_type not in cls.RELATIONSHIPS:
            return False
        expected = f"{source_label}->{target_label}"
        return expected in cls.RELATIONSHIPS[rel_type]

    @classmethod
    def get_mastery_level(cls, score: float) -> str:
        """Map a numeric score (0.0-1.0) to a mastery label."""
        if score >= cls.MASTERY_THRESHOLDS["expert"]:
            return "expert"
        if score >= cls.MASTERY_THRESHOLDS["mastered"]:
            return "mastered"
        if score >= cls.MASTERY_THRESHOLDS["proficient"]:
            return "proficient"
        if score >= cls.MASTERY_THRESHOLDS["developing"]:
            return "developing"
        return "struggling"
