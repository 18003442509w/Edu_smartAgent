"""Agent Guard — agent-layer behavior boundary enforcement.

Responsibilities:
- Domain boundary: ensures agents only answer within their domain
- Tool permissions: FC whitelist, MCP permission levels, write-op approval
- Quality control: output format, minimum confidence, citation requirement
"""

import re
from typing import Any

from app.core.config import settings


class AgentGuard:
    """Enforces agent-level constraints: what an agent is allowed to say,
    which tools it can call, and how confident it must be to respond."""

    # Agent domain maps — each agent is restricted to specific intents/topics
    DOMAIN_BOUNDARIES: dict[str, set[str]] = {
        "math_agent": {
            "math", "arithmetic", "algebra", "geometry", "calculus",
            "mathematics", "数学", "计算", "方程", "几何", "统计",
        },
        "physics_agent": {
            "physics", "mechanics", "electromagnetism", "thermodynamics",
            "物理", "力学", "电磁", "热力学",
        },
        "language_agent": {
            "language", "grammar", "writing", "reading", "composition",
            "语文", "语法", "写作", "阅读", "作文",
        },
        "english_agent": {
            "english", "vocabulary", "grammar", "speaking", "listening",
            "英语", "单词", "口语", "听力",
        },
        "general_assistant": {
            "*",  # wildcard — allowed to handle anything
        },
        "orchestrator": {
            "*",
        },
    }

    # Tool permission levels per agent
    TOOL_PERMISSIONS: dict[str, dict[str, list[str]]] = {
        "math_agent": {
            "allow": ["calculator", "equation_solver", "graph_plotter", "latex_render"],
            "deny": [],
            "require_approval": [],
        },
        "physics_agent": {
            "allow": ["simulation_runner", "unit_converter", "formula_lookup"],
            "deny": [],
            "require_approval": [],
        },
        "general_assistant": {
            "allow": ["*"],
            "deny": ["admin_tools", "user_deletion"],
            "require_approval": ["send_email", "export_data"],
        },
        "orchestrator": {
            "allow": ["*"],
            "deny": [],
            "require_approval": [],
        },
    }

    def __init__(
        self,
        domain_boundaries: dict[str, set[str]] | None = None,
        tool_permissions: dict[str, dict] | None = None,
    ) -> None:
        if domain_boundaries:
            self.DOMAIN_BOUNDARIES = domain_boundaries
        if tool_permissions:
            self.TOOL_PERMISSIONS = tool_permissions

    # ------------------------------------------------------------------
    # Domain boundary
    # ------------------------------------------------------------------
    def check_boundary(self, agent_id: str, intent: str) -> tuple[bool, str]:
        """Check whether `intent` falls within the agent's domain.

        Returns (allowed: bool, reason: str).
        """
        domains = self.DOMAIN_BOUNDARIES.get(agent_id)
        if domains is None:
            # Unknown agent — allow by default with warning
            return (
                True,
                f"Agent '{agent_id}' not in domain registry — allowed by default",
            )

        if "*" in domains:
            return True, "unrestricted agent"

        intent_lower = intent.lower().strip()
        for domain_keyword in domains:
            if domain_keyword in intent_lower:
                return True, f"intent '{intent}' matches domain '{domain_keyword}'"

        return (
            False,
            f"intent '{intent}' is outside agent '{agent_id}' domain: {sorted(domains)}",
        )

    def get_agent_domains(self, agent_id: str) -> set[str]:
        """Return the allowed domain keywords for an agent."""
        return self.DOMAIN_BOUNDARIES.get(agent_id, set())

    # ------------------------------------------------------------------
    # Tool permissions
    # ------------------------------------------------------------------
    def check_tool_permission(self, agent_id: str, tool_name: str) -> bool:
        """Return True if the agent is permitted to call `tool_name`."""
        perms = self.TOOL_PERMISSIONS.get(agent_id)
        if perms is None:
            return False  # Unknown agent — deny

        allow = perms.get("allow", [])
        deny = perms.get("deny", [])

        # Check deny-list first
        if tool_name in deny:
            return False
        for pattern in deny:
            if "*" in pattern and self._glob_match(pattern, tool_name):
                return False

        # Check allow-list
        if "*" in allow:
            return True
        if tool_name in allow:
            return True
        for pattern in allow:
            if "*" in pattern and self._glob_match(pattern, tool_name):
                return True

        return False

    def requires_approval(self, agent_id: str, tool_name: str) -> bool:
        """Return True if the tool call requires explicit approval."""
        perms = self.TOOL_PERMISSIONS.get(agent_id)
        if perms is None:
            return True  # Unknown agent — require approval
        require = perms.get("require_approval", [])
        if "*" in require:
            return True
        if tool_name in require:
            return True
        for pattern in require:
            if "*" in pattern and self._glob_match(pattern, tool_name):
                return True
        return False

    @staticmethod
    def _glob_match(pattern: str, text: str) -> bool:
        """Simple glob matching for tool name patterns."""
        regex = "^" + re.escape(pattern).replace(r"\*", ".*") + "$"
        return re.match(regex, text) is not None

    # ------------------------------------------------------------------
    # Quality control
    # ------------------------------------------------------------------
    def validate_confidence(
        self, confidence: float, threshold: float = 0.7
    ) -> bool:
        """Check if the agent's confidence meets the minimum threshold."""
        if not isinstance(confidence, (int, float)):
            return False
        return confidence >= threshold

    def check_citation_requirement(self, output: str) -> bool:
        """Verify that the output includes citations when referencing facts.

        Simple heuristic: checks for markdown-style reference markers or
        explicit source mentions like [1], [ref], (Source: ...), etc.
        Factual claims without citations fail this check.
        """
        # If output is very short or purely conversational, citations may
        # not be required
        if len(output.strip()) < 100:
            return True

        citation_patterns = [
            r"\[\d+\]",               # [1], [2]
            r"\[[\w-]+\]",            # [ref-1], [author]
            r"来源[：:]",             # Chinese source marker
            r"参考[：:]",             # Chinese reference marker
            r"Source[s]?:",           # English source marker
            r"Reference[s]?:",        # English reference marker
            r"引用[：:]",             # Chinese citation marker
            r"根据\S{2,10}[，,]?",    # "According to X,"
        ]

        for pattern in citation_patterns:
            if re.search(pattern, output, re.IGNORECASE):
                return True

        # Check for URL presence as proxy for citation
        if re.search(r"https?://", output):
            return True

        return False

    def get_citation_score(self, output: str) -> float:
        """Return a 0-1 score indicating how well-cited the output is."""
        citations = re.findall(r"\[\d+\]|\[[\w-]+\]|来源|参考|Source|Reference", output)
        sentences = re.split(r"[。！？\.\!\?]+", output)
        sentences = [s for s in sentences if len(s.strip()) > 5]
        if not sentences:
            return 1.0
        return min(1.0, len(citations) / len(sentences))
