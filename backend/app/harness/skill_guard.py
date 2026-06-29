"""Skill Guard — skill-layer constraint enforcement.

Guards:
- Invocation limit: max 10 skill calls per task
- Nesting depth: max depth 3 (skill calls within skill calls)
- Loop detection: same skill + same params called twice for one task
- Parameter validation: strict typing and required-field checking
- Result schema validation: output must match expected schema
"""

import hashlib
import json
from collections import defaultdict
from typing import Any


class SkillGuard:
    """Enforces runtime constraints on skill invocations to prevent runaway
    calls, infinite loops, and invalid parameter passing."""

    MAX_INVOCATIONS_PER_TASK: int = 10
    MAX_NESTING_DEPTH: int = 3

    def __init__(self) -> None:
        # task_id -> invocation count
        self._invocation_counts: dict[str, int] = defaultdict(int)
        # task_id -> set of (skill_id, params_hash) for loop detection
        self._invocation_history: dict[str, set[tuple[str, str]]] = defaultdict(set)
        # task_id -> current nesting depth
        self._nesting_stack: dict[str, int] = defaultdict(int)

    # ------------------------------------------------------------------
    # Invocation limit
    # ------------------------------------------------------------------
    def check_invocation_limit(self, task_id: str) -> bool:
        """Return True if the task has not yet hit the max invocation count."""
        return self._invocation_counts.get(task_id, 0) < self.MAX_INVOCATIONS_PER_TASK

    def increment_invocation(self, task_id: str) -> None:
        """Record one more skill invocation for the task."""
        self._invocation_counts[task_id] = (
            self._invocation_counts.get(task_id, 0) + 1
        )

    def get_invocation_count(self, task_id: str) -> int:
        return self._invocation_counts.get(task_id, 0)

    def reset_task(self, task_id: str) -> None:
        """Clear all counters and history for a task."""
        self._invocation_counts.pop(task_id, None)
        self._invocation_history.pop(task_id, None)
        self._nesting_stack.pop(task_id, None)

    # ------------------------------------------------------------------
    # Nesting depth
    # ------------------------------------------------------------------
    def check_nesting_depth(self, current_depth: int) -> bool:
        """Return True if current_depth <= MAX_NESTING_DEPTH (3)."""
        return current_depth <= self.MAX_NESTING_DEPTH

    def push_nesting(self, task_id: str) -> int:
        """Increment nesting depth for a task, returning the new depth."""
        current = self._nesting_stack.get(task_id, 0)
        new_depth = current + 1
        self._nesting_stack[task_id] = new_depth
        return new_depth

    def pop_nesting(self, task_id: str) -> int:
        """Decrement nesting depth for a task, returning the new depth."""
        current = self._nesting_stack.get(task_id, 1)
        new_depth = max(0, current - 1)
        self._nesting_stack[task_id] = new_depth
        return new_depth

    def get_nesting_depth(self, task_id: str) -> int:
        return self._nesting_stack.get(task_id, 0)

    # ------------------------------------------------------------------
    # Loop detection
    # ------------------------------------------------------------------
    def detect_loop(
        self, task_id: str, skill_id: str, params: dict
    ) -> bool:
        """Return True if this exact (skill_id, params) combination has
        already been invoked for this task (loop detected)."""
        params_key = self._hash_params(params)
        call_signature = (skill_id, params_key)
        history = self._invocation_history.get(task_id, set())
        if call_signature in history:
            return True
        history.add(call_signature)
        self._invocation_history[task_id] = history
        return False

    def record_invocation(
        self, task_id: str, skill_id: str, params: dict
    ) -> None:
        """Record a skill invocation for future loop detection."""
        params_key = self._hash_params(params)
        call_signature = (skill_id, params_key)
        history = self._invocation_history.get(task_id, set())
        history.add(call_signature)
        self._invocation_history[task_id] = history

    @staticmethod
    def _hash_params(params: dict) -> str:
        """Generate a stable hash of the params dict."""
        canonical = json.dumps(params, sort_keys=True, ensure_ascii=False, default=str)
        return hashlib.md5(canonical.encode()).hexdigest()

    # ------------------------------------------------------------------
    # Parameter validation
    # ------------------------------------------------------------------
    def validate_params(
        self, skill_id: str, params: dict, schema: dict
    ) -> tuple[bool, str]:
        """Validate that `params` conform to the skill's parameter schema.

        Returns (ok: bool, error_message: str).
        """
        required = schema.get("required", [])
        properties = schema.get("properties", {})

        # Check required fields
        for field in required:
            if field not in params:
                return False, f"Skill '{skill_id}' missing required param: '{field}'"

        # Check each provided param against schema
        for param_name, param_value in params.items():
            prop_schema = properties.get(param_name, {})
            if not prop_schema:
                # No schema for this param — allow by default
                continue

            ok, err = self._validate_single_param(
                param_name, param_value, prop_schema
            )
            if not ok:
                return False, f"Skill '{skill_id}' param error: {err}"

        return True, "ok"

    def _validate_single_param(
        self, name: str, value: Any, schema: dict
    ) -> tuple[bool, str]:
        """Validate a single parameter value against its schema."""
        expected_type = schema.get("type", "any")

        type_map = {
            "string": str,
            "number": (int, float),
            "integer": int,
            "boolean": bool,
            "array": list,
            "object": dict,
            "any": object,
        }

        if expected_type != "any":
            expected_py_type = type_map.get(expected_type)
            if expected_py_type and not isinstance(value, expected_py_type):
                return (
                    False,
                    f"'{name}' expected {expected_type}, got {type(value).__name__}",
                )

        # Enum check
        if "enum" in schema and value not in schema["enum"]:
            return (
                False,
                f"'{name}' value '{value}' not in enum: {schema['enum']}",
            )

        # Numeric constraints
        if isinstance(value, (int, float)):
            if "minimum" in schema and value < schema["minimum"]:
                return False, f"'{name}' {value} < minimum {schema['minimum']}"
            if "maximum" in schema and value > schema["maximum"]:
                return False, f"'{name}' {value} > maximum {schema['maximum']}"

        # String constraints
        if isinstance(value, str):
            if "minLength" in schema and len(value) < schema["minLength"]:
                return (
                    False,
                    f"'{name}' length {len(value)} < min {schema['minLength']}",
                )
            if "maxLength" in schema and len(value) > schema["maxLength"]:
                return (
                    False,
                    f"'{name}' length {len(value)} > max {schema['maxLength']}",
                )
            if "pattern" in schema:
                import re

                if not re.match(schema["pattern"], value):
                    return (
                        False,
                        f"'{name}' does not match pattern {schema['pattern']}",
                    )

        # Array constraints
        if isinstance(value, list):
            if "minItems" in schema and len(value) < schema["minItems"]:
                return False, f"'{name}' has {len(value)} items < min {schema['minItems']}"
            if "maxItems" in schema and len(value) > schema["maxItems"]:
                return False, f"'{name}' has {len(value)} items > max {schema['maxItems']}"

        return True, "ok"

    # ------------------------------------------------------------------
    # Result schema validation
    # ------------------------------------------------------------------
    def validate_result(
        self, result: dict, schema: dict
    ) -> tuple[bool, str]:
        """Validate that a skill's output matches the expected result schema."""
        if not schema:
            return True, "no schema — ok"

        required = schema.get("required", [])
        properties = schema.get("properties", {})

        for field in required:
            if field not in result:
                return False, f"Result missing required field: '{field}'"

        for field, prop_schema in properties.items():
            if field in result:
                ok, err = self._validate_single_param(
                    field, result[field], prop_schema
                )
                if not ok:
                    return False, err

        return True, "ok"
