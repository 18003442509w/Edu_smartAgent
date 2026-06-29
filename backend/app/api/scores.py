"""Scores CRUD API routes — full CRUD + stats + visualization + export."""

import logging
from datetime import date
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select, func, and_, desc, asc

from app.core.database import get_db
from app.core.redis_client import get_redis
from app.api.deps import get_current_user, require_role
from app.models.score import Score, ScoreDetail
from app.models.user import User
from app.schemas.score import (
    ScoreCreate,
    ScoreUpdate,
    ScoreResponse,
    ScoreQueryParams,
    ScoreStatsResponse,
)
from app.services.score_service import (
    get_scores,
    create_score,
    update_score,
    delete_score,
    get_stats,
    get_visualization_data,
    export_scores,
)

logger = logging.getLogger(__name__)

router = APIRouter()


# ──────────────────────────────────────────────────────────────────────
# GET / — list scores (pagination + filters + sorting)
# ──────────────────────────────────────────────────────────────────────


@router.get("/")
async def list_scores(
    student_id: Optional[int] = Query(None),
    subject_id: Optional[int] = Query(None),
    exam_type: Optional[str] = Query(None),
    term: Optional[str] = Query(None),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    sort_by: Optional[str] = Query(None, description="Field to sort by"),
    sort_order: str = Query("desc", pattern="^(asc|desc)$"),
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
    redis=Depends(get_redis),
):
    """List scores with pagination, filters, and sorting.

    - Students can only see their own scores.
    - Teachers can see their class students' scores.
    - Admins can see everything.
    """
    # RBAC: scope to current user if student
    if current_user["role"] == "student":
        student_id = current_user["id"]
    elif current_user["role"] == "parent":
        # Parents see their children — for now allow explicit student_id filter
        pass

    params = ScoreQueryParams(
        student_id=student_id,
        subject_id=subject_id,
        exam_type=exam_type,
        term=term,
        start_date=start_date,
        end_date=end_date,
        page=page,
        page_size=page_size,
    )

    result = await get_scores(db=db, redis=redis, params=params, sort_by=sort_by, sort_order=sort_order)
    return result


# ──────────────────────────────────────────────────────────────────────
# POST / — create score
# ──────────────────────────────────────────────────────────────────────


@router.post("/", response_model=ScoreResponse, status_code=status.HTTP_201_CREATED)
async def create_score_route(
    data: ScoreCreate,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
    redis=Depends(get_redis),
):
    """Create a new score record. Teachers and admins only."""
    if current_user["role"] not in ("teacher", "admin"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    score = await create_score(db=db, redis=redis, data=data, creator_id=current_user["id"])
    return ScoreResponse.model_validate(score)


# ──────────────────────────────────────────────────────────────────────
# POST /batch — batch import scores
# ──────────────────────────────────────────────────────────────────────


@router.post("/batch", status_code=status.HTTP_201_CREATED)
async def batch_import_scores(
    data: List[ScoreCreate],
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
    redis=Depends(get_redis),
):
    """Batch import multiple score records. Teachers and admins only."""
    if current_user["role"] not in ("teacher", "admin"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    created = []
    errors = []
    for idx, item in enumerate(data):
        try:
            score = await create_score(db=db, redis=redis, data=item, creator_id=current_user["id"])
            created.append(ScoreResponse.model_validate(score))
        except Exception as exc:
            errors.append({"index": idx, "error": str(exc)})

    return {
        "total_submitted": len(data),
        "created": len(created),
        "errors": len(errors),
        "items": created,
        "error_details": errors,
    }


# ──────────────────────────────────────────────────────────────────────
# GET /{id} — get score detail
# ──────────────────────────────────────────────────────────────────────


@router.get("/{score_id}", response_model=ScoreResponse)
async def get_score_detail(
    score_id: int,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Get a specific score record with details."""
    result = await db.execute(select(Score).where(Score.id == score_id))
    score = result.scalar_one_or_none()
    if score is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Score not found")

    # Students can only see their own
    if current_user["role"] == "student" and score.student_id != current_user["id"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    return ScoreResponse.model_validate(score)


# ──────────────────────────────────────────────────────────────────────
# PUT /{id} — update score
# ──────────────────────────────────────────────────────────────────────


@router.put("/{score_id}", response_model=ScoreResponse)
async def update_score_route(
    score_id: int,
    data: ScoreUpdate,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
    redis=Depends(get_redis),
):
    """Update a score record. Teachers and admins only."""
    if current_user["role"] not in ("teacher", "admin"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    score = await update_score(db=db, redis=redis, score_id=score_id, data=data)
    return ScoreResponse.model_validate(score)


# ──────────────────────────────────────────────────────────────────────
# DELETE /{id} — soft delete
# ──────────────────────────────────────────────────────────────────────


@router.delete("/{score_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_score_route(
    score_id: int,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
    redis=Depends(get_redis),
):
    """Delete a score record. Teachers and admins only."""
    if current_user["role"] not in ("teacher", "admin"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    await delete_score(db=db, redis=redis, score_id=score_id)


# ──────────────────────────────────────────────────────────────────────
# GET /stats — statistics overview
# ──────────────────────────────────────────────────────────────────────


@router.get("/stats", response_model=ScoreStatsResponse)
async def get_score_stats(
    student_id: Optional[int] = Query(None),
    subject_id: Optional[int] = Query(None),
    exam_type: Optional[str] = Query(None),
    term: Optional[str] = Query(None),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Compute aggregate statistics for scores matching filters."""
    if current_user["role"] == "student":
        student_id = current_user["id"]

    stats = await get_stats(
        db=db,
        student_id=student_id,
        subject_id=subject_id,
        exam_type=exam_type,
        term=term,
        start_date=start_date,
        end_date=end_date,
    )
    return stats


# ──────────────────────────────────────────────────────────────────────
# GET /visualize — visualization data
# ──────────────────────────────────────────────────────────────────────


@router.get("/visualize")
async def get_visualization_data_route(
    student_id: Optional[int] = Query(None),
    subject_id: Optional[int] = Query(None),
    term: Optional[str] = Query(None),
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Get chart-ready visualization data (trends, distributions, rankings)."""
    if current_user["role"] == "student":
        student_id = current_user["id"]

    data = await get_visualization_data(
        db=db,
        student_id=student_id,
        subject_id=subject_id,
        term=term,
    )
    return data


# ──────────────────────────────────────────────────────────────────────
# GET /export — export Excel/CSV
# ──────────────────────────────────────────────────────────────────────


@router.get("/export")
async def export_scores_route(
    format: str = Query("csv", pattern="^(csv|excel|xlsx)$"),
    student_id: Optional[int] = Query(None),
    subject_id: Optional[int] = Query(None),
    exam_type: Optional[str] = Query(None),
    term: Optional[str] = Query(None),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Export scores data as Excel (.xlsx) or CSV file."""
    if current_user["role"] == "student":
        student_id = current_user["id"]

    params = {
        "student_id": student_id,
        "subject_id": subject_id,
        "exam_type": exam_type,
        "term": term,
        "start_date": start_date,
        "end_date": end_date,
    }

    file_bytes, filename, media_type = await export_scores(db=db, params=params, format=format)

    return StreamingResponse(
        iter([file_bytes]),
        media_type=media_type,
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )
