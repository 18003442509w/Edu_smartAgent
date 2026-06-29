"""Growth Reporter — individual, class, and grade-level reports."""
import math
from collections import Counter, defaultdict
from typing import Optional
from sqlalchemy import text
from app.core.database import get_db
from openai import AsyncOpenAI
from app.core.config import settings


class GrowthReporter:
    """Generates growth reports at individual, class, and grade levels."""

    def __init__(self):
        self.client = AsyncOpenAI(api_key=settings.deepseek_api_key, base_url=settings.deepseek_base_url)

    # ------------------------------------------------------------------
    # Individual Report
    # ------------------------------------------------------------------

    async def individual_report(self, student_id: int, subject_id: int) -> dict:
        """Generate a comprehensive individual student growth report.

        Queries all scores and error details for the student in the given subject.
        Computes statistics, trend data, identifies strengths/weaknesses, and uses
        the LLM to synthesize personalised recommendations.

        Returns
        -------
        dict
            Keys: overall_stats, trend_chart_data, strength_areas, weakness_areas,
            improvement_from_baseline, projected_score, recommendations, error_summary.
        """
        scores = await self._fetch_student_scores(student_id, subject_id)
        if not scores:
            return {
                "error": "no_score_data",
                "message": f"未找到学生 {student_id} 在学科 {subject_id} 的成绩数据",
            }

        stats = self._compute_statistics([s["percentage"] for s in scores])

        # Trend chart data
        trend_chart_data = [
            {"exam_date": s["exam_date"], "percentage": s["percentage"], "exam_type": s["exam_type"]}
            for s in scores
        ]

        # Improvement from baseline (first score)
        first_pct = scores[0]["percentage"]
        last_pct = scores[-1]["percentage"]
        improvement_from_baseline = round(last_pct - first_pct, 2)

        # Projected next score: simple average-of-recent projection
        recent_window = min(5, len(scores))
        recent_avgs = [s["percentage"] for s in scores[-recent_window:]]
        projected_score = round(sum(recent_avgs) / len(recent_avgs), 2) if recent_avgs else 0.0

        # Error analysis for strengths/weaknesses
        error_details = await self._fetch_student_errors(student_id, subject_id)
        topic_stats: dict[str, dict] = {}
        for e in error_details:
            tag = e.get("topic_tag", "未分类")
            if tag not in topic_stats:
                topic_stats[tag] = {"total": 0, "errors": 0}
            topic_stats[tag]["total"] += 1
            topic_stats[tag]["errors"] += 1

        strength_areas: list[dict] = []
        weakness_areas: list[dict] = []
        for topic, info in topic_stats.items():
            rate = info["errors"] / info["total"] if info["total"] > 0 else 0.0
            entry = {"topic": topic, "total_questions": info["total"], "error_rate": round(rate, 3)}
            if rate <= 0.3:
                strength_areas.append(entry)
            else:
                weakness_areas.append(entry)

        strength_areas.sort(key=lambda x: x["error_rate"])
        weakness_areas.sort(key=lambda x: x["error_rate"], reverse=True)

        # LLM recommendations
        recommendations = await self._generate_individual_recommendations(
            student_id=student_id,
            stats=stats,
            weakness_areas=weakness_areas[:5],
            improvement=improvement_from_baseline,
        )

        return {
            "overall_stats": stats,
            "trend_chart_data": trend_chart_data,
            "strength_areas": strength_areas,
            "weakness_areas": weakness_areas,
            "improvement_from_baseline": improvement_from_baseline,
            "projected_score": projected_score,
            "recommendations": recommendations,
            "error_summary": {
                "total_questions_analyzed": len(error_details),
                "weak_topic_count": len(weakness_areas),
                "strong_topic_count": len(strength_areas),
            },
        }

    # ------------------------------------------------------------------
    # Class Report
    # ------------------------------------------------------------------

    async def class_report(self, class_id: int, subject_id: int) -> dict:
        """Generate a class-level growth report.

        Aggregates scores for all enrolled students and produces distribution,
        top/bottom performers, common weaknesses, and teaching recommendations.

        Returns
        -------
        dict
            Keys: class_average, distribution, top_performers, bottom_performers,
            improvement_trend, common_weaknesses, teaching_recommendations, student_count.
        """
        student_ids = await self._fetch_class_students(class_id)
        if not student_ids:
            return {
                "error": "no_students",
                "message": f"班级 {class_id} 没有注册学生",
            }

        # Collect all scores
        all_scores: list[float] = []
        student_avgs: dict[int, float] = {}
        for sid in student_ids:
            scores = await self._fetch_student_scores(sid, subject_id)
            if scores:
                avg = sum(s["percentage"] for s in scores) / len(scores)
                student_avgs[sid] = avg
                all_scores.append(avg)

        if not all_scores:
            return {
                "error": "no_score_data",
                "message": f"班级 {class_id} 在学科 {subject_id} 无成绩数据",
            }

        # Distribution: 5 buckets
        distribution = self._build_distribution(all_scores, buckets=5)

        # Top 10% and bottom 10%
        sorted_students = sorted(student_avgs.items(), key=lambda x: x[1], reverse=True)
        top_count = max(1, int(len(sorted_students) * 0.1))
        bottom_count = max(1, int(len(sorted_students) * 0.1))

        top_performers = [
            {"student_id": sid, "average_score": round(avg, 2)}
            for sid, avg in sorted_students[:top_count]
        ]
        bottom_performers = [
            {"student_id": sid, "average_score": round(avg, 2)}
            for sid, avg in sorted_students[-bottom_count:]
        ]

        # Improvement trend: average recent score change across class
        trends: list[float] = []
        for sid in student_ids:
            scores = await self._fetch_student_scores(sid, subject_id)
            if len(scores) >= 2:
                recent = scores[-3:] if len(scores) >= 3 else scores
                earlier = scores[: -len(recent)] if len(scores) > len(recent) else scores[:1]
                if earlier:
                    avg_recent = sum(s["percentage"] for s in recent) / len(recent)
                    avg_earlier = sum(s["percentage"] for s in earlier) / len(earlier)
                    trends.append(avg_recent - avg_earlier)

        improvement_trend = round(sum(trends) / len(trends), 2) if trends else 0.0

        # Common weaknesses across the class
        common_weaknesses = await self._find_common_weaknesses(student_ids, subject_id)

        # Teaching recommendations via LLM
        teaching_recommendations = await self._generate_class_recommendations(
            class_id=class_id,
            class_avg=round(sum(all_scores) / len(all_scores), 2),
            distribution=distribution,
            common_weaknesses=common_weaknesses,
            improvement_trend=improvement_trend,
        )

        return {
            "class_average": round(sum(all_scores) / len(all_scores), 2),
            "distribution": distribution,
            "top_performers": top_performers,
            "bottom_performers": bottom_performers,
            "improvement_trend": improvement_trend,
            "common_weaknesses": common_weaknesses,
            "teaching_recommendations": teaching_recommendations,
            "student_count": len(student_ids),
        }

    # ------------------------------------------------------------------
    # Grade Report
    # ------------------------------------------------------------------

    async def grade_report(self, grade: str, subject_id: int) -> dict:
        """Generate a grade-level report aggregating all classes in the grade.

        Returns
        -------
        dict
            Keys: grade_average, class_comparisons, overall_trend,
            curriculum_alignment_score, class_count.
        """
        # Find all classes for the grade
        async for db in get_db():
            stmt = text("""
                SELECT id, name FROM classes WHERE grade = :grade
                ORDER BY id ASC
            """)
            result = await db.execute(stmt, {"grade": int(grade) if grade.isdigit() else grade})
            class_rows = result.fetchall()

            if not class_rows:
                return {"error": "no_classes", "message": f"年级 {grade} 没有班级"}

            class_comparisons: list[dict] = []
            all_class_avgs: list[float] = []

            for crow in class_rows:
                class_id = int(crow.id)
                class_name = crow.name
                avg_info = await self._compute_class_avg(class_id, subject_id)
                if avg_info["student_count"] > 0:
                    class_comparisons.append({
                        "class_id": class_id,
                        "class_name": class_name,
                        "average_score": avg_info["average"],
                        "student_count": avg_info["student_count"],
                    })
                    all_class_avgs.append(avg_info["average"])

            grade_average = round(sum(all_class_avgs) / len(all_class_avgs), 2) if all_class_avgs else 0.0

            # Overall trend: average of class trends
            overall_trend = 0.0
            trend_values: list[float] = []
            for crow in class_rows:
                class_id = int(crow.id)
                trend = await self._compute_class_trend(class_id, subject_id)
                trend_values.append(trend)
            if trend_values:
                overall_trend = round(sum(trend_values) / len(trend_values), 2)

            # Curriculum alignment: check which subjects are being assessed
            curriculum_alignment_score = await self._curriculum_alignment(grade)

            return {
                "grade_average": grade_average,
                "class_comparisons": class_comparisons,
                "overall_trend": overall_trend,
                "curriculum_alignment_score": curriculum_alignment_score,
                "class_count": len(class_rows),
            }

        return {"error": "database_error", "message": "无法访问数据库"}

    # ------------------------------------------------------------------
    # Statistics helper
    # ------------------------------------------------------------------

    def _compute_statistics(self, values: list[float]) -> dict:
        """Compute basic descriptive statistics for a list of numbers.

        Returns mean, median, std, min, max, q1, q3, count.
        """
        if not values:
            return {
                "mean": 0.0, "median": 0.0, "std": 0.0,
                "min": 0.0, "max": 0.0, "q1": 0.0, "q3": 0.0, "count": 0,
            }

        sorted_vals = sorted(values)
        n = len(sorted_vals)
        mean_val = sum(sorted_vals) / n

        # Median
        if n % 2 == 0:
            median_val = (sorted_vals[n // 2 - 1] + sorted_vals[n // 2]) / 2.0
        else:
            median_val = sorted_vals[n // 2]

        # Standard deviation (population)
        variance = sum((x - mean_val) ** 2 for x in sorted_vals) / n
        std_val = math.sqrt(variance)

        # Quartiles
        def percentile_at(seq: list[float], pct: float) -> float:
            k = (len(seq) - 1) * pct
            f = int(k)
            c = k - f
            if f + 1 < len(seq):
                return seq[f] + c * (seq[f + 1] - seq[f])
            return seq[f]

        q1 = percentile_at(sorted_vals, 0.25)
        q3 = percentile_at(sorted_vals, 0.75)

        return {
            "mean": round(mean_val, 2),
            "median": round(median_val, 2),
            "std": round(std_val, 2),
            "min": round(sorted_vals[0], 2),
            "max": round(sorted_vals[-1], 2),
            "q1": round(q1, 2),
            "q3": round(q3, 2),
            "count": n,
        }

    # ------------------------------------------------------------------
    # Distribution builder
    # ------------------------------------------------------------------

    def _build_distribution(self, values: list[float], buckets: int = 5) -> list[dict]:
        """Build a histogram distribution with the given number of buckets."""
        if not values:
            return []
        min_val = min(values)
        max_val = max(values)
        if min_val == max_val:
            return [{"range": f"{min_val:.0f}-{max_val:.0f}", "count": len(values), "label": "uniform"}]
        bucket_width = (max_val - min_val) / buckets
        dist: list[dict] = []
        for i in range(buckets):
            lower = min_val + i * bucket_width
            upper = lower + bucket_width
            count = sum(1 for v in values if lower <= v < upper)
            # Include max value in the last bucket
            if i == buckets - 1:
                count = sum(1 for v in values if lower <= v <= upper)
            dist.append({
                "range": f"{lower:.0f}-{upper:.0f}",
                "count": count,
                "label": f"bucket_{i+1}",
            })
        return dist

    # ------------------------------------------------------------------
    # LLM recommendation generators
    # ------------------------------------------------------------------

    async def _generate_individual_recommendations(
        self,
        student_id: int,
        stats: dict,
        weakness_areas: list[dict],
        improvement: float,
    ) -> str:
        """Use LLM to generate personalized learning recommendations."""
        weakness_text = "\n".join(
            f"- {w['topic']} (错误率: {w['error_rate']:.0%})"
            for w in weakness_areas[:5]
        ) if weakness_areas else "无明显弱项"

        prompt = (
            f"根据以下学生成绩数据，提供3-5条有针对性的学习建议：\n\n"
            f"学生ID: {student_id}\n"
            f"平均分: {stats['mean']:.1f}%, 中位数: {stats['median']:.1f}%\n"
            f"标准差: {stats['std']:.1f}\n"
            f"进步幅度: {improvement:+.1f}个百分点\n"
            f"薄弱知识点:\n{weakness_text}\n\n"
            f"请用简洁实用的语言给出建议，每条建议不超过60字，重点放在针对性练习和复习策略上。"
        )
        try:
            resp = await self.client.chat.completions.create(
                model=settings.deepseek_chat_model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.6,
                max_tokens=400,
            )
            content = resp.choices[0].message.content
            return content.strip() if content else "请保持当前学习习惯，继续努力。"
        except Exception:
            if improvement < 0:
                return "建议增加基础概念复习频率，针对薄弱知识点进行专项练习。"
            elif weakness_areas:
                top_weak = weakness_areas[0]
                return f"重点关注「{top_weak['topic']}」的学习，通过错题本整理和概念图梳理来加深理解。"
            return "保持现有学习节奏，可适当增加拓展练习以巩固优势。"

    async def _generate_class_recommendations(
        self,
        class_id: int,
        class_avg: float,
        distribution: list[dict],
        common_weaknesses: list[dict],
        improvement_trend: float,
    ) -> str:
        """Use LLM to generate teaching strategy recommendations for a class."""
        weak_text = "\n".join(
            f"- {w['topic']} (影响 {w['student_count']} 名学生)"
            for w in common_weaknesses[:5]
        ) if common_weaknesses else "无显著共性薄弱点"

        dist_text = ", ".join(
            f"{d['range']}: {d['count']}人" for d in distribution
        )

        prompt = (
            f"根据以下班级成绩数据，为教师提供3-5条教学策略建议：\n\n"
            f"班级ID: {class_id}\n"
            f"班级平均分: {class_avg:.1f}%\n"
            f"成绩分布: {dist_text}\n"
            f"整体进步趋势: {improvement_trend:+.1f}个百分点\n"
            f"共性薄弱知识点:\n{weak_text}\n\n"
            f"请从教学设计、分层辅导、针对性复习等角度给出建议，每条建议不超过80字。"
        )
        try:
            resp = await self.client.chat.completions.create(
                model=settings.deepseek_chat_model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.6,
                max_tokens=500,
            )
            content = resp.choices[0].message.content
            return content.strip() if content else "建议组织分层教学，针对薄弱知识点加强练习。"
        except Exception:
            return "建议组织分层辅导，针对共性薄弱知识点开展专题复习，同时关注成绩分布两端的学生的个性化需求。"

    # ------------------------------------------------------------------
    # Internal DB helpers
    # ------------------------------------------------------------------

    async def _fetch_student_scores(self, student_id: int, subject_id: int) -> list[dict]:
        """Fetch all scores for a given student+subject, ordered by date."""
        async for db in get_db():
            stmt = text("""
                SELECT score_value, total_score, exam_date, exam_type, term
                FROM scores
                WHERE student_id = :sid AND subject_id = :subid
                ORDER BY exam_date ASC
            """)
            result = await db.execute(stmt, {"sid": student_id, "subid": subject_id})
            rows = result.fetchall()
            return [
                {
                    "percentage": round((float(r.score_value) / float(r.total_score)) * 100, 2)
                    if float(r.total_score) > 0 else 0.0,
                    "score_value": float(r.score_value),
                    "total_score": float(r.total_score),
                    "exam_date": str(r.exam_date),
                    "exam_type": r.exam_type,
                    "term": r.term,
                }
                for r in rows
            ]
        return []

    async def _fetch_student_errors(self, student_id: int, subject_id: int) -> list[dict]:
        """Fetch error detail records for a student+subject."""
        async for db in get_db():
            stmt = text("""
                SELECT sd.topic_tag, sd.is_correct, sd.error_pattern
                FROM score_details sd
                JOIN scores s ON sd.score_id = s.id
                WHERE s.student_id = :sid AND s.subject_id = :subid
            """)
            result = await db.execute(stmt, {"sid": student_id, "subid": subject_id})
            rows = result.fetchall()
            return [
                {"topic_tag": r.topic_tag, "is_correct": r.is_correct, "error_pattern": r.error_pattern}
                for r in rows
            ]
        return []

    async def _fetch_class_students(self, class_id: int) -> list[int]:
        """Get all student IDs enrolled in a class."""
        async for db in get_db():
            stmt = text("SELECT student_id FROM class_enrollments WHERE class_id = :cid")
            result = await db.execute(stmt, {"cid": class_id})
            return [int(r.student_id) for r in result.fetchall()]
        return []

    async def _compute_class_avg(self, class_id: int, subject_id: int) -> dict:
        """Compute the average score for a class in a given subject."""
        async for db in get_db():
            stmt = text("""
                SELECT AVG(s.score_value / NULLIF(s.total_score, 0)) * 100 AS avg_pct,
                       COUNT(DISTINCT s.student_id) AS student_cnt
                FROM scores s
                JOIN class_enrollments ce ON s.student_id = ce.student_id
                WHERE ce.class_id = :cid AND s.subject_id = :subid
            """)
            result = await db.execute(stmt, {"cid": class_id, "subid": subject_id})
            row = result.fetchone()
            if row and row.avg_pct is not None:
                return {"average": round(float(row.avg_pct), 2), "student_count": int(row.student_cnt)}
        return {"average": 0.0, "student_count": 0}

    async def _compute_class_trend(self, class_id: int, subject_id: int) -> float:
        """Compute the recent trend (average change) for a class."""
        async for db in get_db():
            stmt = text("""
                SELECT s.student_id, s.score_value, s.total_score, s.exam_date
                FROM scores s
                JOIN class_enrollments ce ON s.student_id = ce.student_id
                WHERE ce.class_id = :cid AND s.subject_id = :subid
                ORDER BY s.student_id, s.exam_date ASC
            """)
            result = await db.execute(stmt, {"cid": class_id, "subid": subject_id})
            rows = result.fetchall()
            if not rows:
                return 0.0

            grouped: dict[int, list[float]] = defaultdict(list)
            for r in rows:
                pct = (float(r.score_value) / float(r.total_score)) * 100 if float(r.total_score) > 0 else 0.0
                grouped[int(r.student_id)].append(pct)

            trends: list[float] = []
            for pcts in grouped.values():
                if len(pcts) >= 2:
                    trends.append(pcts[-1] - pcts[0])
            return round(sum(trends) / len(trends), 2) if trends else 0.0
        return 0.0

    async def _find_common_weaknesses(self, student_ids: list[int], subject_id: int) -> list[dict]:
        """Find topics that are commonly weak across multiple students in a class."""
        topic_error_rates: dict[str, list[float]] = defaultdict(list)
        topic_student_counts: dict[str, set[int]] = defaultdict(set)

        for sid in student_ids:
            errors = await self._fetch_student_errors(sid, subject_id)
            topic_buckets: dict[str, list[bool]] = defaultdict(list)
            for e in errors:
                tag = e.get("topic_tag", "未分类")
                topic_buckets[tag].append(e.get("is_correct", True))

            for tag, corrects in topic_buckets.items():
                total = len(corrects)
                errs = sum(1 for c in corrects if not c)
                if total >= 2 and errs >= 2:
                    rate = errs / total
                    topic_error_rates[tag].append(rate)
                    topic_student_counts[tag].add(sid)

        # Rank by number of affected students descending
        results: list[dict] = []
        for topic, rates in topic_error_rates.items():
            results.append({
                "topic": topic,
                "student_count": len(topic_student_counts[topic]),
                "avg_error_rate": round(sum(rates) / len(rates), 3),
            })
        results.sort(key=lambda x: x["student_count"], reverse=True)
        return results[:10]

    async def _curriculum_alignment(self, grade: str) -> float:
        """Compute a simple curriculum alignment score based on assessment coverage."""
        async for db in get_db():
            stmt = text("""
                SELECT COUNT(DISTINCT s.subject_id) AS assessed_subjects,
                       (SELECT COUNT(*) FROM subjects) AS total_subjects
                FROM scores s
                JOIN class_enrollments ce ON s.student_id = ce.student_id
                JOIN classes c ON ce.class_id = c.id
                WHERE c.grade = :grade
            """)
            result = await db.execute(stmt, {"grade": int(grade) if grade.isdigit() else grade})
            row = result.fetchone()
            if row and row.total_subjects and row.total_subjects > 0:
                return round(float(row.assessed_subjects) / float(row.total_subjects), 2)
        return 0.0
