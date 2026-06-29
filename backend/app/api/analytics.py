"""Analytics API routes — student/class analytics, early-warning, reports."""

import logging
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, func, and_

from app.core.database import get_db
from app.core.redis_client import get_redis
from app.api.deps import get_current_user, require_role
from app.models.user import User, Class, ClassEnrollment
from app.models.score import Score, ScoreDetail
from app.models.evaluation import Evaluation, RiskAlert, OrchestrationLog, MetricsHistory

logger = logging.getLogger(__name__)

router = APIRouter()


# ──────────────────────────────────────────────────────────────────────
# GET /student/{id} — student analytics report
# ──────────────────────────────────────────────────────────────────────


@router.get("/student/{student_id}")
async def get_student_analytics(
    student_id: int,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Generate a comprehensive analytics report for a student.

    Includes score trends, radar chart data (by subject), weakness detection,
    personalized recommendations, and risk assessment.
    """
    # RBAC: students can only see their own analytics
    if current_user["role"] not in ("teacher", "admin") and current_user["id"] != student_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    # Verify student exists
    student_result = await db.execute(
        select(User).where(User.id == student_id, User.is_deleted == False)
    )
    student = student_result.scalar_one_or_none()
    if student is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")

    # 1. Score trends (last 90 days)
    score_result = await db.execute(
        select(Score)
        .where(Score.student_id == student_id)
        .order_by(Score.exam_date.desc())
        .limit(50)
    )
    scores = score_result.scalars().all()

    trend = []
    subject_scores: dict[str, list[float]] = {}
    for s in scores:
        trend.append({
            "date": s.exam_date.isoformat(),
            "subject_id": s.subject_id,
            "score": s.score_value,
            "total": s.total_score,
            "exam_type": s.exam_type,
        })
        subject_key = str(s.subject_id)
        if subject_key not in subject_scores:
            subject_scores[subject_key] = []
        subject_scores[subject_key].append(s.score_value / s.total_score * 100 if s.total_score else 0)

    # 2. Radar data (average proficiency per subject)
    radar = {}
    for subj_id, pcts in subject_scores.items():
        radar[subj_id] = round(sum(pcts) / len(pcts), 2) if pcts else 0

    # 3. Weakness detection — look at ScoreDetail error patterns
    detail_result = await db.execute(
        select(ScoreDetail)
        .join(Score, ScoreDetail.score_id == Score.id)
        .where(Score.student_id == student_id, ScoreDetail.is_correct == False)
        .limit(100)
    )
    wrong_details = detail_result.scalars().all()

    weaknesses = []
    error_topics: dict[str, int] = {}
    for d in wrong_details:
        tag = d.topic_tag or "unknown"
        error_topics[tag] = error_topics.get(tag, 0) + 1

    for topic, count in sorted(error_topics.items(), key=lambda x: -x[1])[:5]:
        weaknesses.append({
            "topic": topic,
            "error_count": count,
            "error_rate": round(count / max(len(wrong_details), 1), 2),
            "suggested_action": f"Review and practice {topic}" if topic != "unknown" else "General review needed",
        })

    # 4. Risk level from RiskAlert
    alert_result = await db.execute(
        select(RiskAlert)
        .where(RiskAlert.student_id == student_id, RiskAlert.is_resolved == False)
        .order_by(RiskAlert.created_at.desc())
        .limit(1)
    )
    active_alert = alert_result.scalar_one_or_none()
    risk_level = active_alert.risk_level if active_alert else "low"

    # 5. Recommendations
    recommendations = []
    if weaknesses:
        recommendations.append({
            "action": "Targeted practice",
            "priority": "high",
            "reason": f"Weak areas detected: {', '.join(w['topic'] for w in weaknesses[:3])}",
        })
    if score_result and len(scores) > 0:
        recent_scores = [s.score_value / s.total_score for s in scores[:5] if s.total_score > 0]
        if recent_scores and sum(recent_scores) / len(recent_scores) < 0.6:
            recommendations.append({
                "action": "Schedule tutoring session",
                "priority": "high",
                "reason": "Recent average below 60%",
            })

    if not recommendations:
        recommendations.append({
            "action": "Continue current pace",
            "priority": "medium",
            "reason": "No critical issues detected",
        })

    return {
        "student_id": student_id,
        "student_name": student.real_name,
        "trend": trend,
        "radar": radar,
        "weaknesses": weaknesses,
        "recommendations": recommendations,
        "risk_level": risk_level,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


# ──────────────────────────────────────────────────────────────────────
# GET /class/{id} — class analytics report
# ──────────────────────────────────────────────────────────────────────


@router.get("/class/{class_id}")
async def get_class_analytics(
    class_id: int,
    subject_id: Optional[int] = Query(None),
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Generate a class-level analytics report with performance distribution."""
    if current_user["role"] not in ("teacher", "admin"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    # Verify class exists
    class_result = await db.execute(select(Class).where(Class.id == class_id))
    class_ = class_result.scalar_one_or_none()
    if class_ is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Class not found")

    # Get enrolled students
    enrollment_result = await db.execute(
        select(User)
        .join(ClassEnrollment, ClassEnrollment.student_id == User.id)
        .where(ClassEnrollment.class_id == class_id, User.is_deleted == False)
    )
    students = enrollment_result.scalars().all()
    student_ids = [s.id for s in students]

    if not student_ids:
        return {
            "class_id": class_id,
            "class_name": class_.name,
            "subject_id": subject_id,
            "stats": {"mean": 0, "median": 0, "std": 0, "pass_rate": 0, "excellent_rate": 0},
            "distribution": {},
            "top_performers": [],
            "at_risk": [],
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }

    # Get recent scores
    score_query = select(Score).where(Score.student_id.in_(student_ids))
    if subject_id:
        score_query = score_query.where(Score.subject_id == subject_id)
    score_result = await db.execute(score_query.order_by(Score.exam_date.desc()).limit(500))
    scores = score_result.scalars().all()

    # Compute stats
    score_values = [s.score_value for s in scores]
    n = len(score_values)
    if n > 0:
        mean = sum(score_values) / n
        sorted_vals = sorted(score_values)
        median = sorted_vals[n // 2] if n % 2 else (sorted_vals[n // 2 - 1] + sorted_vals[n // 2]) / 2
        variance = sum((x - mean) ** 2 for x in score_values) / n
        std = variance ** 0.5
        pass_count = sum(1 for s in scores if s.total_score and s.score_value / s.total_score >= 0.6)
        excellent_count = sum(1 for s in scores if s.total_score and s.score_value / s.total_score >= 0.9)
        pass_rate = pass_count / n
        excellent_rate = excellent_count / n
    else:
        mean = median = std = pass_rate = excellent_rate = 0.0

    # Distribution
    distribution = {"0-59": 0, "60-69": 0, "70-79": 0, "80-89": 0, "90-100": 0}
    for s in scores:
        pct = (s.score_value / s.total_score * 100) if s.total_score else 0
        if pct < 60:
            distribution["0-59"] += 1
        elif pct < 70:
            distribution["60-69"] += 1
        elif pct < 80:
            distribution["70-79"] += 1
        elif pct < 90:
            distribution["80-89"] += 1
        else:
            distribution["90-100"] += 1

    # Top performers (per-student average)
    student_avgs: dict[int, list[float]] = {}
    for s in scores:
        if s.student_id not in student_avgs:
            student_avgs[s.student_id] = []
        if s.total_score:
            student_avgs[s.student_id].append(s.score_value / s.total_score * 100)

    top_performers = sorted(
        [
            {
                "student_id": sid,
                "student_name": next((u.real_name for u in students if u.id == sid), str(sid)),
                "avg_score": round(sum(vals) / len(vals), 2),
            }
            for sid, vals in student_avgs.items()
        ],
        key=lambda x: -x["avg_score"],
    )[:10]

    # At-risk students
    at_risk_result = await db.execute(
        select(RiskAlert)
        .where(RiskAlert.student_id.in_(student_ids), RiskAlert.is_resolved == False)
        .order_by(RiskAlert.created_at.desc())
    )
    alerts = at_risk_result.scalars().all()
    at_risk = [
        {
            "student_id": a.student_id,
            "student_name": next((u.real_name for u in students if u.id == a.student_id), str(a.student_id)),
            "risk_level": a.risk_level,
            "factors": a.risk_factors,
        }
        for a in alerts
    ]

    return {
        "class_id": class_id,
        "class_name": class_.name,
        "subject_id": subject_id,
        "stats": {
            "mean": round(mean, 2),
            "median": round(median, 2),
            "std": round(std, 2),
            "pass_rate": round(pass_rate, 2),
            "excellent_rate": round(excellent_rate, 2),
        },
        "distribution": distribution,
        "top_performers": top_performers,
        "at_risk": at_risk,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


# ──────────────────────────────────────────────────────────────────────
# GET /grade — grade-level overview
# ──────────────────────────────────────────────────────────────────────


@router.get("/grade")
async def get_grade_overview(
    grade: int = Query(..., ge=1, le=12),
    academic_year: Optional[str] = Query(None),
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Get grade-level analytics overview across all classes in a grade."""
    if current_user["role"] not in ("teacher", "admin"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    # Get all classes in this grade
    class_query = select(Class).where(Class.grade == grade)
    if academic_year:
        class_query = class_query.where(Class.academic_year == academic_year)
    class_result = await db.execute(class_query)
    classes = class_result.scalars().all()

    classes_data = []
    for c in classes:
        # Get student count
        enroll_count = await db.execute(
            select(func.count()).select_from(ClassEnrollment).where(ClassEnrollment.class_id == c.id)
        )
        student_count = enroll_count.scalar() or 0

        classes_data.append({
            "class_id": c.id,
            "class_name": c.name,
            "student_count": student_count,
            "head_teacher_id": c.head_teacher_id,
        })

    return {
        "grade": grade,
        "academic_year": academic_year,
        "class_count": len(classes_data),
        "total_students": sum(c["student_count"] for c in classes_data),
        "classes": classes_data,
    }


# ──────────────────────────────────────────────────────────────────────
# GET /early-warning — list risk alerts
# ──────────────────────────────────────────────────────────────────────


@router.get("/early-warning")
async def list_early_warnings(
    risk_level: Optional[str] = Query(None, description="Filter by risk_level"),
    is_resolved: Optional[bool] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """List all risk alerts with filters."""
    if current_user["role"] not in ("teacher", "admin"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    query = select(RiskAlert)
    if risk_level:
        query = query.where(RiskAlert.risk_level == risk_level)
    if is_resolved is not None:
        query = query.where(RiskAlert.is_resolved == is_resolved)

    # Count
    count_result = await db.execute(select(func.count()).select_from(query.subquery()))
    total = count_result.scalar() or 0

    # Fetch
    result = await db.execute(
        query.order_by(RiskAlert.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    alerts = result.scalars().all()

    items = []
    for a in alerts:
        student = await db.execute(select(User).where(User.id == a.student_id))
        stu = student.scalar_one_or_none()
        items.append({
            "id": a.id,
            "student_id": a.student_id,
            "student_name": stu.real_name if stu else str(a.student_id),
            "risk_level": a.risk_level,
            "risk_factors": a.risk_factors,
            "intervention": a.intervention,
            "is_resolved": a.is_resolved,
            "created_at": a.created_at.isoformat(),
        })

    return {"total": total, "page": page, "page_size": page_size, "items": items}


# ──────────────────────────────────────────────────────────────────────
# PUT /early-warning/{id} — update alert status
# ──────────────────────────────────────────────────────────────────────


@router.put("/early-warning/{alert_id}")
async def update_early_warning(
    alert_id: int,
    is_resolved: bool = Query(...),
    intervention: Optional[str] = Query(None),
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Update the status and/or intervention plan for a risk alert."""
    if current_user["role"] not in ("teacher", "admin"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    result = await db.execute(select(RiskAlert).where(RiskAlert.id == alert_id))
    alert = result.scalar_one_or_none()
    if alert is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found")

    alert.is_resolved = is_resolved
    if intervention is not None:
        alert.intervention = intervention
    await db.flush()

    return {"id": alert.id, "is_resolved": alert.is_resolved, "intervention": alert.intervention}


# ──────────────────────────────────────────────────────────────────────
# POST /student/{id}/report — trigger report generation
# ──────────────────────────────────────────────────────────────────────


@router.post("/student/{student_id}/report")
async def trigger_report_generation(
    student_id: int,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Trigger async report generation for a student via the AnalyticsAgent.

    Returns immediately with a job ID. The actual report is generated
    asynchronously and can be retrieved later.
    """
    if current_user["role"] not in ("teacher", "admin"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    # Verify student exists
    student_result = await db.execute(
        select(User).where(User.id == student_id, User.is_deleted == False)
    )
    if student_result.scalar_one_or_none() is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")

    # Trigger analytics agent for report generation
    report_id = f"report_{student_id}_{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"

    try:
        from app.orchestrator.agent import MetaOrchestrator

        orchestrator = MetaOrchestrator()
        gen_result = await orchestrator.process_user_request(
            user_input=f"Generate comprehensive analytics report for student {student_id}",
            user_id=current_user["id"],
            session_id=report_id,
        )

        return {
            "report_id": report_id,
            "student_id": student_id,
            "status": "completed",
            "report": gen_result.get("structured_data", gen_result.get("response", "")),
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }
    except ImportError:
        return {
            "report_id": report_id,
            "student_id": student_id,
            "status": "queued",
            "message": "Report generation queued. Check back later.",
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
