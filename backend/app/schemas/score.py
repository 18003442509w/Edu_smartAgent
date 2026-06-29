"""成绩 Pydantic Schema."""
from datetime import date, datetime
from typing import Optional, List

from pydantic import BaseModel, Field, model_validator


class ScoreDetailCreate(BaseModel):
    question_number: int = Field(..., ge=1)
    topic_tag: Optional[str] = Field(None, max_length=128)
    is_correct: bool
    student_answer: Optional[str] = None
    correct_answer: Optional[str] = None
    error_pattern: Optional[str] = Field(None, max_length=256)


class ScoreCreate(BaseModel):
    student_id: int
    subject_id: int
    exam_type: str = Field(..., max_length=64, examples=["midterm", "final", "quiz"])
    score_value: float = Field(..., ge=0)
    total_score: float = Field(..., ge=0)
    exam_date: date
    term: str = Field(..., max_length=32, examples=["2024-2025-1"])
    grade_rank: Optional[int] = Field(None, ge=1)
    details: Optional[List[ScoreDetailCreate]] = None

    @model_validator(mode="after")
    def check_score_range(self):
        if self.score_value > self.total_score:
            raise ValueError("score_value must not exceed total_score")
        return self


class ScoreUpdate(BaseModel):
    score_value: Optional[float] = Field(None, ge=0)
    exam_type: Optional[str] = None
    grade_rank: Optional[int] = Field(None, ge=1)


class ScoreDetailResponse(BaseModel):
    id: int
    question_number: int
    topic_tag: Optional[str] = None
    is_correct: bool
    student_answer: Optional[str] = None
    correct_answer: Optional[str] = None
    error_pattern: Optional[str] = None

    model_config = {"from_attributes": True}


class ScoreResponse(BaseModel):
    id: int
    student_id: int
    subject_id: int
    exam_type: str
    score_value: float
    total_score: float
    exam_date: date
    term: str
    grade_rank: Optional[int] = None
    created_at: datetime
    updated_at: datetime
    details: Optional[List[ScoreDetailResponse]] = None

    model_config = {"from_attributes": True}


class ScoreQueryParams(BaseModel):
    student_id: Optional[int] = None
    subject_id: Optional[int] = None
    exam_type: Optional[str] = None
    term: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    page: int = Field(1, ge=1)
    page_size: int = Field(20, ge=1, le=100)


class ScoreStatsResponse(BaseModel):
    mean: float
    median: float
    std: float
    max: float
    min: float
    count: int
    distribution: dict  # score range -> count mapping


class ScoreVisualizationData(BaseModel):
    trend: List[dict]   # [{exam_date, score_value, exam_type}]
    distribution: dict  # range -> count
    ranking: List[dict] # [{student_id, student_name, score_value, rank}]
