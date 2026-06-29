"""Performance Analyzer — trend analysis, anomaly detection, cohort comparison."""
import math
from datetime import datetime, timedelta, timezone
from typing import Optional
from sqlalchemy import text
from app.core.database import get_db
from openai import AsyncOpenAI
from app.core.config import settings


class PerformanceAnalyzer:
    """Analyzes student performance through trends, anomalies, and cohort benchmarking."""

    def __init__(self):
        self.client = AsyncOpenAI(api_key=settings.deepseek_api_key, base_url=settings.deepseek_base_url)

    # ------------------------------------------------------------------
    # Trend Analysis
    # ------------------------------------------------------------------

    async def trend_analysis(self, student_id: int, subject_id: int, days: int = 90) -> dict:
        """Analyze score trends over time.

        Queries the scores table for the given student+subject over the specified
        day range.  Computes a 3-point moving average, fits a simple linear
        regression on the score percentages, categorises the trend direction, and
        produces a naive linear forecast for the next exam.

        Returns
        -------
        dict
            Keys: trend, slope, moving_averages, scores, improvement_rate,
            forecast_next_score, mean_pct, std_pct, data_points.
        """
        scores = await self._fetch_scores(student_id, subject_id, days)

        if len(scores) < 2:
            return {
                "trend": "insufficient_data",
                "slope": 0.0,
                "moving_averages": [],
                "scores": scores,
                "improvement_rate": 0.0,
                "forecast_next_score": None,
                "mean_pct": scores[0]["percentage"] if scores else 0.0,
                "std_pct": 0.0,
                "data_points": len(scores),
            }

        percentages = [s["percentage"] for s in scores]
        n = len(percentages)

        # --- moving average (window = 3) ---
        moving_averages: list[Optional[float]] = []
        for i in range(n):
            if i >= 2:
                ma = sum(percentages[i - 2 : i + 1]) / 3.0
                moving_averages.append(round(ma, 2))
            else:
                moving_averages.append(None)

        # --- simple linear regression on (index, percentage) ---
        x_mean = (n - 1) / 2.0
        y_mean = sum(percentages) / n

        numerator = sum((i - x_mean) * (percentages[i] - y_mean) for i in range(n))
        denominator = sum((i - x_mean) ** 2 for i in range(n))

        if denominator == 0:
            slope = 0.0
        else:
            slope = numerator / denominator

        # Normalise slope to per-exam change (divide by n to get per-exam delta)
        slope_per_exam = slope

        if slope_per_exam > 0.02:
            trend = "up"
        elif slope_per_exam < -0.02:
            trend = "down"
        else:
            trend = "stable"

        # --- improvement rate (last vs first) ---
        first_pct = percentages[0]
        last_pct = percentages[-1]
        if first_pct > 0:
            improvement_rate = round((last_pct - first_pct) / first_pct, 4)
        else:
            improvement_rate = 0.0

        # --- forecast: linear projection for next exam ---
        forecast_next_score = round(y_mean + slope * n, 2)
        forecast_next_score = max(0.0, min(100.0, forecast_next_score))

        # --- descriptive stats ---
        variance = sum((p - y_mean) ** 2 for p in percentages) / n
        std_pct = round(math.sqrt(variance), 2)

        return {
            "trend": trend,
            "slope": round(slope_per_exam, 4),
            "moving_averages": moving_averages,
            "scores": scores,
            "improvement_rate": improvement_rate,
            "forecast_next_score": forecast_next_score,
            "mean_pct": round(y_mean, 2),
            "std_pct": std_pct,
            "data_points": n,
        }

    # ------------------------------------------------------------------
    # Anomaly Detection
    # ------------------------------------------------------------------

    async def anomaly_detect(self, scores: list[dict]) -> list[dict]:
        """Detect anomalous scores using IQR and consecutive-drop heuristics.

        Expects each element of ``scores`` to contain at least ``score_value``,
        ``total_score``, and ``exam_date``.

        Returns a list of anomaly dictionaries, each with:
          exam_date, score_value, percentage, anomaly_type, severity, description.
        """
        if not scores:
            return []

        # Build percentage list and keep index mapping
        percentages: list[float] = []
        enriched: list[dict] = []
        for s in scores:
            sv = float(s.get("score_value", 0))
            ts = float(s.get("total_score", 100))
            pct = round((sv / ts) * 100, 2) if ts > 0 else 0.0
            percentages.append(pct)
            enriched.append({
                "exam_date": s.get("exam_date", ""),
                "score_value": sv,
                "total_score": ts,
                "percentage": pct,
            })

        anomalies: list[dict] = []

        # --- IQR method ---
        sorted_pcts = sorted(percentages)
        n = len(sorted_pcts)
        q1 = sorted_pcts[int(n * 0.25)] if n >= 4 else sorted_pcts[0]
        q3 = sorted_pcts[int(n * 0.75)] if n >= 4 else sorted_pcts[-1]
        iqr = q3 - q1
        lower_bound = q1 - 1.5 * iqr
        upper_bound = q3 + 1.5 * iqr

        for i, pct in enumerate(percentages):
            if pct < lower_bound:
                severity = "high" if pct < lower_bound - iqr else "medium"
                anomalies.append({
                    "exam_date": enriched[i]["exam_date"],
                    "score_value": enriched[i]["score_value"],
                    "percentage": pct,
                    "anomaly_type": "outlier",
                    "severity": severity,
                    "description": f"Score {pct}% is below the IQR lower bound of {round(lower_bound, 1)}% (Q1={round(q1,1)}, Q3={round(q3,1)}, IQR={round(iqr,1)})",
                })
            elif pct > upper_bound:
                anomalies.append({
                    "exam_date": enriched[i]["exam_date"],
                    "score_value": enriched[i]["score_value"],
                    "percentage": pct,
                    "anomaly_type": "spike",
                    "severity": "low",
                    "description": f"Score {pct}% is above the IQR upper bound of {round(upper_bound, 1)}% — unusual improvement",
                })

        # --- consecutive drop (>20% from previous) ---
        for i in range(1, len(percentages)):
            prev = percentages[i - 1]
            curr = percentages[i]
            if prev > 0 and (prev - curr) > 20:
                drop_pct = round(((prev - curr) / prev) * 100, 1)
                severity = "high" if drop_pct > 30 else "medium"
                # Avoid duplicate: only add if not already flagged as IQR outlier
                already_flagged = any(
                    a["exam_date"] == enriched[i]["exam_date"] and a["anomaly_type"] in ("outlier",)
                    for a in anomalies
                )
                if not already_flagged:
                    anomalies.append({
                        "exam_date": enriched[i]["exam_date"],
                        "score_value": enriched[i]["score_value"],
                        "percentage": curr,
                        "anomaly_type": "drop",
                        "severity": severity,
                        "description": f"Score dropped from {prev}% to {curr}% ({drop_pct}% decline from previous exam)",
                    })

        # Sort by exam_date
        anomalies.sort(key=lambda a: str(a["exam_date"]))
        return anomalies

    # ------------------------------------------------------------------
    # Cohort Comparison
    # ------------------------------------------------------------------

    async def cohort_compare(self, student_id: int, class_id: int, subject_id: int) -> dict:
        """Compare a student's performance against their class cohort.

        Queries class enrollment to get all student_ids in the class.  Computes
        the average score for every student in the class for the given subject,
        then derives percentile rank, gap from mean, trend comparison, and
        top-performer benchmark.

        Returns
        -------
        dict
            Keys: student_avg, class_avg, percentile_rank, gap_from_mean,
            trend_vs_class, top_performer_avg, student_count.
        """
        import statistics as stats_lib

        # 1. Get all students in the class
        student_ids = await self._fetch_class_students(class_id)
        if not student_ids:
            return {
                "student_avg": 0.0,
                "class_avg": 0.0,
                "percentile_rank": 0.0,
                "gap_from_mean": 0.0,
                "trend_vs_class": "unknown",
                "top_performer_avg": 0.0,
                "student_count": 0,
            }

        # 2. Compute average percentage for each student
        class_averages: dict[int, float] = {}
        for sid in student_ids:
            avg = await self._fetch_student_avg(sid, subject_id)
            class_averages[sid] = avg

        student_avg = class_averages.get(student_id, 0.0)

        # 3. Class-wide stats
        all_avgs = list(class_averages.values())
        if not all_avgs:
            return {
                "student_avg": student_avg,
                "class_avg": 0.0,
                "percentile_rank": 0.0,
                "gap_from_mean": 0.0,
                "trend_vs_class": "unknown",
                "top_performer_avg": 0.0,
                "student_count": 0,
            }

        class_mean = sum(all_avgs) / len(all_avgs)

        # Percentile rank: fraction of students scoring <= student
        count_below = sum(1 for a in all_avgs if a <= student_avg)
        percentile_rank = round((count_below / len(all_avgs)) * 100, 1)

        gap_from_mean = round(student_avg - class_mean, 2)

        # Top 10% average
        sorted_avgs = sorted(all_avgs, reverse=True)
        top_count = max(1, int(len(sorted_avgs) * 0.1))
        top_performer_avg = round(sum(sorted_avgs[:top_count]) / top_count, 2)

        # 4. Trend vs class — compare recent trajectory of student vs class
        student_trend = await self._compute_recent_trend(student_id, subject_id)
        class_trend = await self._compute_class_recent_trend(student_ids, subject_id)

        if student_trend > 0 and class_trend > 0:
            trend_vs_class = "outperforming"
        elif student_trend < 0 and class_trend < 0:
            trend_vs_class = "declining_with_class"
        elif student_trend > 0 and class_trend <= 0:
            trend_vs_class = "improving_while_class_stable"
        elif student_trend < 0 and class_trend >= 0:
            trend_vs_class = "falling_behind"
        else:
            trend_vs_class = "stable"

        return {
            "student_avg": round(student_avg, 2),
            "class_avg": round(class_mean, 2),
            "percentile_rank": percentile_rank,
            "gap_from_mean": gap_from_mean,
            "trend_vs_class": trend_vs_class,
            "top_performer_avg": top_performer_avg,
            "student_count": len(student_ids),
        }

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _fetch_scores(self, student_id: int, subject_id: int, days: int) -> list[dict]:
        """Fetch scores from DB and return list with percentage pre-computed."""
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
                    "percentage": round((float(r.score_value) / float(r.total_score)) * 100, 2)
                    if float(r.total_score) > 0
                    else 0.0,
                }
                for r in rows
            ]
        return []

    async def _fetch_student_avg(self, student_id: int, subject_id: int) -> float:
        """Return the average score percentage for a student in a subject."""
        async for db in get_db():
            stmt = text("""
                SELECT AVG(score_value / NULLIF(total_score, 0)) * 100 AS avg_pct
                FROM scores
                WHERE student_id = :sid AND subject_id = :subid
            """)
            result = await db.execute(stmt, {"sid": student_id, "subid": subject_id})
            row = result.fetchone()
            if row and row.avg_pct is not None:
                return round(float(row.avg_pct), 2)
        return 0.0

    async def _fetch_class_students(self, class_id: int) -> list[int]:
        """Get all student IDs enrolled in a class."""
        async for db in get_db():
            stmt = text("""
                SELECT student_id FROM class_enrollments WHERE class_id = :cid
            """)
            result = await db.execute(stmt, {"cid": class_id})
            return [int(r.student_id) for r in result.fetchall()]
        return []

    async def _compute_recent_trend(self, student_id: int, subject_id: int, window: int = 3) -> float:
        """Compute a recent trend slope for a single student (last *window* exams)."""
        async for db in get_db():
            stmt = text("""
                SELECT score_value, total_score
                FROM scores
                WHERE student_id = :sid AND subject_id = :subid
                ORDER BY exam_date DESC
                LIMIT :lim
            """)
            result = await db.execute(stmt, {"sid": student_id, "subid": subject_id, "lim": window})
            rows = result.fetchall()
            pcts = [
                (float(r.score_value) / float(r.total_score)) * 100
                if float(r.total_score) > 0
                else 0.0
                for r in reversed(rows)
            ]
            if len(pcts) < 2:
                return 0.0
            return (pcts[-1] - pcts[0]) / max(len(pcts) - 1, 1)
        return 0.0

    async def _compute_class_recent_trend(self, student_ids: list[int], subject_id: int, window: int = 3) -> float:
        """Compute an aggregate recent trend slope for a group of students."""
        trends: list[float] = []
        for sid in student_ids:
            t = await self._compute_recent_trend(sid, subject_id, window)
            trends.append(t)
        if not trends:
            return 0.0
        return sum(trends) / len(trends)
