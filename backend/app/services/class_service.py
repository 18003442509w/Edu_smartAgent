"""Class business logic — CRUD for classes and enrollments."""

import logging
from typing import Optional, List

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User, Class, ClassEnrollment, UserRole
from app.schemas.user import ClassCreate

logger = logging.getLogger(__name__)


async def list_classes(
    db: AsyncSession,
    grade: Optional[int] = None,
    academic_year: Optional[str] = None,
) -> List[Class]:
    """List all classes with optional filters."""
    query = select(Class).order_by(Class.grade, Class.name)
    if grade is not None:
        query = query.where(Class.grade == grade)
    if academic_year:
        query = query.where(Class.academic_year == academic_year)

    result = await db.execute(query)
    return list(result.scalars().all())


async def create_class(db: AsyncSession, data: ClassCreate) -> Class:
    """Create a new class."""
    # Verify head teacher exists if provided
    if data.head_teacher_id:
        teacher_result = await db.execute(
            select(User).where(
                User.id == data.head_teacher_id,
                User.role == UserRole.teacher,
                User.is_deleted == False,
            )
        )
        if teacher_result.scalar_one_or_none() is None:
            from fastapi import HTTPException
            raise HTTPException(
                status_code=400,
                detail=f"Teacher with id {data.head_teacher_id} not found",
            )

    cls = Class(
        name=data.name,
        grade=data.grade,
        academic_year=data.academic_year,
        head_teacher_id=data.head_teacher_id,
    )
    db.add(cls)
    await db.flush()
    await db.refresh(cls)

    logger.info("Class created: id=%d, name=%s, grade=%d", cls.id, cls.name, cls.grade)
    return cls


async def get_class_students(db: AsyncSession, class_id: int) -> List[User]:
    """Get all students enrolled in a class."""
    result = await db.execute(
        select(User)
        .join(ClassEnrollment, ClassEnrollment.student_id == User.id)
        .where(
            ClassEnrollment.class_id == class_id,
            User.is_deleted == False,
        )
        .order_by(User.real_name)
    )
    return list(result.scalars().all())


async def enroll_student(
    db: AsyncSession,
    class_id: int,
    student_id: int,
) -> ClassEnrollment:
    """Enroll a student into a class."""
    # Verify class exists
    cls_result = await db.execute(select(Class).where(Class.id == class_id))
    if cls_result.scalar_one_or_none() is None:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Class not found")

    # Verify student exists and is a student
    stu_result = await db.execute(
        select(User).where(
            User.id == student_id,
            User.role == UserRole.student,
            User.is_deleted == False,
        )
    )
    if stu_result.scalar_one_or_none() is None:
        from fastapi import HTTPException
        raise HTTPException(
            status_code=400,
            detail=f"Student with id {student_id} not found or not a student role",
        )

    # Check for duplicate enrollment
    dup = await db.execute(
        select(ClassEnrollment).where(
            ClassEnrollment.class_id == class_id,
            ClassEnrollment.student_id == student_id,
        )
    )
    if dup.scalar_one_or_none():
        from fastapi import HTTPException
        raise HTTPException(
            status_code=409,
            detail=f"Student {student_id} is already enrolled in class {class_id}",
        )

    enrollment = ClassEnrollment(class_id=class_id, student_id=student_id)
    db.add(enrollment)
    await db.flush()
    await db.refresh(enrollment)

    logger.info("Student %d enrolled in class %d", student_id, class_id)
    return enrollment


async def remove_student(
    db: AsyncSession,
    class_id: int,
    student_id: int,
) -> None:
    """Remove a student from a class."""
    result = await db.execute(
        select(ClassEnrollment).where(
            ClassEnrollment.class_id == class_id,
            ClassEnrollment.student_id == student_id,
        )
    )
    enrollment = result.scalar_one_or_none()
    if enrollment is None:
        from fastapi import HTTPException
        raise HTTPException(
            status_code=404,
            detail=f"Student {student_id} is not enrolled in class {class_id}",
        )

    await db.delete(enrollment)
    await db.flush()

    logger.info("Student %d removed from class %d", student_id, class_id)
