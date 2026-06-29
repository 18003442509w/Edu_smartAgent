"""Note Structurer — extracts knowledge points, identifies difficulties,
generates exercises, structures notes."""
from __future__ import annotations

import json
import re
from typing import Any

import httpx

from app.core.config import settings


class NoteStructurer:
    """Structures raw educational content into organized notes with knowledge
    points, difficulty analysis, exercises, and outlines.

    Uses LLM (DeepSeek) for semantic understanding with fallback to keyword-
    based extraction when the LLM is unavailable.
    """

    MAX_CONTENT_CHARS: int = 4000

    def __init__(self) -> None:
        self._api_key: str = settings.deepseek_api_key
        self._base_url: str = settings.deepseek_base_url.rstrip("/")
        self._chat_model: str = settings.deepseek_chat_model

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def extract_knowledge_points(self, content: str) -> list[dict[str, Any]]:
        """Extract knowledge points from content using LLM.

        Returns list of dicts with keys:
            name, description, importance (1-5), category, related_concepts.

        Falls back to keyword-based extraction if the LLM call fails.
        """
        if not content or not content.strip():
            return []

        truncated = content[: self.MAX_CONTENT_CHARS]

        system_prompt = (
            "你是一个教育知识点提取专家。从文本中提取关键知识点，以JSON数组返回。"
            "每个元素格式："
            '{"name": "知识点名称", "description": "简要描述", '
            '"importance": 1-5的整数, "category": "分类", '
            '"related_concepts": ["相关概念"]}。'
            "只输出JSON数组，不要其他内容。"
        )

        user_prompt = f"请从以下文本中提取知识点：\n\n{truncated}"

        try:
            raw = await self._call_llm(system_prompt, user_prompt, temperature=0.2)
            parsed = self._extract_json(raw)
            if isinstance(parsed, list) and len(parsed) > 0:
                result: list[dict[str, Any]] = []
                for item in parsed:
                    if isinstance(item, dict) and item.get("name"):
                        result.append({
                            "name": str(item.get("name", "")),
                            "description": str(item.get("description", "")),
                            "importance": int(item.get("importance", 3)),
                            "category": str(item.get("category", "未分类")),
                            "related_concepts": (
                                item.get("related_concepts", [])
                                if isinstance(item.get("related_concepts"), list)
                                else []
                            ),
                        })
                if result:
                    return result
        except Exception:
            pass

        # Fallback: keyword extraction
        return self._keyword_extract(content)

    async def identify_difficulties(
        self, content: str, knowledge_points: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """Identify difficult concepts from content.

        Args:
            content: Raw educational content text.
            knowledge_points: Previously extracted knowledge points.

        Returns list of dicts with keys:
            concept, difficulty_reason, suggested_approach, prerequisite_knowledge.
        """
        if not content or not content.strip():
            return []

        kp_names = [kp.get("name", "") for kp in knowledge_points if kp.get("name")]
        kp_list_str = ", ".join(kp_names[:20]) if kp_names else "未提供"

        truncated = content[: self.MAX_CONTENT_CHARS]

        system_prompt = (
            "你是一个教育难点分析专家。根据提供的知识点列表和文本内容，"
            "识别学生通常难以理解的概念，并说明原因和教学建议。"
            "返回JSON数组，格式："
            '[{"concept": "难懂的概念", "difficulty_reason": "为何难懂", '
            '"suggested_approach": "教学建议", '
            '"prerequisite_knowledge": ["前置知识点"]}]。'
            "只输出JSON数组，不要其他内容。"
        )

        user_prompt = (
            f"知识点列表：{kp_list_str}\n\n"
            f"文本内容：\n{truncated}\n\n"
            f"请识别其中的难点概念。"
        )

        try:
            raw = await self._call_llm(system_prompt, user_prompt, temperature=0.3)
            parsed = self._extract_json(raw)
            if isinstance(parsed, list):
                result: list[dict[str, Any]] = []
                for item in parsed:
                    if isinstance(item, dict):
                        result.append({
                            "concept": str(item.get("concept", "")),
                            "difficulty_reason": str(item.get("difficulty_reason", "")),
                            "suggested_approach": str(item.get("suggested_approach", "")),
                            "prerequisite_knowledge": (
                                item.get("prerequisite_knowledge", [])
                                if isinstance(item.get("prerequisite_knowledge"), list)
                                else []
                            ),
                        })
                return result
        except Exception:
            pass

        return []

    async def generate_exercises(
        self, knowledge_points: list[dict[str, Any]], difficulty: int = 3
    ) -> list[dict[str, Any]]:
        """Generate review exercises based on knowledge points.

        Args:
            knowledge_points: Extracted knowledge point dicts.
            difficulty: Target difficulty level 1-5.

        Returns list of dicts with keys:
            question, type (single_choice/multi_choice/short_answer),
            answer, related_kp, options (for choice types).
        """
        if not knowledge_points:
            return []

        kp_texts: list[str] = []
        for kp in knowledge_points[:10]:
            name = kp.get("name", "")
            desc = kp.get("description", "")
            if name:
                kp_texts.append(f"- {name}: {desc}" if desc else f"- {name}")
        kp_str = "\n".join(kp_texts) if kp_texts else "无知识点"

        difficulty_labels = {1: "入门", 2: "基础", 3: "中等", 4: "较难", 5: "困难"}
        diff_label = difficulty_labels.get(difficulty, "中等")

        system_prompt = (
            "你是一个教育练习题生成专家。根据知识点列表生成练习题。"
            "返回JSON数组，格式："
            '[{"question": "题目", "type": "single_choice|multi_choice|short_answer", '
            '"answer": "正确答案", "options": ["A.选项1", "B.选项2", ...], '
            '"related_kp": "相关知识点名称", "explanation": "解析"}]。'
            "纯短答题不需要options字段。只输出JSON数组。"
        )

        user_prompt = (
            f"知识点列表：\n{kp_str}\n\n"
            f"请生成4道练习题，难度：{diff_label}({difficulty}/5)。"
            f"包含选择题和简答题。"
        )

        try:
            raw = await self._call_llm(system_prompt, user_prompt, temperature=0.5)
            parsed = self._extract_json(raw)
            if isinstance(parsed, list):
                result: list[dict[str, Any]] = []
                for item in parsed:
                    if isinstance(item, dict):
                        result.append({
                            "question": str(item.get("question", "")),
                            "type": str(item.get("type", "short_answer")),
                            "answer": str(item.get("answer", "")),
                            "options": (
                                item.get("options", [])
                                if isinstance(item.get("options"), list)
                                else []
                            ),
                            "related_kp": str(item.get("related_kp", "")),
                            "explanation": str(item.get("explanation", "")),
                            "difficulty": difficulty,
                        })
                return result
        except Exception:
            pass

        return []

    async def structure_note(self, content: str, subject: str) -> dict[str, Any]:
        """Full note structuring pipeline.

        Orchestrates knowledge point extraction, difficulty identification,
        exercise generation, and outline/summary creation.

        Args:
            content: Raw educational content text.
            subject: Subject name (e.g. "数学", "物理").

        Returns dict with keys:
            summary, knowledge_points, difficulties, exercises, outline.
        """
        if not content or not content.strip():
            return {
                "summary": "",
                "knowledge_points": [],
                "difficulties": [],
                "exercises": [],
                "outline": "",
                "subject": subject,
            }

        # Step 1: Extract knowledge points
        knowledge_points = await self.extract_knowledge_points(content)

        # Step 2: Identify difficulties
        difficulties = await self.identify_difficulties(content, knowledge_points)

        # Step 3: Generate exercises
        exercises = await self.generate_exercises(knowledge_points)

        # Step 4: Generate outline / summary
        outline = await self._generate_outline(content, subject, knowledge_points)
        summary = await self._generate_summary(content, subject, knowledge_points)

        return {
            "summary": summary,
            "knowledge_points": knowledge_points,
            "difficulties": difficulties,
            "exercises": exercises,
            "outline": outline,
            "subject": subject,
        }

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _generate_outline(
        self,
        content: str,
        subject: str,
        knowledge_points: list[dict[str, Any]],
    ) -> str:
        """Generate a hierarchical outline from content."""
        kp_names = [kp.get("name", "") for kp in knowledge_points if kp.get("name")]
        kp_list = ", ".join(kp_names[:15]) if kp_names else ""

        truncated = content[: self.MAX_CONTENT_CHARS]

        system_prompt = (
            "你是一个教育内容结构分析专家。根据文本内容生成层级大纲。"
            "使用缩进表示层级，每行一个标题。"
            "格式示例：\n"
            "1. 大标题\n  1.1 子标题\n    1.1.1 细节\n"
            "只输出大纲文本。"
        )

        user_prompt = (
            f"学科：{subject}\n"
            f"涉及知识点：{kp_list}\n\n"
            f"文本内容：\n{truncated}\n\n"
            f"请生成层级大纲。"
        )

        try:
            raw = await self._call_llm(system_prompt, user_prompt, temperature=0.2)
            return raw.strip()
        except Exception:
            # Build a simple outline from knowledge points
            if knowledge_points:
                lines = [f"# {subject}"]
                for i, kp in enumerate(knowledge_points[:15], 1):
                    lines.append(f"{i}. {kp.get('name', '')}")
                return "\n".join(lines)
            return ""

    async def _generate_summary(
        self,
        content: str,
        subject: str,
        knowledge_points: list[dict[str, Any]],
    ) -> str:
        """Generate a concise summary of the content."""
        truncated = content[: self.MAX_CONTENT_CHARS]
        kp_names = [kp.get("name", "") for kp in knowledge_points if kp.get("name")]
        kp_list = ", ".join(kp_names[:15]) if kp_names else ""

        system_prompt = (
            "你是一个教育内容总结专家。用3-5句话概括文本的主要内容和要点。"
            "只输出总结文本。"
        )

        user_prompt = (
            f"学科：{subject}\n"
            f"关键知识点：{kp_list}\n\n"
            f"文本内容：\n{truncated}\n\n"
            f"请总结。"
        )

        try:
            raw = await self._call_llm(system_prompt, user_prompt, temperature=0.3)
            return raw.strip()
        except Exception:
            # Simple first-sentence fallback
            sentences = re.split(r"[。！？\n]", content)
            return sentences[0].strip() if sentences else ""

    def _keyword_extract(self, content: str) -> list[dict[str, Any]]:
        """Fallback keyword-based knowledge point extraction."""
        # Extract Chinese phrases (2-8 chars) and English terms as candidates
        cn_phrases = re.findall(r"[一-鿿]{2,8}", content)
        en_terms = re.findall(r"[A-Z][a-z]+(?:[ ][A-Z][a-z]+)*", content)

        # Count frequencies
        from collections import Counter

        cn_counter = Counter(cn_phrases)
        en_counter = Counter(en_terms)

        # Filter meaningful terms (appearing more than once, not too common)
        # Common Chinese stop words
        cn_stops = {
            "一个", "这个", "那个", "可以", "我们", "他们", "它们",
            "什么", "怎么", "为什么", "如果", "然后", "但是", "所以",
            "因为", "而且", "或者", "不过", "只是", "已经", "没有",
            "一些", "所有", "很多", "不是", "就是", "也是", "还是",
            "通过", "根据", "关于", "对于", "由于", "以及", "和",
            "进行", "使用", "需要", "具有", "问题", "方法", "过程",
        }

        result: list[dict[str, Any]] = []
        seen: set[str] = set()

        for phrase, count in cn_counter.most_common(30):
            if phrase in cn_stops or len(phrase) < 2:
                continue
            if phrase in seen:
                continue
            seen.add(phrase)
            importance = min(5, max(1, count))
            result.append({
                "name": phrase,
                "description": "",
                "importance": importance,
                "category": "自动提取",
                "related_concepts": [],
            })

        for term, count in en_counter.most_common(10):
            if term in seen or len(term) < 3:
                continue
            seen.add(term)
            importance = min(5, max(1, count))
            result.append({
                "name": term,
                "description": "",
                "importance": importance,
                "category": "自动提取",
                "related_concepts": [],
            })

        return result[:20]

    # ------------------------------------------------------------------
    # LLM & JSON helpers
    # ------------------------------------------------------------------

    async def _call_llm(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.3,
        max_tokens: int = 2048,
    ) -> str:
        """Call DeepSeek chat completions API."""
        url = f"{self._base_url}/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self._chat_model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        async with httpx.AsyncClient(timeout=120.0) as client:
            response = await client.post(url, json=payload, headers=headers)
            response.raise_for_status()
            data = response.json()
            return data["choices"][0]["message"]["content"]

    @staticmethod
    def _extract_json(text: str) -> Any:
        """Extract JSON object or array from LLM response text."""
        text = text.strip()
        # Remove code fences if present
        if text.startswith("```"):
            lines = text.split("\n")
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip().startswith("```"):
                lines = lines[:-1]
            text = "\n".join(lines).strip()

        # Direct parse
        try:
            return json.loads(text)
        except (json.JSONDecodeError, ValueError):
            pass

        # Find first [ or { and matching close
        for open_char, close_char in [("[", "]"), ("{", "}")]:
            start = text.find(open_char)
            end = text.rfind(close_char)
            if start != -1 and end != -1 and end > start:
                try:
                    return json.loads(text[start : end + 1])
                except (json.JSONDecodeError, ValueError):
                    continue

        return []
