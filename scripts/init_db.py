#!/usr/bin/env python3
"""Initialize the Smart Education database.

This script:
  1. Creates all PostgreSQL tables via SQLAlchemy Base.metadata.create_all
  2. Creates Neo4j constraints and indexes for the knowledge graph
  3. Seeds a default admin user (admin / admin123)
  4. Seeds default subjects (语文/数学/英语/物理/化学/生物/历史/地理/政治)
  5. Seeds default RBAC roles

Usage:
    python scripts/init_db.py              # Use settings from .env
    python scripts/init_db.py --drop       # Drop all tables first (DANGER)
    python scripts/init_db.py --confirm    # Skip interactive confirmation
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import os

# Ensure the backend package is importable
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker

from app.core.config import settings
from app.core.database import Base, engine as default_engine
from app.core.neo4j_client import neo4j_manager
from app.core.security import hash_password
from app.graph.queries import CypherQueries
from app.models import (
    User, UserSession, Class, ClassEnrollment, Subject,
    Score, ScoreDetail, Note, LearningPath,
    Evaluation, RiskAlert, OrchestrationLog, MetricsHistory,
)
from app.models.user import UserRole


# ── PostgreSQL Initialization ───────────────────────────────────────────────

async def init_postgresql(drop_all: bool = False) -> None:
    """Create all PostgreSQL tables and seed initial data."""
    print("=" * 60)
    print("  Initializing PostgreSQL database …")
    print("=" * 60)

    engine = default_engine

    async with engine.begin() as conn:
        if drop_all:
            print("  [!] Dropping all existing tables …")
            await conn.run_sync(Base.metadata.drop_all)
            print("  [OK] All tables dropped.")

        print("  Creating tables …")
        await conn.run_sync(Base.metadata.create_all)
        print("  [OK] All tables created.")

    # Seed initial data
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with session_factory() as db:
        await seed_default_subjects(db)
        await seed_admin_user(db)
        await db.commit()

    print("  [OK] PostgreSQL initialization complete.\n")


async def seed_admin_user(db: AsyncSession) -> None:
    """Create default admin user if one doesn't exist."""
    from sqlalchemy import select

    result = await db.execute(select(User).where(User.username == "admin"))
    existing = result.scalar_one_or_none()

    if existing:
        print("  [skip] Admin user already exists.")
        return

    admin = User(
        username="admin",
        password_hash=hash_password("admin123"),
        real_name="系统管理员",
        role=UserRole.admin,
    )
    db.add(admin)
    print("  [+] Created admin user (admin / admin123)")


async def seed_default_subjects(db: AsyncSession) -> None:
    """Seed default Chinese K-12 subjects."""
    from sqlalchemy import select

    result = await db.execute(select(Subject))
    existing = result.scalars().all()
    existing_codes = {s.code for s in existing}

    default_subjects = [
        {"name": "语文", "code": "chinese", "category": "language"},
        {"name": "数学", "code": "math", "category": "math"},
        {"name": "英语", "code": "english", "category": "language"},
        {"name": "物理", "code": "physics", "category": "science"},
        {"name": "化学", "code": "chemistry", "category": "science"},
        {"name": "生物", "code": "biology", "category": "science"},
        {"name": "历史", "code": "history", "category": "humanities"},
        {"name": "地理", "code": "geography", "category": "humanities"},
        {"name": "政治", "code": "politics", "category": "humanities"},
    ]

    added = 0
    for subj in default_subjects:
        if subj["code"] in existing_codes:
            continue
        db.add(Subject(
            name=subj["name"],
            code=subj["code"],
            category=subj["category"],
        ))
        added += 1

    if added:
        print(f"  [+] Added {added} default subjects.")
    else:
        print("  [skip] All default subjects already exist.")


# ── Neo4j Initialization ───────────────────────────────────────────────────

def init_neo4j() -> None:
    """Create Neo4j constraints and indexes for the knowledge graph."""
    print("=" * 60)
    print("  Initializing Neo4j knowledge graph …")
    print("=" * 60)

    queries = CypherQueries()

    # Create uniqueness constraints
    constraints = queries.create_constraints()
    for cypher, params in constraints:
        try:
            neo4j_manager.query(cypher, params)
            label = cypher.split("FOR (n:")[1].split(")")[0] if "FOR (n:" in cypher else "?"
            print(f"  [+] Constraint created for {label}")
        except Exception as exc:
            print(f"  [!] Constraint error: {exc}")

    # Create indexes
    indexes = queries.create_indexes()
    for cypher, params in indexes:
        try:
            neo4j_manager.query(cypher, params)
            print(f"  [+] Index created")
        except Exception as exc:
            print(f"  [!] Index error: {exc}")

    print("  [OK] Neo4j initialization complete.\n")


# ── Seed default roles ──────────────────────────────────────────────────────

async def seed_default_roles(db: AsyncSession) -> None:
    """Ensure all default roles exist (handled by enum, but log for clarity)."""
    roles = [r.value for r in UserRole]
    print(f"  [info] Available roles: {', '.join(roles)}")


# ── Main ────────────────────────────────────────────────────────────────────

async def main(drop_all: bool = False, confirm: bool = False) -> None:
    """Run the full initialization."""
    print()
    print("╔══════════════════════════════════════════════════════════╗")
    print("║   Smart Education System — Database Initialization       ║")
    print("╠══════════════════════════════════════════════════════════╣")
    print(f"║   PG Host:  {settings.db_host:<40} ║")
    print(f"║   PG Port:  {settings.db_port:<40} ║")
    print(f"║   PG DB:    {settings.db_name:<40} ║")
    print(f"║   Neo4j:    {settings.neo4j_uri:<40} ║")
    print(f"║   Redis:    {settings.redis_host}:{settings.redis_port:<34} ║")
    print("╚══════════════════════════════════════════════════════════╝")
    print()

    if drop_all and not confirm:
        print("  ⚠  WARNING: --drop flag will DELETE ALL DATA!")
        response = input("  Type 'yes' to confirm: ")
        if response.strip().lower() != "yes":
            print("  Aborted.")
            return

    # 1. PostgreSQL
    try:
        await init_postgresql(drop_all=drop_all)
    except Exception as exc:
        print(f"  [ERROR] PostgreSQL initialization failed: {exc}")
        import traceback
        traceback.print_exc()
        return

    # 2. Neo4j
    try:
        init_neo4j()
    except Exception as exc:
        print(f"  [WARNING] Neo4j initialization failed (non-fatal): {exc}")
        import traceback
        traceback.print_exc()

    print("╔══════════════════════════════════════════════════════════╗")
    print("║   Initialization complete!                               ║")
    print("║                                                          ║")
    print("║   Admin login:  admin / admin123                         ║")
    print("║   Next step:    python scripts/seed_data.py              ║")
    print("╚══════════════════════════════════════════════════════════╝")
    print()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Initialize Smart Education database.")
    parser.add_argument(
        "--drop",
        action="store_true",
        help="Drop all existing tables before creation (DANGEROUS).",
    )
    parser.add_argument(
        "--confirm",
        action="store_true",
        help="Skip interactive confirmation for --drop.",
    )
    args = parser.parse_args()

    asyncio.run(main(drop_all=args.drop, confirm=args.confirm))
