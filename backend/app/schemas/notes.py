"""笔记 Pydantic Schema."""
from datetime import datetime
from typing import Optional, List

from pydantic import BaseModel, Field


class NoteCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=256)
    subject_id: Optional[int] = None
    content: dict = Field(..., examples=[{"text": "二次函数顶点式: y = a(x-h)^2 + k"}])
    tags: Optional[List[str]] = None
    source_doc: Optional[str] = None
    difficulty_level: Optional[str] = Field(None, examples=["easy", "medium", "hard"])


class NoteResponse(BaseModel):
    id: int
    user_id: int
    subject_id: Optional[int] = None
    title: str
    content: dict
    source_doc: Optional[str] = None
    difficulty_level: Optional[str] = None
    tags: Optional[List[str]] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class NoteSearchQuery(BaseModel):
    query: Optional[str] = Field(None, min_length=1, examples=["二次函数"])
    subject_id: Optional[int] = None
    tags: Optional[List[str]] = None
    page: int = Field(1, ge=1)
    page_size: int = Field(20, ge=1, le=100)


class NoteSearchResult(BaseModel):
    total: int
    page: int
    page_size: int
    items: List[NoteResponse]
    query_embedding_time_ms: Optional[float] = None


class FlashcardItem(BaseModel):
    front: str
    back: str
    topic_tag: Optional[str] = None


class MindmapNode(BaseModel):
    id: str
    label: str
    children: Optional[List["MindmapNode"]] = None
    notes: Optional[str] = None


class MindmapResponse(BaseModel):
    root: MindmapNode
    subject_id: Optional[int] = None
    topic: str
