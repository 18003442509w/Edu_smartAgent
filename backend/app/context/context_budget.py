"""Context Budget — token budget management for 5-layer progressive disclosure.

Budget allocation (from 32000 total):
    L0 (system prompt):        <= 500
    L1 (task context):         <= 800
    L2 (snapshot):             <= 1500
    L3 (tool results):         <= 2000
    L4 (user interaction):     <= 1000
    Reserve:                   <= 26200

The reserve is used for model output, overhead, and dynamic expansion.
"""

from typing import Any

from app.core.config import settings


class ContextBudget:
    """Manages token allocation across 5 progressive-disclosure layers.

    Layers (L0-L4) have soft caps; the reserve covers model output and
    overhead.  Consumption tracking ensures we do not exceed the global max.
    """

    # Hard budget ceilings per layer (tokens)
    DEFAULT_LAYER_CAPS: dict[str, int] = {
        "L0_system": 500,
        "L1_task": 800,
        "L2_snapshot": 1500,
        "L3_tool_results": 2000,
        "L4_user_interaction": 1000,
    }

    RESERVE_LABEL: str = "reserve"

    def __init__(self, max_tokens: int | None = None) -> None:
        self.max_tokens = max_tokens or settings.context_max_tokens
        self.layer_caps = dict(self.DEFAULT_LAYER_CAPS)

        # Current consumption per layer
        self._consumed: dict[str, int] = {
            layer: 0 for layer in self.layer_caps
        }
        self._consumed[self.RESERVE_LABEL] = 0

        # Compute initial reserve
        self._reserve_cap = self.max_tokens - sum(self.layer_caps.values())

    # ------------------------------------------------------------------
    # Allocation
    # ------------------------------------------------------------------
    def allocate(self, layer: str) -> int:
        """Return the remaining token budget available for `layer`.

        This is the layer cap minus what has already been consumed.
        """
        cap = self.layer_caps.get(layer, self._reserve_cap)
        used = self._consumed.get(layer, 0)
        return max(0, cap - used)

    def consume(self, layer: str, tokens: int) -> bool:
        """Try to consume `tokens` from `layer`'s budget.

        Returns True if the consumption was within budget, False if it
        would exceed the cap.  In either case the tokens are counted.
        """
        cap = self.layer_caps.get(
            layer,
            self._reserve_cap if layer == self.RESERVE_LABEL else 0,
        )
        current = self._consumed.get(layer, 0)
        new_total = current + tokens
        self._consumed[layer] = new_total
        return new_total <= cap

    def consume_reserve(self, tokens: int) -> bool:
        """Consume from the global reserve."""
        return self.consume(self.RESERVE_LABEL, tokens)

    # ------------------------------------------------------------------
    # Query
    # ------------------------------------------------------------------
    def remaining(self) -> int:
        """Return total remaining tokens across all layers + reserve."""
        total_used = sum(self._consumed.values())
        return max(0, self.max_tokens - total_used)

    def remaining_in_layer(self, layer: str) -> int:
        """Return tokens remaining in a specific layer."""
        cap = self.layer_caps.get(layer, 0)
        used = self._consumed.get(layer, 0)
        return max(0, cap - used)

    def is_over_budget(self) -> bool:
        """Return True if any layer or total has exceeded its cap."""
        total = sum(self._consumed.values())
        if total > self.max_tokens:
            return True
        for layer, used in self._consumed.items():
            if layer == self.RESERVE_LABEL:
                continue
            cap = self.layer_caps.get(layer, 0)
            if used > cap:
                return True
        return False

    # ------------------------------------------------------------------
    # Reporting
    # ------------------------------------------------------------------
    def get_usage_report(self) -> dict:
        """Return a detailed usage report for monitoring."""
        report: dict[str, Any] = {
            "max_tokens": self.max_tokens,
            "total_consumed": sum(self._consumed.values()),
            "total_remaining": self.remaining(),
            "layers": {},
        }

        for layer, cap in self.layer_caps.items():
            used = self._consumed.get(layer, 0)
            report["layers"][layer] = {
                "cap": cap,
                "used": used,
                "remaining": max(0, cap - used),
                "usage_pct": round(used / max(cap, 1) * 100, 1),
            }

        reserve_used = self._consumed.get(self.RESERVE_LABEL, 0)
        report["reserve"] = {
            "cap": self._reserve_cap,
            "used": reserve_used,
            "remaining": max(0, self._reserve_cap - reserve_used),
            "usage_pct": round(
                reserve_used / max(self._reserve_cap, 1) * 100, 1
            ),
        }

        return report

    # ------------------------------------------------------------------
    # Management
    # ------------------------------------------------------------------
    def reset(self) -> None:
        """Reset all layer consumption to zero."""
        for layer in list(self._consumed.keys()):
            self._consumed[layer] = 0

    def set_layer_cap(self, layer: str, cap: int) -> None:
        """Adjust the cap for a specific layer at runtime."""
        self.layer_caps[layer] = cap
        # Recompute reserve
        self._reserve_cap = self.max_tokens - sum(self.layer_caps.values())

    def get_layer_cap(self, layer: str) -> int:
        """Return the cap for a layer."""
        return self.layer_caps.get(layer, 0)

    @staticmethod
    def estimate_tokens(text: str) -> int:
        """Rough token count estimation (~3 chars/token for mixed CN/EN)."""
        return max(1, len(text) // 3)

    @staticmethod
    def estimate_tokens_batch(texts: list[str]) -> int:
        """Estimate token count for a batch of texts."""
        return sum(
            ContextBudget.estimate_tokens(t) for t in texts
        )
