"""Users CRUD API routes — user management, roles, classes."""

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, func

from app.core.database import get_db
from app.core.security import hash_password
from app.api.deps import get_current_user, require_role
from app.models.user import User, UserRole, Class, ClassEnrollment
from app.schemas.user import (
    UserCreate,
    UserUpdate,
    UserResponse,
    UserListResponse,
    ClassCreate,
    ClassResponse,
)
from app.services.user_service import (
    list_users,
    create_user,
    update_user,
    delete_user,
    get_user_detail,
)
from app.services.class_service import (
    list_classes,
    create_class,
    get_class_students,
    enroll_student,
    remove_student,
)

logger = logging.getLogger(__name__)

router = APIRouter()


# ──────────────────────────────────────────────────────────────────────
# GET / — list users (admin only)
# ──────────────────────────────────────────────────────────────────────


@router.get("/", response_model=UserListResponse)
async def list_users_route(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=1000),
    role: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    is_deleted: Optional[bool] = Query(None),
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """List users with pagination and filters.

    - Admins: can see all users and filter by role, search, deletion status.
    - Teachers: can only see students.
    - Students/Parents: can only see themselves (use GET /me instead).
    """
    if current_user["role"] not in ("admin", "teacher"):
        # Non-privileged users should use GET /me
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Use GET /api/auth/me to view your own profile",
        )

    # Teachers can only list students
    if current_user["role"] == "teacher":
        role = "student"

    return await list_users(
        db=db,
        page=page,
        page_size=page_size,
        role=role,
        search=search,
        is_deleted=is_deleted,
    )


# ──────────────────────────────────────────────────────────────────────
# POST / — create user (admin only)
# ──────────────────────────────────────────────────────────────────────


@router.post("/", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def create_user_route(
    data: UserCreate,
    current_user: dict = Depends(require_role("admin")),
    db=Depends(get_db),
):
    """Create a new user. Admin only."""
    # Check for duplicate username
    existing = await db.execute(
        select(User).where(User.username == data.username)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Username '{data.username}' already exists",
        )

    user = await create_user(db=db, data=data)
    return UserResponse.model_validate(user)


# ──────────────────────────────────────────────────────────────────────
# GET /roles — list roles (MUST be before /{user_id} to avoid route conflict)
# ──────────────────────────────────────────────────────────────────────


@router.get("/roles")
async def list_roles(current_user: dict = Depends(get_current_user)):
    """List available user roles in the system."""
    roles = [
        {"value": r.value, "label": r.value.capitalize()}
        for r in UserRole
    ]
    return {"roles": roles}


# ──────────────────────────────────────────────────────────────────────
# GET /classes — list classes (MUST be before /{user_id})
# ──────────────────────────────────────────────────────────────────────


@router.get("/classes")
async def list_classes_route(
    grade: Optional[int] = Query(None, ge=1, le=12),
    academic_year: Optional[str] = Query(None),
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """List all classes with optional grade/year filters."""
    classes = await list_classes(db=db, grade=grade, academic_year=academic_year)
    return {"items": [ClassResponse.model_validate(c) for c in classes]}


@router.post("/classes", response_model=ClassResponse, status_code=status.HTTP_201_CREATED)
async def create_class_route(
    data: ClassCreate,
    current_user: dict = Depends(require_role("admin", "teacher")),
    db=Depends(get_db),
):
    """Create a new class. Admin and teachers only."""
    cls = await create_class(db=db, data=data)
    return ClassResponse.model_validate(cls)


@router.get("/classes/{class_id}/students")
async def get_class_students_route(
    class_id: int,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """List all students enrolled in a class."""
    cls_result = await db.execute(select(Class).where(Class.id == class_id))
    if cls_result.scalar_one_or_none() is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Class not found")
    students = await get_class_students(db=db, class_id=class_id)
    return {
        "class_id": class_id,
        "students": [UserResponse.model_validate(s) for s in students],
    }


@router.post("/classes/{class_id}/enroll")
async def enroll_student_route(
    class_id: int,
    student_id: int = Query(..., description="Student user ID"),
    current_user: dict = Depends(require_role("admin", "teacher")),
    db=Depends(get_db),
):
    """Enroll a student into a class."""
    enrollment = await enroll_student(db=db, class_id=class_id, student_id=student_id)
    return {"class_id": class_id, "student_id": student_id, "enrolled_at": enrollment.enrolled_at.isoformat()}


@router.delete("/classes/{class_id}/enroll", status_code=status.HTTP_204_NO_CONTENT)
async def remove_student_route(
    class_id: int,
    student_id: int = Query(..., description="Student user ID"),
    current_user: dict = Depends(require_role("admin", "teacher")),
    db=Depends(get_db),
):
    """Remove a student from a class."""
    await remove_student(db=db, class_id=class_id, student_id=student_id)


# ──────────────────────────────────────────────────────────────────────
# GET /{id} — user detail
# ──────────────────────────────────────────────────────────────────────


@router.get("/{user_id}", response_model=UserResponse)
async def get_user_detail_route(
    user_id: int,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Get a specific user's detail.

    Users can view their own profile. Teachers can view any student.
    Admins can view anyone.
    """
    # RBAC
    if current_user["id"] != user_id and current_user["role"] not in ("admin", "teacher"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    result = await db.execute(
        select(User).where(User.id == user_id)
    )
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    # Teachers can only see students
    if current_user["role"] == "teacher" and user.role.value not in ("student",):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    return UserResponse.model_validate(user)


# ──────────────────────────────────────────────────────────────────────
# PUT /{id} — update user
# ──────────────────────────────────────────────────────────────────────


@router.put("/{user_id}", response_model=UserResponse)
async def update_user_route(
    user_id: int,
    data: UserUpdate,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Update a user's profile.

    Users can update their own profile (limited fields).
    Admins can update anyone.
    """
    # Verify user exists
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    # RBAC: only admin or self
    if current_user["id"] != user_id and current_user["role"] != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    # Non-admins cannot change role
    if current_user["role"] != "admin" and data.role is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only admins can change roles",
        )

    updated = await update_user(db=db, user_id=user_id, data=data)
    return UserResponse.model_validate(updated)


# ──────────────────────────────────────────────────────────────────────
# DELETE /{id} — soft delete (admin only)
# ──────────────────────────────────────────────────────────────────────


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user_route(
    user_id: int,
    current_user: dict = Depends(require_role("admin")),
    db=Depends(get_db),
):
    """Soft-delete a user. Admin only."""
    # Prevent self-deletion
    if current_user["id"] == user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot delete your own account",
        )

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    await delete_user(db=db, user_id=user_id)
