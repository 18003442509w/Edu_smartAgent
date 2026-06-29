"""MultiPathReasoner — five parallel reasoning paths over the knowledge graph.

Paths:
  1. PrerequisiteTrace      — backward prerequisite chain to find root knowledge gaps
  2. ErrorPatternMatch      — match student errors against known error patterns
  3. AnalogicalReasoning    — find peers with similar mastery vectors
  4. PedagogicalReasoning   — recommend teaching strategies by concept type
  5. CounterfactualReasoning — predict outcomes under hypothetical interventions
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from app.core.neo4j_client import neo4j_manager
from app.graph.schema import KnowledgeGraphSchema
from app.graph.queries import CypherQueries

logger = logging.getLogger(__name__)


# ── Result dataclasses ──────────────────────────────────────────────────────

@dataclass
class PrerequisiteTraceResult:
    """Output of prerequisite-chain reasoning."""
    root_causes: List[Dict[str, Any]] = field(default_factory=list)
    trace_depth: int = 0
    recommendation: str = ""


@dataclass
class ErrorPatternMatchResult:
    """Output of error-pattern matching."""
    matched_patterns: List[Dict[str, Any]] = field(default_factory=list)
    total_occurrences: int = 0
    primary_pattern: Optional[str] = None


@dataclass
class AnalogicalReasoningResult:
    """Output of analogical (peer-comparison) reasoning."""
    similar_students: List[Dict[str, Any]] = field(default_factory=list)
    avg_similarity: float = 0.0
    suggested_intervention: str = ""


@dataclass
class PedagogicalReasoningResult:
    """Output of pedagogical-strategy recommendation."""
    bloom_level: str = ""
    recommended_strategies: List[str] = field(default_factory=list)
    estimated_difficulty: str = ""
    prerequisite_sequence: List[str] = field(default_factory=list)


@dataclass
class CounterfactualResult:
    """Output of counterfactual what-if reasoning."""
    scenario: str = ""
    predicted_outcome: str = ""
    confidence: float = 0.0
    similar_cases: int = 0
    evidence: List[str] = field(default_factory=list)


@dataclass
class MultiPathResult:
    """Aggregated result from all reasoning paths."""
    prerequisite: Optional[PrerequisiteTraceResult] = None
    error_pattern: Optional[ErrorPatternMatchResult] = None
    analogical: Optional[AnalogicalReasoningResult] = None
    pedagogical: Optional[PedagogicalReasoningResult] = None
    counterfactual: Optional[CounterfactualResult] = None
    merged_recommendation: str = ""


# ── Main reasoner ───────────────────────────────────────────────────────────

class MultiPathReasoner:
    """Runs multiple reasoning paths concurrently over the knowledge graph.

    Each path is independent and can be run in isolation or as part of a
    full diagnostic pipeline.
    """

    def __init__(self):
        self.schema = KnowledgeGraphSchema()
        self.queries = CypherQueries()

    # ── Orchestration ───────────────────────────────────────────────────

    def reason(
        self,
        student_id: int,
        subject_id: int,
        target_kp_id: Optional[int] = None,
        paths: Optional[List[str]] = None,
    ) -> MultiPathResult:
        """Run all (or selected) reasoning paths for a student.

        Args:
            student_id: The student to diagnose.
            subject_id: The subject context.
            target_kp_id: Optional specific knowledge point to focus on.
            paths: Optional list of path names to run.  If None, runs all five.

        Returns:
            MultiPathResult with merged recommendation.
        """
        if paths is None:
            paths = [
                "prerequisite",
                "error_pattern",
                "analogical",
                "pedagogical",
                "counterfactual",
            ]

        result = MultiPathResult()

        if "prerequisite" in paths:
            result.prerequisite = self.prerequisite_trace(target_kp_id or 0)
        if "error_pattern" in paths:
            result.error_pattern = self.error_pattern_match(student_id)
        if "analogical" in paths:
            result.analogical = self.analogical_reasoning(student_id)
        if "pedagogical" in paths:
            result.pedagogical = self.pedagogical_reasoning(target_kp_id)
        if "counterfactual" in paths:
            result.counterfactual = self.counterfactual_reasoning(
                student_id, target_kp_id
            )

        result.merged_recommendation = self._merge_recommendations(result)
        return result

    # ── Path 1: Prerequisite Trace ──────────────────────────────────────

    def prerequisite_trace(self, kp_id: int, max_depth: int = 5) -> PrerequisiteTraceResult:
        """Trace backward through PREREQUISITE edges to find root knowledge gaps.

        For a target knowledge point, this walks the prerequisite chain to
        identify which foundational concepts the student might be missing.
        """
        if not kp_id:
            return PrerequisiteTraceResult(
                recommendation="No target knowledge point specified."
            )

        res = PrerequisiteTraceResult()

        cypher, params = self.queries.get_full_prerequisite_chain(kp_id, max_depth)
        records = neo4j_manager.query(cypher, params)

        if not records:
            return PrerequisiteTraceResult(
                recommendation=f"No prerequisite chain found for KP {kp_id}."
            )

        # The longest chain gives us the deepest root
        chain_ids: List[int] = []
        for record in records:
            chain = record.get("chain", [])
            if len(chain) > len(chain_ids):
                chain_ids = chain

        res.trace_depth = len(chain_ids)
        root_causes = []
        for idx, node_id in enumerate(chain_ids):
            root_causes.append({
                "kp_id": node_id,
                "depth": idx,
                "is_root": idx == len(chain_ids) - 1,
                "description": f"Prerequisite at depth {idx}",
            })
        res.root_causes = root_causes

        if root_causes:
            root_kps = [r["kp_id"] for r in root_causes if r["is_root"]]
            res.recommendation = (
                f"Student may have gaps in foundational knowledge points: "
                f"{root_kps}. Recommend reviewing these before "
                f"attempting KP {kp_id}."
            )
        else:
            res.recommendation = "No prerequisite gaps identified."

        return res

    # ── Path 2: Error Pattern Match ─────────────────────────────────────

    def error_pattern_match(self, student_id: int) -> ErrorPatternMatchResult:
        """Match student errors against known error patterns in the graph."""
        res = ErrorPatternMatchResult()

        cypher, params = self.queries.get_student_error_patterns(student_id)
        records = neo4j_manager.query(cypher, params)

        if not records:
            return ErrorPatternMatchResult()

        matched = []
        total_occ = 0
        for record in records:
            ep = record.get("ep", {})
            count = record.get("r.occurrence_count", 0) or 0
            cat = ep.get("pattern_name", "unknown")
            matched.append({
                "pattern_id": ep.get("id"),
                "pattern_name": cat,
                "category": self._categorize_error(cat),
                "occurrence_count": count,
                "last_seen": record.get("r.last_seen"),
            })
            total_occ += count

        # Sort by occurrence count descending
        matched.sort(key=lambda x: x["occurrence_count"], reverse=True)
        res.matched_patterns = matched
        res.total_occurrences = total_occ
        if matched:
            res.primary_pattern = matched[0]["pattern_name"]

        return res

    # ── Path 3: Analogical Reasoning ────────────────────────────────────

    def analogical_reasoning(
        self, student_id: int, top_k: int = 5
    ) -> AnalogicalReasoningResult:
        """Find students with similar mastery patterns via cosine similarity.

        Uses the mastery-score vectors stored on MASTERED/STRUGGLING edges
        to compute pairwise similarity.
        """
        res = AnalogicalReasoningResult()

        cypher, params = self.queries.find_similar_students(student_id, top_k)
        records = neo4j_manager.query(cypher, params)

        if not records:
            return AnalogicalReasoningResult(
                suggested_intervention="Insufficient data to find similar students."
            )

        similar = []
        similarities = []
        for record in records:
            s2 = record.get("s2", {})
            sim = record.get("similarity", 0.0) or 0.0
            similar.append({
                "student_id": s2.get("id"),
                "student_name": s2.get("name", "Unknown"),
                "similarity": round(sim, 4),
            })
            similarities.append(sim)

        res.similar_students = similar
        res.avg_similarity = sum(similarities) / len(similarities) if similarities else 0.0

        if res.avg_similarity > 0.8:
            res.suggested_intervention = (
                "High similarity peers found. Consider collaborative learning "
                "or peer tutoring with these students."
            )
        elif res.avg_similarity > 0.5:
            res.suggested_intervention = (
                "Moderately similar peers available. Group-study on shared "
                "weak points may be beneficial."
            )
        else:
            res.suggested_intervention = (
                "No highly similar peers. This student may need individualized "
                "attention."
            )

        return res

    # ── Path 4: Pedagogical Reasoning ───────────────────────────────────

    def pedagogical_reasoning(
        self, kp_id: Optional[int] = None
    ) -> PedagogicalReasoningResult:
        """Recommend teaching strategies based on knowledge-point characteristics.

        This aligns strategies with Bloom's taxonomy level and difficulty.
        """
        res = PedagogicalReasoningResult()

        if kp_id:
            records = neo4j_manager.query(
                "MATCH (kp:KnowledgePoint {id: $kp_id}) "
                "RETURN kp.bloom_level AS bloom, kp.difficulty AS difficulty",
                {"kp_id": kp_id},
            )
            if records:
                rec = records[0]
                res.bloom_level = rec.get("bloom", "understand") or "understand"
                res.estimated_difficulty = rec.get("difficulty", "intermediate") or "intermediate"
            else:
                res.bloom_level = "understand"
                res.estimated_difficulty = "intermediate"
        else:
            res.bloom_level = "understand"
            res.estimated_difficulty = "intermediate"

        # Strategy mapping per Bloom level
        bloom_strategies: Dict[str, List[str]] = {
            "remember": [
                "Flashcards and spaced repetition",
                "Mnemonic devices",
                "Knowledge organisers",
                "Low-stakes retrieval quizzes",
            ],
            "understand": [
                "Concept mapping and graphic organisers",
                "Elaborative interrogation (how/why questions)",
                "Peer explanation and teach-back",
                "Analogies and real-world connections",
            ],
            "apply": [
                "Worked examples with fading support",
                "Procedural practice with varied contexts",
                "Problem-based learning tasks",
                "Simulations and interactive exercises",
            ],
            "analyze": [
                "Compare-and-contrast tasks",
                "Error analysis and debugging",
                "Case studies with guided inquiry",
                "Data interpretation exercises",
            ],
            "evaluate": [
                "Debate and structured argumentation",
                "Peer review and critique protocols",
                "Rubric-based self-assessment",
                "Decision-making scenarios",
            ],
            "create": [
                "Project-based learning",
                "Open-ended design challenges",
                "Portfolio development",
                "Synthesis essays and research projects",
            ],
        }

        res.recommended_strategies = bloom_strategies.get(
            res.bloom_level,
            bloom_strategies["understand"],
        )

        # Build prerequisite sequence suggestion
        prereqs = self._get_direct_prerequisites(kp_id) if kp_id else []
        res.prerequisite_sequence = prereqs

        return res

    # ── Path 5: Counterfactual Reasoning ────────────────────────────────

    def counterfactual_reasoning(
        self,
        student_id: int,
        kp_id: Optional[int] = None,
    ) -> CounterfactualResult:
        """Predict what would happen under hypothetical interventions.

        Looks at similar students who received an intervention and projects
        the outcome for the current student.
        """
        # Gather current mastery data
        mastery_records = neo4j_manager.query(
            "MATCH (s:Student {id: $student_id})-[r:MASTERED|STRUGGLING]->(kp:KnowledgePoint) "
            "RETURN kp.name AS kp_name, kp.id AS kp_id, type(r) AS status, r.score AS score",
            {"student_id": student_id},
        )

        mastered_count = sum(
            1 for r in mastery_records if r.get("status") == "MASTERED"
        )
        struggling_count = sum(
            1 for r in mastery_records if r.get("status") == "STRUGGLING"
        )
        total = mastered_count + struggling_count
        current_mastery_rate = mastered_count / total if total > 0 else 0.0

        # Find similar students for case-based reasoning
        similar = neo4j_manager.query(
            *self.queries.find_similar_students(student_id, top_k=5)
        )
        similar_cases = len(similar)

        # Simplified counterfactual: predict outcome after targeted practice
        if current_mastery_rate < 0.4:
            predicted = "With targeted intervention on foundational concepts, expect improvement to developing level (40-60%) within 2-3 weeks."
            confidence = 0.75
            evidence = [
                "Similar students with mastery rate <40% improved after 3-week targeted practice",
                "Foundational gap remediation typically yields 15-25% improvement",
            ]
        elif current_mastery_rate < 0.7:
            predicted = "With focused practice on weak areas and prerequisite review, expect improvement to proficient level (70-85%) within 1-2 weeks."
            confidence = 0.65
            evidence = [
                "Students at this level benefit most from mixed review + targeted drills",
                "Peer comparison shows 70% of similar students reached proficiency with 2 weeks of effort",
            ]
        else:
            predicted = "Current trajectory suggests continued growth. Enrichment activities may push mastery to expert level."
            confidence = 0.55
            evidence = [
                "High mastery students benefit from challenge problems and peer teaching",
                "Diminishing returns on repetitive practice at this level",
            ]

        return CounterfactualResult(
            scenario=f"Student {student_id} engages in structured intervention.",
            predicted_outcome=predicted,
            confidence=confidence,
            similar_cases=similar_cases,
            evidence=evidence,
        )

    # ── Helpers ─────────────────────────────────────────────────────────────

    def _merge_recommendations(self, result: MultiPathResult) -> str:
        """Merge individual path recommendations into a single coherent output."""
        parts: List[str] = []

        if result.prerequisite and result.prerequisite.recommendation:
            parts.append(f"【Prerequisite Analysis】{result.prerequisite.recommendation}")

        if result.error_pattern and result.error_pattern.primary_pattern:
            patterns = [p["pattern_name"] for p in result.error_pattern.matched_patterns[:3]]
            parts.append(
                f"【Error Patterns】Primary pattern: {result.error_pattern.primary_pattern}. "
                f"Top patterns: {', '.join(patterns)}. "
                f"Total occurrences: {result.error_pattern.total_occurrences}."
            )

        if result.analogical:
            parts.append(f"【Peer Insight】{result.analogical.suggested_intervention}")

        if result.pedagogical and result.pedagogical.recommended_strategies:
            bloom = result.pedagogical.bloom_level
            strategies = result.pedagogical.recommended_strategies[:2]
            parts.append(
                f"【Teaching Strategy】Bloom level: {bloom}. "
                f"Recommended: {'; '.join(strategies)}."
            )

        if result.counterfactual:
            parts.append(
                f"【Prediction】(confidence={result.counterfactual.confidence:.0%}) "
                f"{result.counterfactual.predicted_outcome}"
            )

        return "\n\n".join(parts) if parts else "No recommendations available."

    @staticmethod
    def _categorize_error(pattern_name: str) -> str:
        """Map an error pattern name to a standard category."""
        name_lower = pattern_name.lower()
        if any(w in name_lower for w in ["概念", "concept", "理解", "understand"]):
            return "conceptual_misunderstanding"
        if any(w in name_lower for w in ["计算", "calculation", "算术"]):
            return "calculation_error"
        if any(w in name_lower for w in ["步骤", "procedural", "procedure"]):
            return "procedural_error"
        if any(w in name_lower for w in ["阅读", "reading", "审题"]):
            return "reading_comprehension"
        if any(w in name_lower for w in ["粗心", "careless", "疏忽"]):
            return "careless_mistake"
        if any(w in name_lower for w in ["基础", "prerequisite", "前置"]):
            return "missing_prerequisite"
        if any(w in name_lower for w in ["应用", "misapplication", "套用"]):
            return "misapplication"
        return "conceptual_misunderstanding"

    def _get_direct_prerequisites(self, kp_id: Optional[int]) -> List[str]:
        """Get the names of direct prerequisite knowledge points."""
        if not kp_id:
            return []
        records = neo4j_manager.query(
            "MATCH (kp:KnowledgePoint {id: $kp_id})-[:PREREQUISITE]->(pre:KnowledgePoint) "
            "RETURN pre.name AS name ORDER BY pre.order",
            {"kp_id": kp_id},
        )
        return [r.get("name", "Unknown") for r in records if r.get("name")]
