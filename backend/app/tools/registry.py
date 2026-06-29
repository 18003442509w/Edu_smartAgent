"""Unified Tool Registry — manages native function-calling tools, MCP tools,
and custom tools with agent-level visibility control."""

from typing import Any, Callable


class ToolRegistry:
    """Central registry for all tool definitions and their implementations.

    Tools are keyed by name and may be:
    - native: DeepSeek/OpenAI-compatible function-calling definitions
    - mcp: tools discovered from MCP servers
    - custom: arbitrary Python callables registered at runtime
    """

    def __init__(self) -> None:
        # name -> {definition, handler, source, servers}
        self._tools: dict[str, dict] = {}
        # agent_id -> set of tool names visible to that agent
        self._agent_tools: dict[str, set[str]] = {}

    # ------------------------------------------------------------------
    # Registration
    # ------------------------------------------------------------------
    def register_native(self, tool_def: dict) -> None:
        """Register a native function-calling tool definition.

        tool_def must contain:
          - name: str
          - description: str
          - parameters: JSONSchema dict
          - handler: callable (optional, can be set later)
        """
        name = tool_def["name"]
        self._tools[name] = {
            "definition": tool_def,
            "handler": tool_def.get("handler"),
            "source": "native",
            "servers": [],
        }

    def register_mcp(self, server: str, tool_def: dict) -> None:
        """Register a tool discovered from an MCP server."""
        name = tool_def["name"]
        if name in self._tools:
            # Merge server info
            self._tools[name]["servers"].append(server)
            if self._tools[name]["source"] == "mcp":
                # Update definition with latest
                self._tools[name]["definition"] = tool_def
        else:
            self._tools[name] = {
                "definition": tool_def,
                "handler": None,  # MCP handler resolved at call time
                "source": "mcp",
                "servers": [server],
            }

    def register_custom(
        self, name: str, handler: Callable, tool_def: dict | None = None
    ) -> None:
        """Register a custom Python callable as a tool.

        If tool_def is omitted a minimal definition is generated.
        """
        if tool_def is None:
            tool_def = {
                "name": name,
                "description": handler.__doc__ or f"Custom tool: {name}",
                "parameters": {"type": "object", "properties": {}, "required": []},
            }
        tool_def["name"] = name
        self._tools[name] = {
            "definition": tool_def,
            "handler": handler,
            "source": "custom",
            "servers": [],
        }

    def set_handler(self, name: str, handler: Callable) -> None:
        """Attach or replace the callable handler for a registered tool."""
        if name not in self._tools:
            raise KeyError(f"Tool '{name}' is not registered. Register first.")
        self._tools[name]["handler"] = handler

    # ------------------------------------------------------------------
    # Visibility
    # ------------------------------------------------------------------
    def grant_tool_to_agent(self, agent_id: str, tool_name: str) -> None:
        """Make a tool visible to a specific agent."""
        if tool_name not in self._tools:
            raise KeyError(f"Tool '{tool_name}' is not registered.")
        self._agent_tools.setdefault(agent_id, set()).add(tool_name)

    def grant_all_to_agent(self, agent_id: str) -> None:
        """Grant all registered tools to an agent."""
        self._agent_tools[agent_id] = set(self._tools.keys())

    def revoke_tool_from_agent(self, agent_id: str, tool_name: str) -> None:
        """Remove a tool from an agent's visibility."""
        if agent_id in self._agent_tools:
            self._agent_tools[agent_id].discard(tool_name)

    # ------------------------------------------------------------------
    # Lookup
    # ------------------------------------------------------------------
    def get_tool(self, name: str) -> dict | None:
        """Get the full tool registration entry by name."""
        return self._tools.get(name)

    def get_handler(self, name: str) -> Callable | None:
        """Get only the handler callable for a tool."""
        tool = self._tools.get(name)
        if tool is None:
            return None
        return tool.get("handler")

    def get_definition(self, name: str) -> dict | None:
        """Get only the function-calling definition dict."""
        tool = self._tools.get(name)
        if tool is None:
            return None
        return tool.get("definition")

    def list_all(self) -> list[dict]:
        """Return all registered tools."""
        return [
            {
                "name": name,
                "source": info["source"],
                "servers": info["servers"],
                "definition": info["definition"],
            }
            for name, info in self._tools.items()
        ]

    def list_for_agent(self, agent_id: str) -> list[dict]:
        """Return tools visible to a specific agent."""
        visible = self._agent_tools.get(agent_id, set())
        tools: list[dict] = []
        for name in visible:
            info = self._tools.get(name)
            if info:
                tools.append({
                    "name": name,
                    "source": info["source"],
                    "servers": info["servers"],
                    "definition": info["definition"],
                })
        # If no explicit grants, return all (open-by-default)
        if not visible:
            return self.list_all()
        return tools

    def get_openai_format(self, agent_id: str) -> list[dict]:
        """Return tool definitions in DeepSeek/OpenAI function-calling format.

        Format: [{"type": "function", "function": {"name": ..., "description": ..., "parameters": ...}}]
        """
        tools = self.list_for_agent(agent_id)
        fc_defs: list[dict] = []
        for tool in tools:
            defn = tool["definition"]
            fc_defs.append({
                "type": "function",
                "function": {
                    "name": defn["name"],
                    "description": defn.get("description", ""),
                    "parameters": defn.get("parameters", {"type": "object", "properties": {}, "required": []}),
                },
            })
        return fc_defs

    # ------------------------------------------------------------------
    # Management
    # ------------------------------------------------------------------
    def remove_tool(self, name: str) -> None:
        """Unregister a tool entirely."""
        self._tools.pop(name, None)
        for agent_set in self._agent_tools.values():
            agent_set.discard(name)

    def clear(self) -> None:
        """Remove all tools and agent assignments."""
        self._tools.clear()
        self._agent_tools.clear()

    def count(self) -> int:
        """Return the number of registered tools."""
        return len(self._tools)
