#!/usr/bin/env python3
"""Seed demo data for the Smart Education system.

Creates:
  - 3 classes (高一1班, 高一2班, 高一3班)
  - 15 students (5 per class)
  - 5 teachers
  - 100+ score records with ScoreDetail
  - 20 demo notes
  - Knowledge graph nodes for Math (trigonometry + calculus chains)

Usage:
    python scripts/seed_data.py
    python scripts/seed_data.py --clear   # Clear existing demo data first
"""

from __future__ import annotations

import argparse
import asyncio
import random
import sys
import os
from datetime import date, datetime, timezone, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import async_session_factory
from app.core.security import hash_password
from app.core.neo4j_client import neo4j_manager
from app.graph.queries import CypherQueries
from app.models.user import User, UserRole, Subject, Class, ClassEnrollment
from app.models.score import Score, ScoreDetail
from app.models.note import Note

# ── Constants ───────────────────────────────────────────────────────────────

STUDENT_NAMES = [
    "张明", "李华", "王芳", "刘洋", "陈静",
    "赵磊", "孙悦", "周杰", "吴桐", "郑爽",
    "钱程", "卫兰", "蒋涛", "沈月", "韩雪",
]

TEACHER_NAMES = [
    ("王老师", "math"), ("李老师", "chinese"), ("张老师", "english"),
    ("赵老师", "physics"), ("陈老师", "chemistry"),
]

CLASS_NAMES = [
    {"name": "高一(1)班", "grade": 10, "academic_year": "2025-2026"},
    {"name": "高一(2)班", "grade": 10, "academic_year": "2025-2026"},
    {"name": "高一(3)班", "grade": 10, "academic_year": "2025-2026"},
]

EXAM_TYPES = ["quiz", "monthly", "midterm", "final"]

TOPIC_TAGS = {
    "math": [
        "集合与常用逻辑用语", "一元二次函数", "方程与不等式",
        "函数概念与性质", "指数函数与对数函数", "三角函数",
        "平面向量", "复数", "立体几何初步", "统计与概率",
    ],
    "chinese": [
        "现代文阅读", "文言文阅读", "古诗鉴赏",
        "语言文字运用", "写作",
    ],
    "english": [
        "阅读理解", "完形填空", "语法填空",
        "短文改错", "书面表达",
    ],
    "physics": [
        "运动的描述", "匀变速直线运动", "相互作用",
        "牛顿运动定律", "曲线运动", "万有引力",
    ],
    "chemistry": [
        "物质的量", "离子反应", "氧化还原反应",
        "金属及其化合物", "非金属及其化合物",
    ],
}

ERROR_PATTERNS = [
    "conceptual_misunderstanding",
    "calculation_error",
    "procedural_error",
    "reading_comprehension",
    "careless_mistake",
    "missing_prerequisite",
    "misapplication",
]

NOTE_TEMPLATES = [
    {"title": "三角函数公式总结", "content": {"type": "formula_sheet", "items": ["sin^2+cos^2=1", "和差化积公式", "倍角公式"]}},
    {"title": "牛顿定律笔记", "content": {"type": "outline", "items": ["第一定律：惯性定律", "第二定律：F=ma", "第三定律：作用力与反作用力"]}},
    {"title": "古诗词鉴赏方法", "content": {"type": "methodology", "items": ["意象分析", "手法鉴赏", "情感把握", "语言品味"]}},
    {"title": "英语时态总结", "content": {"type": "summary", "items": ["一般现在时", "一般过去时", "现在完成时", "过去完成时"]}},
    {"title": "氧化还原反应笔记", "content": {"type": "outline", "items": ["化合价变化", "电子转移", "氧化剂与还原剂"]}},
    {"title": "集合基础概念", "content": {"type": "definition", "items": ["集合的定义", "集合的表示法", "子集与真子集"]}},
    {"title": "文言文虚词用法", "content": {"type": "reference", "items": ["之", "乎", "者", "也", "而", "其"]}},
    {"title": "立体几何公式", "content": {"type": "formula_sheet", "items": ["体积公式", "表面积公式", "空间向量"]}},
    {"title": "物理力学框架", "content": {"type": "mindmap", "items": ["静力学", "动力学", "运动学", "能量"]}},
    {"title": "化学方程式配平技巧", "content": {"type": "methodology", "items": ["最小公倍数法", "奇数配偶法", "氧化数法"]}},
]


# ── Seed functions ──────────────────────────────────────────────────────────

async def seed_teachers(db: AsyncSession) -> list:
    """Create 5 teacher users."""
    teachers = []
    for name, subject_code in TEACHER_NAMES:
        result = await db.execute(select(User).where(User.username == name))
        if result.scalar_one_or_none():
            continue
        teacher = User(
            username=name,
            password_hash=hash_password("teacher123"),
            real_name=name,
            role=UserRole.teacher,
        )
        db.add(teacher)
        teachers.append(teacher)
    print(f"  [+] Created {len(teachers)} teachers.")
    return teachers


async def seed_classes(db: AsyncSession, teachers: list) -> list:
    """Create 3 classes and assign head teachers."""
    classes = []
    for i, cls_data in enumerate(CLASS_NAMES):
        result = await db.execute(select(Class).where(Class.name == cls_data["name"]))
        if result.scalar_one_or_none():
            continue
        cls = Class(
            name=cls_data["name"],
            grade=cls_data["grade"],
            academic_year=cls_data["academic_year"],
            head_teacher_id=teachers[i % len(teachers)].id if teachers else None,
        )
        db.add(cls)
        classes.append(cls)
    print(f"  [+] Created {len(classes)} classes.")
    return classes


async def seed_students(db: AsyncSession, classes: list) -> list:
    """Create 15 students (5 per class)."""
    students = []
    for i, name in enumerate(STUDENT_NAMES):
        result = await db.execute(select(User).where(User.username == name))
        if result.scalar_one_or_none():
            continue
        student = User(
            username=name,
            password_hash=hash_password("student123"),
            real_name=name,
            role=UserRole.student,
            student_number=f"2025{1000 + i:04d}",
        )
        db.add(student)
        students.append(student)
    print(f"  [+] Created {len(students)} students.")
    return students


async def seed_enrollments(db: AsyncSession, students: list, classes: list) -> None:
    """Enroll students into classes."""
    count = 0
    for i, student in enumerate(students):
        cls = classes[i // 5 % len(classes)]
        result = await db.execute(
            select(ClassEnrollment).where(
                ClassEnrollment.student_id == student.id,
                ClassEnrollment.class_id == cls.id,
            )
        )
        if result.scalar_one_or_none():
            continue
        enrollment = ClassEnrollment(student_id=student.id, class_id=cls.id)
        db.add(enrollment)
        count += 1
    print(f"  [+] Created {count} enrollments.")


async def seed_scores(db: AsyncSession, students: list) -> None:
    """Create 100+ score records with ScoreDetail."""
    result = await db.execute(select(Subject))
    subjects = result.scalars().all()
    subject_by_code = {s.code: s for s in subjects}

    count = 0
    detail_count = 0
    base_date = date(2025, 9, 1)

    for student in students:
        # Each student gets scores for math (5 exams), chinese (3 exams), english (3 exams)
        exam_configs = [
            ("math", 5),
            ("chinese", 3),
            ("english", 3),
        ]
        for subj_code, num_exams in exam_configs:
            subj = subject_by_code.get(subj_code)
            if not subj:
                continue
            for exam_idx in range(num_exams):
                exam_date = base_date + timedelta(days=exam_idx * 45)
                score_value = random.uniform(40, 98)
                total_score = 100.0 if subj_code in ("math", "physics", "chemistry") else 150.0

                score = Score(
                    student_id=student.id,
                    subject_id=subj.id,
                    exam_type=EXAM_TYPES[exam_idx % len(EXAM_TYPES)],
                    score_value=round(score_value, 1),
                    total_score=total_score,
                    exam_date=exam_date,
                    term=f"2025-{['上','下'][exam_idx // 2]}学期",
                    grade_rank=random.randint(1, 45),
                )
                db.add(score)
                count += 1

                # Add ScoreDetail for each question
                topics = TOPIC_TAGS.get(subj_code, ["综合"])
                for q_num in range(1, random.randint(5, 12)):
                    is_correct = random.random() > 0.25
                    topic = random.choice(topics)
                    detail = ScoreDetail(
                        score=score,
                        question_number=q_num,
                        topic_tag=topic,
                        is_correct=is_correct,
                        student_answer=f"学生答案-{q_num}" if not is_correct else None,
                        correct_answer=f"正确答案-{q_num}",
                        error_pattern=random.choice(ERROR_PATTERNS) if not is_correct else None,
                    )
                    db.add(detail)
                    detail_count += 1

    print(f"  [+] Created {count} score records with {detail_count} details.")


async def seed_notes(db: AsyncSession, students: list) -> None:
    """Create 20 demo notes."""
    result = await db.execute(select(Subject))
    subjects = result.scalars().all()

    count = 0
    for i in range(20):
        template = NOTE_TEMPLATES[i % len(NOTE_TEMPLATES)]
        subj = subjects[i % len(subjects)] if subjects else None
        student = students[i % len(students)]

        note = Note(
            user_id=student.id,
            subject_id=subj.id if subj else None,
            title=f"{template['title']} (Demo)",
            content=template["content"],
            difficulty_level=random.choice(["easy", "medium", "hard"]),
            tags=[template["title"].split(" ")[0]],
        )
        db.add(note)
        count += 1

    print(f"  [+] Created {count} demo notes.")


async def seed_knowledge_graph() -> None:
    """Seed knowledge graph nodes for Math (trigonometry + calculus chains)."""
    queries = CypherQueries()
    count = 0

    # Math subject node
    math_id = 1  # Assume math subject id=1 after init_db

    # Trigonometry chapter nodes
    trig_chapters = [
        {"id": "ch_math_trig", "name": "三角函数", "order": 0, "subject_id": math_id},
    ]
    for ch in trig_chapters:
        neo4j_manager.query(*queries.create_node("Chapter", ch))
        neo4j_manager.query(*queries.create_relationship(
            "Subject", math_id, "Chapter", ch["id"], "CONTAINS",
            {"order": ch["order"], "weight": 1.0},
        ))
        count += 1

    # Trigonometry knowledge points
    trig_kps = [
        {"id": "kp_trig_angle", "name": "任意角与弧度制", "difficulty": "basic", "bloom_level": "understand"},
        {"id": "kp_trig_def", "name": "三角函数定义", "difficulty": "basic", "bloom_level": "understand"},
        {"id": "kp_trig_identity", "name": "同角三角函数关系", "difficulty": "intermediate", "bloom_level": "apply"},
        {"id": "kp_trig_induction", "name": "诱导公式", "difficulty": "intermediate", "bloom_level": "apply"},
        {"id": "kp_trig_graph", "name": "三角函数图像与性质", "difficulty": "intermediate", "bloom_level": "analyze"},
        {"id": "kp_trig_transform", "name": "三角恒等变换", "difficulty": "advanced", "bloom_level": "analyze"},
        {"id": "kp_trig_app", "name": "三角函数应用", "difficulty": "advanced", "bloom_level": "apply"},
    ]
    for kp in trig_kps:
        props = {
            "id": kp["id"],
            "name": kp["name"],
            "description": f"数学-三角函数-{kp['name']}",
            "difficulty": kp["difficulty"],
            "subject_id": math_id,
            "chapter_id": "ch_math_trig",
            "bloom_level": kp["bloom_level"],
            "embedding": None,
            "order": trig_kps.index(kp),
        }
        neo4j_manager.query(*queries.create_node("KnowledgePoint", props))
        neo4j_manager.query(*queries.create_relationship(
            "Chapter", "ch_math_trig", "KnowledgePoint", kp["id"], "CONTAINS",
            {"order": trig_kps.index(kp), "weight": 1.0},
        ))
        count += 1

    # Prerequisite chain for trigonometry
    trig_prereqs = [
        ("kp_trig_def", "kp_trig_angle"),       # def needs angle
        ("kp_trig_identity", "kp_trig_def"),     # identity needs def
        ("kp_trig_induction", "kp_trig_def"),    # induction needs def
        ("kp_trig_graph", "kp_trig_def"),        # graph needs def
        ("kp_trig_transform", "kp_trig_identity"),  # transform needs identity
        ("kp_trig_transform", "kp_trig_induction"),  # transform needs induction
        ("kp_trig_app", "kp_trig_graph"),        # app needs graph
        ("kp_trig_app", "kp_trig_transform"),    # app needs transform
    ]
    for child, parent in trig_prereqs:
        neo4j_manager.query(*queries.create_relationship(
            "KnowledgePoint", child, "KnowledgePoint", parent, "PREREQUISITE",
            {"strength": 0.8, "required_mastery": 0.7},
        ))
        count += 1

    # Calculus chain (simplified)
    calc_kps = [
        {"id": "kp_calc_limit", "name": "极限概念", "difficulty": "intermediate", "bloom_level": "understand"},
        {"id": "kp_calc_derivative", "name": "导数概念", "difficulty": "intermediate", "bloom_level": "understand"},
        {"id": "kp_calc_deriv_rules", "name": "求导法则", "difficulty": "advanced", "bloom_level": "apply"},
        {"id": "kp_calc_deriv_app", "name": "导数应用", "difficulty": "advanced", "bloom_level": "analyze"},
    ]
    for kp in calc_kps:
        props = {
            "id": kp["id"],
            "name": kp["name"],
            "description": f"数学-微积分-{kp['name']}",
            "difficulty": kp["difficulty"],
            "subject_id": math_id,
            "chapter_id": "ch_math_trig",  # Reuse for demo
            "bloom_level": kp["bloom_level"],
            "embedding": None,
            "order": len(trig_kps) + calc_kps.index(kp),
        }
        neo4j_manager.query(*queries.create_node("KnowledgePoint", props))
        count += 1

    calc_prereqs = [
        ("kp_calc_derivative", "kp_calc_limit"),
        ("kp_calc_deriv_rules", "kp_calc_derivative"),
        ("kp_calc_deriv_app", "kp_calc_deriv_rules"),
    ]
    for child, parent in calc_prereqs:
        neo4j_manager.query(*queries.create_relationship(
            "KnowledgePoint", child, "KnowledgePoint", parent, "PREREQUISITE",
            {"strength": 0.8, "required_mastery": 0.7},
        ))
        count += 1

    # Cross-chain prerequisite
    neo4j_manager.query(*queries.create_relationship(
        "KnowledgePoint", "kp_calc_limit", "KnowledgePoint", "kp_trig_graph",
        "PREREQUISITE", {"strength": 0.5, "required_mastery": 0.6},
    ))
    count += 1

    print(f"  [+] Created {count} knowledge graph nodes and relationships.")


# ── Clear data ──────────────────────────────────────────────────────────────

async def clear_demo_data() -> None:
    """Remove all demo data."""
    print("  [!!] Clearing all demo data …")
    async with async_session_factory() as db:
        from sqlalchemy import delete

        tables = [ScoreDetail, Score, Note, LearningPath, Evaluation,
                  RiskAlert, OrchestrationLog, MetricsHistory,
                  ClassEnrollment, Class, User, Subject]
        for table in tables:
            result = await db.execute(delete(table))
            print(f"  [--] Cleared {table.__tablename__}")
        await db.commit()

    # Clear Neo4j
    try:
        neo4j_manager.query("MATCH (n) DETACH DELETE n", {})
        print("  [--] Cleared Neo4j graph")
    except Exception as exc:
        print(f"  [!] Neo4j clear failed: {exc}")

    print("  [OK] All demo data cleared.\n")


# ── Main ────────────────────────────────────────────────────────────────────

async def main(clear: bool = False) -> None:
    """Run the full demo data seeding."""
    print()
    print("╔══════════════════════════════════════════════════════════╗")
    print("║   Smart Education System — Demo Data Seeding             ║")
    print("╚══════════════════════════════════════════════════════════╝")
    print()

    if clear:
        await clear_demo_data()

    async with async_session_factory() as db:
        # Sequential seeding (order matters for FK references)
        teachers = await seed_teachers(db)
        await db.flush()

        classes = await seed_classes(db, teachers)
        await db.flush()

        students = await seed_students(db, classes)
        await db.flush()

        await seed_enrollments(db, students, classes)
        await db.flush()

        await seed_scores(db, students)
        await db.flush()

        await seed_notes(db, students)
        await db.commit()

    # Knowledge graph seeding (synchronous Neo4j)
    try:
        await seed_knowledge_graph()
    except Exception as exc:
        print(f"  [!] Knowledge graph seeding failed (non-fatal): {exc}")

    print()
    print("╔══════════════════════════════════════════════════════════╗")
    print("║   Demo data seeded successfully!                         ║")
    print("║                                                          ║")
    print("║   Students: 15 (5 per class, password: student123)       ║")
    print("║   Teachers: 5  (password: teacher123)                    ║")
    print("║   Classes:  3  (高一1班/2班/3班)                          ║")
    print("║   Scores:   ~100+ records with details                   ║")
    print("║   Notes:    20 demo notes                                ║")
    print("║   Graph:    Trig + Calculus KP chains in Neo4j           ║")
    print("╚══════════════════════════════════════════════════════════╝")
    print()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed demo data for the Smart Education system.")
    parser.add_argument(
        "--clear",
        action="store_true",
        help="Clear all existing data before seeding.",
    )
    args = parser.parse_args()

    asyncio.run(main(clear=args.clear))
