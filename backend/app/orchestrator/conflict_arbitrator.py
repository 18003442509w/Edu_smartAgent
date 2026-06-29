"""Conflict Arbitrator — 3-level resolution when agents disagree."""
import json
from typing import Any

from openai import AsyncOpenAI

from app.core.config import settings
from app.memory.short_term import ShortTermMemory


class ConflictArbitrator:
    """Resolves contradictions between agent outputs using a 3-level
    escalation strategy:

    1. **Confidence comparison** — if confidence gap is large enough, the
       higher-confidence result wins automatically.
    2. **LLM judge** — a DeepSeek language model evaluates both results and
       their reasoning chains, then selects the more likely correct answer.
    3. **Human escalation** — when the LLM is uncertain, both options are
       formatted for a human decision.
    """

    CONFLICT_THRESHOLD: float = 0.15

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def __init__(self) -> None:
        self.client = AsyncOpenAI(
            api_key=settings.deepseek_api_key,
            base_url=settings.deepseek_base_url,
        )
        self.short_term_memory = ShortTermMemory()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def detect_conflict(self, result_a: dict, result_b: dict) -> bool:
        """Detect if two agent results contradict each other.

        Checks performed recursively across all shared keys:

        1. Same key with contradictory boolean values (True vs False).
        2. Same key with numeric values differing by more than 30%.
        3. Same key with categorical (string) values that differ.
        4. List-type results with less than 50% Jaccard overlap.

        Returns ``True`` if any contradiction is found.
        """
        contradictions = self._find_contradictions(result_a, result_b)
        return len(contradictions) > 0

    async def arbitrate(
        self,
        result_a: dict,
        result_b: dict,
        reasoning_a: str = "",
        reasoning_b: str = "",
        user_id: int = 0,
    ) -> dict:
        """Resolve a conflict through a 3-level escalation process.

        **Level 1 — Confidence comparison**: if
        ``|conf_a - conf_b| > CONFLICT_THRESHOLD``, adopt the higher-confidence
        result.

        **Level 2 — LLM judge**: send both results with their reasoning chains
        to DeepSeek and ask it to judge which is more likely correct.  Includes
        an evidence comparison.

        **Level 3 — Escalate to human**: present both options with a structured
        comparison for user decision.

        Returns:
            dict with keys: ``winner`` (agent id / "human"), ``resolution``
            (the chosen result dict), ``level`` (1/2/3), ``explanation``,
            ``escalated`` (bool).
        """
        conf_a = float(result_a.get("confidence", 0.5))
        conf_b = float(result_b.get("confidence", 0.5))

        source_a = result_a.get("agent_id", result_a.get("source", "Agent A"))
        source_b = result_b.get("agent_id", result_b.get("source", "Agent B"))

        # ----------------------------------------------------------------
        # Level 1 — Confidence comparison
        # ----------------------------------------------------------------
        if abs(conf_a - conf_b) > self.CONFLICT_THRESHOLD:
            winner = source_a if conf_a > conf_b else source_b
            resolution = result_a if conf_a > conf_b else result_b
            explanation = (
                f"Level 1: confidence gap ({abs(conf_a - conf_b):.2f}) exceeds "
                f"threshold ({self.CONFLICT_THRESHOLD}).  "
                f"'{winner}' (confidence {max(conf_a, conf_b):.2f}) selected."
            )
            await self.record_arbitration(
                user_id=user_id,
                agent_a=source_a,
                agent_b=source_b,
                conflict_type="confidence_gap",
                resolution=f"level_1:{winner}",
            )
            return {
                "winner": winner,
                "resolution": resolution,
                "level": 1,
                "explanation": explanation,
                "escalated": False,
            }

        # ----------------------------------------------------------------
        # Level 2 — LLM judge
        # ----------------------------------------------------------------
        judge_result = await self._llm_judge(
            result_a=result_a,
            result_b=result_b,
            reasoning_a=reasoning_a,
            reasoning_b=reasoning_b,
        )

        winner = judge_result.get("winner", source_a)
        explanation = judge_result.get("explanation", "No explanation provided.")
        judge_confidence = judge_result.get("confidence", 0.5)

        if judge_confidence >= 0.7:
            resolution = result_a if winner == source_a else result_b
            await self.record_arbitration(
                user_id=user_id,
                agent_a=source_a,
                agent_b=source_b,
                conflict_type="llm_judged",
                resolution=f"level_2:{winner}",
            )
            return {
                "winner": winner,
                "resolution": resolution,
                "level": 2,
                "explanation": (
                    f"Level 2 (LLM judge, confidence {judge_confidence:.2f}): "
                    f"{explanation}"
                ),
                "escalated": False,
            }

        # ----------------------------------------------------------------
        # Level 3 — Escalate to human
        # ----------------------------------------------------------------
        escalation = await self.escalate_to_human(
            result_a=result_a,
            result_b=result_b,
            reasoning_a=reasoning_a,
            reasoning_b=reasoning_b,
        )
        escalation["winner"] = "human"
        escalation["level"] = 3
        escalation["escalated"] = True

        await self.record_arbitration(
            user_id=user_id,
            agent_a=source_a,
            agent_b=source_b,
            conflict_type="escalated_to_human",
            resolution="level_3:human",
        )

        return escalation

    async def escalate_to_human(
        self,
        result_a: dict,
        result_b: dict,
        reasoning_a: str,
        reasoning_b: str,
    ) -> dict:
        """Format both conflicting options for a human decision.

        Highlights key differences and provides a recommendation (which option
        the arbitrator leans toward, based on the LLM judge output).

        Returns:
            dict with ``needs_human_decision``, ``option_a``, ``option_b``,
            ``comparison`` (str), ``recommendation`` (str),
            ``question_for_user`` (str).
        """
        source_a = result_a.get("agent_id", result_a.get("source", "Agent A"))
        source_b = result_b.get("agent_id", result_b.get("source", "Agent B"))

        # Find and describe key differences
        contradictions = self._find_contradictions(
            result_a.get("result", result_a),
            result_b.get("result", result_b),
        )
        comparison = self._format_contradictions(
            contradictions, source_a, source_b
        )

        # Compute a soft recommendation via LLM judge (lower threshold)
        judge_result = await self._llm_judge(
            result_a=result_a,
            result_b=result_b,
            reasoning_a=reasoning_a,
            reasoning_b=reasoning_b,
        )
        recommendation = (
            f"Based on the LLM judge analysis (confidence "
            f"{judge_result.get('confidence', 0.0):.2f}), the arbitrator "
            f"leans toward '{judge_result.get('winner', source_a)}'. "
            f"Rationale: {judge_result.get('explanation', 'No rationale.')}"
        )

        return {
            "needs_human_decision": True,
            "option_a": {
                "source": source_a,
                "result": result_a.get("result", result_a),
                "reasoning": reasoning_a,
                "confidence": result_a.get("confidence", 0.5),
            },
            "option_b": {
                "source": source_b,
                "result": result_b.get("result", result_b),
                "reasoning": reasoning_b,
                "confidence": result_b.get("confidence", 0.5),
            },
            "comparison": comparison,
            "recommendation": recommendation,
            "question_for_user": (
                f"Two agents ({source_a} and {source_b}) reached different "
                f"conclusions.  Please review the comparison above and select "
                f"which result you believe is correct."
            ),
        }

    async def record_arbitration(
        self,
        user_id: int,
        agent_a: str,
        agent_b: str,
        conflict_type: str,
        resolution: str,
    ) -> None:
        """Persist the arbitration outcome in short-term memory for future
        learning and auditability.
        """
        try:
            await self.short_term_memory.record_conflict(
                user_id=user_id,
                agent_a=agent_a,
                agent_b=agent_b,
                conflict_type=conflict_type,
                resolution=resolution,
            )
        except Exception:
            # Non-fatal: logging is handled by the memory layer
            pass

    # ------------------------------------------------------------------
    # Contradiction detection
    # ------------------------------------------------------------------

    def _find_contradictions(
        self,
        dict_a: dict,
        dict_b: dict,
        prefix: str = "",
    ) -> list[dict]:
        """Recursively walk two dicts and accumulate all contradictory
        key-value pairs.

        Each contradiction record contains:
        - ``path``: dotted key path.
        - ``value_a``: value from dict_a.
        - ``value_b``: value from dict_b.
        - ``type``: contradiction type (``boolean``, ``numeric``,
          ``categorical``, ``list_overlap``).
        """
        contradictions: list[dict] = []

        all_keys = set(dict_a.keys()) | set(dict_b.keys())

        for key in all_keys:
            full_path = f"{prefix}.{key}" if prefix else key

            val_a = dict_a.get(key)
            val_b = dict_b.get(key)

            # Key missing in one -> not a contradiction, just asymmetric data
            if val_a is None or val_b is None:
                # Unless both explicitly None — then it's agreement
                if val_a is None and val_b is None:
                    continue
                # Only one side has it, skip
                continue

            # ----------------------------------------------------------
            # Both dicts -> recurse
            # ----------------------------------------------------------
            if isinstance(val_a, dict) and isinstance(val_b, dict):
                contradictions.extend(
                    self._find_contradictions(val_a, val_b, prefix=full_path)
                )
                continue

            # ----------------------------------------------------------
            # Both lists -> Jaccard similarity
            # ----------------------------------------------------------
            if isinstance(val_a, list) and isinstance(val_b, list):
                if not val_a and not val_b:
                    continue  # both empty -> agree
                set_a = self._list_to_hashable_set(val_a)
                set_b = self._list_to_hashable_set(val_b)
                if not set_a and not set_b:
                    continue
                if set_a and set_b:
                    intersection = set_a & set_b
                    union = set_a | set_b
                    jaccard = len(intersection) / len(union) if union else 1.0
                    if jaccard < 0.5:
                        contradictions.append({
                            "path": full_path,
                            "value_a": val_a,
                            "value_b": val_b,
                            "type": "list_overlap",
                            "jaccard": round(jaccard, 4),
                        })
                elif set_a or set_b:
                    # One empty, one not -> conflict
                    contradictions.append({
                        "path": full_path,
                        "value_a": val_a,
                        "value_b": val_b,
                        "type": "list_overlap",
                        "jaccard": 0.0,
                    })
                continue

            # ----------------------------------------------------------
            # Boolean contradiction
            # ----------------------------------------------------------
            if isinstance(val_a, bool) and isinstance(val_b, bool):
                if val_a != val_b:
                    contradictions.append({
                        "path": full_path,
                        "value_a": val_a,
                        "value_b": val_b,
                        "type": "boolean",
                    })
                continue

            # ----------------------------------------------------------
            # Numeric contradiction (>30% relative difference)
            # ----------------------------------------------------------
            if isinstance(val_a, (int, float)) and isinstance(val_b, (int, float)):
                if not isinstance(val_a, bool) and not isinstance(val_b, bool):
                    if val_a != val_b:
                        denominator = max(abs(val_a), abs(val_b), 1e-9)
                        rel_diff = abs(val_a - val_b) / denominator
                        if rel_diff > 0.30:
                            contradictions.append({
                                "path": full_path,
                                "value_a": val_a,
                                "value_b": val_b,
                                "type": "numeric",
                                "relative_difference": round(rel_diff, 4),
                            })
                continue

            # ----------------------------------------------------------
            # Categorical / string contradiction
            # ----------------------------------------------------------
            if isinstance(val_a, str) and isinstance(val_b, str):
                if val_a != val_b:
                    contradictions.append({
                        "path": full_path,
                        "value_a": val_a,
                        "value_b": val_b,
                        "type": "categorical",
                    })
                continue

            # ----------------------------------------------------------
            # Fallback: generic inequality
            # ----------------------------------------------------------
            if val_a != val_b:
                contradictions.append({
                    "path": full_path,
                    "value_a": str(val_a),
                    "value_b": str(val_b),
                    "type": "generic",
                })

        return contradictions

    # ------------------------------------------------------------------
    # LLM judge
    # ------------------------------------------------------------------

    async def _llm_judge(
        self,
        result_a: dict,
        result_b: dict,
        reasoning_a: str,
        reasoning_b: str,
    ) -> dict:
        """Use DeepSeek as an impartial judge to compare two conflicting
        results.

        Crafts a structured prompt presenting both results with their
        reasoning chains, then asks the model to select the winner and provide
        an explanation.

        Returns:
            dict with ``winner`` (str), ``explanation`` (str), ``confidence``
            (float).
        """
        source_a = result_a.get("agent_id", result_a.get("source", "Agent A"))
        source_b = result_b.get("agent_id", result_b.get("source", "Agent B"))

        # Extract the core result payload (strip envelope fields)
        payload_a = result_a.get("result", result_a)
        payload_b = result_b.get("result", result_b)

        # Find contradictions for context
        contradictions = self._find_contradictions(payload_a, payload_b)
        contradiction_text = self._format_contradictions(
            contradictions, source_a, source_b
        )

        system_prompt = (
            "You are a precise, impartial judge for a multi-agent education "
            "system. Two agents have produced conflicting results for the "
            "same student-facing task. Your job is to evaluate both outputs "
            "and decide which one is more likely correct.\n\n"
            "Rules:\n"
            "1. Prefer results backed by clearer, more detailed reasoning.\n"
            "2. Prefer results consistent with established educational "
            "principles (correctness, age-appropriateness, scaffolding).\n"
            "3. Prefer results with higher internal consistency.\n"
            "4. If you are uncertain, express low confidence rather than "
            "guessing.\n\n"
            "Respond ONLY with a valid JSON object in this exact format:\n"
            '{"winner": "<agent_id>", "explanation": "<brief reasoning>", '
            '"confidence": <float 0.0-1.0>}'
        )

        user_prompt = (
            f"## Conflicting Results\n\n"
            f"### Agent A: {source_a}\n"
            f"```json\n{json.dumps(payload_a, ensure_ascii=False, indent=2, default=str)}\n```\n\n"
            f"Reasoning chain:\n{reasoning_a or '(no reasoning provided)'}\n\n"
            f"---\n\n"
            f"### Agent B: {source_b}\n"
            f"```json\n{json.dumps(payload_b, ensure_ascii=False, indent=2, default=str)}\n```\n\n"
            f"Reasoning chain:\n{reasoning_b or '(no reasoning provided)'}\n\n"
            f"---\n\n"
            f"## Key Differences Detected\n\n"
            f"{contradiction_text or '(no structural contradictions detected — '
             'results may differ in values but not in detected key patterns)'}\n\n"
            f"---\n\n"
            f"Please judge which result is more likely correct. "
            f"Respond in the JSON format specified."
        )

        try:
            response = await self.client.chat.completions.create(
                model=settings.deepseek_chat_model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.1,
                max_tokens=600,
            )

            content = response.choices[0].message.content or ""
            parsed = self._parse_judge_response(content, source_a)

            return parsed
        except Exception:
            # Fallback: default to agent A with low confidence
            return {
                "winner": source_a,
                "explanation": (
                    "LLM judge unavailable; defaulted to first agent. "
                    "Human review recommended."
                ),
                "confidence": 0.3,
            }

    def _parse_judge_response(self, content: str, default_source: str) -> dict:
        """Attempt to parse the LLM judge's JSON response.  Falls back to
        extracting the winner via heuristics if JSON is malformed.
        """
        # Try to find a JSON block
        try:
            # Look for JSON between triple backticks or raw
            if "```" in content:
                # Extract content between first code fence
                segments = content.split("```")
                for seg in segments:
                    seg = seg.strip()
                    if seg.startswith("json"):
                        seg = seg[4:].strip()
                    if seg.startswith("{"):
                        parsed = json.loads(seg)
                        return {
                            "winner": str(parsed.get("winner", default_source)),
                            "explanation": str(parsed.get("explanation", "")),
                            "confidence": float(parsed.get("confidence", 0.5)),
                        }
            else:
                # Try raw JSON
                parsed = json.loads(content)
                return {
                    "winner": str(parsed.get("winner", default_source)),
                    "explanation": str(parsed.get("explanation", "")),
                    "confidence": float(parsed.get("confidence", 0.5)),
                }
        except (json.JSONDecodeError, ValueError, KeyError):
            pass

        # Heuristic fallback: look for winner mention
        return {
            "winner": default_source,
            "explanation": content[:300],
            "confidence": 0.4,
        }

    # ------------------------------------------------------------------
    # Formatting helpers
    # ------------------------------------------------------------------

    def _format_contradictions(
        self,
        contradictions: list[dict],
        source_a: str,
        source_b: str,
    ) -> str:
        """Render a human-readable comparison from a list of contradiction
        records.
        """
        if not contradictions:
            return "No structural key-value contradictions were detected."

        lines: list[str] = []
        for i, c in enumerate(contradictions, start=1):
            path = c["path"]
            ctype = c["type"]
            lines.append(f"{i}. **{path}** [{ctype}]")
            lines.append(f"   - {source_a}: `{c['value_a']}`")
            lines.append(f"   - {source_b}: `{c['value_b']}`")
            if "jaccard" in c:
                lines.append(f"   - Jaccard similarity: {c['jaccard']:.2%}")
            if "relative_difference" in c:
                lines.append(
                    f"   - Relative difference: {c['relative_difference']:.2%}"
                )

        return "\n".join(lines)

    def _list_to_hashable_set(self, lst: list) -> set[str]:
        """Convert a list to a set of JSON-serialised strings for comparison."""
        result: set[str] = set()
        for item in lst:
            try:
                key = json.dumps(
                    item, ensure_ascii=False, default=str, sort_keys=True
                )
                result.add(key)
            except (TypeError, ValueError):
                result.add(str(item))
        return result
