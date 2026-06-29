"""Adaptive Tutor -- adjusts teaching depth and content based on student performance."""
import json
from typing import Any

from openai import AsyncOpenAI

from app.core.config import settings


class AdaptiveTutor:
    """Dynamically adjusts teaching strategy based on real-time student performance."""

    def __init__(self) -> None:
        self.client = AsyncOpenAI(
            api_key=settings.deepseek_api_key,
            base_url=settings.deepseek_base_url,
        )

    # ------------------------------------------------------------------
    # Difficulty Adjustment
    # ------------------------------------------------------------------

    async def adjust_depth(
        self, correct_rate: float, current_depth: int
    ) -> int:
        """Adjust teaching difficulty depth based on student correct rate.

        Rules:
            > 90%  -> go deeper (+1)
            70-90% -> maintain (0)
            40-70% -> step back (-1)
            < 40%  -> reset to basics (1)

        The result is clamped to [1, 5].
        """
        if correct_rate > 0.90:
            new_depth = current_depth + 1
        elif correct_rate >= 0.70:
            new_depth = current_depth
        elif correct_rate >= 0.40:
            new_depth = current_depth - 1
        else:
            new_depth = 1

        return max(1, min(5, new_depth))

    # ------------------------------------------------------------------
    # Content Selection
    # ------------------------------------------------------------------

    async def select_content(
        self,
        topic: str,
        depth: int,
        student_profile: dict,
    ) -> dict:
        """Select and generate appropriate instructional content.

        Tailors content complexity to the given depth and student profile
        (including their known weaknesses).

        Returns a dict with:
            concept_intro, key_points, examples, analogies, common_mistakes.
        """
        weaknesses = student_profile.get("weaknesses", [])
        weak_topics = [w.get("topic", "") for w in weaknesses[:3]]
        weak_desc = (
            "已知薄弱点：" + "、".join(weak_topics) if weak_topics
            else "无明显薄弱点"
        )

        complexity_map = {
            1: "入门级别，使用生活化的比喻和最基础的概念解释",
            2: "基础级别，引入核心定义和简单的例题",
            3: "中级水平，包含多种解题方法和常见陷阱",
            4: "进阶级别，涉及综合应用和跨知识点的联系",
            5: "挑战级别，涵盖高阶思维、竞赛题型和学术前沿",
        }
        complexity_desc = complexity_map.get(depth, complexity_map[3])

        system_prompt = (
            "你是一位经验丰富的自适应教学专家。请根据学生的知识水平（深度{depth}/5）"
            "和个人薄弱点，生成针对性的教学内容。回复格式必须是 JSON，"
            '包含以下字段：concept_intro（概念引入）、key_points（关键点列表）、'
            'examples（例题列表，每题含题目和解析）、analogies（类比列表）、'
            'common_mistakes（常见错误列表）。所有内容使用中文。'
        ).replace("{depth}", str(depth))

        user_prompt = (
            f"知识点：{topic}\n"
            f"教学深度：{depth}/5 ({complexity_desc})\n"
            f"{weak_desc}\n\n"
            f"请生成适合该水平的教学内容 JSON。"
            f"key_points 至少 3 条，examples 至少 2 道，analogies 至少 1 条，"
            f"common_mistakes 至少 2 条。"
        )

        try:
            response = await self.client.chat.completions.create(
                model=settings.deepseek_chat_model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.7,
                max_tokens=2000,
                response_format={"type": "json_object"},
            )
            content = response.choices[0].message.content or "{}"
            return json.loads(content)
        except Exception:
            # Fallback: structured template-based content
            return {
                "concept_intro": (
                    f"「{topic}」是本学科的核心知识点之一。"
                    f"当前教学深度为 {depth}/5。让我们从基础概念开始，"
                    f"逐步深入理解。"
                ),
                "key_points": [
                    f"{topic} 的定义与核心特征",
                    f"{topic} 的常见应用场景",
                    f"{topic} 与其他知识点的关联",
                ],
                "examples": [
                    {
                        "question": f"请解释 {topic} 的基本含义并举例说明。",
                        "explanation": f"{topic} 是指...（根据具体学科内容展开）",
                    },
                    {
                        "question": f"在实际问题中如何运用 {topic}？",
                        "explanation": f"运用 {topic} 时需要注意以下步骤...",
                    },
                ],
                "analogies": [
                    f"{topic} 就像搭积木一样，需要先掌握基础块才能构建复杂结构。",
                ],
                "common_mistakes": [
                    f"容易混淆 {topic} 与相近概念的区别",
                    f"在应用 {topic} 时忽略前置条件",
                ],
            }

    # ------------------------------------------------------------------
    # Pace Control
    # ------------------------------------------------------------------

    async def pace_control(
        self, response_time_ms: int, engagement_score: float
    ) -> str:
        """Determine pacing strategy based on response time and engagement.

        Returns one of: "speed_up", "maintain", "slow_down", "take_break".

        Thresholds:
            - response_time > 30s or engagement < 0.3 -> take_break
            - response_time > 15s or engagement < 0.5 -> slow_down
            - response_time < 5s and engagement > 0.7 -> speed_up
            - otherwise -> maintain
        """
        if response_time_ms > 30000 or engagement_score < 0.3:
            return "take_break"
        elif response_time_ms > 15000 or engagement_score < 0.5:
            return "slow_down"
        elif response_time_ms < 5000 and engagement_score > 0.7:
            return "speed_up"
        else:
            return "maintain"

    # ------------------------------------------------------------------
    # Concept Explanation
    # ------------------------------------------------------------------

    async def explain_concept(
        self,
        concept: str,
        student_level: int,
        style: str = "conversational",
    ) -> str:
        """Generate an LLM explanation of a concept tailored to the student's level.

        The ``style`` parameter controls tone:
            - "conversational" -> friendly, dialogue-like
            - "academic" -> formal, rigorous
            - "socratic" -> question-driven exploration
        """
        style_instructions = {
            "conversational": (
                "使用亲切、对话式的语气，像一位耐心的老师在和学生聊天。"
                "多用'咱们'、'想一想'等互动表达。"
            ),
            "academic": (
                "使用严谨、学术化的语言，引用定义和定理，"
                "结构清晰、逻辑严密。"
            ),
            "socratic": (
                "使用苏格拉底式提问法，通过一系列引导性问题帮助学生自己发现答案。"
                "每个要点以提问形式呈现。"
            ),
        }
        style_guide = style_instructions.get(style, style_instructions["conversational"])

        level_guide = {
            1: "学生是初学者，请用最简单、形象的语言解释，多用比喻。",
            2: "学生有一定基础但还不牢固，解释时注重建立知识框架。",
            3: "学生已掌握基础，解释时可以引入更多细节和联系。",
            4: "学生水平较好，可以进行较深入的探讨和拓展。",
            5: "学生水平优秀，可以进行学术深度的讨论和前沿延伸。",
        }
        level_desc = level_guide.get(student_level, level_guide[3])

        system_prompt = (
            f"你是一位{style_guide}\n{level_desc}\n"
            "每次只解释一个概念，确保学生真正理解后再进入下一步。"
        )

        user_prompt = f"请向我解释：{concept}"

        try:
            response = await self.client.chat.completions.create(
                model=settings.deepseek_chat_model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.7,
                max_tokens=1200,
            )
            return response.choices[0].message.content or ""
        except Exception:
            # Try once more with lower temperature
            try:
                response = await self.client.chat.completions.create(
                    model=settings.deepseek_chat_model,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    temperature=0.5,
                    max_tokens=800,
                )
                return response.choices[0].message.content or ""
            except Exception:
                return (
                    f"关于「{concept}」的解释：\n\n"
                    f"这是一个需要逐步理解的概念。首先，我们需要了解它的基本定义。"
                    f"然后通过具体例子加深理解。最后，尝试将其与已学知识建立联系。"
                    f"\n\n建议从教材或学习资料中进一步查阅相关内容。"
                )

    # ------------------------------------------------------------------
    # Question Answering
    # ------------------------------------------------------------------

    async def answer_question(
        self,
        question: str,
        student_level: int,
        context: dict | None = None,
    ) -> dict:
        """Answer a student question with step-by-step reasoning.

        The answer's complexity and depth are adjusted to the student's level.

        Returns a dict with:
            answer (str), steps (list[str]), key_insight (str),
            follow_up_questions (list[str]).
        """
        level_guide = {
            1: "用最简单的方式回答，避免术语，每一步都要详细解释。",
            2: "用基础术语回答，确保逻辑步骤清晰。",
            3: "可以适当使用专业术语，提供多种理解角度。",
            4: "进行较深入的分析，指出要点之间的联系。",
            5: "提供深度分析，可以探讨不同解法的优劣和拓展方向。",
        }
        level_desc = level_guide.get(student_level, level_guide[3])

        context_str = ""
        if context:
            topic = context.get("topic", "")
            recent_errors = context.get("recent_errors", [])
            context_str = f"\n当前学习主题：{topic}\n"
            if recent_errors:
                context_str += f"近期错题知识点：{', '.join(recent_errors[:5])}\n"

        system_prompt = (
            "你是一位擅长因材施教的教师。回答学生问题时，请遵循以下原则：\n"
            f"{level_desc}\n"
            "1. 先确保理解学生的真正困惑\n"
            "2. 用分步骤的方式解答，每步后简要说明为什么\n"
            "3. 指出关键洞察点\n"
            "4. 提供 1--2 个追问帮助学生深化理解\n\n"
            "回复格式必须是 JSON：\n"
            '{"answer": "完整回答", "steps": ["步骤1", "步骤2", ...], '
            '"key_insight": "关键洞察", '
            '"follow_up_questions": ["追问1", "追问2"]}'
        )

        user_prompt = f"学生问题：{question}{context_str}"

        try:
            response = await self.client.chat.completions.create(
                model=settings.deepseek_chat_model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.6,
                max_tokens=1500,
                response_format={"type": "json_object"},
            )
            content = response.choices[0].message.content or "{}"
            parsed = json.loads(content)
            return {
                "answer": parsed.get("answer", ""),
                "steps": parsed.get("steps", []),
                "key_insight": parsed.get("key_insight", ""),
                "follow_up_questions": parsed.get("follow_up_questions", []),
            }
        except Exception:
            # Fallback: rule-based structured response
            return {
                "answer": (
                    f"关于「{question}」的解答：\n\n"
                    f"这是一个很好的问题。让我们一步步分析：\n"
                    f"1. 首先，理解问题问的是什么\n"
                    f"2. 回顾相关的基础概念\n"
                    f"3. 将这些概念应用到当前问题上\n"
                    f"4. 检验答案是否合理\n\n"
                    f"如果你需要更详细的解释，可以告诉我具体哪里不清楚。"
                ),
                "steps": [
                    "理解问题的核心",
                    "回顾相关概念",
                    "应用概念推导",
                    "验证答案",
                ],
                "key_insight": "关键在于理解问题的本质，而不是死记硬背公式。",
                "follow_up_questions": [
                    "你能用自己的话复述一下刚才的理解吗？",
                    "如果条件发生变化，答案会怎样改变？",
                ],
            }
