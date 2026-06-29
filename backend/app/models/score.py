"""成绩模型."""
from datetime import datetime, timezone, date
from typing import Optional, List

from sqlalchemy import (
    String, Integer, Float, DateTime, Date, Boolean, ForeignKey, UniqueConstraint, Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class Score(Base):
    __tablename__ = "scores"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    student_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    subject_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    exam_type: Mapped[str] = mapped_column(
        String(64), nullable=False
    )  # e.g., "midterm", "final", "quiz", "monthly"
    score_value: Mapped[float] = mapped_column(Float, nullable=False)
    total_score: Mapped[float] = mapped_column(Float, nullable=False)
    exam_date: Mapped[date] = mapped_column(Date, nullable=False)
    term: Mapped[str] = mapped_column(String(32), nullable=False)
    grade_rank: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    __table_args__ = (
        UniqueConstraint("student_id", "subject_id", "exam_date", name="uq_student_subject_exam"),
    )

    # Relationships
    student: Mapped["User"] = relationship("User", back_populates="scores")
    subject: Mapped["Subject"] = relationship("Subject")
    details: Mapped[List["ScoreDetail"]] = relationship(
        "ScoreDetail", back_populates="score", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return (
            f"<Score(id={self.id}, student_id={self.student_id}, "
            f"subject_id={self.subject_id}, value={self.score_value})>"
        )


class ScoreDetail(Base):
    __tablename__ = "score_details"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    score_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("scores.id", ondelete="CASCADE"), nullable=False, index=True
    )
    question_number: Mapped[int] = mapped_column(Integer, nullable=False)
    topic_tag: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    is_correct: Mapped[bool] = mapped_column(Boolean, nullable=False)
    student_answer: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    correct_answer: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    error_pattern: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)

    # Relationships
    score: Mapped["Score"] = relationship("Score", back_populates="details")

    def __repr__(self) -> str:
        return (
            f"<ScoreDetail(id={self.id}, score_id={self.score_id}, "
            f"question={self.question_number}, correct={self.is_correct})>"
        )
