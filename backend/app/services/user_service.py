"""User business logic — CRUD with RBAC, password hashing, pagination."""

import logging
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select, func, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User, UserRole
from app.core.security import hash_password
from app.schemas.user import UserCreate, UserUpdate, UserListResponse

logger = logging.getLogger(__name__)


async def list_users(
    db: AsyncSession,
    page: int = 1,
    page_size: int = 20,
    role: Optional[str] = None,
    search: Optional[str] = None,
    is_deleted: Optional[bool] = None,
) -> dict:
    """List users with pagination and optional filters."""
    count_query = select(func.count()).select_from(User)
    if role:
        count_query = count_query.where(User.role == UserRole(role))
    if is_deleted is not None:
        count_query = count_query.where(User.is_deleted == is_deleted)
    if search:
        count_query = count_query.where(
            or_(
                User.username.ilike(f"%{search}%"),
                User.real_name.ilike(f"%{search}%"),
                User.student_number.ilike(f"%{search}%"),
            )
        )

    total_result = await db.execute(count_query)
    total = total_result.scalar() or 0

    # Fetch page
    fetch_query = select(User).order_by(User.created_at.desc())
    if role:
        fetch_query = fetch_query.where(User.role == UserRole(role))
    if is_deleted is not None:
        fetch_query = fetch_query.where(User.is_deleted == is_deleted)
    if search:
        fetch_query = fetch_query.where(
            or_(
                User.username.ilike(f"%{search}%"),
                User.real_name.ilike(f"%{search}%"),
                User.student_number.ilike(f"%{search}%"),
            )
        )
    fetch_query = fetch_query.offset((page - 1) * page_size).limit(page_size)

    result = await db.execute(fetch_query)
    users = result.scalars().all()

    from app.schemas.user import UserResponse

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [UserResponse.model_validate(u).model_dump() for u in users],
    }


async def create_user(db: AsyncSession, data: UserCreate) -> User:
    """Create a new user with hashed password.

    The caller should verify uniqueness before calling this function.
    """
    user = User(
        username=data.username,
        password_hash=hash_password(data.password),
        real_name=data.real_name,
        role=UserRole(data.role),
        student_number=data.student_number,
        avatar_url=data.avatar_url,
    )
    db.add(user)
    await db.flush()
    await db.refresh(user)

    logger.info("User created: id=%d, username=%s, role=%s", user.id, user.username, user.role.value)
    return user


async def update_user(
    db: AsyncSession,
    user_id: int,
    data: UserUpdate,
) -> User:
    """Update a user's fields. Partial update — only fields that are set are applied.

    The caller must do RBAC checks and verify the user exists.
    """
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="User not found")

    if data.real_name is not None:
        user.real_name = data.real_name
    if data.role is not None:
        user.role = UserRole(data.role)
    if data.student_number is not None:
        # Verify uniqueness
        if data.student_number:
            dup = await db.execute(
                select(User).where(
                    User.student_number == data.student_number,
                    User.id != user_id,
                )
            )
            if dup.scalar_one_or_none():
                from fastapi import HTTPException
                raise HTTPException(
                    status_code=409,
                    detail=f"Student number '{data.student_number}' already exists",
                )
        user.student_number = data.student_number
    if data.avatar_url is not None:
        user.avatar_url = data.avatar_url
    if data.is_deleted is not None and user.role.value != "admin":
        user.is_deleted = data.is_deleted

    user.updated_at = datetime.now(timezone.utc)
    await db.flush()
    await db.refresh(user)

    logger.info("User updated: id=%d", user.id)
    return user


async def delete_user(db: AsyncSession, user_id: int) -> None:
    """Soft-delete a user by setting is_deleted = True."""
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="User not found")

    user.is_deleted = True
    user.updated_at = datetime.now(timezone.utc)
    await db.flush()

    logger.info("User soft-deleted: id=%d", user.id)


async def get_user_detail(db: AsyncSession, user_id: int) -> dict:
    """Get a user with their class enrollment details."""
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="User not found")

    from app.models.user import ClassEnrollment, Class

    # Get enrollments
    enroll_result = await db.execute(
        select(ClassEnrollment, Class)
        .join(Class, ClassEnrollment.class_id == Class.id)
        .where(ClassEnrollment.student_id == user_id)
    )
    enrollments = enroll_result.all()
    classes = [
        {
            "class_id": e.ClassEnrollment.class_id,
            "class_name": e.Class.name,
            "grade": e.Class.grade,
            "enrolled_at": e.ClassEnrollment.enrolled_at.isoformat(),
        }
        for e in enrollments
    ]

    from app.schemas.user import UserResponse

    user_data = UserResponse.model_validate(user).model_dump()
    user_data["enrollments"] = classes
    return user_data
