"""Score business logic with Redis caching."""

import json
import logging
from datetime import date, datetime, timezone
from typing import Optional, List

from sqlalchemy import select, func, and_, desc, asc
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.score import Score, ScoreDetail
from app.models.user import User
from app.schemas.score import ScoreCreate, ScoreUpdate, ScoreQueryParams, ScoreStatsResponse
from app.services.export_service import export_to_excel, export_to_csv, generate_score_report_template

logger = logging.getLogger(__name__)

# ──────────────────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────────────────


def _build_score_filters(query, params: ScoreQueryParams):
    """Apply filter conditions to a score query."""
    if params.student_id is not None:
        query = query.where(Score.student_id == params.student_id)
    if params.subject_id is not None:
        query = query.where(Score.subject_id == params.subject_id)
    if params.exam_type:
        query = query.where(Score.exam_type == params.exam_type)
    if params.term:
        query = query.where(Score.term == params.term)
    if params.start_date:
        query = query.where(Score.exam_date >= params.start_date)
    if params.end_date:
        query = query.where(Score.exam_date <= params.end_date)
    return query


def _get_cache_key(params: ScoreQueryParams) -> str:
    """Generate a deterministic cache key from query params."""
    parts = [
        f"s:{params.student_id}" if params.student_id else "",
        f"sub:{params.subject_id}" if params.subject_id else "",
        f"e:{params.exam_type}" if params.exam_type else "",
        f"t:{params.term}" if params.term else "",
        f"sd:{params.start_date}" if params.start_date else "",
        f"ed:{params.end_date}" if params.end_date else "",
        f"p:{params.page}",
        f"ps:{params.page_size}",
    ]
    key = "scores:" + ":".join(p for p in parts if p)
    return key


# ──────────────────────────────────────────────────────────────────────
# CRUD operations
# ──────────────────────────────────────────────────────────────────────


async def get_scores(
    db: AsyncSession,
    redis,
    params: ScoreQueryParams,
    sort_by: Optional[str] = None,
    sort_order: str = "desc",
) -> dict:
    """List scores with pagination, caching, and sorting."""
    cache_key = _get_cache_key(params) + f":sort:{sort_by or 'default'}:{sort_order}"

    # Try cache
    try:
        cached = await redis.get(cache_key)
        if cached:
            return json.loads(cached)
    except Exception:
        pass

    # Build count query
    count_query = select(func.count()).select_from(Score)
    count_query = _build_score_filters(count_query, params)
    total_result = await db.execute(count_query)
    total = total_result.scalar() or 0

    # Build fetch query
    fetch_query = select(Score)
    fetch_query = _build_score_filters(fetch_query, params)

    # Sort
    sort_col = Score.exam_date
    if sort_by:
        col_map = {
            "score_value": Score.score_value,
            "exam_date": Score.exam_date,
            "created_at": Score.created_at,
            "grade_rank": Score.grade_rank,
        }
        sort_col = col_map.get(sort_by, Score.exam_date)
    order_func = desc if sort_order == "desc" else asc
    fetch_query = fetch_query.order_by(order_func(sort_col))

    # Paginate
    fetch_query = fetch_query.offset((params.page - 1) * params.page_size).limit(params.page_size)

    result = await db.execute(fetch_query)
    scores = result.scalars().all()

    # Build response
    from app.schemas.score import ScoreResponse

    response = {
        "total": total,
        "page": params.page,
        "page_size": params.page_size,
        "items": [ScoreResponse.model_validate(s).model_dump() for s in scores],
    }

    # Cache
    try:
        await redis.setex(cache_key, 60, json.dumps(response, default=str))
    except Exception:
        pass

    return response


async def create_score(
    db: AsyncSession,
    redis,
    data: ScoreCreate,
    creator_id: int,
) -> Score:
    """Create a new score record, invalidate cache, publish event."""
    score = Score(
        student_id=data.student_id,
        subject_id=data.subject_id,
        exam_type=data.exam_type,
        score_value=data.score_value,
        total_score=data.total_score,
        exam_date=data.exam_date,
        term=data.term,
        grade_rank=data.grade_rank,
    )
    db.add(score)
    await db.flush()

    # Create score details if provided
    if data.details:
        for detail_data in data.details:
            detail = ScoreDetail(
                score_id=score.id,
                question_number=detail_data.question_number,
                topic_tag=detail_data.topic_tag,
                is_correct=detail_data.is_correct,
                student_answer=detail_data.student_answer,
                correct_answer=detail_data.correct_answer,
                error_pattern=detail_data.error_pattern,
            )
            db.add(detail)
        await db.flush()

    await db.refresh(score)

    # Invalidate cache
    try:
        keys = await redis.keys("scores:*")
        if keys:
            await redis.delete(*keys)
    except Exception:
        logger.warning("Failed to invalidate score cache")

    # Publish event to Redis Stream for analytics agent
    try:
        event = {
            "event": "score_created",
            "score_id": score.id,
            "student_id": score.student_id,
            "subject_id": score.subject_id,
            "score_value": score.score_value,
            "exam_type": score.exam_type,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        await redis.xadd("analytics:score_events", event, maxlen=10000)
    except Exception:
        logger.warning("Failed to publish score event to Redis Stream")

    logger.info("Score created: id=%d, student=%d, subject=%d", score.id, score.student_id, score.subject_id)
    return score


async def update_score(
    db: AsyncSession,
    redis,
    score_id: int,
    data: ScoreUpdate,
) -> Score:
    """Update a score record, invalidate cache."""
    result = await db.execute(select(Score).where(Score.id == score_id))
    score = result.scalar_one_or_none()
    if score is None:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Score not found")

    if data.score_value is not None:
        score.score_value = data.score_value
    if data.exam_type is not None:
        score.exam_type = data.exam_type
    if data.grade_rank is not None:
        score.grade_rank = data.grade_rank

    score.updated_at = datetime.now(timezone.utc)
    await db.flush()
    await db.refresh(score)

    # Invalidate cache
    try:
        keys = await redis.keys("scores:*")
        if keys:
            await redis.delete(*keys)
    except Exception:
        pass

    return score


async def delete_score(db: AsyncSession, redis, score_id: int) -> None:
    """Soft-delete a score record."""
    result = await db.execute(select(Score).where(Score.id == score_id))
    score = result.scalar_one_or_none()
    if score is None:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Score not found")

    # Hard delete for scores (no soft delete flag on Score model)
    await db.delete(score)
    await db.flush()

    # Invalidate cache
    try:
        keys = await redis.keys("scores:*")
        if keys:
            await redis.delete(*keys)
    except Exception:
        pass


# ──────────────────────────────────────────────────────────────────────
# Statistics
# ──────────────────────────────────────────────────────────────────────


async def get_stats(
    db: AsyncSession,
    student_id: Optional[int] = None,
    subject_id: Optional[int] = None,
    exam_type: Optional[str] = None,
    term: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> ScoreStatsResponse:
    """Compute aggregate score statistics."""
    query = select(Score.score_value)
    if student_id is not None:
        query = query.where(Score.student_id == student_id)
    if subject_id is not None:
        query = query.where(Score.subject_id == subject_id)
    if exam_type:
        query = query.where(Score.exam_type == exam_type)
    if term:
        query = query.where(Score.term == term)
    if start_date:
        query = query.where(Score.exam_date >= start_date)
    if end_date:
        query = query.where(Score.exam_date <= end_date)

    result = await db.execute(query)
    values = [row[0] for row in result.all()]

    if not values:
        return ScoreStatsResponse(
            mean=0, median=0, std=0, max=0, min=0, count=0, distribution={}
        )

    n = len(values)
    mean = sum(values) / n
    sorted_vals = sorted(values)
    median = sorted_vals[n // 2] if n % 2 else (sorted_vals[n // 2 - 1] + sorted_vals[n // 2]) / 2
    variance = sum((x - mean) ** 2 for x in values) / n
    std = variance ** 0.5

    # Distribution into 10 bins
    if max(values) > min(values):
        bin_width = (max(values) - min(values)) / 10
        distribution: dict[str, int] = {}
        for v in values:
            bin_idx = min(int((v - min(values)) / bin_width), 9)
            low = round(min(values) + bin_idx * bin_width, 1)
            high = round(low + bin_width, 1)
            label = f"{low}-{high}"
            distribution[label] = distribution.get(label, 0) + 1
    else:
        distribution = {str(round(values[0], 1)): len(values)}

    return ScoreStatsResponse(
        mean=round(mean, 2),
        median=round(median, 2),
        std=round(std, 2),
        max=round(max(values), 2),
        min=round(min(values), 2),
        count=n,
        distribution=distribution,
    )


# ──────────────────────────────────────────────────────────────────────
# Visualization
# ──────────────────────────────────────────────────────────────────────


async def get_visualization_data(
    db: AsyncSession,
    student_id: Optional[int] = None,
    subject_id: Optional[int] = None,
    term: Optional[str] = None,
) -> dict:
    """Get chart-ready visualization data."""
    query = select(Score).order_by(Score.exam_date.asc())
    if student_id is not None:
        query = query.where(Score.student_id == student_id)
    if subject_id is not None:
        query = query.where(Score.subject_id == subject_id)
    if term:
        query = query.where(Score.term == term)

    result = await db.execute(query)
    scores = result.scalars().all()

    # Trend data
    trend = []
    for s in scores:
        trend.append({
            "exam_date": s.exam_date.isoformat(),
            "score_value": s.score_value,
            "total_score": s.total_score,
            "exam_type": s.exam_type,
            "percentage": round(s.score_value / s.total_score * 100, 1) if s.total_score else 0,
        })

    # Distribution
    dist: dict[str, int] = {}
    for s in scores:
        pct = round(s.score_value / s.total_score * 100) if s.total_score else 0
        if pct < 60:
            bucket = "0-59"
        elif pct < 70:
            bucket = "60-69"
        elif pct < 80:
            bucket = "70-79"
        elif pct < 90:
            bucket = "80-89"
        else:
            bucket = "90-100"
        dist[bucket] = dist.get(bucket, 0) + 1

    # Ranking
    ranking = []
    for s in sorted(scores, key=lambda x: -x.score_value)[:20]:
        student_name = str(s.student_id)
        try:
            stu_result = await db.execute(select(User).where(User.id == s.student_id))
            stu = stu_result.scalar_one_or_none()
            if stu:
                student_name = stu.real_name
        except Exception:
            pass
        ranking.append({
            "student_id": s.student_id,
            "student_name": student_name,
            "score_value": s.score_value,
            "total_score": s.total_score,
            "exam_type": s.exam_type,
            "exam_date": s.exam_date.isoformat(),
            "rank": s.grade_rank,
        })

    return {
        "trend": trend,
        "distribution": dist,
        "ranking": ranking,
    }


# ──────────────────────────────────────────────────────────────────────
# Export
# ──────────────────────────────────────────────────────────────────────


async def export_scores(
    db: AsyncSession,
    params: dict,
    format: str,
) -> tuple[bytes, str, str]:
    """Export scores to Excel or CSV format.

    Returns (file_bytes, filename, media_type).
    """
    query = select(Score)
    if params.get("student_id"):
        query = query.where(Score.student_id == params["student_id"])
    if params.get("subject_id"):
        query = query.where(Score.subject_id == params["subject_id"])
    if params.get("exam_type"):
        query = query.where(Score.exam_type == params["exam_type"])
    if params.get("term"):
        query = query.where(Score.term == params["term"])
    if params.get("start_date"):
        query = query.where(Score.exam_date >= params["start_date"])
    if params.get("end_date"):
        query = query.where(Score.exam_date <= params["end_date"])

    query = query.order_by(Score.exam_date.desc())
    result = await db.execute(query)
    scores = result.scalars().all()

    # Build row data
    rows = []
    for s in scores:
        student_name = str(s.student_id)
        try:
            stu_result = await db.execute(select(User).where(User.id == s.student_id))
            stu = stu_result.scalar_one_or_none()
            if stu:
                student_name = stu.real_name
        except Exception:
            pass

        rows.append({
            "ID": s.id,
            "StudentID": s.student_id,
            "StudentName": student_name,
            "SubjectID": s.subject_id,
            "ExamType": s.exam_type,
            "Score": s.score_value,
            "TotalScore": s.total_score,
            "Percentage": round(s.score_value / s.total_score * 100, 1) if s.total_score else 0,
            "ExamDate": s.exam_date.isoformat(),
            "Term": s.term,
            "Rank": s.grade_rank or "",
        })

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")

    if format in ("excel", "xlsx"):
        file_bytes = export_to_excel(rows, f"ScoreExport_{timestamp}")
        filename = f"scores_export_{timestamp}.xlsx"
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        return file_bytes, filename, media_type
    else:
        file_bytes = export_to_csv(rows)
        filename = f"scores_export_{timestamp}.csv"
        media_type = "text/csv"
        return file_bytes, filename, media_type
