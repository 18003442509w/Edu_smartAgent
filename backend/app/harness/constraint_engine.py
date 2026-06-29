"""Constraint Engine — unified constraint checking across 5 dimensions.

Loads config/harness.yaml and exposes typed check methods for:
- model constraints (hallucination thresholds, output quality rules)
- agent constraints (domain boundaries, tool permission levels)
- skill constraints (invocation limits, param schemas)
- data constraints (access policies, data quality rules)
- inter-agent constraints (collaboration protocols, arbitration rules)
"""

from typing import Any

from app.core.config import settings


class ConstraintEngine:
    """Central hub that loads harness configuration and routes constraint
    checks to the appropriate dimension."""

    def __init__(self, config: dict | None = None) -> None:
        if config is None:
            config = settings.load_harness_config()
        self._config = config or {}

    # ------------------------------------------------------------------
    # Dimension accessors
    # ------------------------------------------------------------------
    @property
    def model_constraints(self) -> dict:
        return self._config.get("model", {})

    @property
    def agent_constraints(self) -> dict:
        return self._config.get("agents", {})

    @property
    def skill_constraints(self) -> dict:
        return self._config.get("skills", {})

    @property
    def data_constraints(self) -> dict:
        return self._config.get("data", {})

    @property
    def inter_agent_constraints(self) -> dict:
        return self._config.get("inter_agent", {})

    # ------------------------------------------------------------------
    # Generic check helper
    # ------------------------------------------------------------------
    def _check(self, rules: dict, constraint_name: str, value: Any) -> tuple[bool, str]:
        """Generic constraint check against a rules dict.

        Supports the following rule types:
          - allowed_values: list of permitted values
          - min / max: numeric bounds
          - min_length / max_length: string/list length bounds
          - pattern: regex pattern (stringified)
          - required: boolean (must be truthy)
          - forbidden_values: list of disallowed values
        """
        rule = rules.get(constraint_name)
        if rule is None:
            return True, f"constraint '{constraint_name}' not found — allowed by default"

        # Required check
        if rule.get("required") and not value:
            return False, f"'{constraint_name}' is required but got empty value"

        if not value and not rule.get("required"):
            return True, "optional value omitted"

        # Allowed values
        if "allowed_values" in rule and value not in rule["allowed_values"]:
            return (
                False,
                f"'{constraint_name}' value '{value}' not in allowed: {rule['allowed_values']}",
            )

        # Forbidden values
        if "forbidden_values" in rule and value in rule["forbidden_values"]:
            return (
                False,
                f"'{constraint_name}' value '{value}' is forbidden",
            )

        # Numeric bounds
        if isinstance(value, (int, float)):
            if "min" in rule and value < rule["min"]:
                return (
                    False,
                    f"'{constraint_name}' {value} below minimum {rule['min']}",
                )
            if "max" in rule and value > rule["max"]:
                return (
                    False,
                    f"'{constraint_name}' {value} exceeds maximum {rule['max']}",
                )

        # Length bounds
        if isinstance(value, (str, list, tuple)):
            val_len = len(value)
            if "min_length" in rule and val_len < rule["min_length"]:
                return (
                    False,
                    f"'{constraint_name}' length {val_len} below minimum {rule['min_length']}",
                )
            if "max_length" in rule and val_len > rule["max_length"]:
                return (
                    False,
                    f"'{constraint_name}' length {val_len} exceeds maximum {rule['max_length']}",
                )

        # Regex pattern
        if "pattern" in rule and isinstance(value, str):
            import re

            if not re.match(rule["pattern"], value):
                return (
                    False,
                    f"'{constraint_name}' '{value}' does not match pattern {rule['pattern']}",
                )

        return True, "ok"

    # ------------------------------------------------------------------
    # Dimension-specific check methods
    # ------------------------------------------------------------------
    def check_model_constraint(
        self, constraint_name: str, value: Any
    ) -> tuple[bool, str]:
        """Check a model-layer constraint (hallucination / quality / safety)."""
        return self._check(self.model_constraints, constraint_name, value)

    def check_agent_constraint(
        self, agent_id: str, constraint_name: str, value: Any
    ) -> tuple[bool, str]:
        """Check an agent-layer constraint, agent-specific overrides first."""
        agent_rules = self.agent_constraints.get(agent_id, {})
        if constraint_name in agent_rules:
            return self._check(agent_rules, constraint_name, value)
        # Fall back to global agent constraints
        global_agent = self.agent_constraints.get("default", {})
        return self._check(global_agent, constraint_name, value)

    def check_skill_constraint(
        self, constraint_name: str, value: Any
    ) -> tuple[bool, str]:
        """Check a skill-layer constraint."""
        return self._check(self.skill_constraints, constraint_name, value)

    def check_data_constraint(
        self, constraint_name: str, value: Any
    ) -> tuple[bool, str]:
        """Check a data-layer constraint."""
        return self._check(self.data_constraints, constraint_name, value)

    def check_inter_agent_constraint(
        self, constraint_name: str, value: Any
    ) -> tuple[bool, str]:
        """Check an inter-agent constraint."""
        return self._check(self.inter_agent_constraints, constraint_name, value)

    # ------------------------------------------------------------------
    # Bulk / convenience checks
    # ------------------------------------------------------------------
    def check_all_dimensions(
        self,
        model_value: Any = None,
        agent_id: str = "",
        agent_value: Any = None,
        skill_value: Any = None,
        data_value: Any = None,
        inter_agent_value: Any = None,
        constraint_name: str = "",
    ) -> list[dict]:
        """Run a named constraint across all relevant dimensions and return
        a unified results list."""
        results: list[dict] = []
        if model_value is not None:
            ok, msg = self.check_model_constraint(constraint_name, model_value)
            results.append({"dimension": "model", "ok": ok, "message": msg})
        if agent_value is not None and agent_id:
            ok, msg = self.check_agent_constraint(
                agent_id, constraint_name, agent_value
            )
            results.append({"dimension": "agent", "ok": ok, "message": msg})
        if skill_value is not None:
            ok, msg = self.check_skill_constraint(constraint_name, skill_value)
            results.append({"dimension": "skill", "ok": ok, "message": msg})
        if data_value is not None:
            ok, msg = self.check_data_constraint(constraint_name, data_value)
            results.append({"dimension": "data", "ok": ok, "message": msg})
        if inter_agent_value is not None:
            ok, msg = self.check_inter_agent_constraint(
                constraint_name, inter_agent_value
            )
            results.append({"dimension": "inter_agent", "ok": ok, "message": msg})
        return results

    def reload_config(self, config: dict | None = None) -> None:
        """Reload harness configuration at runtime."""
        if config is None:
            config = settings.load_harness_config()
        self._config = config or {}

    def get_constraint_schema(self, dimension: str) -> dict:
        """Return the full constraint schema for a dimension for UI display."""
        mapping = {
            "model": self.model_constraints,
            "agent": self.agent_constraints,
            "skill": self.skill_constraints,
            "data": self.data_constraints,
            "inter_agent": self.inter_agent_constraints,
        }
        return mapping.get(dimension, {})
