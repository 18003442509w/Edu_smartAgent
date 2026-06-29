"""用户、班级 Pydantic Schema."""
from datetime import datetime
from typing import Optional, List

from pydantic import BaseModel, Field, field_validator


# ── User ──────────────────────────────────────────────────────

class UserBase(BaseModel):
    username: str = Field(..., min_length=3, max_length=64, examples=["zhangsan"])
    real_name: str = Field(..., min_length=1, max_length=128, examples=["张三"])
    role: str = Field(..., examples=["student"])
    student_number: Optional[str] = Field(None, max_length=32, examples=["2024001"])
    avatar_url: Optional[str] = Field(None, max_length=512)

    @field_validator("role")
    @classmethod
    def validate_role(cls, v: str) -> str:
        allowed = {"admin", "teacher", "student", "parent"}
        if v not in allowed:
            raise ValueError(f"role must be one of {allowed}")
        return v


class UserCreate(UserBase):
    password: str = Field(..., min_length=6, max_length=128, examples=["securePass123"])


class UserUpdate(BaseModel):
    real_name: Optional[str] = Field(None, min_length=1, max_length=128)
    role: Optional[str] = None
    student_number: Optional[str] = None
    avatar_url: Optional[str] = None
    is_deleted: Optional[bool] = None

    @field_validator("role")
    @classmethod
    def validate_role(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        allowed = {"admin", "teacher", "student", "parent"}
        if v not in allowed:
            raise ValueError(f"role must be one of {allowed}")
        return v


class UserResponse(BaseModel):
    id: int
    username: str
    real_name: str
    role: str
    student_number: Optional[str] = None
    avatar_url: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    is_deleted: bool

    model_config = {"from_attributes": True}


class UserListResponse(BaseModel):
    total: int
    page: int
    page_size: int
    items: List[UserResponse]


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=64, examples=["zhangsan"])
    password: str = Field(..., min_length=6, max_length=128, examples=["securePass123"])


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse


# ── Class ─────────────────────────────────────────────────────

class ClassCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=128, examples=["三年级一班"])
    grade: int = Field(..., ge=1, le=12, examples=[3])
    academic_year: str = Field(..., max_length=16, examples=["2024-2025"])
    head_teacher_id: Optional[int] = None


class ClassResponse(BaseModel):
    id: int
    name: str
    grade: int
    academic_year: str
    head_teacher_id: Optional[int] = None
    created_at: datetime

    model_config = {"from_attributes": True}
