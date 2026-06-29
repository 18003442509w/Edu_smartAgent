"""Memory Compressor — LLM-powered session compression.

Compresses verbose multi-turn conversation into structured summaries.
Target compression ratio: < 20% of original token count.

Uses DeepSeek chat API to perform semantic compression, key-decision
extraction, and noise filtering.
"""

import json
import time
from typing import Any

from app.core.config import settings


class MemoryCompressor:
    """Uses LLM calls to distill session content into compact structured
    representations suitable for L2 and L3 storage layers."""

    def __init__(self) -> None:
        self._api_key = settings.deepseek_api_key
        self._base_url = settings.deepseek_base_url.rstrip("/")
        self._chat_model = settings.deepseek_chat_model

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _estimate_tokens(self, messages: list[dict]) -> int:
        """Rough token estimation: ~4 chars per token for Chinese, ~3.5 for
        mixed, capped at a safe over-estimate."""
        total_chars = sum(len(str(m.get("content", ""))) for m in messages)
        return max(1, int(total_chars / 3.0))

    def _build_summary_prompt(
        self, messages: list[dict], target_ratio: float
    ) -> str:
        """Construct the compression prompt for the LLM."""
        conversation = json.dumps(messages, ensure_ascii=False, indent=2)
        return f"""你是一个教育会话压缩器。请将以下多智能体对话压缩为结构化摘要。

压缩要求：
1. 输出JSON格式，不要输出其他内容
2. 压缩比例不超过原始token的 {target_ratio * 100:.0f}%
3. 保留以下关键信息：
   - 用户意图和需求
   - 关键决策和推理过程
   - 教学策略变化
   - 知识点覆盖情况
   - 工具调用结果摘要
   - 冲突及其解决方式
   - 最终输出/建议

输出JSON结构：
{{
  "session_goal": "string",
  "intent_summary": "string",
  "key_decisions": [{"decision": "string", "rationale": "string", "agent": "string"}],
  "knowledge_points": ["string"],
  "teaching_strategies": [{"strategy": "string", "outcome": "string"}],
  "tool_usage": [{"tool": "string", "purpose": "string", "result_summary": "string"}],
  "conflicts": [{"between": ["string"], "resolution": "string"}],
  "final_outcome": "string",
  "user_satisfaction": "positive|neutral|negative",
  "tags": ["string"]
}}

原始对话：
{conversation}
"""

    @staticmethod
    def _extract_json(text: str) -> dict:
        """Best-effort JSON extraction from LLM response."""
        text = text.strip()
        # Remove markdown code fences if present
        if text.startswith("```"):
            lines = text.split("\n")
            # Remove first and last fence lines
            if lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].startswith("```"):
                lines = lines[:-1]
            text = "\n".join(lines)
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            # Try to find JSON object between braces
            start = text.find("{")
            end = text.rfind("}")
            if start != -1 and end != -1 and end > start:
                try:
                    return json.loads(text[start : end + 1])
                except json.JSONDecodeError:
                    pass
            return {"raw_output": text, "parse_error": True}

    async def _call_llm(self, prompt: str) -> str:
        """Call DeepSeek chat API for compression."""
        import httpx

        url = f"{self._base_url}/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self._chat_model,
            "messages": [
                {
                    "role": "system",
                    "content": "你是一个精准的JSON输出引擎。只输出合法的JSON，不要添加任何解释或markdown标记。",
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.1,
            "max_tokens": 2048,
        }

        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(url, json=payload, headers=headers)
            response.raise_for_status()
            data = response.json()
            return data["choices"][0]["message"]["content"]

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    async def compress_to_summary(
        self, messages: list[dict], target_ratio: float = 0.2
    ) -> dict:
        """Compress a list of conversation messages into a structured JSON
        summary.  Returns the parsed JSON dict.

        The output includes the original token count, compressed token count,
        the actual compression ratio, and the summary content.
        """
        if not messages:
            return {
                "original_tokens": 0,
                "compressed_tokens": 0,
                "ratio": 0.0,
                "summary": {},
            }

        original_tokens = self._estimate_tokens(messages)
        prompt = self._build_summary_prompt(messages, target_ratio)

        try:
            raw_response = await self._call_llm(prompt)
            summary = self._extract_json(raw_response)
        except Exception as exc:
            # Fallback: minimal manual compression
            summary = {
                "session_goal": "compression_failed",
                "intent_summary": str(messages[-1].get("content", ""))[:300]
                if messages
                else "",
                "key_decisions": [],
                "knowledge_points": [],
                "teaching_strategies": [],
                "tool_usage": [],
                "conflicts": [],
                "final_outcome": "",
                "user_satisfaction": "neutral",
                "tags": ["compression_error"],
                "_error": str(exc),
            }

        compressed_text = json.dumps(summary, ensure_ascii=False)
        compressed_tokens = max(1, int(len(compressed_text) / 3.0))
        actual_ratio = compressed_tokens / max(original_tokens, 1)

        return {
            "original_tokens": original_tokens,
            "compressed_tokens": compressed_tokens,
            "ratio": round(actual_ratio, 4),
            "summary": summary,
            "compressed_at": time.time(),
        }

    async def extract_key_decisions(self, messages: list[dict]) -> list[dict]:
        """Extract the key decisions made during a session, each with
        the deciding agent, rationale, and supporting evidence."""
        if not messages:
            return []

        conversation = json.dumps(messages, ensure_ascii=False, indent=2)
        prompt = f"""分析以下教育多智能体对话，提取所有关键决策。

对每个决策输出JSON：
{{
  "decisions": [
    {{
      "step": int,
      "decision": "string",
      "rationale": "string",
      "deciding_agent": "string",
      "evidence": ["string"],
      "impact": "high|medium|low"
    }}
  ]
}}

只输出合法的JSON对象。

对话内容：
{conversation}
"""
        try:
            raw = await self._call_llm(prompt)
            result = self._extract_json(raw)
            return result.get("decisions", [])
        except Exception:
            return []

    async def filter_noise(self, session_data: dict) -> dict:
        """Remove noise from session data: filler content, redundant
        information, greetings, and low-signal turns.

        Returns a cleaned version of session_data.
        """
        noise_patterns = [
            r"^(你好|您好|hi|hello|hey)[\s!！。．\.]*$",
            r"^(谢谢|感谢|thanks|thank you)[\s!！。．\.]*$",
            r"^(不客气|不用谢|you're welcome)[\s!！。．\.]*$",
            r"^(好的|ok|okay|明白了|知道了)[\s!！。．\.]*$",
        ]

        import re

        cleaned = {}
        for key, value in session_data.items():
            if isinstance(value, str):
                is_noise = False
                for pattern in noise_patterns:
                    if re.match(pattern, value.strip().lower()):
                        is_noise = True
                        break
                if not is_noise and len(value.strip()) > 2:
                    cleaned[key] = value
            elif isinstance(value, list):
                filtered = []
                for item in value:
                    if isinstance(item, str):
                        is_noise = False
                        for pattern in noise_patterns:
                            if re.match(
                                pattern, str(item).strip().lower()
                            ):
                                is_noise = True
                                break
                        if not is_noise and len(str(item).strip()) > 2:
                            filtered.append(item)
                    else:
                        filtered.append(item)
                cleaned[key] = filtered
            elif isinstance(value, dict):
                cleaned[key] = await self.filter_noise(value)
            else:
                cleaned[key] = value

        return cleaned
