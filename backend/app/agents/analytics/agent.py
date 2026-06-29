"""Analytics Agent — performance analysis, weakness detection, growth reporting, early warning."""
from datetime import datetime, timedelta, timezone
from sqlalchemy import text
from openai import AsyncOpenAI

from app.agents.base import BaseAgent, TaskEnvelope
from app.agents.analytics.tools import ANALYTICS_TOOLS
from app.agents.analytics.performance_analyzer import PerformanceAnalyzer
from app.agents.analytics.weakness_detector import WeaknessDetector
from app.agents.analytics.growth_reporter import GrowthReporter
from app.agents.analytics.early_warning import EarlyWarning
from app.core.config import settings
from app.core.database import get_db


class AnalyticsAgent(BaseAgent):
    """Analytics Agent with 4 core skills.

    Skills
    ------
    - performance_analysis : trend analysis, anomaly detection, cohort comparison
    - weakness_detection   : error pattern mining, weakness clustering, prerequisite tracing
    - growth_reporting     : individual, class, and grade-level growth reports
    - early_warning        : risk scoring, intervention suggestions, progress monitoring
    """

    def __init__(self):
        super().__init__("analytics-agent", "Analytics Agent", "analytics")
        self.client = AsyncOpenAI(api_key=settings.deepseek_api_key, base_url=settings.deepseek_base_url)
        self.performance_analyzer = PerformanceAnalyzer()
        self.weakness_detector = WeaknessDetector()
        self.growth_reporter = GrowthReporter()
        self.early_warning = EarlyWarning()
        self.register_tools(ANALYTICS_TOOLS)
        self._register_skills()

    # ------------------------------------------------------------------
    # Skill registration
    # ------------------------------------------------------------------

    def _register_skills(self) -> None:
        """Register the four core analytics skills with their handlers."""
        self.register_skill("performance_analysis", self._skill_performance_analysis)
        self.register_skill("weakness_detection", self._skill_weakness_detection)
        self.register_skill("growth_reporting", self._skill_growth_reporting)
        self.register_skill("early_warning", self._skill_early_warning)

    # ------------------------------------------------------------------
    # Task execution — intent routing
    # ------------------------------------------------------------------

    async def execute(self, task: TaskEnvelope) -> dict:
        """Execute an analytics task by routing to the appropriate skill.

        Inspects the task's intent string, sub_task payload, and skills list
        to determine which skill to invoke.
        """
        intent = task.sub_task.get("intent", task.intent) if task.sub_task else task.intent
        params = {}
        if task.sub_task:
            params.update(task.sub_task.get("params", {}))
        params.update(task.context)

        # Resolve tool-call names before falling through to intent matching
        if task.sub_task:
            tool_name = task.sub_task.get("name", "")
            result = await self._handle_tool_call(tool_name, params)
            if result is not None:
                return result

        # Intent-based routing
        skill_map: dict[str, tuple[str, dict]] = {
            "trend_analysis": ("performance_analysis", params),
            "anomaly_detect": ("performance_analysis", params),
            "cohort_compare": ("performance_analysis", params),
            "error_pattern": ("weakness_detection", params),
            "weakness_cluster": ("weakness_detection", params),
            "prerequisite_trace": ("weakness_detection", params),
            "individual_report": ("growth_reporting", params),
            "class_report": ("growth_reporting", params),
            "grade_report": ("growth_reporting", params),
            "risk_scoring": ("early_warning", params),
            "intervention": ("early_warning", params),
            "progress_monitor": ("early_warning", params),
        }

        for key, (skill_id, p) in skill_map.items():
            if key in intent or key in str(task.sub_task):
                result = await self.invoke_skill(skill_id, p)
                return result

        # Fallback: if skills list is explicitly populated, use first
        if task.skills:
            result = await self.invoke_skill(task.skills[0], params)
            return result

        return {"error": "No matching analytics skill found", "intent": intent}

    # ------------------------------------------------------------------
    # Skill: Performance Analysis
    # ------------------------------------------------------------------

    async def _skill_performance_analysis(self, params: dict) -> dict:
        """Full performance analysis pipeline.

        Routes to trend analysis, anomaly detection, and/or cohort comparison
        based on the analysis_type parameter.
        """
        student_id = params.get("student_id")
        subject_id = params.get("subject_id")
        days = params.get("days", 90)
        analysis_type = params.get("analysis_type", "all")

        result: dict = {}

        if student_id and subject_id:
            if analysis_type in ("all", "trend"):
                result["trend"] = await self.performance_analyzer.trend_analysis(
                    student_id, subject_id, days
                )

            if analysis_type in ("all", "anomaly"):
                scores = params.get("scores", [])
                if not scores:
                    scores_data = await self._get_student_scores(student_id, subject_id, days)
                    scores = [
                        {
                            "score_value": s["score_value"],
                            "total_score": s["total_score"],
                            "exam_date": s["exam_date"],
                        }
                        for s in scores_data
                    ]
                result["anomalies"] = await self.performance_analyzer.anomaly_detect(scores)

            if analysis_type in ("all", "cohort"):
                class_id = params.get("class_id")
                if class_id:
                    result["cohort_comparison"] = await self.performance_analyzer.cohort_compare(
                        student_id, class_id, subject_id
                    )

        return result

    # ------------------------------------------------------------------
    # Skill: Weakness Detection
    # ------------------------------------------------------------------

    async def _skill_weakness_detection(self, params: dict) -> dict:
        """Detect knowledge weaknesses through multiple analysis methods."""
        student_id = params.get("student_id")
        subject_id = params.get("subject_id")
        result: dict = {}

        if student_id and subject_id:
            score_details = await self._get_score_details(student_id, subject_id)
            result["error_patterns"] = await self.weakness_detector.error_pattern_mining(
                score_details
            )

        students: list[int] = params.get("students", [])
        if students and subject_id:
            result["weakness_clusters"] = await self.weakness_detector.weakness_cluster(
                students, subject_id
            )

        concept: str = params.get("concept", "")
        if concept:
            kg_data = params.get("knowledge_graph_data", {})
            result["prerequisites"] = await self.weakness_detector.prerequisite_trace(
                concept, kg_data
            )

        return result

    # ------------------------------------------------------------------
    # Skill: Growth Reporting
    # ------------------------------------------------------------------

    async def _skill_growth_reporting(self, params: dict) -> dict:
        """Generate growth reports at individual, class, or grade level."""
        student_id = params.get("student_id")
        subject_id = params.get("subject_id")
        report_type = params.get("report_type", "individual")

        if report_type == "class" and params.get("class_id"):
            return await self.growth_reporter.class_report(params["class_id"], subject_id)

        if report_type == "grade" and params.get("grade"):
            return await self.growth_reporter.grade_report(params["grade"], subject_id)

        if student_id and subject_id:
            return await self.growth_reporter.individual_report(student_id, subject_id)

        return {"error": "Insufficient parameters for growth report"}

    # ------------------------------------------------------------------
    # Skill: Early Warning
    # ------------------------------------------------------------------

    async def _skill_early_warning(self, params: dict) -> dict:
        """Early warning system — risk scoring, intervention, progress monitoring."""
        student_id = params.get("student_id")
        result: dict = {}

        if student_id:
            risk = await self.early_warning.risk_scoring(student_id)
            result["risk_assessment"] = risk
            if risk.get("risk_level") in ("high", "critical"):
                result["intervention"] = await self.early_warning.intervention_suggest(
                    student_id, risk.get("risk_factors", [])
                )

        intervention_id: str = params.get("intervention_id", "")
        if intervention_id and student_id:
            result["progress"] = await self.early_warning.progress_monitor(
                student_id, intervention_id
            )

        return result

    # ------------------------------------------------------------------
    # Tool-call dispatch
    # ------------------------------------------------------------------

    async def _handle_tool_call(self, tool_name: str, params: dict) -> dict | None:
        """Dispatch function-calling tool names to the appropriate internal method.

        Returns a result dict if the tool was handled, or None to fall through
        to intent-based routing.
        """
        if tool_name == "analyze_score_trend":
            sid = params.get("student_id")
            subid = params.get("subject_id")
            days = params.get("days", 90)
            if sid and subid:
                return {"trend": await self.performance_analyzer.trend_analysis(sid, subid, days)}
            return {"error": "analyze_score_trend requires student_id and subject_id"}

        if tool_name == "detect_anomalies":
            scores = params.get("scores", [])
            if scores:
                return {"anomalies": await self.performance_analyzer.anomaly_detect(scores)}
            return {"error": "detect_anomalies requires a scores array"}

        if tool_name == "mine_error_patterns":
            sid = params.get("student_id")
            subid = params.get("subject_id")
            if sid and subid:
                details = await self._get_score_details(sid, subid)
                return {"error_patterns": await self.weakness_detector.error_pattern_mining(details)}
            return {"error": "mine_error_patterns requires student_id and subject_id"}

        if tool_name == "cluster_weaknesses":
            sids = params.get("student_ids", [])
            subid = params.get("subject_id")
            if sids and subid:
                return {"clusters": await self.weakness_detector.weakness_cluster(sids, subid)}
            return {"error": "cluster_weaknesses requires student_ids and subject_id"}

        if tool_name == "generate_growth_report":
            target_type = params.get("target_type", "")
            target_id = params.get("target_id")
            subid = params.get("subject_id")
            if target_type == "student" and target_id:
                return await self.growth_reporter.individual_report(target_id, subid)
            if target_type == "class" and target_id:
                return await self.growth_reporter.class_report(target_id, subid)
            if target_type == "grade" and params.get("grade"):
                return await self.growth_reporter.grade_report(params["grade"], subid)
            return {"error": "generate_growth_report requires valid target_type and target_id"}

        if tool_name == "calculate_risk_score":
            sid = params.get("student_id")
            if sid:
                risk = await self.early_warning.risk_scoring(sid)
                if not params.get("include_details", False):
                    risk.pop("detail_scores", None)
                return {"risk": risk}
            return {"error": "calculate_risk_score requires student_id"}

        if tool_name == "compare_cohorts":
            sid = params.get("student_id")
            cid = params.get("class_id")
            subid = params.get("subject_id")
            if sid and cid and subid:
                return {"comparison": await self.performance_analyzer.cohort_compare(sid, cid, subid)}
            return {"error": "compare_cohorts requires student_id, class_id, and subject_id"}

        return None

    # ------------------------------------------------------------------
    # DB helper methods
    # ------------------------------------------------------------------

    async def _get_student_scores(
        self, student_id: int, subject_id: int, days: int = 90
    ) -> list[dict]:
        """Helper: get recent scores for a student+subject within a day range."""
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        async for db in get_db():
            stmt = text("""
                SELECT score_value, total_score, exam_date, exam_type, term
                FROM scores
                WHERE student_id = :sid AND subject_id = :subid AND exam_date >= :cutoff
                ORDER BY exam_date ASC
            """)
            result = await db.execute(
                stmt, {"sid": student_id, "subid": subject_id, "cutoff": cutoff.date()}
            )
            rows = result.fetchall()
            return [
                {
                    "score_value": float(r.score_value),
                    "total_score": float(r.total_score),
                    "exam_date": str(r.exam_date),
                    "exam_type": r.exam_type,
                    "term": r.term,
                }
                for r in rows
            ]
        return []

    async def _get_score_details(self, student_id: int, subject_id: int) -> list[dict]:
        """Helper: get score details with error patterns for a student+subject."""
        async for db in get_db():
            stmt = text("""
                SELECT sd.question_number, sd.topic_tag, sd.is_correct,
                       sd.error_pattern, sd.student_answer, sd.correct_answer
                FROM score_details sd
                JOIN scores s ON sd.score_id = s.id
                WHERE s.student_id = :sid AND s.subject_id = :subid
                ORDER BY s.exam_date DESC
            """)
            result = await db.execute(stmt, {"sid": student_id, "subid": subject_id})
            rows = result.fetchall()
            return [
                {
                    "question_number": r.question_number,
                    "topic_tag": r.topic_tag,
                    "is_correct": r.is_correct,
                    "error_pattern": r.error_pattern,
                    "student_answer": r.student_answer,
                    "correct_answer": r.correct_answer,
                }
                for r in rows
            ]
        return []
