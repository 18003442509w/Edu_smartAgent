"""Progressive Disclosure Engine — 5-layer context injection.

Decides which context layers to inject into the LLM prompt based on task
changes, then builds the complete prompt by assembling layers in order:
    L0: System prompt (agent persona + rules)
    L1: Task context (current task + plan)
    L2: Snapshot (recent session state)
    L3: Tool results (latest tool call outputs)
    L4: User interaction (current message + conversation history)
"""

import hashlib
import json
from typing import Any

from app.context.context_budget import ContextBudget
from app.context.context_retriever import ContextRetriever


class DisclosureEngine:
    """Orchestrates progressive disclosure of context across 5 layers.

    On task changes, evaluates which layers need refreshing and builds an
    optimized prompt that stays within the token budget.
    """

    def __init__(
        self,
        budget: ContextBudget,
        retriever: ContextRetriever,
    ) -> None:
        self._budget = budget
        self._retriever = retriever

        # Cache layer hashes for change detection
        self._layer_hashes: dict[str, str] = {}

        # Store last built context per session
        self._last_context: dict[str, dict] = {}

    # ------------------------------------------------------------------
    # Main context builder
    # ------------------------------------------------------------------
    async def build_context(
        self,
        task: dict,
        agent_id: str,
        session_id: str,
    ) -> dict:
        """Build the complete progressive-disclosure context for a given task.

        Args:
            task: task dict with at least {task_id, intent, ...}
            agent_id: the agent being prompted
            session_id: current session identifier

        Returns:
            {
                "layers": {"L0_system": "...", "L1_task": "...", ...},
                "full_prompt": "concatenated prompt string",
                "usage": {...budget report...},
                "changed_layers": [list of layer keys that were refreshed],
            }
        """
        previous = self._last_context.get(session_id, {})
        changed_layers: list[str] = []

        # Determine what needs refreshing
        needs_refresh = self._compute_refresh_mask(task, previous.get("task", {}))

        # Build each layer
        layers: dict[str, str] = {}

        # L0: System prompt — refresh only on agent change or first call
        if needs_refresh.get("L0_system", True):
            layers["L0_system"] = await self.inject_system_prompt(agent_id)
            changed_layers.append("L0_system")
        else:
            layers["L0_system"] = previous.get("layers", {}).get("L0_system", "")

        # L1: Task context
        if needs_refresh.get("L1_task", True):
            layers["L1_task"] = await self.inject_task_context(task)
            changed_layers.append("L1_task")
        else:
            layers["L1_task"] = previous.get("layers", {}).get("L1_task", "")

        # L2: Snapshot
        if needs_refresh.get("L2_snapshot", True):
            layers["L2_snapshot"] = await self.inject_snapshot(task, session_id)
            changed_layers.append("L2_snapshot")
        else:
            layers["L2_snapshot"] = previous.get("layers", {}).get("L2_snapshot", "")

        # L3: Tool results (always refreshed if tool calls were made)
        if needs_refresh.get("L3_tool_results", True):
            tool_calls = task.get("tool_calls", [])
            layers["L3_tool_results"] = await self.inject_tool_results(tool_calls)
            if tool_calls:
                changed_layers.append("L3_tool_results")
        else:
            layers["L3_tool_results"] = previous.get("layers", {}).get("L3_tool_results", "")

        # L4: User interaction
        if needs_refresh.get("L4_user_interaction", True):
            user_message = task.get("user_message", "")
            history = task.get("history", [])
            layers["L4_user_interaction"] = await self.inject_user_interaction(
                user_message, history
            )
            changed_layers.append("L4_user_interaction")
        else:
            layers["L4_user_interaction"] = previous.get("layers", {}).get("L4_user_interaction", "")

        # Apply token budget — trim if over
        layers = self._apply_budget(layers)

        # Concatenate full prompt
        full_prompt = self._assemble_prompt(layers)

        # Cache for next call
        self._last_context[session_id] = {
            "task": task,
            "layers": layers,
            "full_prompt": full_prompt,
        }

        # Compute layer hashes for next round
        for key, text in layers.items():
            self._layer_hashes[key] = hashlib.md5(
                text.encode("utf-8")
            ).hexdigest()

        return {
            "layers": layers,
            "full_prompt": full_prompt,
            "usage": self._budget.get_usage_report(),
            "changed_layers": changed_layers,
        }

    # ------------------------------------------------------------------
    # Layer injectors
    # ------------------------------------------------------------------
    async def inject_system_prompt(self, agent_id: str) -> str:
        """Build the L0 system prompt for an agent.

        Includes agent persona, behavioral rules, and output format.
        Truncated to the L0 budget cap.
        """
        l0_budget = self._budget.get_layer_cap("L0_system")

        system_prompts = {
            "math_agent": (
                "你是一个专业的数学教育智能体。\n"
                "职责：解答数学问题，讲解数学概念，设计练习题，评估学生数学能力。\n"
                "规则：\n"
                "1. 提供清晰、逐步的解题过程\n"
                "2. 使用合适的难度等级进行教学\n"
                "3. 当学生犯错时，分析错误原因并提供纠正\n"
                "4. 引用知识点图谱中的相关概念\n"
                "5. 不得回答与数学无关的问题\n"
            ),
            "physics_agent": (
                "你是一个专业的物理教育智能体。\n"
                "职责：解答物理问题，讲解物理概念，设计实验，评估学生物理能力。\n"
                "规则：\n"
                "1. 提供详细的物理原理推导\n"
                "2. 结合实际生活现象帮助理解\n"
                "3. 注意单位换算和计算准确性\n"
                "4. 引用知识点图谱中的相关概念\n"
                "5. 不得回答与物理无关的问题\n"
            ),
            "language_agent": (
                "你是一个专业的语文教育智能体。\n"
                "职责：批改作文，讲解阅读理解，教授写作技巧，评估语文能力。\n"
                "规则：\n"
                "1. 提供具体的修改建议而非笼统评价\n"
                "2. 结合文章结构和修辞手法进行点评\n"
                "3. 分级标注问题严重程度\n"
                "4. 鼓励学生，激发写作兴趣\n"
                "5. 不得回答与语文无关的问题\n"
            ),
            "english_agent": (
                "你是一个专业的英语教育智能体。\n"
                "职责：辅导英语学习，批改英语写作，练习口语，评估英语能力。\n"
                "规则：\n"
                "1. 根据学生水平调整语言难度\n"
                "2. 提供发音和语法纠正\n"
                "3. 使用目标语言进行大部分交流\n"
                "4. 引用知识点图谱中的相关概念\n"
                "5. 不得回答与英语无关的问题\n"
            ),
            "orchestrator": (
                "你是一个教育系统的协调智能体。\n"
                "职责：分析用户意图，分解任务，调度专业智能体，合并结果。\n"
                "规则：\n"
                "1. 准确识别用户学科需求\n"
                "2. 生成最优的任务分解DAG\n"
                "3. 监控子任务执行状态\n"
                "4. 智能合并多个智能体的输出\n"
                "5. 处理智能体之间的冲突\n"
            ),
            "general_assistant": (
                "你是一个通用教育助手智能体。\n"
                "职责：处理多学科综合问题，提供学习建议，引导用户找到合适的帮助。\n"
                "规则：\n"
                "1. 对无法回答的问题，引导到合适的专业智能体\n"
                "2. 提供学习方法和技巧建议\n"
                "3. 保持友好和鼓励的态度\n"
                "4. 引用可用的知识库资源\n"
            ),
        }

        prompt = system_prompts.get(
            agent_id,
            f"你是一个教育智能体 ({agent_id})。请根据你的职责提供专业的教学服务。",
        )

        # Trim to budget
        max_chars = l0_budget * 3  # ~3 chars per token
        if len(prompt) > max_chars:
            prompt = prompt[: max_chars - 3] + "..."

        self._budget.consume("L0_system", self._budget.estimate_tokens(prompt))
        return prompt

    async def inject_task_context(self, task: dict) -> str:
        """Build the L1 task context describing the current task and plan."""
        l1_budget = self._budget.get_layer_cap("L1_task")

        parts: list[str] = []

        intent = task.get("intent", "unknown")
        task_id = task.get("task_id", "unknown")
        parts.append(f"当前任务ID: {task_id}")
        parts.append(f"用户意图: {intent}")

        # Task plan / DAG
        dag = task.get("dag", task.get("plan", []))
        if dag:
            parts.append("任务计划:")
            if isinstance(dag, list):
                for i, node in enumerate(dag[:10]):
                    node_name = node.get("name", node.get("id", f"step_{i}"))
                    node_status = node.get("status", "pending")
                    parts.append(f"  {i + 1}. {node_name} [{node_status}]")
            elif isinstance(dag, dict):
                parts.append(json.dumps(dag, ensure_ascii=False, indent=2))

        # Current step
        current_step = task.get("current_step", task.get("step"))
        if current_step:
            parts.append(f"当前步骤: {current_step}")

        # Learning context
        subject = task.get("subject", "")
        grade = task.get("grade_level", "")
        if subject:
            parts.append(f"学科: {subject}")
        if grade:
            parts.append(f"年级: {grade}")

        prompt = "\n".join(parts)

        # Trim
        max_chars = l1_budget * 3
        if len(prompt) > max_chars:
            prompt = prompt[: max_chars - 3] + "..."

        self._budget.consume("L1_task", self._budget.estimate_tokens(prompt))
        return prompt

    async def inject_snapshot(
        self, task: dict, session_id: str
    ) -> str:
        """Build L2 snapshot: recent session state from working memory."""
        l2_budget = self._budget.get_layer_cap("L2_snapshot")

        user_id = task.get("user_id", 0)

        # Retrieve relevant context from working memory
        working_items = await self._retriever.retrieve_from_working(
            task, session_id
        )

        parts: list[str] = []
        parts.append("--- 会话快照 ---")

        if working_items:
            parts.append("近期任务状态:")
            for item in working_items[:5]:
                item_str = json.dumps(item, ensure_ascii=False, default=str)
                parts.append(f"  - {item_str[:200]}")

        # Add short-term memory context
        if user_id:
            st_items = await self._retriever.retrieve_from_short_term(
                task, user_id
            )
            if st_items:
                parts.append("近期学习记录:")
                for item in st_items[:3]:
                    parts.append(
                        f"  - {json.dumps(item, ensure_ascii=False, default=str)[:200]}"
                    )

        prompt = "\n".join(parts)

        max_chars = l2_budget * 3
        if len(prompt) > max_chars:
            prompt = prompt[: max_chars - 3] + "..."

        self._budget.consume("L2_snapshot", self._budget.estimate_tokens(prompt))
        return prompt

    async def inject_tool_results(
        self, tool_calls: list[dict]
    ) -> str:
        """Build L3 context: results from recently executed tool calls."""
        l3_budget = self._budget.get_layer_cap("L3_tool_results")

        if not tool_calls:
            self._budget.consume("L3_tool_results", 0)
            return ""

        parts: list[str] = ["--- 工具调用结果 ---"]
        total_chars = len(parts[0])

        for i, call in enumerate(tool_calls):
            tool_name = call.get("tool_name", call.get("name", "unknown"))
            result = call.get("result", {})

            # Summarize result to save tokens
            result_str = json.dumps(result, ensure_ascii=False, default=str)
            if len(result_str) > 300:
                result_str = result_str[:297] + "..."

            line = f"[{i + 1}] {tool_name}: {result_str}"
            total_chars += len(line)

            # Check budget
            if total_chars > l3_budget * 3:
                parts.append(f"... ({len(tool_calls) - i} more results trimmed)")
                break

            parts.append(line)

        prompt = "\n".join(parts)
        self._budget.consume(
            "L3_tool_results", self._budget.estimate_tokens(prompt)
        )
        return prompt

    async def inject_user_interaction(
        self,
        user_message: str,
        history: list,
    ) -> str:
        """Build L4 context: the current user message and conversation history."""
        l4_budget = self._budget.get_layer_cap("L4_user_interaction")

        parts: list[str] = []

        # Recent history
        if history:
            parts.append("--- 对话历史 ---")
            for msg in history[-6:]:  # last 6 messages
                role = msg.get("role", "unknown")
                content = str(msg.get("content", ""))[:200]
                parts.append(f"[{role}]: {content}")

        # Current message
        parts.append("--- 当前用户消息 ---")
        parts.append(user_message if user_message else "")

        prompt = "\n".join(parts)

        max_chars = l4_budget * 3
        if len(prompt) > max_chars:
            # Keep the current message intact, trim history
            current_part = parts[-2] + "\n" + parts[-1] if len(parts) >= 2 else parts[-1]
            history_part = "\n".join(parts[:-2]) if len(parts) > 2 else ""
            available = max_chars - len(current_part)
            if available > 0 and history_part:
                history_part = history_part[:available]
                prompt = history_part + "\n" + current_part
            else:
                prompt = current_part[:max_chars]

        self._budget.consume(
            "L4_user_interaction", self._budget.estimate_tokens(prompt)
        )
        return prompt

    # ------------------------------------------------------------------
    # Refresh decision
    # ------------------------------------------------------------------
    def should_refresh_layer(
        self,
        layer: str,
        current_task: dict,
        previous_task: dict,
    ) -> bool:
        """Check if a layer needs refreshing based on task changes."""
        # Always refresh on first call (no previous task)
        if not previous_task:
            return True

        if layer == "L0_system":
            # Refresh if agent changed
            return current_task.get("agent_id") != previous_task.get("agent_id")

        elif layer == "L1_task":
            # Refresh if task intent or plan changed
            return (
                current_task.get("intent") != previous_task.get("intent")
                or current_task.get("task_id") != previous_task.get("task_id")
            )

        elif layer == "L2_snapshot":
            # Refresh every N turns (or when session state changes significantly)
            return current_task.get("step_count", 0) % 3 == 0

        elif layer == "L3_tool_results":
            # Refresh whenever new tool calls were made
            return bool(current_task.get("tool_calls"))

        elif layer == "L4_user_interaction":
            # Always refresh — user message is new each turn
            return True

        return True

    def _compute_refresh_mask(
        self, current_task: dict, previous_task: dict
    ) -> dict[str, bool]:
        """Compute which layers need refreshing."""
        mask: dict[str, bool] = {}
        for layer in [
            "L0_system",
            "L1_task",
            "L2_snapshot",
            "L3_tool_results",
            "L4_user_interaction",
        ]:
            mask[layer] = self.should_refresh_layer(
                layer, current_task, previous_task
            )
        return mask

    # ------------------------------------------------------------------
    # Assembly + budget enforcement
    # ------------------------------------------------------------------
    def _assemble_prompt(self, layers: dict[str, str]) -> str:
        """Concatenate layers in order into a single prompt string."""
        order = [
            "L0_system",
            "L1_task",
            "L2_snapshot",
            "L3_tool_results",
            "L4_user_interaction",
        ]
        parts: list[str] = []
        for key in order:
            text = layers.get(key, "")
            if text.strip():
                parts.append(text)
        return "\n\n".join(parts)

    def _apply_budget(self, layers: dict[str, str]) -> dict[str, str]:
        """Enforce token budget by trimming layers that exceed their cap.

        Trim order: L3 first (least critical), then L2, L1, L4, L0 (most critical).
        """
        trim_order = [
            "L3_tool_results",
            "L2_snapshot",
            "L1_task",
            "L4_user_interaction",
            "L0_system",
        ]

        result = dict(layers)
        for layer in trim_order:
            text = result.get(layer, "")
            if not text:
                continue
            budget = self._budget.allocate(layer)
            estimated = self._budget.estimate_tokens(text)
            if estimated > budget and budget > 0:
                max_chars = budget * 3
                result[layer] = text[:max_chars] + "\n[context trimmed]"

        return result

    # ------------------------------------------------------------------
    # Management
    # ------------------------------------------------------------------
    def reset_session(self, session_id: str) -> None:
        """Clear cached context for a session."""
        self._last_context.pop(session_id, None)

    def reset_all(self) -> None:
        """Clear all session caches."""
        self._last_context.clear()
        self._layer_hashes.clear()
        self._budget.reset()
