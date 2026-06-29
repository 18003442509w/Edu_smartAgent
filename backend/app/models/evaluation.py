"""评估、风险告警、编排日志、指标历史模型."""
from datetime import datetime, timezone
from typing import Optional, List

from sqlalchemy import (
    String, Integer, Float, DateTime, Boolean, ForeignKey,
)
from sqlalchemy.dialects.postgresql import JSONB, ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class Evaluation(Base):
    __tablename__ = "evaluations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    student_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    evaluator_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    subject_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("subjects.id", ondelete="SET NULL"), nullable=True
    )
    eval_type: Mapped[str] = mapped_column(
        String(64), nullable=False
    )  # e.g., "summative", "formative", "diagnostic", "self"
    eval_data: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    student: Mapped["User"] = relationship("User", foreign_keys=[student_id])
    evaluator: Mapped[Optional["User"]] = relationship("User", foreign_keys=[evaluator_id])
    subject: Mapped[Optional["Subject"]] = relationship("Subject")

    def __repr__(self) -> str:
        return (
            f"<Evaluation(id={self.id}, student_id={self.student_id}, "
            f"eval_type={self.eval_type})>"
        )


class RiskAlert(Base):
    __tablename__ = "risk_alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    student_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    risk_level: Mapped[str] = mapped_column(
        String(32), nullable=False
    )  # "low", "medium", "high", "critical"
    risk_factors: Mapped[Optional[List[str]]] = mapped_column(ARRAY(String), nullable=True)
    intervention: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    is_resolved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    student: Mapped["User"] = relationship("User")

    def __repr__(self) -> str:
        return (
            f"<RiskAlert(id={self.id}, student_id={self.student_id}, "
            f"risk_level={self.risk_level}, resolved={self.is_resolved})>"
        )


class OrchestrationLog(Base):
    __tablename__ = "orchestration_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    intent: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    task_dag: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)
    routed_agents: Mapped[Optional[List[str]]] = mapped_column(ARRAY(String), nullable=True)
    conflict_log: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)
    latency_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    token_usage: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)
    success: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    user: Mapped[Optional["User"]] = relationship("User")

    def __repr__(self) -> str:
        return (
            f"<OrchestrationLog(id={self.id}, session_id={self.session_id}, "
            f"intent={self.intent}, success={self.success})>"
        )


class MetricsHistory(Base):
    __tablename__ = "metrics_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    metric_name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    metric_value: Mapped[float] = mapped_column(Float, nullable=False)
    dimensions: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    def __repr__(self) -> str:
        return (
            f"<MetricsHistory(id={self.id}, metric_name={self.metric_name}, "
            f"value={self.metric_value})>"
        )
