"""Teaching Agent -- adaptive teaching, exercise generation, knowledge diagnosis, learning path planning."""

import asyncio
import json
import time
from typing import Any

from openai import AsyncOpenAI

from app.agents.base import BaseAgent, TaskEnvelope
from app.agents.teaching.tools import TEACHING_TOOLS
from app.agents.teaching.knowledge_diagnoser import KnowledgeDiagnoser
from app.agents.teaching.adaptive_tutor import AdaptiveTutor
from app.agents.teaching.exercise_generator import ExerciseGenerator
from app.agents.teaching.learning_path_planner import LearningPathPlanner
from app.core.config import settings


class TeachingAgent(BaseAgent):
    """Teaching Agent with 4 core skills: knowledge diagnosis, adaptive
    tutoring, exercise generation, and learning path planning.

    This agent serves as the main orchestrator for all teaching-related
    tasks.  It routes incoming tasks to the appropriate sub-skill based
    on task intent metadata, then invokes specialized component classes
    to perform the actual work.
    """

    def __init__(self) -> None:
        super().__init__(
            agent_id="teaching-agent",
            agent_name="Teaching Agent",
            domain="teaching",
        )
        self.client = AsyncOpenAI(
            api_key=settings.deepseek_api_key,
            base_url=settings.deepseek_base_url,
        )
        self.diagnoser = KnowledgeDiagnoser()
        self.tutor = AdaptiveTutor()
        self.exercise_gen = ExerciseGenerator()
        self.path_planner = LearningPathPlanner()

        self.register_tools(TEACHING_TOOLS)
        self._register_skills()

    # ------------------------------------------------------------------
    # Skill Registration
    # ------------------------------------------------------------------

    def _register_skills(self) -> None:
        """Register all four teaching-domain skills."""
        self.register_skill("knowledge_diagnosis", self._skill_knowledge_diagnosis)
        self.register_skill("adaptive_tutoring", self._skill_adaptive_tutoring)
        self.register_skill("exercise_generation", self._skill_exercise_generation)
        self.register_skill("learning_path_planning", self._skill_learning_path_planning)

    # ------------------------------------------------------------------
    # Main Execute -- Route to appropriate skill
    # ------------------------------------------------------------------

    async def execute(self, task: TaskEnvelope) -> dict:
        """Execute a teaching task by routing to the appropriate skill.

        Routing logic (checked in order):
            1. If ``task.skills`` is non-empty, use ``task.skills[0]``.
            2. Otherwise, inspect ``task.sub_task`` for keys that imply a
               specific skill (e.g. "topic" + "difficulty" -> exercise).
            3. Fall back to ``task.intent`` for skill inference.
        """
        params: dict = task.sub_task or {}

        # 1. Explicit skill routing
        if task.skills:
            skill_id = task.skills[0]
            if skill_id in self.skills:
                result = await self.invoke_skill(skill_id, params)
                result.setdefault("routed_by", "skills_list")
                result.setdefault("confidence", 0.85)
                return result

        # 2. Implicit routing from sub_task structure
        inferred = self._infer_skill_from_params(params)
        if inferred and inferred in self.skills:
            result = await self.invoke_skill(inferred, params)
            result.setdefault("routed_by", "param_inference")
            result.setdefault("confidence", 0.80)
            return result

        # 3. Intent-based routing
        intent_map = {
            "teach": "adaptive_tutoring",
            "diagnose": "knowledge_diagnosis",
            "exercise": "exercise_generation",
            "quiz": "exercise_generation",
            "learning_path": "learning_path_planning",
            "path": "learning_path_planning",
            "tutor": "adaptive_tutoring",
            "explain": "adaptive_tutoring",
            "teaching": "adaptive_tutoring",
        }
        mapped_skill = intent_map.get(task.intent)
        if mapped_skill and mapped_skill in self.skills:
            result = await self.invoke_skill(mapped_skill, params)
            result.setdefault("routed_by", "intent_map")
            result.setdefault("confidence", 0.75)
            return result

        # 4. Default: use LLM to handle the task generically
        return await self._handle_generic(task, params)

    def _infer_skill_from_params(self, params: dict) -> str | None:
        """Infer which skill should handle the task based on parameter structure."""
        # Exercise generation: has topic + difficulty
        if "topic" in params and "difficulty" in params:
            return "exercise_generation"

        # Knowledge diagnosis: has student_id + wants profile/gap
        if "student_id" in params:
            if params.get("action") in ("diagnose", "profile", "gap_analysis",
                                         "assess", "evaluate"):
                return "knowledge_diagnosis"
            if "goal" in params:
                return "learning_path_planning"
            if "path_id" in params or "learning_path" in params:
                return "learning_path_planning"
            if "question" in params or "concept" in params:
                return "adaptive_tutoring"

        # Adaptive tutoring: has topic/concept + level
        if ("concept" in params or "question" in params) and "level" in params:
            return "adaptive_tutoring"

        # Learning path planning: has goal
        if "goal" in params and "student_id" in params:
            return "learning_path_planning"

        return None

    async def _handle_generic(
        self, task: TaskEnvelope, params: dict
    ) -> dict:
        """Handle tasks that don't match any specific skill using the LLM."""
        messages = [
            {
                "role": "system",
                "content": (
                    "你是一位教育专家。请根据以下任务请求，提供有帮助的教学指导。"
                    "如果你需要更多信息来完成这个任务，请在回复中指出。"
                ),
            },
            {
                "role": "user",
                "content": (
                    f"任务意图：{task.intent}\n"
                    f"任务参数：{json.dumps(params, ensure_ascii=False)}\n"
                    f"可用技能：{list(self.skills.keys())}\n\n"
                    f"请提供你的专业分析和建议。"
                ),
            },
        ]
        try:
            response = await self.client.chat.completions.create(
                model=settings.deepseek_chat_model,
                messages=messages,
                temperature=0.6,
                max_tokens=800,
            )
            return {
                "agent": self.agent_name,
                "intent": task.intent,
                "routed_by": "generic_llm",
                "response": response.choices[0].message.content,
                "available_skills": list(self.skills.keys()),
                "confidence": 0.60,
            }
        except Exception as exc:
            return {
                "agent": self.agent_name,
                "intent": task.intent,
                "routed_by": "generic_fallback",
                "error": str(exc),
                "available_skills": list(self.skills.keys()),
                "suggestion": (
                    "请明确指定一个技能：knowledge_diagnosis, "
                    "adaptive_tutoring, exercise_generation, "
                    "learning_path_planning"
                ),
                "confidence": 0.30,
            }

    # ------------------------------------------------------------------
    # Skill: Knowledge Diagnosis
    # ------------------------------------------------------------------

    async def _skill_knowledge_diagnosis(self, params: dict) -> dict:
        """Full knowledge diagnosis pipeline.

        Expected params:
            - student_id (int)
            - subject_id (int)
            - topic (str, optional)
            - action (str, optional): "assess", "gap", "profile", or "full"
        """
        student_id = params.get("student_id")
        subject_id = params.get("subject_id")
        topic = params.get("topic", "")
        action = params.get("action", "full")

        if student_id is None or subject_id is None:
            return {
                "error": "student_id and subject_id are required for knowledge diagnosis",
                "confidence": 0.0,
            }

        student_id = int(student_id)
        subject_id = int(subject_id)

        if action == "assess":
            level = await self.diagnoser.assess_level(
                student_id, subject_id, topic
            )
            return {"action": "assess", **level, "confidence": 0.85}

        if action == "gap":
            gaps = await self.diagnoser.gap_analysis(
                student_id, subject_id
            )
            return {
                "action": "gap",
                "student_id": student_id,
                "subject_id": subject_id,
                "gaps": gaps,
                "gap_count": len(gaps),
                "confidence": 0.80,
            }

        # "profile" or "full" -- comprehensive profile
        profile = await self.diagnoser.generate_profile(
            student_id, subject_id
        )
        return {
            "action": "profile",
            **profile,
            "confidence": 0.82,
        }

    # ------------------------------------------------------------------
    # Skill: Adaptive Tutoring
    # ------------------------------------------------------------------

    async def _skill_adaptive_tutoring(self, params: dict) -> dict:
        """Adaptive tutoring: adjust difficulty, select content, control pace.

        Expected params:
            - concept / question (str): what to teach/answer
            - student_level (int): 1-5
            - correct_rate (float, optional): for depth adjustment
            - current_depth (int, optional): for depth adjustment
            - response_time_ms (int, optional): for pace control
            - engagement_score (float, optional): for pace control
            - style (str, optional): teaching style
            - student_profile (dict, optional): for content selection
            - action (str, optional): "explain", "answer", "adjust", "content", "pace"
        """
        action = params.get("action", "explain")

        if action == "adjust":
            correct_rate = float(params.get("correct_rate", 0.5))
            current_depth = int(params.get("current_depth", 3))
            new_depth = await self.tutor.adjust_depth(correct_rate, current_depth)
            return {
                "action": "adjust",
                "previous_depth": current_depth,
                "new_depth": new_depth,
                "correct_rate": correct_rate,
                "confidence": 0.95,
            }

        if action == "content":
            topic = params.get("topic") or params.get("concept") or params.get("user_input", "")
            depth = int(params.get("depth", 3))
            student_profile = params.get("student_profile", {})
            content = await self.tutor.select_content(topic, depth, student_profile)
            return {
                "action": "content",
                "topic": topic,
                "depth": depth,
                "content": content,
                "confidence": 0.75,
            }

        if action == "pace":
            response_time_ms = int(params.get("response_time_ms", 5000))
            engagement_score = float(params.get("engagement_score", 0.6))
            pace = await self.tutor.pace_control(response_time_ms, engagement_score)
            return {
                "action": "pace",
                "response_time_ms": response_time_ms,
                "engagement_score": engagement_score,
                "pace_strategy": pace,
                "confidence": 0.90,
            }

        if action == "answer":
            question = params.get("question") or params.get("concept") or params.get("user_input", "")
            student_level = int(params.get("student_level", 2))
            context = params.get("context", None)
            answer = await self.tutor.answer_question(question, student_level, context)
            return {
                "action": "answer",
                "question": question,
                **answer,
                "confidence": 0.78,
            }

        # Default: explain a concept
        concept = params.get("concept") or params.get("question") or ""
        # If no explicit concept, extract from user input
        if not concept:
            user_msg = params.get("user_input") or params.get("user_message") or ""
            if user_msg:
                concept = user_msg  # Pass full user input for the LLM to interpret
        student_level = int(params.get("student_level", 2))
        style = params.get("style", "conversational")
        explanation = await self.tutor.explain_concept(concept, student_level, style)
        return {
            "action": "explain",
            "concept": concept,
            "student_level": student_level,
            "style": style,
            "explanation": explanation,
            "confidence": 0.76,
        }

    # ------------------------------------------------------------------
    # Skill: Exercise Generation
    # ------------------------------------------------------------------

    async def _skill_exercise_generation(self, params: dict) -> dict:
        """Generate exercises with auto-grading and hints.

        Expected params:
            - topic (str)
            - difficulty (int): 1-5
            - count (int, optional): default 3
            - action (str, optional): "generate", "grade", "hint", "batch"
            - question (str, optional): for grading/hinting
            - student_answer (str, optional): for grading/hinting
            - rubric (str, optional): for grading
            - hint_level (int, optional): 1-3 for hint generation
            - topics (list[str], optional): for batch generation
        """
        action = params.get("action", "generate")

        if action == "generate":
            topic = params.get("topic", "")
            difficulty = int(params.get("difficulty", 3))
            count = int(params.get("count", 3))
            exercises = await self.exercise_gen.generate(topic, difficulty, count)
            return {
                "action": "generate",
                "topic": topic,
                "difficulty": difficulty,
                "count": len(exercises),
                "exercises": exercises,
                "confidence": 0.78,
            }

        if action == "grade":
            question = params.get("question", "")
            student_answer = params.get("student_answer", "")
            rubric = params.get("rubric", "")
            grading = await self.exercise_gen.auto_grade(
                question, student_answer, rubric
            )
            return {
                "action": "grade",
                **grading,
                "confidence": 0.72,
            }

        if action == "hint":
            question = params.get("question", "")
            student_answer = params.get("student_answer", "")
            hint_level = int(params.get("hint_level", 1))
            hint = await self.exercise_gen.generate_hint(
                question, student_answer, hint_level
            )
            return {
                "action": "hint",
                "question": question,
                "hint_level": hint_level,
                "hint": hint,
                "confidence": 0.74,
            }

        if action == "batch":
            topics: list[str] = params.get("topics", [])
            difficulty = int(params.get("difficulty", 3))
            count_per = int(params.get("count_per_topic", 2))
            exercises = await self.exercise_gen.batch_generate(
                topics, difficulty, count_per
            )
            return {
                "action": "batch",
                "topics": topics,
                "difficulty": difficulty,
                "total_count": len(exercises),
                "exercises": exercises,
                "confidence": 0.76,
            }

        # Default: generate
        return await self._skill_exercise_generation(
            {**params, "action": "generate"}
        )

    # ------------------------------------------------------------------
    # Skill: Learning Path Planning
    # ------------------------------------------------------------------

    async def _skill_learning_path_planning(self, params: dict) -> dict:
        """Plan personalized learning path with milestones.

        Expected params:
            - student_id (int)
            - subject_id (int)
            - goal (str)
            - action (str, optional): "plan", "update", "adapt"
            - path_id (int, optional): for update/adapt
            - node_id (str, optional): for update
            - status (str, optional): for update ("active"/"completed"/"paused")
            - performance_data (dict, optional): for adapt
        """
        action = params.get("action", "plan")

        if action == "plan":
            student_id = int(params.get("student_id", 0))
            subject_id = int(params.get("subject_id", 0))
            goal = params.get("goal", "")

            if not student_id or not subject_id or not goal:
                return {
                    "error": "student_id, subject_id, and goal are required for path planning",
                    "confidence": 0.0,
                }

            plan = await self.path_planner.plan_path(
                student_id, subject_id, goal
            )
            return {
                "action": "plan",
                **plan,
                "confidence": 0.80,
            }

        if action == "update":
            path_id = int(params.get("path_id", 0))
            node_id = params.get("node_id", "")
            status = params.get("status", "active")

            if not path_id or not node_id:
                return {
                    "error": "path_id and node_id are required for milestone update",
                    "confidence": 0.0,
                }

            await self.path_planner.update_milestone(path_id, node_id, status)
            return {
                "action": "update",
                "path_id": path_id,
                "node_id": node_id,
                "status": status,
                "confidence": 0.95,
            }

        if action == "adapt":
            student_id = int(params.get("student_id", 0))
            performance_data = params.get("performance_data", {})

            if not student_id or not performance_data:
                return {
                    "error": "student_id and performance_data are required for path adaptation",
                    "confidence": 0.0,
                }

            adapted = await self.path_planner.adapt_path(
                student_id, performance_data
            )
            return {
                "action": "adapt",
                **adapted,
                "confidence": 0.78,
            }

        # Default: plan
        return await self._skill_learning_path_planning(
            {**params, "action": "plan"}
        )

    # ------------------------------------------------------------------
    # LLM Teaching Helper
    # ------------------------------------------------------------------

    async def _llm_teach(
        self, messages: list[dict], tools: list[dict] | None = None
    ) -> dict:
        """Call DeepSeek with a teaching-context system prompt.

        This is a lower-level helper that wraps the LLM call with proper
        teaching system instructions and optional function-calling tools.

        Args:
            messages: The conversation messages.
            tools: Optional list of tool definitions for function calling.

        Returns:
            A dict with the LLM response content and metadata.
        """
        system_prompt = (
            "你是一位经验丰富、耐心细致的 AI 教师，名叫「智教」。\n"
            "你擅长：\n"
            "- 因材施教，根据学生水平调整讲解深度\n"
            "- 使用类比和实际例子帮助学生理解抽象概念\n"
            "- 通过提问引导学生主动思考\n"
            "- 准确诊断学生的知识薄弱点\n"
            "- 设计科学合理的学习路径\n\n"
            "教学原则：\n"
            "1. 先了解学生当前水平再讲解\n"
            "2. 每次只聚焦一个核心概念\n"
            "3. 鼓励学生提问和表达\n"
            "4. 及时给予正向反馈\n"
            "5. 用简单的话说清楚复杂的事"
        )

        full_messages = [
            {"role": "system", "content": system_prompt},
            *messages,
        ]

        kwargs: dict[str, Any] = {
            "model": settings.deepseek_chat_model,
            "messages": full_messages,
            "temperature": 0.7,
            "max_tokens": 2000,
        }

        if tools:
            # Convert tools to OpenAI function-calling format if needed
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"

        try:
            response = await self.client.chat.completions.create(**kwargs)

            choice = response.choices[0]
            result: dict = {
                "content": choice.message.content,
                "role": choice.message.role,
                "finish_reason": choice.finish_reason,
                "model": response.model,
            }

            # Include tool calls if present
            if choice.message.tool_calls:
                result["tool_calls"] = [
                    {
                        "id": tc.id,
                        "type": tc.type,
                        "name": tc.function.name,
                        "arguments": tc.function.arguments,
                    }
                    for tc in choice.message.tool_calls
                ]

            # Token usage
            if response.usage:
                result["token_usage"] = {
                    "prompt_tokens": response.usage.prompt_tokens,
                    "completion_tokens": response.usage.completion_tokens,
                    "total_tokens": response.usage.total_tokens,
                }

            return result

        except Exception as exc:
            return {
                "content": None,
                "error": str(exc),
                "finish_reason": "error",
            }
