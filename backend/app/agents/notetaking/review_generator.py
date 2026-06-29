"""Review Generator — creates flashcards, mindmaps, chapter summaries, and quizzes."""
from __future__ import annotations

import json
import uuid
from typing import Any

import httpx

from app.core.config import settings


class ReviewGenerator:
    """Generates review materials from structured note content including
    flashcards, mindmaps, chapter summaries, and quizzes.

    Uses LLM (DeepSeek) for content generation with deterministic fallbacks
    when the LLM is unavailable.
    """

    MAX_CONTENT_LENGTH: int = 6000

    def __init__(self) -> None:
        self._api_key: str = settings.deepseek_api_key
        self._base_url: str = settings.deepseek_base_url.rstrip("/")
        self._chat_model: str = settings.deepseek_chat_model

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def create_flashcards(self, note_content: dict[str, Any]) -> list[dict[str, Any]]:
        """Create flashcards from structured note content.

        Each flashcard has:
            id (str), front (question/concept), back (answer/explanation),
            category (str), difficulty (int 1-5).

        Uses LLM to generate 5-15 Q&A pairs. Falls back to simple extraction
        from knowledge points if LLM fails.

        Args:
            note_content: Structured note data with keys like
                summary, knowledge_points, difficulties, exercises, etc.

        Returns:
            List of flashcard dicts.
        """
        content_str = self._serialize_content(note_content)
        if not content_str:
            return []

        # Determine subject/category
        category = note_content.get("subject", note_content.get("category", "general"))
        kp_count = len(note_content.get("knowledge_points", []))

        system_prompt = (
            "你是一个教育抽认卡(Flashcard)生成专家。根据笔记内容生成Anki风格的抽认卡。"
            "返回JSON数组，格式："
            '[{"front": "问题/概念", "back": "答案/解释", '
            '"category": "分类", "difficulty": 1-5整数}]。'
            "要求：front简洁明了，back详细准确。只输出JSON数组。"
        )

        target_count = min(15, max(5, kp_count + 3))

        user_prompt = (
            f"笔记内容：\n{content_str[: self.MAX_CONTENT_LENGTH]}\n\n"
            f"请生成约{target_count}张抽认卡。"
        )

        try:
            raw = await self._call_llm(system_prompt, user_prompt, temperature=0.4)
            parsed = self._extract_json(raw)
            if isinstance(parsed, list) and len(parsed) > 0:
                flashcards: list[dict[str, Any]] = []
                for item in parsed:
                    if isinstance(item, dict) and (item.get("front") or item.get("question")):
                        flashcards.append({
                            "id": str(uuid.uuid4()),
                            "front": str(item.get("front", item.get("question", ""))),
                            "back": str(item.get("back", item.get("answer", ""))),
                            "category": str(item.get("category", category)),
                            "difficulty": int(item.get("difficulty", 3)),
                        })
                if flashcards:
                    return flashcards
        except Exception:
            pass

        # Fallback: create simple flashcards from knowledge points
        return self._fallback_flashcards(note_content, category)

    async def build_mindmap(self, note_content: dict[str, Any]) -> dict[str, Any]:
        """Build a mindmap tree structure from note content.

        Returns a nested dict suitable for D3.js visualization:
            {root: {name: str, children: [{name: str, children: [...]}]}}

        Args:
            note_content: Structured note data.

        Returns:
            Mindmap tree dict with 'root' key.
        """
        content_str = self._serialize_content(note_content)
        if not content_str:
            return {"root": {"name": "Empty Note", "children": []}}

        subject = note_content.get("subject", "Topic")

        system_prompt = (
            "你是一个思维导图构建专家。根据笔记内容生成层级化思维导图树结构。"
            "返回JSON，格式："
            '{"root": {"name": "主题名", "children": ['
            '{"name": "子主题", "children": [{"name": "细节", "children": []}]}]}}。'
            "最多4层深度。只输出JSON对象。"
        )

        user_prompt = (
            f"主主题：{subject}\n\n"
            f"笔记内容：\n{content_str[: self.MAX_CONTENT_LENGTH]}\n\n"
            f"请构建思维导图树结构。"
        )

        try:
            raw = await self._call_llm(system_prompt, user_prompt, temperature=0.3)
            parsed = self._extract_json(raw)
            if isinstance(parsed, dict) and "root" in parsed:
                return self._validate_mindmap(parsed)
            if isinstance(parsed, dict) and "name" in parsed:
                return {"root": self._validate_node(parsed)}
        except Exception:
            pass

        # Fallback: build from knowledge points
        return self._fallback_mindmap(note_content, subject)

    async def summarize_chapter(self, notes: list[dict[str, Any]]) -> str:
        """Summarize multiple notes into a coherent chapter summary.

        Uses LLM to synthesize a 200-500 word summary connecting concepts
        across all provided notes.

        Args:
            notes: List of note dicts, each containing at least 'content'
                   or 'summary' or 'text'.

        Returns:
            A coherent summary string.
        """
        if not notes:
            return ""

        # Build combined text from all notes
        combined_parts: list[str] = []
        for note in notes:
            if isinstance(note, dict):
                text = (
                    note.get("summary", "")
                    or note.get("text", "")
                    or json.dumps(note.get("content", {}), ensure_ascii=False)
                )
                if text and text.strip():
                    combined_parts.append(text.strip())
            elif isinstance(note, str):
                combined_parts.append(note)

        combined = "\n---\n".join(combined_parts)
        if not combined.strip():
            return ""

        system_prompt = (
            "你是一个教育内容总结专家。根据多段笔记内容，生成一个连贯的章节总结。"
            "总结应涵盖所有笔记的核心内容，200-500字，逻辑连贯。"
            "只输出总结文本，不要标题标记。"
        )

        user_prompt = (
            f"以下是一组笔记内容：\n\n{combined[: self.MAX_CONTENT_LENGTH]}\n\n"
            f"请生成章节总结。"
        )

        try:
            raw = await self._call_llm(system_prompt, user_prompt, temperature=0.3, max_tokens=1024)
            return raw.strip()
        except Exception:
            # Fallback: concatenate first sentences
            sentences: list[str] = []
            for part in combined_parts[:5]:
                import re
                first = re.split(r"[。！？\n]", part)[0]
                if first.strip():
                    sentences.append(first.strip())
            return "。".join(sentences) + "。" if sentences else combined[:500]

    async def generate_quiz(
        self, note_content: dict[str, Any], count: int = 5
    ) -> list[dict[str, Any]]:
        """Generate a quick quiz from notes with multiple choice questions.

        Args:
            note_content: Structured note data.
            count: Number of questions to generate (default 5).

        Returns list of dicts with keys:
            question, options (list of str), correct_index (int),
            explanation, difficulty (int).
        """
        content_str = self._serialize_content(note_content)
        if not content_str:
            return []

        count = max(1, min(10, count))

        system_prompt = (
            "你是一个教育测验生成专家。根据笔记内容生成选择题。"
            "返回JSON数组，格式："
            '[{"question": "题目", "options": ["A.选项1", "B.选项2", "C.选项3", "D.选项4"], '
            '"correct_index": 0-3的整数(正确答案在options中的索引), '
            '"explanation": "解析", "difficulty": 1-5的整数}]。'
            "确保只有一个正确答案，其他为合理干扰项。只输出JSON数组。"
        )

        user_prompt = (
            f"笔记内容：\n{content_str[: self.MAX_CONTENT_LENGTH]}\n\n"
            f"请生成{count}道选择题。"
        )

        try:
            raw = await self._call_llm(system_prompt, user_prompt, temperature=0.5)
            parsed = self._extract_json(raw)
            if isinstance(parsed, list):
                result: list[dict[str, Any]] = []
                for item in parsed:
                    if isinstance(item, dict):
                        options = item.get("options", [])
                        if isinstance(options, list) and len(options) >= 2:
                            correct_idx = int(item.get("correct_index", 0))
                            if correct_idx >= len(options):
                                correct_idx = 0
                            result.append({
                                "question": str(item.get("question", "")),
                                "options": [str(o) for o in options],
                                "correct_index": correct_idx,
                                "explanation": str(item.get("explanation", "")),
                                "difficulty": int(item.get("difficulty", 3)),
                            })
                return result[:count]
        except Exception:
            pass

        return []

    # ------------------------------------------------------------------
    # Fallback generators
    # ------------------------------------------------------------------

    def _fallback_flashcards(
        self, note_content: dict[str, Any], category: str
    ) -> list[dict[str, Any]]:
        """Create simple flashcards from knowledge points without LLM."""
        flashcards: list[dict[str, Any]] = []
        knowledge_points = note_content.get("knowledge_points", [])
        if not isinstance(knowledge_points, list):
            knowledge_points = []

        for kp in knowledge_points:
            if isinstance(kp, dict) and kp.get("name"):
                flashcards.append({
                    "id": str(uuid.uuid4()),
                    "front": f"[{category}] {kp['name']} 是什么？",
                    "back": str(kp.get("description", "请参考教材")),
                    "category": category,
                    "difficulty": int(kp.get("importance", 3)),
                })

        # Also create cards from exercises
        exercises = note_content.get("exercises", [])
        if isinstance(exercises, list):
            for ex in exercises:
                if isinstance(ex, dict) and ex.get("question"):
                    options = ex.get("options", [])
                    back = str(ex.get("answer", ""))
                    if options:
                        back += "\n" + "\n".join(str(o) for o in options)
                    flashcards.append({
                        "id": str(uuid.uuid4()),
                        "front": str(ex.get("question", "")),
                        "back": back,
                        "category": f"{category}-习题",
                        "difficulty": int(ex.get("difficulty", 3)),
                    })

        return flashcards[:20]

    def _fallback_mindmap(
        self, note_content: dict[str, Any], subject: str
    ) -> dict[str, Any]:
        """Build mindmap from knowledge points without LLM."""
        children: list[dict[str, Any]] = []

        knowledge_points = note_content.get("knowledge_points", [])
        if not isinstance(knowledge_points, list):
            knowledge_points = []

        # Group by category
        categories: dict[str, list[dict[str, Any]]] = {}
        for kp in knowledge_points:
            if isinstance(kp, dict):
                cat = str(kp.get("category", "未分类"))
                if cat not in categories:
                    categories[cat] = []
                categories[cat].append(kp)

        for cat_name, kps in categories.items():
            cat_children: list[dict[str, Any]] = []
            for kp in kps[:6]:
                kp_children: list[dict[str, Any]] = []
                related = kp.get("related_concepts", [])
                if isinstance(related, list):
                    for rc in related[:4]:
                        kp_children.append({"name": str(rc), "children": []})
                cat_children.append({
                    "name": str(kp.get("name", "")),
                    "children": kp_children,
                })
            children.append({"name": cat_name, "children": cat_children})

        # Add difficulties branch
        difficulties = note_content.get("difficulties", [])
        if isinstance(difficulties, list) and difficulties:
            diff_nodes: list[dict[str, Any]] = []
            for d in difficulties[:5]:
                if isinstance(d, dict):
                    diff_nodes.append({
                        "name": str(d.get("concept", "")),
                        "children": [],
                    })
            children.append({"name": "难点", "children": diff_nodes})

        if not children:
            children = [{"name": "无内容", "children": []}]

        return {
            "root": {
                "name": subject or "笔记",
                "children": children,
            }
        }

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _serialize_content(self, note_content: dict[str, Any]) -> str:
        """Serialize structured note content into a string for LLM input."""
        if not note_content:
            return ""

        parts: list[str] = []

        # Handle case where content has a 'note_content' wrapper
        inner = note_content.get("note_content", note_content)
        if isinstance(inner, dict):
            # Summary
            summary = inner.get("summary", inner.get("text", ""))
            if summary and isinstance(summary, str):
                parts.append(f"总结：{summary}")

            # Knowledge points
            kps = inner.get("knowledge_points", [])
            if isinstance(kps, list) and kps:
                kp_lines = ["知识点："]
                for kp in kps[:15]:
                    if isinstance(kp, dict):
                        kp_lines.append(
                            f"  - {kp.get('name', '')}: {kp.get('description', '')}"
                        )
                parts.append("\n".join(kp_lines))

            # Outline
            outline = inner.get("outline", "")
            if outline and isinstance(outline, str):
                parts.append(f"大纲：{outline}")

            # Difficulties
            diffs = inner.get("difficulties", [])
            if isinstance(diffs, list) and diffs:
                diff_lines = ["难点："]
                for d in diffs[:5]:
                    if isinstance(d, dict):
                        diff_lines.append(
                            f"  - {d.get('concept', '')}: {d.get('difficulty_reason', '')}"
                        )
                parts.append("\n".join(diff_lines))

            # Exercises
            exs = inner.get("exercises", [])
            if isinstance(exs, list) and exs:
                ex_lines = ["练习题："]
                for ex in exs[:5]:
                    if isinstance(ex, dict):
                        ex_lines.append(f"  - Q: {ex.get('question', '')}")
                parts.append("\n".join(ex_lines))

            # Raw content
            content = inner.get("content", "")
            if content:
                if isinstance(content, str):
                    parts.append(f"内容：{content[:1000]}")
                elif isinstance(content, dict):
                    parts.append(f"内容：{json.dumps(content, ensure_ascii=False)[:1000]}")

        elif isinstance(inner, str):
            parts.append(inner)

        # If nothing was extracted, serialize the whole dict
        if not parts:
            parts.append(json.dumps(note_content, ensure_ascii=False)[:2000])

        return "\n\n".join(parts)

    def _validate_mindmap(self, data: dict[str, Any]) -> dict[str, Any]:
        """Ensure mindmap has valid structure."""
        root = data.get("root", data)
        if not isinstance(root, dict):
            return {"root": {"name": "Topic", "children": []}}

        def validate_node(node: dict[str, Any]) -> dict[str, Any]:
            result: dict[str, Any] = {
                "name": str(node.get("name", "Untitled")),
            }
            children = node.get("children", [])
            if isinstance(children, list) and children:
                validated = []
                for child in children:
                    if isinstance(child, dict):
                        validated.append(validate_node(child))
                result["children"] = validated
            else:
                result["children"] = []
            return result

        return {"root": validate_node(root)}

    def _validate_node(self, node: dict[str, Any]) -> dict[str, Any]:
        """Recursively validate a mindmap tree node."""
        if not isinstance(node, dict):
            return {"name": str(node), "children": []}
        result: dict[str, Any] = {
            "name": str(node.get("name", "Untitled")),
        }
        children = node.get("children", [])
        if isinstance(children, list) and children:
            validated = []
            for child in children:
                if isinstance(child, dict):
                    validated.append(self._validate_node(child))
            result["children"] = validated
        else:
            result["children"] = []
        return result

    @staticmethod
    def _extract_json(text: str) -> Any:
        """Extract JSON object or array from LLM response text."""
        text = text.strip()
        # Remove code fences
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

    # ------------------------------------------------------------------
    # LLM call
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
