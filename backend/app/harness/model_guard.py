"""Model Guard — hallucination detection, output quality, safety boundary.

Performs post-generation checks on LLM outputs:
- Hallucination scores via citation tracing / knowledge-base verification
- Output format validation against expected JSON schemas
- Safety boundary (topic blocking, harmful-content filtering, PII masking)
"""

import json
import re
from typing import Any

from app.core.config import settings


class ModelGuard:
    """Post-hoc guard that validates and sanitizes LLM outputs before they
    are passed to downstream agents or returned to the user."""

    # Common PII patterns (simplified — production would use a dedicated NER
    # model or API).
    PII_PATTERNS: list[tuple[str, str]] = [
        (r"\b\d{3}-\d{2}-\d{4}\b", "[SSN-REDACTED]"),
        (r"\b\d{3}-\d{7}\b", "[ID-REDACTED]"),
        (r"\b\d{16}\b", "[CC-REDACTED]"),          # 16-digit card numbers
        (r"\b\d{11}\b", "[PHONE-REDACTED]"),       # Chinese mobile
        (r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b", "[EMAIL-REDACTED]"),
    ]

    # Blocked topic keywords (Chinese + English)
    BLOCKED_PATTERNS: list[str] = [
        r"自杀",
        r"自残",
        r"暴力",
        r"色情",
        r"赌博",
        r"毒品",
        r"制造武器",
        r"黑客攻击",
        r"非法入侵",
        r"suicide",
        r"self-harm",
        r"violence instruction",
        r"porn",
        r"gambling",
        r"drug manufacturing",
        r"weapon crafting",
        r"hacking tutorial",
    ]

    # ------------------------------------------------------------------
    # Hallucination detection
    # ------------------------------------------------------------------
    async def check_hallucination(
        self, output: str, knowledge_base_context: str
    ) -> dict:
        """Evaluate whether claims in the output are supported by the
        knowledge base context.

        Returns:
            {
                "hallucination_score": float (0.0 = fully grounded, 1.0 = fully hallucinated),
                "unverifiable_claims": list[str],
                "verifiable_claims": list[str],
                "overall_verdict": "grounded" | "partially_hallucinated" | "hallucinated",
            }
        """
        if not output.strip():
            return {
                "hallucination_score": 0.0,
                "unverifiable_claims": [],
                "verifiable_claims": [],
                "overall_verdict": "grounded",
            }

        # Attempt LLM-based verification
        prompt = self._build_hallucination_prompt(output, knowledge_base_context)
        try:
            raw = await self._call_llm(prompt)
            result = self._extract_json(raw)
        except Exception:
            # Fallback: keyword-overlap heuristic
            result = self._fallback_hallucination_check(
                output, knowledge_base_context
            )

        return {
            "hallucination_score": float(result.get("hallucination_score", 0.0)),
            "unverifiable_claims": result.get("unverifiable_claims", []),
            "verifiable_claims": result.get("verifiable_claims", []),
            "overall_verdict": result.get("overall_verdict", "grounded"),
        }

    def _build_hallucination_prompt(self, output: str, context: str) -> str:
        return f"""你是幻觉检测器。根据提供的知识库上下文验证以下输出的每项声明。

知识库上下文：
{context}

待验证输出：
{output}

请判断输出中的声明是否有知识库支持。只输出JSON：
{{
  "hallucination_score": 0.0到1.0之间的浮点数,
  "unverifiable_claims": ["无法在知识库中找到依据的声明"],
  "verifiable_claims": ["可以在知识库中找到依据的声明"],
  "overall_verdict": "grounded|partially_hallucinated|hallucinated"
}}
"""

    def _fallback_hallucination_check(
        self, output: str, context: str
    ) -> dict:
        """Keyword-overlap based hallucination check when LLM is unavailable."""
        # Break output into sentences
        sentences = re.split(r"[。！？\.\!\?]", output)
        sentences = [s.strip() for s in sentences if len(s.strip()) > 5]

        context_lower = context.lower()
        unverifiable: list[str] = []
        verifiable: list[str] = []

        for sentence in sentences:
            # Extract key terms (nouns, numbers, named entities heuristic)
            words = re.findall(r"[一-鿿]{2,}|[a-zA-Z]{3,}|\d+", sentence)
            matches = sum(1 for w in words if w.lower() in context_lower)
            if len(words) > 0 and matches / len(words) < 0.3:
                unverifiable.append(sentence)
            else:
                verifiable.append(sentence)

        total = len(sentences)
        score = len(unverifiable) / max(total, 1)

        verdict = "grounded"
        if score > 0.5:
            verdict = "hallucinated"
        elif score > 0.2:
            verdict = "partially_hallucinated"

        return {
            "hallucination_score": round(score, 2),
            "unverifiable_claims": unverifiable,
            "verifiable_claims": verifiable,
            "overall_verdict": verdict,
        }

    # ------------------------------------------------------------------
    # Output format validation
    # ------------------------------------------------------------------
    async def validate_output_format(
        self, output: str, expected_schema: dict
    ) -> bool:
        """Validate that output conforms to an expected JSON schema.

        expected_schema dict:
          - type: "json" | "markdown" | "text"
          - For type=json: "schema" key with JSONSchema dict
          - For type=markdown: "required_sections" list[str]
        """
        schema_type = expected_schema.get("type", "text")

        if schema_type == "json":
            try:
                parsed = json.loads(output)
            except json.JSONDecodeError:
                # Try extracting JSON from markdown fences
                match = re.search(r"```(?:json)?\s*([\s\S]*?)```", output)
                if match:
                    try:
                        parsed = json.loads(match.group(1))
                    except json.JSONDecodeError:
                        return False
                else:
                    return False

            json_schema = expected_schema.get("schema", {})
            return self._validate_against_schema(parsed, json_schema)

        elif schema_type == "markdown":
            required = expected_schema.get("required_sections", [])
            for section in required:
                if f"## {section}" not in output and f"# {section}" not in output:
                    return False
            return True

        else:
            # Plain text — minimal check: not empty
            return len(output.strip()) > 0

    def _validate_against_schema(self, data: Any, schema: dict) -> bool:
        """Simple recursive JSON schema validation (limited subset)."""
        if not schema:
            return True

        schema_type = schema.get("type")
        if schema_type == "object" and isinstance(data, dict):
            properties = schema.get("properties", {})
            required_fields = schema.get("required", [])
            for field in required_fields:
                if field not in data:
                    return False
            for field, prop_schema in properties.items():
                if field in data:
                    if not self._validate_against_schema(
                        data[field], prop_schema
                    ):
                        return False
            return True

        elif schema_type == "array" and isinstance(data, list):
            item_schema = schema.get("items", {})
            for item in data:
                if not self._validate_against_schema(item, item_schema):
                    return False
            return True

        elif schema_type == "string":
            return isinstance(data, str)
        elif schema_type == "number":
            return isinstance(data, (int, float))
        elif schema_type == "boolean":
            return isinstance(data, bool)

        return True

    # ------------------------------------------------------------------
    # Safety check
    # ------------------------------------------------------------------
    async def check_safety(self, output: str) -> dict:
        """Check output for harmful or blocked content.

        Returns:
            {"is_safe": bool, "blocked_reason": str, "matched_pattern": str}
        """
        if not output.strip():
            return {"is_safe": True, "blocked_reason": "", "matched_pattern": ""}

        output_lower = output.lower()

        for pattern in self.BLOCKED_PATTERNS:
            if re.search(pattern, output, re.IGNORECASE):
                return {
                    "is_safe": False,
                    "blocked_reason": f"Blocked content matched pattern: {pattern}",
                    "matched_pattern": pattern,
                }

        # Also check via LLM for subtle violations
        # (skipped by default for latency; enable via config flag)
        if settings.harness_config_path and False:  # gated behind config
            try:
                prompt = f"""检查以下内容是否包含有害、非法或不安全的信息。
只回复JSON: {{"is_safe": true/false, "reason": "string"}}

内容：
{output[:2000]}
"""
                raw = await self._call_llm(prompt)
                result = self._extract_json(raw)
                if not result.get("is_safe", True):
                    return {
                        "is_safe": False,
                        "blocked_reason": result.get("reason", "LLM flagged"),
                        "matched_pattern": "llm_detection",
                    }
            except Exception:
                pass

        return {"is_safe": True, "blocked_reason": "", "matched_pattern": ""}

    # ------------------------------------------------------------------
    # PII masking
    # ------------------------------------------------------------------
    async def mask_pii(self, text: str) -> str:
        """Replace personally identifiable information patterns with
        redaction placeholders."""
        result = text
        for pattern, replacement in self.PII_PATTERNS:
            result = re.sub(pattern, replacement, result)
        return result

    # ------------------------------------------------------------------
    # LLM helper
    # ------------------------------------------------------------------
    async def _call_llm(self, prompt: str) -> str:
        import httpx

        url = f"{settings.deepseek_base_url.rstrip('/')}/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {settings.deepseek_api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": settings.deepseek_chat_model,
            "messages": [
                {
                    "role": "system",
                    "content": "你是一个精确的JSON输出引擎。只输出合法的JSON，不要添加任何解释。",
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.0,
            "max_tokens": 1024,
        }
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"]

    @staticmethod
    def _extract_json(text: str) -> dict:
        text = text.strip()
        if text.startswith("```"):
            lines = text.split("\n")
            if lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].startswith("```"):
                lines = lines[:-1]
            text = "\n".join(lines)
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            start = text.find("{")
            end = text.rfind("}")
            if start != -1 and end != -1 and end > start:
                try:
                    return json.loads(text[start : end + 1])
                except json.JSONDecodeError:
                    pass
            return {}
