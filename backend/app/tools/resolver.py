"""Tool Resolver — maps tool names to callable implementations with
parameter validation, type coercion, and permission checks."""

import inspect
from typing import Any, Callable

from app.tools.registry import ToolRegistry


class ToolResolver:
    """Resolves a tool name to its executable handler, performing parameter
    validation and permission checks en route."""

    def __init__(self, registry: ToolRegistry, agent_guard: Any = None) -> None:
        self._registry = registry
        self._agent_guard = agent_guard  # AgentGuard instance

    # ------------------------------------------------------------------
    # Resolution
    # ------------------------------------------------------------------
    async def resolve(
        self, tool_name: str, params: dict, agent_id: str
    ) -> tuple[Callable | None, dict]:
        """Resolve a tool call into (handler, validated_params).

        Steps:
        1. Look up the tool in the registry
        2. Check agent permissions via agent_guard
        3. Validate and coerce parameters against the tool's schema
        4. Return the handler and cleaned params

        Returns (handler, params_dict) or (None, error_dict) on failure.
        """
        tool = self._registry.get_tool(tool_name)
        if tool is None:
            return (
                None,
                {
                    "error": "tool_not_found",
                    "message": f"Tool '{tool_name}' is not registered",
                },
            )

        # Permission check
        if self._agent_guard is not None:
            if not self._agent_guard.check_tool_permission(agent_id, tool_name):
                return (
                    None,
                    {
                        "error": "permission_denied",
                        "message": f"Agent '{agent_id}' cannot use tool '{tool_name}'",
                    },
                )

        # Validate & coerce params
        ok, msg = self.validate_params(tool_name, params)
        if not ok:
            return (
                None,
                {"error": "invalid_params", "message": msg},
            )

        # Coerce types
        cleaned = self._coerce_params(params, tool["definition"])
        handler = tool.get("handler")

        return (handler, cleaned)

    # ------------------------------------------------------------------
    # Parameter validation
    # ------------------------------------------------------------------
    def validate_params(
        self, tool_name: str, params: dict
    ) -> tuple[bool, str]:
        """Validate parameters against the tool's JSONSchema definition.

        Returns (ok, message).
        """
        tool = self._registry.get_tool(tool_name)
        if tool is None:
            return False, f"Tool '{tool_name}' not found"

        schema = tool["definition"].get("parameters", {})
        if not schema:
            return True, "no parameter schema — allowing all"

        properties = schema.get("properties", {})
        required = schema.get("required", [])

        # Check required params
        for req in required:
            if req not in params or params[req] is None:
                return False, f"Missing required parameter: '{req}'"

        # Check types
        for name, value in params.items():
            prop = properties.get(name, {})
            if not prop:
                continue
            expected_type = prop.get("type", "any")
            if not self._check_type(value, expected_type):
                return (
                    False,
                    f"Parameter '{name}': expected {expected_type}, "
                    f"got {type(value).__name__}",
                )

            # Enum
            if "enum" in prop and value not in prop["enum"]:
                return (
                    False,
                    f"Parameter '{name}': value '{value}' not in {prop['enum']}",
                )

        return True, "ok"

    @staticmethod
    def _check_type(value: Any, expected: str) -> bool:
        if expected == "any":
            return True
        mapping = {
            "string": str,
            "number": (int, float),
            "integer": int,
            "boolean": bool,
            "array": list,
            "object": dict,
        }
        py_type = mapping.get(expected)
        if py_type is None:
            return True
        return isinstance(value, py_type)

    def _coerce_params(self, params: dict, tool_def: dict) -> dict:
        """Coerce parameter types to match the tool schema."""
        schema = tool_def.get("parameters", {})
        properties = schema.get("properties", {})
        cleaned: dict = {}

        for name, value in params.items():
            prop = properties.get(name, {})
            if not prop:
                cleaned[name] = value
                continue
            expected = prop.get("type", "any")
            cleaned[name] = self._coerce_value(value, expected)

        return cleaned

    @staticmethod
    def _coerce_value(value: Any, expected: str) -> Any:
        """Coerce a single value to the expected type."""
        if value is None:
            return None

        try:
            if expected == "string":
                return str(value)
            elif expected == "number":
                return float(value)
            elif expected == "integer":
                return int(float(value))
            elif expected == "boolean":
                if isinstance(value, bool):
                    return value
                if isinstance(value, str):
                    return value.lower() in ("true", "1", "yes")
                return bool(value)
            elif expected == "array":
                if isinstance(value, list):
                    return value
                if isinstance(value, str):
                    import json

                    try:
                        return json.loads(value)
                    except json.JSONDecodeError:
                        return [value]
                return [value]
            elif expected == "object":
                if isinstance(value, dict):
                    return value
                if isinstance(value, str):
                    import json

                    try:
                        return json.loads(value)
                    except json.JSONDecodeError:
                        return {"value": value}
                return {"value": value}
        except (ValueError, TypeError):
            pass

        return value

    # ------------------------------------------------------------------
    # Introspection
    # ------------------------------------------------------------------
    def get_param_schema(self, tool_name: str) -> dict:
        """Return the JSONSchema for a tool's parameters."""
        tool = self._registry.get_tool(tool_name)
        if tool is None:
            return {}
        return tool["definition"].get("parameters", {})

    def describe_tool(self, tool_name: str) -> dict | None:
        """Return a human-readable tool description."""
        tool = self._registry.get_tool(tool_name)
        if tool is None:
            return None
        defn = tool["definition"]
        return {
            "name": defn["name"],
            "description": defn.get("description", ""),
            "parameters": defn.get("parameters", {}),
            "source": tool["source"],
        }
