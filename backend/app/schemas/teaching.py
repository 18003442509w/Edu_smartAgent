"""教学会话 Pydantic Schema."""
from datetime import datetime
from typing import Optional, List, Any

from pydantic import BaseModel, Field


class TeachingSessionRequest(BaseModel):
    subject_id: Optional[int] = None
    topic: Optional[str] = Field(None, max_length=256)
    message: str = Field(..., min_length=1, examples=["请解释二次函数的概念"])
    session_id: Optional[str] = None


class AgentMessage(BaseModel):
    role: str = Field(..., examples=["assistant", "user", "system"])
    content: str
    agent_id: Optional[str] = None
    skill_id: Optional[str] = None
    thinking: Optional[str] = None
    citations: Optional[List[dict]] = None


class TeachingSessionResponse(BaseModel):
    session_id: str
    subject_id: int
    topic: str
    messages: List[AgentMessage]
    created_at: datetime


class Exercise(BaseModel):
    id: Optional[str] = None
    question: str
    question_type: str = Field(..., examples=["multiple_choice", "fill_blank", "essay"])
    options: Optional[List[str]] = None
    correct_answer: Optional[str] = None
    explanation: Optional[str] = None
    topic_tag: Optional[str] = None
    difficulty: Optional[str] = Field(None, examples=["easy", "medium", "hard"])


class ExerciseRequest(BaseModel):
    subject_id: int
    topic: str = Field(..., min_length=1, max_length=256)
    difficulty: Optional[str] = Field(None, examples=["easy", "medium", "hard"])
    count: int = Field(5, ge=1, le=20)


class ExerciseResponse(BaseModel):
    exercises: List[Exercise]
    generated_by: Optional[str] = None


class GradeRequest(BaseModel):
    student_id: int
    subject_id: int
    exercise_id: Optional[str] = None
    student_answer: str = Field(..., min_length=1)
    correct_answer: Optional[str] = None


class GradeResponse(BaseModel):
    is_correct: bool
    score: float
    feedback: str
    error_pattern: Optional[str] = None
    improvement_hint: Optional[str] = None


class LearningPathResponse(BaseModel):
    student_id: int
    subject_id: int
    current_node_id: Optional[str] = None
    completed_nodes: Optional[List[str]] = None
    milestones: Optional[dict] = None
    status: str
    updated_at: datetime

    model_config = {"from_attributes": True}
