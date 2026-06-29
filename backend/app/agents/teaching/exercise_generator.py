"""Exercise Generator -- creates exercises, auto-grades, and generates hints."""
import json
import uuid
from typing import Any

from openai import AsyncOpenAI

from app.core.config import settings


class ExerciseGenerator:
    """Generates exercises, performs auto-grading, and provides progressive hints."""

    def __init__(self) -> None:
        self.client = AsyncOpenAI(
            api_key=settings.deepseek_api_key,
            base_url=settings.deepseek_base_url,
        )

    # ------------------------------------------------------------------
    # Exercise Generation
    # ------------------------------------------------------------------

    async def generate(
        self,
        topic: str,
        difficulty: int,
        count: int = 3,
    ) -> list[dict]:
        """Generate exercises for a topic at a given difficulty level.

        Each exercise dict contains:
            id, question, type, options (if MC), correct_answer,
            rubric, points, estimated_time_minutes.
        """
        difficulty_map = {
            1: "非常简单，考察最基础的概念识记，适合刚接触该知识点的学生",
            2: "简单，考察基本理解和简单应用",
            3: "中等，考察综合理解和标准应用",
            4: "较难，考察分析能力和多步骤推理",
            5: "困难，考察创新思维和复杂问题解决能力",
        }
        diff_desc = difficulty_map.get(difficulty, difficulty_map[3])

        type_hint = "混合使用以下题型：multiple_choice（选择题）、short_answer（简答题）、essay（论述题）"

        system_prompt = (
            "你是一位出题专家。请根据指定知识点和难度生成高质量的练习题。"
            "每道题必须包含清晰的题目、标准答案和评分标准。"
            "回复必须是 JSON 数组，每个元素包含以下字段：\n"
            "- question: 题目内容（字符串）\n"
            "- type: 题型，multiple_choice/short_answer/essay\n"
            "- options: 选择题选项列表（仅 multiple_choice 需要，4 个选项，每个含 key 和 text）\n"
            "- correct_answer: 正确答案或参考答案\n"
            "- rubric: 评分标准，说明如何给分\n"
            "- points: 分值（整数，选择题 5 分，简答 10 分，论述 15-20 分）\n"
            "- estimated_time_minutes: 预计完成时间\n"
            "确保题目质量高、无歧义、适合指定难度。使用中文。"
        )

        user_prompt = (
            f"知识点：{topic}\n"
            f"难度：{difficulty}/5 ({diff_desc})\n"
            f"生成 {count} 道题\n"
            f"{type_hint}"
        )

        try:
            response = await self.client.chat.completions.create(
                model=settings.deepseek_chat_model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.8,
                max_tokens=3000,
                response_format={"type": "json_object"},
            )
            content = response.choices[0].message.content or "{}"
            parsed = json.loads(content)

            # The model may return {"exercises": [...]} or a direct list
            exercises: list[dict] = []
            if isinstance(parsed, list):
                exercises = parsed
            elif isinstance(parsed, dict):
                exercises = parsed.get("exercises", parsed.get("questions", []))
                if not exercises and "question" in parsed:
                    exercises = [parsed]

            # Enrich each exercise with an id and validate
            result: list[dict] = []
            for ex in exercises[:count]:
                ex["id"] = ex.get("id", str(uuid.uuid4())[:8])
                ex.setdefault("type", "short_answer")
                ex.setdefault("options", None)
                ex.setdefault("rubric", "根据答案的完整性和准确性评分")
                ex.setdefault("points", 10)
                ex.setdefault("estimated_time_minutes", 5)
                result.append(ex)

            return result
        except Exception:
            # Fallback: generate simple exercises deterministically
            return self._fallback_generate(topic, difficulty, count)

    def _fallback_generate(
        self, topic: str, difficulty: int, count: int
    ) -> list[dict]:
        """Deterministic fallback exercise generation when LLM is unavailable."""
        templates: list[dict] = [
            {
                "question": f"请解释「{topic}」的核心概念，并举例说明其应用场景。",
                "type": "short_answer",
                "options": None,
                "correct_answer": f"「{topic}」的核心概念是指...（需要结合具体学科内容回答）",
                "rubric": "概念解释准确得 5 分，举例恰当得 5 分",
                "points": 10,
                "estimated_time_minutes": 5,
            },
            {
                "question": f"下列关于「{topic}」的说法，哪一项是正确的？",
                "type": "multiple_choice",
                "options": [
                    {"key": "A", "text": f"{topic} 只适用于特定场景"},
                    {"key": "B", "text": f"{topic} 是学科的基础概念之一"},
                    {"key": "C", "text": f"{topic} 与其他概念没有关联"},
                    {"key": "D", "text": f"{topic} 仅在理论中有意义"},
                ],
                "correct_answer": "B",
                "rubric": "选择正确得 5 分，错误得 0 分",
                "points": 5,
                "estimated_time_minutes": 2,
            },
            {
                "question": (
                    f"请结合实例分析「{topic}」在实际问题中的应用，"
                    f"并讨论可能遇到的挑战和解决方案。"
                ),
                "type": "essay",
                "options": None,
                "correct_answer": (
                    f"应包含：1) {topic} 的定义；2) 具体应用实例；"
                    f"3) 分析应用中的挑战；4) 提出至少一种解决方案"
                ),
                "rubric": "定义清晰 5 分，实例具体 5 分，分析深入 5 分，方案可行 5 分",
                "points": 20,
                "estimated_time_minutes": 15,
            },
            {
                "question": f"判断对错：「{topic}」是学习后续知识的前提基础。请说明理由。",
                "type": "short_answer",
                "options": None,
                "correct_answer": (
                    f"正确。{topic} 提供了理解后续知识所需的框架和工具，"
                    f"没有这个基础将难以深入学习相关领域。"
                ),
                "rubric": "判断正确 2 分，理由充分 8 分",
                "points": 10,
                "estimated_time_minutes": 5,
            },
            {
                "question": (
                    f"某学生在学习「{topic}」时遇到了困难，请你设计一个针对性练习方案。"
                ),
                "type": "short_answer",
                "options": None,
                "correct_answer": "应包含分层练习设计：基础巩固 -> 进阶应用 -> 综合挑战",
                "rubric": "方案有层次 5 分，目标明确 3 分，可操作 2 分",
                "points": 10,
                "estimated_time_minutes": 8,
            },
        ]

        # Select templates, cycling if count > len(templates)
        result: list[dict] = []
        for i in range(count):
            tmpl = templates[i % len(templates)].copy()
            tmpl["id"] = str(uuid.uuid4())[:8]
            # Adjust points slightly by difficulty
            tmpl["points"] = max(1, tmpl["points"] + (difficulty - 3) * 2)
            result.append(tmpl)
        return result

    # ------------------------------------------------------------------
    # Auto-Grading
    # ------------------------------------------------------------------

    async def auto_grade(
        self, question: str, student_answer: str, rubric: str
    ) -> dict:
        """Auto-grade a student's answer against the rubric.

        Returns a dict with:
            is_correct (bool), score (int 0-100), feedback (str),
            error_analysis (str), corrections (str).
        """
        system_prompt = (
            "你是一位严格的阅卷老师。请根据题目、学生答案和评分标准进行批改。"
            "回复必须是 JSON 格式，包含以下字段：\n"
            "- is_correct: 答案是否基本正确（布尔值）\n"
            "- score: 得分（0-100 的整数）\n"
            "- feedback: 整体评价和反馈\n"
            "- error_analysis: 错误分析（若无错误则为空字符串）\n"
            "- corrections: 纠正建议或标准答案的对照说明\n"
            "评分要客观公正，反馈要有建设性。使用中文。"
        )

        user_prompt = (
            f"题目：{question}\n"
            f"评分标准：{rubric}\n"
            f"学生答案：{student_answer}"
        )

        try:
            response = await self.client.chat.completions.create(
                model=settings.deepseek_chat_model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.3,
                max_tokens=1000,
                response_format={"type": "json_object"},
            )
            content = response.choices[0].message.content or "{}"
            parsed = json.loads(content)
            return {
                "is_correct": parsed.get("is_correct", False),
                "score": parsed.get("score", 0),
                "feedback": parsed.get("feedback", ""),
                "error_analysis": parsed.get("error_analysis", ""),
                "corrections": parsed.get("corrections", ""),
            }
        except Exception:
            # Rule-based fallback grading
            answer_lower = student_answer.lower().strip()
            if not answer_lower:
                return {
                    "is_correct": False,
                    "score": 0,
                    "feedback": "未提供答案，请尝试作答后再提交。",
                    "error_analysis": "空白答案",
                    "corrections": "请根据评分标准中的要点逐一作答。",
                }

            # Simple heuristic: longer answers tend to be more complete
            word_count = len(student_answer)
            if word_count < 10:
                score = max(10, word_count * 3)
            elif word_count < 50:
                score = 50
            else:
                score = 70

            return {
                "is_correct": score >= 60,
                "score": min(score, 100),
                "feedback": (
                    f"答案长度 {word_count} 字。"
                    f"请对照评分标准检查是否覆盖了所有要点。"
                ),
                "error_analysis": "无法进行深度分析（评分服务暂不可用）",
                "corrections": "建议参照标准答案进行对照修改。",
            }

    # ------------------------------------------------------------------
    # Hint Generation
    # ------------------------------------------------------------------

    async def generate_hint(
        self, question: str, student_answer: str, level: int
    ) -> str:
        """Generate a progressive hint for the given question.

        Level mapping:
            1 -- nudge / direction (reveals no answer content)
            2 -- partial approach (reveals some methodology)
            3 -- near-solution (almost gives the answer away)
        """
        level_instructions = {
            1: (
                "给出最轻度的提示：只指出思考方向或相关的知识点，"
                "不透露任何解题步骤或答案内容。像是一个温和的引导。"
            ),
            2: (
                "给出中等程度的提示：提供部分解题思路或方法框架，"
                "但仍保留关键步骤让学生自己完成。"
            ),
            3: (
                "给出接近答案的提示：详细列出解题步骤和推理过程，"
                "但仍鼓励学生用自己的话组织最终答案。"
            ),
        }
        hint_guide = level_instructions.get(level, level_instructions[1])

        student_context = ""
        if student_answer and student_answer.strip():
            student_context = (
                f"\n学生当前答案（可据此给出针对性提示）：{student_answer}"
            )

        system_prompt = (
            "你是一位善于引导学生自主思考的辅导老师。你的任务是给出提示，"
            "而不是直接给出答案。提示应该让学生离正确答案更近一步，"
            f"但不剥夺他们自己发现答案的机会。{hint_guide}"
        )

        user_prompt = (
            f"题目：{question}{student_context}\n\n"
            f"请给出第 {level} 级提示。"
        )

        try:
            response = await self.client.chat.completions.create(
                model=settings.deepseek_chat_model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.5,
                max_tokens=600,
            )
            return response.choices[0].message.content or ""
        except Exception:
            # Fallback hints by level
            fallback_hints = {
                1: (
                    f"想一想，解决这个问题需要用到哪些我们已经学过的概念？"
                    f"试着回忆一下和「{question[:20]}...」相关的知识点。"
                ),
                2: (
                    f"你可以先尝试拆解这个问题的结构："
                    f"1) 已知条件是什么？2) 需要求什么？"
                    f"3) 这两者之间可以通过哪些已知的关系连接起来？"
                ),
                3: (
                    f"这道题的关键步骤是：首先确定问题的类型，"
                    f"然后选择对应的解题方法。具体来说，你可以先列出已知条件，"
                    f"再根据条件一步步推导。如果卡住了，检查是否有隐含条件没用到。"
                    f"最后用代入法验证你的答案是否合理。"
                ),
            }
            return fallback_hints.get(level, fallback_hints[1])

    # ------------------------------------------------------------------
    # Batch Generation
    # ------------------------------------------------------------------

    async def batch_generate(
        self,
        topics: list[str],
        difficulty: int,
        count_per_topic: int = 2,
    ) -> list[dict]:
        """Generate exercises for multiple topics concurrently."""
        import asyncio

        tasks = [
            self.generate(topic, difficulty, count_per_topic)
            for topic in topics
        ]
        results = await asyncio.gather(*tasks)

        all_exercises: list[dict] = []
        for ex_list in results:
            all_exercises.extend(ex_list)

        # Re-index for uniqueness
        for i, ex in enumerate(all_exercises):
            if "topic" not in ex:
                # Assign topic based on batch position
                topic_idx = i // count_per_topic
                if topic_idx < len(topics):
                    ex["topic"] = topics[topic_idx]

        return all_exercises
