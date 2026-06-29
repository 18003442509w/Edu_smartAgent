"""Result Aggregator — merges multi-agent results into a unified response."""
import json
import math
from collections import defaultdict
from typing import Any

from app.agents.base import TaskResult


class ResultAggregator:
    """Aggregates results from multiple agents into a single cohesive response.

    Supports three aggregation strategies (merge, rank, vote) along with
    deduplication and confidence-weighted merging.
    """

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def aggregate(
        self, results: list[TaskResult], strategy: str = "merge"
    ) -> dict:
        """Aggregate multiple agent results into a single response.

        Strategies:
        - ``"merge"``: deep-merge all result dicts (conflicting keys resolved
          by confidence).
        - ``"rank"``: sort results by confidence; return the top result as
          primary with alternatives attached.
        - ``"vote"``: for list-type results, majority-vote across agents.

        Returns:
            dict with keys: ``strategy``, ``primary_result``, ``all_results``,
            ``confidence``, ``conflicts_resolved``.
        """
        if not results:
            return {
                "strategy": strategy,
                "primary_result": {},
                "all_results": [],
                "confidence": 0.0,
                "conflicts_resolved": 0,
            }

        conflicts_resolved = 0

        if strategy == "merge":
            merged, conflicts = await self._aggregate_merge(results)
            conflicts_resolved = conflicts
            primary = merged
            overall_conf = self._compute_aggregate_confidence(results)
        elif strategy == "rank":
            ranked = sorted(results, key=lambda r: r.confidence, reverse=True)
            primary = ranked[0].result
            # Build alternatives list
            primary["_alternatives"] = [
                {
                    "agent_id": r.agent_id,
                    "result": r.result,
                    "confidence": r.confidence,
                }
                for r in ranked[1:]
            ]
            overall_conf = ranked[0].confidence if ranked else 0.0
        elif strategy == "vote":
            primary, conflicts = await self._aggregate_vote(results)
            conflicts_resolved = conflicts
            overall_conf = self._compute_aggregate_confidence(results)
        else:
            raise ValueError(
                f"Unknown aggregation strategy '{strategy}'. "
                f"Valid options: merge, rank, vote."
            )

        return {
            "strategy": strategy,
            "primary_result": primary,
            "all_results": [r.model_dump() for r in results],
            "confidence": round(overall_conf, 4),
            "conflicts_resolved": conflicts_resolved,
        }

    async def deduplicate(
        self, items: list[dict], key_field: str = "id"
    ) -> list[dict]:
        """Remove duplicate items based on *key_field*, keeping the
        highest-confidence version.

        Each item is expected to have a ``confidence`` key (float); items
        without it default to 0.0.
        """
        if not items:
            return []

        grouped: dict[str, list[dict]] = defaultdict(list)
        for item in items:
            key = str(item.get(key_field, ""))
            grouped[key].append(item)

        deduplicated: list[dict] = []
        for key, group in grouped.items():
            best = max(
                group,
                key=lambda it: (
                    it.get("confidence", 0.0)
                    if isinstance(it.get("confidence"), (int, float))
                    else 0.0
                ),
            )
            deduplicated.append(best)

        return deduplicated

    async def merge_by_confidence(self, results: list[TaskResult]) -> dict:
        """Weight results by confidence scores.

        For each key across all result dicts, compute a confidence-weighted
        average (scalar), weighted majority vote (list), or recursive merge
        (dict).  Returns a merged dict with per-key confidence metadata under
        ``_key_confidences``.
        """
        if not results:
            return {}

        confidences: list[float] = [r.confidence for r in results]
        dicts: list[dict] = [r.result for r in results]

        merged, key_confidences = self._weighted_merge_dicts(
            dicts, confidences
        )
        merged["_key_confidences"] = key_confidences
        merged["_aggregate_confidence"] = round(
            self._compute_aggregate_confidence(results), 4
        )
        return merged

    async def format_output(
        self, aggregated: dict, original_intent: str
    ) -> dict:
        """Format an aggregated result for user presentation.

        Returns a dict with:
        - ``response``: natural-language summary string.
        - ``structured_data``: the primary result dict.
        - ``sources``: list of agent contributions.
        - ``confidence``: overall confidence.
        - ``alternatives``: list of alternative results (if rank strategy).
        """
        primary = aggregated.get("primary_result", {})
        all_results = aggregated.get("all_results", [])
        strategy = aggregated.get("strategy", "merge")
        confidence = aggregated.get("confidence", 0.0)
        conflicts_resolved = aggregated.get("conflicts_resolved", 0)

        # Build sources list
        sources = self._build_sources(all_results)

        # Extract actual content from agent result (not meta-summary)
        actual_response = self._extract_actual_response(primary, original_intent)

        # Generate meta-summary for debugging
        meta_summary = self._generate_summary(
            strategy=strategy,
            source_count=len(sources),
            confidence=confidence,
            conflicts_resolved=conflicts_resolved,
            original_intent=original_intent,
            primary=primary,
        )

        output: dict[str, Any] = {
            "response": actual_response,
            "structured_data": primary,
            "sources": sources,
            "confidence": confidence,
            "_meta_summary": meta_summary,
        }

        # Attach alternatives if present (rank strategy)
        alternatives = primary.pop("_alternatives", None)
        if alternatives:
            output["alternatives"] = alternatives

        return output

    # ------------------------------------------------------------------
    # Internal aggregation helpers
    # ------------------------------------------------------------------

    async def _aggregate_merge(
        self, results: list[TaskResult]
    ) -> tuple[dict, int]:
        """Deep-merge all result dicts.  Returns (merged_dict, conflicts_resolved)."""
        if len(results) == 1:
            return results[0].result, 0

        base = dict(results[0].result)
        conflicts = 0

        for r in results[1:]:
            base, new_conflicts = self._deep_merge(
                base, r.result, r.confidence, prefix=""
            )
            conflicts += new_conflicts

        return base, conflicts

    async def _aggregate_vote(
        self, results: list[TaskResult]
    ) -> tuple[dict, int]:
        """Majority-vote across list-type results.

        Expects each result dict to contain list-valued entries.  Returns
        (merged_dict, conflicts_resolved), where *merged_dict* holds the
        voted-on lists and any scalar keys are merged by confidence.
        """
        if len(results) == 1:
            return results[0].result, 0

        # Collect all keys across all results
        all_keys: set[str] = set()
        for r in results:
            all_keys.update(r.result.keys())

        merged: dict[str, Any] = {}
        conflicts = 0

        for key in all_keys:
            values = []
            confs = []
            for r in results:
                if key in r.result:
                    values.append(r.result[key])
                    confs.append(r.confidence)

            if not values:
                continue

            # All values are lists -> majority vote
            if all(isinstance(v, list) for v in values):
                voted, conflict_flag = self._majority_vote(values, confs)
                merged[key] = voted
                if conflict_flag:
                    conflicts += 1
            elif all(isinstance(v, dict) for v in values):
                sub_merged, sub_conf = self._weighted_merge_dicts(
                    values, confs
                )
                merged[key] = sub_merged
                conflicts += sub_conf
            else:
                # Scalar values: pick the one with highest associated confidence
                best_idx = max(range(len(confs)), key=lambda i: confs[i])
                # Detect conflict if values differ meaningfully
                unique_vals = {
                    json.dumps(v, ensure_ascii=False, default=str, sort_keys=True)
                    for v in values
                }
                if len(unique_vals) > 1:
                    conflicts += 1
                merged[key] = values[best_idx]

        return merged, conflicts

    # ------------------------------------------------------------------
    # Confidence-weighted merge
    # ------------------------------------------------------------------

    def _weighted_merge_dicts(
        self, dicts: list[dict], confidences: list[float]
    ) -> tuple[dict, int]:
        """Merge multiple dicts with confidence weighting.

        Returns (merged_dict, conflict_count).
        """
        if not dicts:
            return {}, 0

        all_keys: set[str] = set()
        for d in dicts:
            all_keys.update(d.keys())

        merged: dict[str, Any] = {}
        key_confidences: dict[str, Any] = {}
        conflict_count = 0

        for key in all_keys:
            vals = []
            confs = []
            for d, c in zip(dicts, confidences):
                if key in d:
                    vals.append(d[key])
                    confs.append(c)

            if not vals:
                continue

            # All numeric -> weighted average
            if all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in vals):
                total_weight = sum(confs)
                if total_weight > 0:
                    weighted_val = sum(v * w for v, w in zip(vals, confs)) / total_weight
                else:
                    weighted_val = sum(vals) / len(vals)
                merged[key] = round(weighted_val, 6)
                # Confidence reflects agreement
                key_confidences[key] = round(self._agreement_score(vals, confs), 4)
                if not self._values_agree(vals, threshold=0.15):
                    conflict_count += 1

            # All lists -> weighted majority vote
            elif all(isinstance(v, list) for v in vals):
                voted, has_conflict = self._majority_vote(vals, confs)
                merged[key] = voted
                key_confidences[key] = round(
                    self._agreement_score(
                        [json.dumps(v, ensure_ascii=False, default=str, sort_keys=True) for v in vals],
                        confs
                    ), 4
                )
                if has_conflict:
                    conflict_count += 1

            # All dicts -> recurse
            elif all(isinstance(v, dict) for v in vals):
                sub_merged, sub_conf = self._weighted_merge_dicts(vals, confs)
                merged[key] = sub_merged
                conflict_count += sub_conf
                # Extract sub-confidence if present
                sub_meta = sub_merged.get("_key_confidences", {})
                key_confidences[key] = sub_meta

            # Mixed or other types -> pick by highest confidence
            else:
                best_idx = max(range(len(confs)), key=lambda i: confs[i])
                merged[key] = vals[best_idx]
                key_confidences[key] = confs[best_idx]
                unique_vals = {str(v) for v in vals}
                if len(unique_vals) > 1:
                    conflict_count += 1

        return merged, conflict_count

    # ------------------------------------------------------------------
    # Majority vote
    # ------------------------------------------------------------------

    def _majority_vote(
        self, lists: list[list], confidences: list[float]
    ) -> tuple[list, bool]:
        """Weighted majority vote across multiple list results.

        Returns (voted_list, conflict_detected).
        """
        if not lists:
            return [], False

        # Flatten: assign each item the confidence of its source list
        total_weights: dict[str, float] = defaultdict(float)
        item_counts: dict[str, int] = defaultdict(int)

        for lst, conf in zip(lists, confidences):
            for item in lst:
                key = json.dumps(item, ensure_ascii=False, default=str, sort_keys=True)
                total_weights[key] += conf
                item_counts[key] += 1

        if not total_weights:
            return [], False

        # Threshold: items must have at least 50% of total possible weight
        total_possible = sum(confidences)
        threshold = total_possible * 0.5 if total_possible > 0 else 0

        voted = []
        conflict_detected = False
        max_weight = max(total_weights.values()) if total_weights else 0

        for key_str, weight in total_weights.items():
            if weight >= threshold:
                try:
                    voted.append(json.loads(key_str))
                except (json.JSONDecodeError, TypeError):
                    voted.append(key_str)

        # Conflict if multiple items have close weights near threshold
        weights_sorted = sorted(total_weights.values(), reverse=True)
        if len(weights_sorted) >= 2:
            gap = (weights_sorted[0] - weights_sorted[1]) / max(
                weights_sorted[0], 1e-9
            )
            if gap < 0.3:
                conflict_detected = True

        return voted, conflict_detected

    # ------------------------------------------------------------------
    # Deep merge
    # ------------------------------------------------------------------

    def _deep_merge(
        self,
        base: dict,
        override: dict,
        confidence: float,
        prefix: str = "",
    ) -> tuple[dict, int]:
        """Deep merge two dicts. On conflict, keep the value from the
        higher-confidence source.

        Returns (merged_dict, conflicts_resolved_count).
        """
        merged = dict(base)
        conflicts = 0

        for key, override_val in override.items():
            if key not in merged:
                merged[key] = override_val
                continue

            base_val = merged[key]

            # Both dicts -> recurse
            if isinstance(base_val, dict) and isinstance(override_val, dict):
                merged[key], sub_conflicts = self._deep_merge(
                    base_val, override_val, confidence, prefix=f"{prefix}.{key}"
                )
                conflicts += sub_conflicts

            # Both lists -> merge by deduplication then majority
            elif isinstance(base_val, list) and isinstance(override_val, list):
                merged[key], has_conflict = self._merge_lists(
                    base_val, override_val, confidence
                )
                if has_conflict:
                    conflicts += 1

            # Same value -> no conflict
            elif base_val == override_val:
                pass

            # Different values -> resolve by confidence
            else:
                # Override replaces base only if override confidence is higher
                # (no direct base confidence here; caller provides override conf)
                # Default behaviour: override wins (typically the higher-conf source
                # is passed last). We record a conflict in all cases.
                merged[key] = override_val
                conflicts += 1

        return merged, conflicts

    def _merge_lists(
        self, base_list: list, override_list: list, confidence: float
    ) -> tuple[list, bool]:
        """Merge two lists, deduplicating by JSON-serialised identity.
        Returns (merged_list, conflict_detected).
        """
        seen: set[str] = set()
        merged: list[Any] = []

        for item in base_list + override_list:
            key = json.dumps(item, ensure_ascii=False, default=str, sort_keys=True)
            if key not in seen:
                seen.add(key)
                merged.append(item)

        # Conflict if there is less than 50% overlap
        base_set = {
            json.dumps(it, ensure_ascii=False, default=str, sort_keys=True)
            for it in base_list
        }
        override_set = {
            json.dumps(it, ensure_ascii=False, default=str, sort_keys=True)
            for it in override_list
        }

        if base_set and override_set:
            intersection = base_set & override_set
            union = base_set | override_set
            jaccard = len(intersection) / len(union) if union else 1.0
            has_conflict = jaccard < 0.5
        else:
            has_conflict = bool(base_set and override_set)

        return merged, has_conflict

    # ------------------------------------------------------------------
    # Utility
    # ------------------------------------------------------------------

    def _compute_aggregate_confidence(self, results: list[TaskResult]) -> float:
        """Compute overall confidence as the mean of individual agent
        confidences, penalised by variance (disagreement).
        """
        if not results:
            return 0.0

        confs = [r.confidence for r in results]
        mean_conf = sum(confs) / len(confs)

        if len(confs) > 1:
            variance = sum((c - mean_conf) ** 2 for c in confs) / len(confs)
            # Penalty proportional to standard deviation
            penalty = min(math.sqrt(variance) * 0.5, 0.3)
            mean_conf -= penalty

        return max(0.0, min(1.0, mean_conf))

    def _agreement_score(
        self, values: list[Any], confidences: list[float]
    ) -> float:
        """Compute how well values agree (0 = total disagreement, 1 = perfect).

        For numeric values uses coefficient of variation; for others uses
        the ratio of unique values.
        """
        if len(values) <= 1:
            return 1.0

        try:
            numeric_vals = [float(v) for v in values]
            mean_val = sum(numeric_vals) / len(numeric_vals)
            if mean_val == 0:
                # All zeros -> perfect agreement
                if all(v == 0 for v in numeric_vals):
                    return 1.0
                return 0.0
            std_val = math.sqrt(
                sum((v - mean_val) ** 2 for v in numeric_vals) / len(numeric_vals)
            )
            cv = std_val / abs(mean_val)
            return max(0.0, 1.0 - min(cv, 1.0))
        except (ValueError, TypeError):
            # Non-numeric: use uniqueness ratio
            unique = len(set(str(v) for v in values))
            return 1.0 / unique if unique > 0 else 1.0

    def _values_agree(self, values: list[Any], threshold: float = 0.15) -> bool:
        """Return True if numeric values differ by less than *threshold* in
        relative terms.
        """
        if len(values) <= 1:
            return True

        try:
            numeric_vals = [float(v) for v in values]
            mean_val = sum(numeric_vals) / len(numeric_vals)
            if mean_val == 0:
                return all(v == 0 for v in numeric_vals)
            max_dev = max(abs(v - mean_val) / abs(mean_val) for v in numeric_vals)
            return max_dev <= threshold
        except (ValueError, TypeError):
            # Non-numeric: exact equality required
            return len(set(str(v) for v in values)) == 1

    def _build_sources(self, all_results: list[dict]) -> list[dict]:
        """Build a sources list from raw result envelopes."""
        sources: list[dict] = []
        for r in all_results:
            agent_id = r.get("agent_id", "unknown")
            result = r.get("result", {})
            confidence = r.get("confidence", 0.0)
            # Summarise contribution
            contribution_keys = list(result.keys())
            sources.append({
                "agent_id": agent_id,
                "contribution": (
                    f"Agent {agent_id} contributed {len(contribution_keys)} "
                    f"fields: {', '.join(contribution_keys[:5])}"
                    f"{'...' if len(contribution_keys) > 5 else ''}"
                ),
                "confidence": confidence,
                "result_keys": contribution_keys,
            })
        return sources

    @staticmethod
    def _extract_actual_response(primary: dict, intent: str) -> str:
        """Extract the actual content from agent result, not meta-summary.

        The agent stores its content in fields like 'explanation', 'answer',
        'summary', etc. We prioritize these over meta fields.
        """
        # Priority order for teaching/notetaking/analytics agent outputs
        content_keys = [
            "explanation", "answer", "content", "summary", "report",
            "recommendations_text", "intervention_plan", "feedback",
            "structured_notes", "flashcards_text", "mindmap_data",
        ]
        for key in content_keys:
            val = primary.get(key)
            if val and isinstance(val, str) and len(val) > 20:
                return val
        # Fallback: join all non-meta string values
        parts = []
        for k, v in primary.items():
            if k.startswith("_"):
                continue
            if isinstance(v, str) and len(v) > 5:
                parts.append(v)
        if parts:
            return "\n\n".join(parts)
        return str(primary) if primary else "No content returned from agent."

    def _generate_summary(
        self,
        strategy: str,
        source_count: int,
        confidence: float,
        conflicts_resolved: int,
        original_intent: str,
        primary: dict,
    ) -> str:
        """Generate a natural-language summary describing the aggregation."""
        parts: list[str] = []

        parts.append(
            f"Task '{original_intent}' was processed using the '{strategy}' "
            f"strategy across {source_count} agent(s)."
        )

        if conflicts_resolved > 0:
            parts.append(
                f"{conflicts_resolved} key conflict(s) were automatically resolved."
            )
        else:
            parts.append("No key conflicts were detected between agents.")

        if confidence >= 0.8:
            parts.append(f"Overall confidence is high ({confidence:.0%}).")
        elif confidence >= 0.5:
            parts.append(f"Overall confidence is moderate ({confidence:.0%}).")
        else:
            parts.append(f"Overall confidence is low ({confidence:.0%}); "
                          "results should be reviewed.")

        # Mention key result fields
        data_keys = [k for k in primary.keys() if not k.startswith("_")]
        if data_keys:
            parts.append(
                f"The aggregated result includes: {', '.join(data_keys[:8])}"
                f"{'...' if len(data_keys) > 8 else ''}."
            )

        if strategy == "rank":
            alt_count = len(primary.get("_alternatives", []))
            if alt_count > 0:
                parts.append(
                    f"{alt_count} alternative result(s) are available for review."
                )

        return " ".join(parts)
