"""笔记与学习路径模型."""
from datetime import datetime, timezone
from typing import Optional, List

from sqlalchemy import (
    String, Integer, DateTime, Boolean, ForeignKey, Text, Float,
)
from sqlalchemy.dialects.postgresql import JSONB, ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class Note(Base):
    __tablename__ = "notes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    subject_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("subjects.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    content: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    source_doc: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    difficulty_level: Mapped[Optional[str]] = mapped_column(
        String(32), nullable=True
    )  # e.g., "easy", "medium", "hard"
    tags: Mapped[Optional[List[str]]] = mapped_column(ARRAY(String), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # Relationships
    user: Mapped["User"] = relationship("User", back_populates="notes")
    subject: Mapped[Optional["Subject"]] = relationship("Subject")

    def __repr__(self) -> str:
        return f"<Note(id={self.id}, title={self.title}, user_id={self.user_id})>"


class LearningPath(Base):
    __tablename__ = "learning_paths"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    student_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    subject_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    current_node_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    completed_nodes: Mapped[Optional[List[str]]] = mapped_column(ARRAY(String), nullable=True)
    milestones: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="active"
    )  # "active", "completed", "paused"
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # Relationships
    student: Mapped["User"] = relationship("User", back_populates="learning_paths")
    subject: Mapped["Subject"] = relationship("Subject")

    def __repr__(self) -> str:
        return (
            f"<LearningPath(id={self.id}, student_id={self.student_id}, "
            f"subject_id={self.subject_id}, status={self.status})>"
        )
