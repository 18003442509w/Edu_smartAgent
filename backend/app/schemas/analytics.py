"""学情分析 Pydantic Schema."""
from datetime import datetime
from typing import Optional, List

from pydantic import BaseModel, Field


class StudentAnalyticsResponse(BaseModel):
    student_id: int
    student_name: str
    trend: List[dict]    # [{date, subject, score, change_pct}]
    radar: dict          # {subject: proficiency_score}
    weaknesses: List[dict]  # [{topic, error_rate, suggested_action}]
    recommendations: List[dict]  # [{action, priority, reason}]
    risk_level: Optional[str] = None
    generated_at: datetime


class ClassAnalyticsResponse(BaseModel):
    class_id: int
    class_name: str
    subject_id: Optional[int] = None
    stats: dict  # {mean, median, std, pass_rate, excellent_rate}
    distribution: dict  # score_range -> count
    top_performers: List[dict]  # [{student_id, student_name, avg_score}]
    at_risk: List[dict]  # [{student_id, student_name, risk_level, factors}]
    generated_at: datetime


class RiskAlertResponse(BaseModel):
    id: int
    student_id: int
    risk_level: str
    risk_factors: Optional[List[str]] = None
    intervention: Optional[str] = None
    is_resolved: bool
    created_at: datetime

    model_config = {"from_attributes": True}
