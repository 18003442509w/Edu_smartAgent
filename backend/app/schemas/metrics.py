"""监控指标 Pydantic Schema."""
from datetime import datetime
from typing import Optional, List

from pydantic import BaseModel, Field


class MetricsSnapshot(BaseModel):
    """系统级指标快照."""
    mrr: float = Field(..., ge=0, le=1, examples=[0.85])
    ndcg: float = Field(..., ge=0, le=1, examples=[0.91])
    recall: float = Field(..., ge=0, le=1, examples=[0.88])
    precision: float = Field(..., ge=0, le=1, examples=[0.87])
    task_success_rate: float = Field(..., ge=0, le=1, examples=[0.95])
    hallucination_rate: float = Field(..., ge=0, le=1, examples=[0.03])
    context_hit_rate: float = Field(..., ge=0, le=1, examples=[0.92])
    token_hit_rate: float = Field(..., ge=0, le=1, examples=[0.78])
    cache_hit_rate: float = Field(..., ge=0, le=1, examples=[0.45])
    user_satisfaction: float = Field(..., ge=0, le=5, examples=[4.2])
    recorded_at: Optional[datetime] = None


class MetricsTrendResponse(BaseModel):
    """时间序列指标趋势."""
    metric_name: Optional[str] = None
    start_date: datetime
    end_date: datetime
    daily_snapshots: List[MetricsSnapshot]


class AgentMetricsSnapshot(BaseModel):
    """智能体级指标."""
    agent_id: str
    agent_name: str
    total_tasks: int = 0
    success_tasks: int = 0
    avg_latency_ms: float = 0.0
    avg_tokens_per_task: int = 0
    routed_count: int = 0
    conflict_count: int = 0


class QualityMetricsSnapshot(BaseModel):
    """内容质量指标."""
    response_accuracy: float = Field(..., ge=0, le=1)
    pedagogical_score: float = Field(..., ge=0, le=5)
    engagement_score: float = Field(..., ge=0, le=5)
    personalization_score: float = Field(..., ge=0, le=5)
    safety_violations: int = 0
    total_evaluations: int = 0
    recorded_at: Optional[datetime] = None
