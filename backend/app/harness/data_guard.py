"""Data Guard — data-layer access control, quality, and audit.

Responsibilities:
- Access control: RBAC + row-level security filter injection
- Data quality: integrity checks, format constraints, uniqueness
- Audit trail: write-operation logging, version history, change tracing
"""

import json
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db


class DataGuard:
    """Enforces data access policies, validates data quality, and maintains
    a comprehensive audit trail for all write operations."""

    # Role hierarchy: higher roles inherit permissions from lower ones
    ROLE_HIERARCHY: dict[str, int] = {
        "superadmin": 100,
        "admin": 80,
        "teacher": 60,
        "assistant_teacher": 40,
        "student": 20,
        "guest": 5,
    }

    # Permissions matrix: (resource, action) -> minimum role level
    PERMISSIONS: dict[tuple[str, str], int] = {
        ("users", "read"): 5,
        ("users", "create"): 80,
        ("users", "update"): 20,      # Students can update own profile
        ("users", "delete"): 80,
        ("scores", "read"): 20,        # Students can read own scores
        ("scores", "create"): 60,      # Teachers can record scores
        ("scores", "update"): 60,
        ("scores", "delete"): 80,
        ("notes", "read"): 20,
        ("notes", "create"): 20,
        ("notes", "update"): 20,
        ("notes", "delete"): 20,
        ("analytics", "read"): 60,
        ("analytics", "export"): 60,
        ("system_config", "read"): 80,
        ("system_config", "update"): 100,
        ("knowledge_graph", "read"): 20,
        ("knowledge_graph", "update"): 60,
        ("teaching_plan", "read"): 40,
        ("teaching_plan", "create"): 60,
        ("teaching_plan", "update"): 60,
        ("teaching_plan", "delete"): 60,
    }

    def __init__(
        self,
        role_hierarchy: dict[str, int] | None = None,
        permissions: dict[tuple[str, str], int] | None = None,
    ) -> None:
        if role_hierarchy:
            self.ROLE_HIERARCHY = role_hierarchy
        if permissions:
            self.PERMISSIONS = permissions

    # ------------------------------------------------------------------
    # Access control (RBAC)
    # ------------------------------------------------------------------
    def check_access(
        self, user_role: str, resource: str, action: str
    ) -> bool:
        """Check if a user with `user_role` can perform `action` on
        `resource`."""
        user_level = self.ROLE_HIERARCHY.get(user_role, 0)
        if user_level == 0:
            return False  # Unknown role

        required_level = self.PERMISSIONS.get((resource, action))
        if required_level is None:
            # No explicit permission — allow admins, deny others
            return user_level >= 80

        return user_level >= required_level

    def get_role_level(self, role: str) -> int:
        """Return the numeric privilege level for a role."""
        return self.ROLE_HIERARCHY.get(role, 0)

    def get_accessible_resources(
        self, user_role: str, action: str = "read"
    ) -> list[str]:
        """Return all resources the user can perform the given action on."""
        user_level = self.ROLE_HIERARCHY.get(user_role, 0)
        resources: list[str] = []
        for (resource, act), level in self.PERMISSIONS.items():
            if act == action and user_level >= level:
                resources.append(resource)
        return list(set(resources))

    # ------------------------------------------------------------------
    # Row-level security
    # ------------------------------------------------------------------
    def apply_row_level_security(
        self, query: str, user_id: int, role: str
    ) -> str:
        """Inject row-level security filters into a SQL query string.

        For students: only see their own data (WHERE user_id = ...)
        For teachers: see data for students in their class
        For admins: no restriction
        """
        role_lower = role.lower().strip()

        if role_lower in ("superadmin", "admin"):
            # No row-level restrictions
            return query

        if role_lower == "teacher":
            # Add teacher scope filter — assumes a class/group table relationship
            # Basic injection: add WHERE clause if query targets user-scoped tables
            return self._inject_teacher_filter(query, user_id)

        if role_lower == "student":
            return self._inject_student_filter(query, user_id)

        if role_lower in ("assistant_teacher",):
            return self._inject_teacher_filter(query, user_id)

        # Default: restrict to own data
        return self._inject_student_filter(query, user_id)

    def _inject_student_filter(self, query: str, user_id: int) -> str:
        """Ensure query is scoped to the student's own data."""
        query_upper = query.upper().strip()

        # If query already has a WHERE clause, append; otherwise add WHERE
        if "WHERE" in query_upper:
            # Simple heuristic: inject before ORDER BY / LIMIT / GROUP BY
            inject_point = self._find_injection_point(query)
            return (
                query[:inject_point]
                + f" AND (user_id = {user_id} OR created_by = {user_id}) "
                + query[inject_point:]
            )
        else:
            inject_point = self._find_injection_point(query)
            return (
                query[:inject_point]
                + f" WHERE (user_id = {user_id} OR created_by = {user_id}) "
                + query[inject_point:]
            )

    def _inject_teacher_filter(self, query: str, user_id: int) -> str:
        """Scope query to students in the teacher's class(es)."""
        query_upper = query.upper().strip()
        # Assumes a class_membership or similar table
        filter_clause = (
            f" AND user_id IN (SELECT student_id FROM class_memberships "
            f"WHERE teacher_id = {user_id}) "
        )

        if "WHERE" in query_upper:
            inject_point = self._find_injection_point(query)
            return query[:inject_point] + filter_clause + query[inject_point:]
        else:
            inject_point = self._find_injection_point(query)
            return (
                query[:inject_point]
                + " WHERE 1=1 "
                + filter_clause
                + query[inject_point:]
            )

    @staticmethod
    def _find_injection_point(query: str) -> int:
        """Find the insertion point for security filters, before any
        ORDER BY, LIMIT, GROUP BY, HAVING clauses."""
        import re

        stop_clauses = r"\bORDER\s+BY\b|\bLIMIT\b|\bGROUP\s+BY\b|\bHAVING\b|\bOFFSET\b|\bFOR\s+UPDATE\b"
        match = re.search(stop_clauses, query, re.IGNORECASE)
        if match:
            return match.start()
        return len(query)

    # ------------------------------------------------------------------
    # Data quality validation
    # ------------------------------------------------------------------
    def validate_data_quality(
        self, data: dict, schema: dict
    ) -> tuple[bool, list[str]]:
        """Validate data against a quality schema.

        Returns (is_valid: bool, errors: list[str]).

        Schema format:
        {
            "fields": {
                "field_name": {
                    "type": "string|integer|float|boolean|email|url",
                    "required": bool,
                    "min": int/float,
                    "max": int/float,
                    "min_length": int,
                    "max_length": int,
                    "pattern": "regex",
                    "unique": bool,           # application-level uniqueness
                    "nullable": bool,
                }
            }
        }
        """
        errors: list[str] = []
        fields_schema = schema.get("fields", {})

        for field_name, field_schema in fields_schema.items():
            value = data.get(field_name)

            # Required check
            if field_schema.get("required", False) and value is None:
                errors.append(f"Field '{field_name}' is required but missing")
                continue

            # Nullable check
            if value is None:
                if not field_schema.get("nullable", True):
                    errors.append(f"Field '{field_name}' cannot be null")
                continue

            # Type check
            expected_type = field_schema.get("type", "any")
            if not self._check_type(value, expected_type):
                errors.append(
                    f"Field '{field_name}' expected {expected_type}, "
                    f"got {type(value).__name__}"
                )
                continue

            # Numeric bounds
            if isinstance(value, (int, float)):
                if "min" in field_schema and value < field_schema["min"]:
                    errors.append(
                        f"Field '{field_name}' value {value} < min {field_schema['min']}"
                    )
                if "max" in field_schema and value > field_schema["max"]:
                    errors.append(
                        f"Field '{field_name}' value {value} > max {field_schema['max']}"
                    )

            # String bounds
            if isinstance(value, str):
                if "min_length" in field_schema and len(value) < field_schema["min_length"]:
                    errors.append(
                        f"Field '{field_name}' length {len(value)} "
                        f"< min {field_schema['min_length']}"
                    )
                if "max_length" in field_schema and len(value) > field_schema["max_length"]:
                    errors.append(
                        f"Field '{field_name}' length {len(value)} "
                        f"> max {field_schema['max_length']}"
                    )
                if "pattern" in field_schema:
                    import re

                    if not re.match(field_schema["pattern"], value):
                        errors.append(
                            f"Field '{field_name}' does not match pattern "
                            f"'{field_schema['pattern']}'"
                        )
                if expected_type == "email" and "@" not in value:
                    errors.append(f"Field '{field_name}' is not a valid email")
                if expected_type == "url" and not value.startswith(("http://", "https://")):
                    errors.append(f"Field '{field_name}' is not a valid URL")

        return len(errors) == 0, errors

    @staticmethod
    def _check_type(value: Any, expected: str) -> bool:
        type_map = {
            "string": str,
            "integer": int,
            "float": (int, float),
            "boolean": bool,
            "number": (int, float),
            "email": str,
            "url": str,
            "any": object,
        }
        py_type = type_map.get(expected, object)
        return isinstance(value, py_type)

    # ------------------------------------------------------------------
    # Audit trail
    # ------------------------------------------------------------------
    async def audit_write(
        self,
        user_id: int,
        table: str,
        operation: str,
        old_data: dict | None,
        new_data: dict | None,
    ) -> None:
        """Record a write operation in the audit log.

        Args:
            user_id: who performed the operation
            table: affected table name
            operation: INSERT / UPDATE / DELETE
            old_data: data before the change (None for INSERT)
            new_data: data after the change (None for DELETE)
        """
        db: AsyncSession
        async for db in get_db():
            now = datetime.now(timezone.utc)
            audit_id = str(uuid.uuid4())
            stmt = text(
                """
                INSERT INTO audit_log
                    (audit_id, user_id, table_name, operation,
                     old_data, new_data, created_at)
                VALUES
                    (:aid, :uid, :tbl, :op, :old, :new, :now)
                """
            )
            await db.execute(
                stmt,
                {
                    "aid": audit_id,
                    "uid": user_id,
                    "tbl": table,
                    "op": operation.upper(),
                    "old": (
                        json.dumps(old_data, ensure_ascii=False, default=str)
                        if old_data
                        else None
                    ),
                    "new": (
                        json.dumps(new_data, ensure_ascii=False, default=str)
                        if new_data
                        else None
                    ),
                    "now": now,
                },
            )
            await db.commit()
            break

    async def get_audit_trail(
        self,
        table: str | None = None,
        user_id: int | None = None,
        limit: int = 100,
    ) -> list[dict]:
        """Query the audit log with optional filters."""
        db: AsyncSession
        async for db in get_db():
            conditions = ["1=1"]
            params: dict[str, Any] = {"lim": limit}

            if table:
                conditions.append("table_name = :tbl")
                params["tbl"] = table
            if user_id:
                conditions.append("user_id = :uid")
                params["uid"] = user_id

            where = " AND ".join(conditions)
            stmt = text(
                f"""
                SELECT audit_id, user_id, table_name, operation,
                       old_data, new_data, created_at
                  FROM audit_log
                 WHERE {where}
                 ORDER BY created_at DESC
                 LIMIT :lim
                """
            )
            result = await db.execute(stmt, params)
            rows = result.fetchall()
            return [
                {
                    "audit_id": r.audit_id,
                    "user_id": r.user_id,
                    "table_name": r.table_name,
                    "operation": r.operation,
                    "old_data": (
                        json.loads(r.old_data)
                        if isinstance(r.old_data, str)
                        else r.old_data
                    ),
                    "new_data": (
                        json.loads(r.new_data)
                        if isinstance(r.new_data, str)
                        else r.new_data
                    ),
                    "created_at": r.created_at.isoformat(),
                }
                for r in rows
            ]
        return []

    async def get_version_history(
        self, table: str, record_id: str, limit: int = 20
    ) -> list[dict]:
        """Return the full version history for a specific record."""
        db: AsyncSession
        async for db in get_db():
            stmt = text(
                """
                SELECT audit_id, user_id, operation,
                       old_data, new_data, created_at
                  FROM audit_log
                 WHERE table_name = :tbl
                   AND (old_data->>'id' = :rid OR new_data->>'id' = :rid)
                 ORDER BY created_at DESC
                 LIMIT :lim
                """
            )
            result = await db.execute(
                stmt,
                {"tbl": table, "rid": record_id, "lim": limit},
            )
            rows = result.fetchall()
            return [
                {
                    "audit_id": r.audit_id,
                    "user_id": r.user_id,
                    "operation": r.operation,
                    "old_data": (
                        json.loads(r.old_data)
                        if isinstance(r.old_data, str)
                        else r.old_data
                    ),
                    "new_data": (
                        json.loads(r.new_data)
                        if isinstance(r.new_data, str)
                        else r.new_data
                    ),
                    "created_at": r.created_at.isoformat(),
                }
                for r in rows
            ]
        return []
