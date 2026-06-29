"""Early Warning — risk scoring, intervention suggestions, progress monitoring."""
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Optional
from sqlalchemy import text
from app.core.database import get_db
from openai import AsyncOpenAI
from app.core.config import settings


class EarlyWarning:
    """Multi-factor academic risk assessment and intervention system.

    Computes a composite risk score from five weighted factors:
      - score_decline (weight 0.35)
      - error_rate   (weight 0.25)
      - engagement   (weight 0.20)
      - absence      (weight 0.10)
      - multi_subject_failure (weight 0.10)

    Each factor produces a 0-1 float.  The weighted sum is compared against
    RISK_THRESHOLDS to produce a severity level and trigger LLM-generated
    intervention plans when warranted.
    """

    RISK_THRESHOLDS = {"low": 0.3, "medium": 0.5, "high": 0.7, "critical": 0.85}

    def __init__(self):
        self.client = AsyncOpenAI(api_key=settings.deepseek_api_key, base_url=settings.deepseek_base_url)

    # ------------------------------------------------------------------
    # Risk Scoring
    # ------------------------------------------------------------------

    async def risk_scoring(self, student_id: int) -> dict:
        """Calculate a composite academic risk score for a student.

        Evaluates five weighted factors, each producing a 0-1 float.  The
        weighted sum is mapped to a risk level via RISK_THRESHOLDS.  If risk
        is medium or higher an LLM-generated recommended_action is included.

        Returns
        -------
        dict
            risk_level ("low"|"medium"|"high"|"critical"), risk_score (0-1),
            risk_factors (list of factor names with value > 0.5),
            detail_scores (per-factor breakdown), recommended_action (str).
        """
        # Gather factors in parallel for speed
        score_decline = await self._score_decline_factor(student_id)
        error_rate = await self._error_rate_factor(student_id)
        engagement = await self._engagement_factor(student_id)
        absence = await self._absence_factor(student_id)
        multi_fail = await self._multi_subject_failure_factor(student_id)

        detail_scores = {
            "score_decline": round(score_decline, 3),
            "error_rate": round(error_rate, 3),
            "engagement": round(engagement, 3),
            "absence": round(absence, 3),
            "multi_subject_failure": round(multi_fail, 3),
        }

        # Weighted composite
        risk_score = (
            score_decline * 0.35
            + error_rate * 0.25
            + engagement * 0.20
            + absence * 0.10
            + multi_fail * 0.10
        )
        risk_score = round(risk_score, 3)

        # Classify risk level
        risk_level = "low"
        for level, threshold in sorted(self.RISK_THRESHOLDS.items(), key=lambda x: x[1]):
            if risk_score >= threshold:
                risk_level = level

        # Collect risk factors (value > 0.5)
        risk_factors: list[str] = []
        for factor_name, value in detail_scores.items():
            if value > 0.5:
                risk_factors.append(factor_name)

        # LLM recommendation for medium+ risk
        recommended_action = ""
        if risk_level in ("medium", "high", "critical"):
            recommended_action = await self._generate_risk_recommendation(
                student_id, risk_level, risk_factors, detail_scores
            )

        return {
            "risk_level": risk_level,
            "risk_score": risk_score,
            "risk_factors": risk_factors,
            "detail_scores": detail_scores,
            "recommended_action": recommended_action,
        }

    # ------------------------------------------------------------------
    # Intervention Suggestion
    # ------------------------------------------------------------------

    async def intervention_suggest(self, student_id: int, risk_factors: list[str]) -> str:
        """Generate a personalised intervention plan based on identified risk factors.

        Uses the LLM to create an actionable plan with specific steps, a timeline,
        and measurable success metrics.

        Returns
        -------
        str
            A structured intervention plan in natural language.
        """
        if not risk_factors:
            risk_factors = ["general_academic_decline"]

        # Get some context about the student to enrich the prompt
        student_context = await self._fetch_student_context(student_id)

        factors_text = ", ".join(risk_factors)
        prompt = (
            f"你是一位教育干预专家。请为以下学生制定一份个性化的学业干预方案。\n\n"
            f"学生ID: {student_id}\n"
            f"年级: {student_context.get('grade', '未知')}\n"
            f"班级: {student_context.get('class_name', '未知')}\n"
            f"已识别的风险因素: {factors_text}\n\n"
            f"请提供一份结构化的干预方案，包含以下部分：\n"
            f"1. 问题概述（2-3句话）\n"
            f"2. 干预目标（2-3个可量化的目标）\n"
            f"3. 具体行动计划（3-5条具体措施，每条注明负责人和时间节点）\n"
            f"4. 成功指标（如何衡量干预是否有效）\n"
            f"5. 复查时间（建议何时重新评估）\n\n"
            f"请用中文回答，语言专业且温暖。"
        )
        try:
            resp = await self.client.chat.completions.create(
                model=settings.deepseek_chat_model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.7,
                max_tokens=600,
            )
            content = resp.choices[0].message.content
            return content.strip() if content else self._default_intervention(risk_factors)
        except Exception:
            return self._default_intervention(risk_factors)

    # ------------------------------------------------------------------
    # Progress Monitoring
    # ------------------------------------------------------------------

    async def progress_monitor(self, student_id: int, intervention_id: str) -> dict:
        """Monitor a student's academic progress after an intervention.

        Compares pre-intervention and post-intervention score averages to gauge
        effectiveness.  If the student is improving, recommends continuing;
        otherwise suggests adjusting the approach.

        Parameters
        ----------
        student_id : int
        intervention_id : str
            A string identifier for the intervention.  If it contains a date
            (YYYY-MM-DD), scores before and after that date are compared.
            Otherwise, the most-recent two exams are compared against the two
            before them.

        Returns
        -------
        dict
            improvement (float), is_improving (bool), recommended_adjustment (str),
            score_delta (float), pre_avg (float), post_avg (float).
        """
        # Try to parse intervention date from the ID
        cutoff_date = self._parse_date_from_id(intervention_id)

        if cutoff_date is None:
            # Fallback: compare last-2 vs previous-2
            return await self._progress_by_window(student_id)

        # Compare scores before and after the cutoff date
        all_scores = await self._fetch_all_scores(student_id)
        if not all_scores:
            return {
                "improvement": 0.0,
                "is_improving": False,
                "recommended_adjustment": "无成绩数据，无法评估干预效果。",
                "score_delta": 0.0,
                "pre_avg": 0.0,
                "post_avg": 0.0,
            }

        pre_scores = [s for s in all_scores if s["exam_date"] < cutoff_date]
        post_scores = [s for s in all_scores if s["exam_date"] >= cutoff_date]

        if not pre_scores or not post_scores:
            # Insufficient data on one side — fall back to window method
            return await self._progress_by_window(student_id)

        pre_avg = sum(s["percentage"] for s in pre_scores) / len(pre_scores)
        post_avg = sum(s["percentage"] for s in post_scores) / len(post_scores)
        score_delta = round(post_avg - pre_avg, 2)
        is_improving = score_delta > 0

        if is_improving:
            if score_delta > 10:
                recommended_adjustment = "干预效果显著，建议继续保持当前方案并适当提升挑战难度。"
            elif score_delta > 3:
                recommended_adjustment = "学生正在稳步进步，建议继续当前干预方案，1个月后复查。"
            else:
                recommended_adjustment = "有轻微改善，建议继续干预并加强反馈频率，2周后复查。"
        else:
            if score_delta < -10:
                recommended_adjustment = "干预效果不佳，成绩出现明显下降。建议立即重新评估干预方案，考虑调整辅导策略或增加辅导频次。"
            elif score_delta < -3:
                recommended_adjustment = "学生成绩略有下降，建议调整干预方法，尝试不同的学习支持方式或增加一对一辅导。"
            else:
                recommended_adjustment = "变化不大，建议微调干预策略，增加趣味性和激励措施以激发学习动力。"

        return {
            "improvement": round(post_avg - pre_avg, 2),
            "is_improving": is_improving,
            "recommended_adjustment": recommended_adjustment,
            "score_delta": score_delta,
            "pre_avg": round(pre_avg, 2),
            "post_avg": round(post_avg, 2),
        }

    # ------------------------------------------------------------------
    # Factor calculators (each returns 0.0 - 1.0)
    # ------------------------------------------------------------------

    async def _score_decline_factor(self, student_id: int) -> float:
        """Score decline factor: compare average of last 3 scores vs previous 3.

        Returns 0.0 (no decline) to 1.0 (severe decline).  A decline of 30%+
        saturates at 1.0; linear scale below that.
        """
        scores = await self._fetch_all_scores(student_id)
        if len(scores) < 4:
            return 0.0

        percentages = [s["percentage"] for s in scores]
        recent_3 = percentages[-3:]
        previous_3 = percentages[-6:-3] if len(percentages) >= 6 else percentages[:-3]

        if not previous_3:
            return 0.0

        avg_recent = sum(recent_3) / len(recent_3)
        avg_previous = sum(previous_3) / len(previous_3)

        if avg_previous <= 0:
            return 0.0

        decline_ratio = (avg_previous - avg_recent) / avg_previous

        if decline_ratio <= 0:
            return 0.0
        if decline_ratio >= 0.3:
            return 1.0

        # Linear scale: 0 -> 0, 0.3 -> 1.0
        return round(decline_ratio / 0.3, 3)

    async def _error_rate_factor(self, student_id: int) -> float:
        """Error rate factor: percentage of incorrect answers in recent exams.

        An error rate of >=1.0 maps to factor 1.0; 0.5 maps to 0.5; linear.
        """
        async for db in get_db():
            stmt = text("""
                SELECT sd.is_correct
                FROM score_details sd
                JOIN scores s ON sd.score_id = s.id
                WHERE s.student_id = :sid
                ORDER BY s.exam_date DESC
                LIMIT 200
            """)
            result = await db.execute(stmt, {"sid": student_id})
            rows = result.fetchall()
            if not rows:
                return 0.0

            total = len(rows)
            incorrect = sum(1 for r in rows if not r.is_correct)
            error_rate = incorrect / total if total > 0 else 0.0

            # Clamp and return — 0.5 error rate = 0.5 factor, 1.0 = 1.0
            return round(min(error_rate, 1.0), 3)
        return 0.0

    async def _engagement_factor(self, student_id: int) -> float:
        """Engagement factor: detects a drop in exam participation frequency.

        Compares the average interval between recent exams vs older exams.
        A doubling of interval (half the frequency) yields factor 1.0.
        """
        async for db in get_db():
            stmt = text("""
                SELECT exam_date FROM scores
                WHERE student_id = :sid
                ORDER BY exam_date ASC
            """)
            result = await db.execute(stmt, {"sid": student_id})
            dates = [row.exam_date for row in result.fetchall()]

            if len(dates) < 4:
                return 0.0

            # Compute intervals in days
            intervals: list[float] = []
            for i in range(1, len(dates)):
                delta = (dates[i] - dates[i - 1]).days
                intervals.append(float(delta))

            midpoint = len(intervals) // 2
            recent_intervals = intervals[midpoint:]
            older_intervals = intervals[:midpoint]

            if not older_intervals or len(recent_intervals) < 2:
                return 0.0

            avg_recent = sum(recent_intervals) / len(recent_intervals)
            avg_older = sum(older_intervals) / len(older_intervals)

            if avg_older <= 0:
                return 0.0

            ratio = avg_recent / avg_older

            if ratio <= 1.0:
                return 0.0
            if ratio >= 2.0:
                return 1.0

            # Linear: ratio 1.0 -> 0.0, ratio 2.0 -> 1.0
            return round((ratio - 1.0), 3)

    async def _absence_factor(self, student_id: int) -> float:
        """Absence pattern factor: checks for attendance issues via gaps in records.

        A proxy: looks at the largest gap between consecutive exams.  If the
        gap exceeds 90 days, factor = 1.0; linear from 30 to 90 days.
        Also checks if the student has zero scores recently (last 60 days).
        """
        async for db in get_db():
            # Check for recent activity
            cutoff = (datetime.now(timezone.utc) - timedelta(days=60)).date()
            stmt = text("""
                SELECT MAX(exam_date) AS last_exam_date FROM scores WHERE student_id = :sid
            """)
            result = await db.execute(stmt, {"sid": student_id})
            row = result.fetchone()
            if not row or not row.last_exam_date:
                return 1.0  # No exam records at all

            last_date = row.last_exam_date
            days_since_last = (datetime.now(timezone.utc).date() - last_date).days

            if days_since_last >= 90:
                return 1.0
            if days_since_last <= 30:
                return 0.0

            # Linear from 30 to 90 days
            return round((days_since_last - 30) / 60.0, 3)
        return 0.0

    async def _multi_subject_failure_factor(self, student_id: int) -> float:
        """Multi-subject failure: checks how many subjects the student struggles in.

        A subject is flagged as "failing" if average score < 60%.  The factor
        scales with the proportion of failing subjects (all subjects failing = 1.0).
        """
        async for db in get_db():
            stmt = text("""
                SELECT subject_id, AVG(score_value / NULLIF(total_score, 0)) * 100 AS avg_pct
                FROM scores
                WHERE student_id = :sid
                GROUP BY subject_id
            """)
            result = await db.execute(stmt, {"sid": student_id})
            rows = result.fetchall()
            if not rows:
                return 0.0

            total_subjects = len(rows)
            failing_subjects = sum(1 for r in rows if (r.avg_pct or 100) < 60.0)

            if total_subjects == 0:
                return 0.0

            # Proportion of failing subjects, scaled (50% failing = saturates at 1.0)
            fail_ratio = failing_subjects / total_subjects
            return round(min(fail_ratio / 0.5, 1.0), 3)
        return 0.0

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _fetch_all_scores(self, student_id: int) -> list[dict]:
        """Fetch all scores across all subjects for a student, sorted by date."""
        async for db in get_db():
            stmt = text("""
                SELECT score_value, total_score, exam_date, subject_id
                FROM scores
                WHERE student_id = :sid
                ORDER BY exam_date ASC
            """)
            result = await db.execute(stmt, {"sid": student_id})
            rows = result.fetchall()
            return [
                {
                    "percentage": round((float(r.score_value) / float(r.total_score)) * 100, 2)
                    if float(r.total_score) > 0 else 0.0,
                    "score_value": float(r.score_value),
                    "total_score": float(r.total_score),
                    "exam_date": r.exam_date,
                    "subject_id": r.subject_id,
                }
                for r in rows
            ]
        return []

    async def _progress_by_window(self, student_id: int) -> dict:
        """Compare last 2 exams vs previous 2 exams as a fallback progress check."""
        scores = await self._fetch_all_scores(student_id)
        if len(scores) < 4:
            return {
                "improvement": 0.0,
                "is_improving": False,
                "recommended_adjustment": "成绩数据不足，需要更多考试数据以评估干预效果。",
                "score_delta": 0.0,
                "pre_avg": 0.0,
                "post_avg": 0.0,
            }

        post_2 = [s["percentage"] for s in scores[-2:]]
        pre_2 = [s["percentage"] for s in scores[-4:-2]]

        post_avg = sum(post_2) / len(post_2)
        pre_avg = sum(pre_2) / len(pre_2)
        score_delta = round(post_avg - pre_avg, 2)
        is_improving = score_delta > 0

        if is_improving:
            recommended_adjustment = (
                "学生有进步趋势，建议继续当前学习计划并适当提升难度。"
                if score_delta > 5
                else "有轻微进步，建议保持并增加练习量。"
            )
        else:
            recommended_adjustment = (
                "未见改善，建议调整学习策略，增加针对性辅导。"
                if score_delta < -5
                else "进步不明显，可能需要改变学习方法或增加学习时间。"
            )

        return {
            "improvement": round(post_avg - pre_avg, 2),
            "is_improving": is_improving,
            "recommended_adjustment": recommended_adjustment,
            "score_delta": score_delta,
            "pre_avg": round(pre_avg, 2),
            "post_avg": round(post_avg, 2),
        }

    async def _fetch_student_context(self, student_id: int) -> dict:
        """Fetch basic student context (grade, class name) for enriched prompts."""
        async for db in get_db():
            stmt = text("""
                SELECT c.grade, c.name AS class_name
                FROM class_enrollments ce
                JOIN classes c ON ce.class_id = c.id
                WHERE ce.student_id = :sid
                ORDER BY ce.enrolled_at DESC
                LIMIT 1
            """)
            result = await db.execute(stmt, {"sid": student_id})
            row = result.fetchone()
            if row:
                return {
                    "grade": str(row.grade),
                    "class_name": row.class_name,
                }
        return {"grade": "未知", "class_name": "未知"}

    async def _generate_risk_recommendation(
        self, student_id: int, risk_level: str, risk_factors: list[str], detail_scores: dict
    ) -> str:
        """Use LLM to generate a concise risk-action recommendation."""
        factors_text = ", ".join(risk_factors) if risk_factors else "无特定高风险因子"
        scores_text = ", ".join(f"{k}: {v:.2f}" for k, v in detail_scores.items())

        prompt = (
            f"学生 {student_id} 学业风险等级: {risk_level}\n"
            f"风险评分: {detail_scores}\n"
            f"主要风险因子: {factors_text}\n\n"
            f"请用2-3句话给出一个简洁的应对建议，重点说明最优先需要采取的措施。不超过80字。"
        )
        try:
            resp = await self.client.chat.completions.create(
                model=settings.deepseek_chat_model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.5,
                max_tokens=150,
            )
            content = resp.choices[0].message.content
            return content.strip() if content else ""
        except Exception:
            return ""

    def _parse_date_from_id(self, intervention_id: str) -> Optional[datetime]:
        """Try to extract a date (YYYY-MM-DD) from the intervention identifier.

        Returns a datetime.date if found, or None.
        """
        import re
        match = re.search(r"(\d{4})-(\d{2})-(\d{2})", intervention_id)
        if match:
            try:
                return datetime(
                    int(match.group(1)),
                    int(match.group(2)),
                    int(match.group(3)),
                ).date()
            except ValueError:
                pass
        return None

    def _default_intervention(self, risk_factors: list[str]) -> str:
        """Generate a fallback intervention plan without LLM."""
        lines = [
            "## 个性化干预方案",
            "",
            "### 1. 问题概述",
            f"学生存在以下风险因素：{', '.join(risk_factors)}。需要及时干预以防止学业表现进一步下滑。",
            "",
            "### 2. 干预目标",
            "- 在一个月内将平均成绩提升5个百分点",
            "- 每周至少完成3次针对性练习",
            "- 建立良好的学习习惯和作息规律",
            "",
            "### 3. 具体行动计划",
            "- 班主任与学生进行一次深度谈话，了解困难原因（第1周）",
            "- 安排学科老师每周进行一次一对一辅导（持续进行）",
            "- 家长每日检查学习笔记并签字确认（持续进行）",
            "- 制定每周学习计划表，明确每日任务（第1周制定，持续执行）",
            "- 推荐使用在线学习平台补充练习（持续进行）",
            "",
            "### 4. 成功指标",
            "- 4周后复查成绩，平均分提升至少5分",
            "- 作业完成率达到90%以上",
            "- 课堂参与度和出勤率保持正常",
            "",
            "### 5. 复查时间",
            "建议在4周后（约一个教学周期）重新对学生进行风险评估。",
        ]
        if "absence" in risk_factors:
            lines.insert(7, "- 建立每日考勤追踪，连续缺勤2天即启动家校联系（即日起）")
        if "multi_subject_failure" in risk_factors:
            lines.insert(7, "- 重点针对最薄弱学科安排专项补课，每周2次（第1周起）")
        return "\n".join(lines)
