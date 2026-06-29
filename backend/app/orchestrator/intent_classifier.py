"""Intent Classifier — DeepSeek-powered intent classification with keyword fallback.

Classification Paths (in priority order):
  1. DeepSeek function-calling with a structured classification schema.
  2. Keyword-pattern matching when the LLM call fails, times out, or returns
     a response that cannot be parsed.

Decomposition:
  Compound / multi-step user requests are broken into sub-intents with
  dependencies by the LLM (fallback: splitting on delimiters like "然后", "and").

Template Matching:
  Historical DAG templates are looked up from ``ShortTermMemory`` using
  pgvector cosine-similarity on the embedding of the user input.
"""

import json
import re
import logging
from typing import Optional

from openai import AsyncOpenAI

from app.core.config import settings
from app.memory.short_term import ShortTermMemory

logger = logging.getLogger(__name__)


class IntentClassifier:
    """Classify natural-language user input into top-level educational intents.

    Primary path: DeepSeek function-calling with a classification schema.
    Fallback path: keyword-pattern matching.

    The seven top-level intents mirror the domain agents in the system:

    ===============  ====================================================
    Intent           Typical user goals
    ===============  ====================================================
    teaching         Learn a concept, practise exercises, ask a teacher
    notetaking       Record, organise, summarise, or format notes
    analytics        Analyse scores, trends, progress, weaknesses
    scores           Look up raw exam scores, rankings, report cards
    users            Manage user account, login, profile settings
    cross_domain     Multi-subject / cross-disciplinary requests
    chitchat         Greetings, thanks, small-talk, help requests
    ===============  ====================================================
    """

    TOP_LEVEL_INTENTS: list[str] = [
        "teaching",
        "notetaking",
        "analytics",
        "scores",
        "users",
        "cross_domain",
        "chitchat",
    ]

    # ------------------------------------------------------------------
    # Function-calling schemas (OpenAI-compatible tool definitions)
    # ------------------------------------------------------------------

    _CLASSIFY_FUNCTION: dict = {
        "name": "classify_intent",
        "description": (
            "Classify the user's educational request into one or more "
            "pre-defined intent categories.  Use 'cross_domain' when the "
            "request spans multiple subject areas.  Use 'chitchat' for "
            "greetings, thanks, or small-talk."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "intent": {
                    "type": "string",
                    "enum": TOP_LEVEL_INTENTS,
                    "description": "Primary intent of the user message",
                },
                "confidence": {
                    "type": "number",
                    "minimum": 0.0,
                    "maximum": 1.0,
                    "description": "Confidence score for the primary intent",
                },
                "sub_intents": {
                    "type": "array",
                    "description": (
                        "Secondary intents if the request is compound "
                        "(empty list for single-intent requests)."
                    ),
                    "items": {
                        "type": "object",
                        "properties": {
                            "intent": {
                                "type": "string",
                                "enum": TOP_LEVEL_INTENTS,
                            },
                            "description": {
                                "type": "string",
                                "description": "What the sub-intent is about",
                            },
                        },
                        "required": ["intent", "description"],
                    },
                },
            },
            "required": ["intent", "confidence", "sub_intents"],
        },
    }

    _DECOMPOSE_FUNCTION: dict = {
        "name": "decompose_intent",
        "description": (
            "Break a compound user request into a sequence of sub-intents "
            "with dependency relationships and execution priorities.  Each "
            "sub-intent represents one step the system must complete."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "sub_intents": {
                    "type": "array",
                    "description": (
                        "Ordered list of sub-intents.  For a simple "
                        "single-intent request return one element."
                    ),
                    "items": {
                        "type": "object",
                        "properties": {
                            "intent": {
                                "type": "string",
                                "enum": TOP_LEVEL_INTENTS,
                                "description": "The intent category",
                            },
                            "description": {
                                "type": "string",
                                "description": "Human-readable summary of this step",
                            },
                            "dependencies": {
                                "type": "array",
                                "items": {"type": "integer"},
                                "description": (
                                    "Zero-based indices of sub-intents that "
                                    "must complete before this one can start"
                                ),
                            },
                            "priority": {
                                "type": "integer",
                                "minimum": 1,
                                "maximum": 5,
                                "description": "1 = highest priority, 5 = lowest",
                            },
                        },
                        "required": [
                            "intent",
                            "description",
                            "dependencies",
                            "priority",
                        ],
                    },
                },
            },
            "required": ["sub_intents"],
        },
    }

    # ------------------------------------------------------------------
    # Keyword fallback patterns
    # ------------------------------------------------------------------

    _DEFAULT_KEYWORD_PATTERNS: dict[str, list[str]] = {
        "teaching": [
            "讲解", "学习", "教我", "练习", "做题", "知识点", "题目",
            "课程", "上课", "老师", "learn", "teach", "exercise", "lesson",
        ],
        "notetaking": [
            "笔记", "记录", "整理", "总结", "归纳", "标注",
            "知识点提取", "格式化", "note", "summary", "organize",
        ],
        "analytics": [
            "分析", "报告", "成绩", "趋势", "弱点", "进步", "对比",
            "统计", "analytics", "report", "progress", "trend",
        ],
        "scores": [
            "分数", "考试", "成绩单", "排名", "得分", "及格", "满分",
            "score", "exam", "grade", "rank",
        ],
        "users": [
            "用户", "登录", "注册", "个人信息", "设置", "密码",
            "profile", "login", "register", "account",
        ],
        "cross_domain": [
            "综合", "全部", "所有学科", "跨学科", "多科目",
            "all subjects", "comprehensive",
        ],
        "chitchat": [
            "你好", "谢谢", "再见", "帮助",
            "hello", "hi", "thanks", "help", "bye",
        ],
    }

    # Delimiters for fallback decomposition
    _DECOMPOSE_DELIMITERS: list[str] = [
        "然后", "同时", "还有", "并且", "接着",
        " and ", " then ", " also ", " furthermore ", " moreover ",
        "，", "；", ",", ";",
    ]

    # ------------------------------------------------------------------
    # Initialisation
    # ------------------------------------------------------------------

    def __init__(self) -> None:
        # Normalise the base URL: the OpenAI SDK expects a trailing /v1.
        base_url = settings.deepseek_base_url.rstrip("/")
        if not base_url.endswith("/v1"):
            base_url += "/v1"

        self.client = AsyncOpenAI(
            api_key=settings.deepseek_api_key,
            base_url=base_url,
        )
        self.short_term_memory = ShortTermMemory()
        self._chat_model = settings.deepseek_chat_model
        self._embedding_model = settings.deepseek_embedding_model
        self._keyword_patterns = self._DEFAULT_KEYWORD_PATTERNS

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def classify(
        self, user_input: str, context: dict | None = None
    ) -> dict:
        """Classify user input into an educational intent.

        Tries DeepSeek function-calling first.  On any failure the keyword
        fallback is used, guaranteeing a result dict is always returned.

        The method also attempts to match a historical task template from
        ``ShortTermMemory`` via embedding similarity.

        Args:
            user_input: Raw natural-language text (Chinese or English).
            context: Optional conversation / session context dict.

        Returns:
            A dict with the following keys::

                {
                    "intent": str,              # Primary top-level intent
                    "confidence": float,        # [0.0, 1.0]
                    "sub_intents": list[dict],  # e.g. [{"intent": "...", "description": "..."}]
                    "matched_template_id": str | None,  # Historical DAG template intent
                    "method": str,              # "deepseek_fc" | "keyword_fallback"
                }
        """
        # -- Path 1: LLM classification ---------------------------------
        llm_result: Optional[dict] = None
        try:
            llm_result = await self._classify_via_llm(user_input, context)
        except Exception:
            logger.warning(
                "DeepSeek FC classification failed — falling back to keyword. "
                "Input: %.200s",
                user_input,
                exc_info=True,
            )

        # -- Path 2: Keyword fallback -----------------------------------
        if llm_result is not None:
            result = llm_result
            result["method"] = "deepseek_fc"
        else:
            result = self._keyword_classify(user_input)
            result["method"] = "keyword_fallback"

        # -- Template matching via embedding -----------------------------
        matched_template_id: Optional[str] = None
        try:
            embedding = await self.get_embedding(user_input)
            template = await self.match_template(embedding)
            if template:
                matched_template_id = template.get("intent")
        except Exception:
            logger.debug(
                "Template matching skipped — embedding call failed",
                exc_info=True,
            )

        result["matched_template_id"] = matched_template_id
        return result

    async def decompose_intent(self, user_input: str) -> list[dict]:
        """Split a potentially compound user request into sub-intents.

        Each returned dict has::

            {
                "intent": str,          # Top-level intent label
                "description": str,     # Human-readable sub-task summary
                "dependencies": list[int],  # Indices of prerequisite sub-intents
                "priority": int,        # 1 (highest) – 5 (lowest)
            }

        Falls back to delimiter-based splitting if the LLM call fails.

        Args:
            user_input: The full user request text.
        """
        try:
            return await self._decompose_via_llm(user_input)
        except Exception:
            logger.warning(
                "Decomposition via DeepSeek failed — using delimiter fallback. "
                "Input: %.200s",
                user_input,
                exc_info=True,
            )
            return self._decompose_by_delimiters(user_input)

    async def match_template(
        self, intent_embedding: list[float]
    ) -> Optional[dict]:
        """Look up a historical success template from ``ShortTermMemory``.

        Uses pgvector cosine-similarity (default threshold 0.7).

        Args:
            intent_embedding: Embedding vector from ``get_embedding()``.

        Returns:
            Template dict ``{intent, dag, success, use_count, similarity}``
            or ``None`` if nothing exceeds the threshold.
        """
        template = await self.short_term_memory.find_task_template(
            intent_embedding
        )
        if template:
            logger.debug(
                "Matched template intent='%s' similarity=%.3f use_count=%d",
                template.get("intent"),
                template.get("similarity", 0.0),
                template.get("use_count", 0),
            )
        return template

    async def get_embedding(self, text: str) -> list[float]:
        """Compute a text embedding via the DeepSeek embedding API.

        Truncates input to 8000 characters to stay within reasonable
        token limits for embedding models.

        Args:
            text: The text to embed.

        Returns:
            A list of floats representing the embedding vector.

        Raises:
            Exception: Propagates API errors to the caller (who should
                catch and handle gracefully).
        """
        # Truncate to avoid hitting token limits on the embedding model.
        # 8 000 chars ≈ 2 000–4 000 tokens depending on language.
        truncated = text[:8000] if len(text) > 8000 else text

        response = await self.client.embeddings.create(
            model=self._embedding_model,
            input=truncated,
        )
        return response.data[0].embedding

    # ------------------------------------------------------------------
    # Keyword fallback
    # ------------------------------------------------------------------

    def _keyword_classify(self, user_input: str) -> dict:
        """Keyword-based fallback classification.

        Counts keyword matches per intent (case-insensitive, supports
        both Chinese and English).  The intent with the highest match
        count wins.  Confidence is proportional to the match ratio and
        capped at 0.85 (since keyword matching is heuristic).

        Args:
            user_input: Raw user text.

        Returns:
            ``{intent, confidence, sub_intents}`` — always well-formed.
        """
        lowered = user_input.lower()
        scores: dict[str, int] = {}

        for intent, patterns in self._keyword_patterns.items():
            count = 0
            for pattern in patterns:
                # findall with escaped pattern counts all occurrences
                count += len(re.findall(re.escape(pattern.lower()), lowered))
            scores[intent] = count

        # Edge case: no keyword matched at all → default to chitchat
        if not scores or all(v == 0 for v in scores.values()):
            return {
                "intent": "chitchat",
                "confidence": 0.3,
                "sub_intents": [],
            }

        # Rank by match count descending
        ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        primary_intent, primary_count = ranked[0]

        # Confidence = (matches for primary) / (total matches), capped
        total_matches = sum(v for _, v in ranked)
        confidence = min(0.85, primary_count / max(total_matches, 1))

        # Sub-intents: other intents that also had keyword hits (max 3)
        sub_intents: list[dict] = []
        for intent, count in ranked[1:4]:
            if count > 0:
                sub_intents.append({
                    "intent": intent,
                    "description": f"Keyword match: {count} keyword hit(s)",
                })

        return {
            "intent": primary_intent,
            "confidence": round(confidence, 2),
            "sub_intents": sub_intents,
        }

    # ------------------------------------------------------------------
    # DeepSeek LLM helpers
    # ------------------------------------------------------------------

    async def _classify_via_llm(
        self, user_input: str, context: dict | None
    ) -> Optional[dict]:
        """Call DeepSeek with function-calling to classify intent.

        Returns ``None`` when the response cannot be parsed, which triggers
        the keyword fallback in :meth:`classify`.
        """
        messages: list[dict] = [
            {
                "role": "system",
                "content": (
                    "You are an intent classifier for a smart education "
                    "multi-agent system. Classify the user's message into "
                    "one of: teaching, notetaking, analytics, scores, "
                    "users, cross_domain, chitchat. Provide a confidence "
                    "score and any secondary sub-intents (empty list if "
                    "the request targets a single intent)."
                ),
            },
        ]

        # Inject recent session / conversation context if provided
        if context:
            context_blurb = json.dumps(context, ensure_ascii=False)
            messages.append({
                "role": "system",
                "content": (
                    f"Recent session context for this user: {context_blurb}"
                ),
            })

        messages.append({"role": "user", "content": user_input})

        response = await self.client.chat.completions.create(
            model=self._chat_model,
            messages=messages,
            tools=[{"type": "function", "function": self._CLASSIFY_FUNCTION}],
            tool_choice="auto",
            temperature=0.0,
            max_tokens=256,
        )

        # Extract the tool-call from the response
        choice = response.choices[0] if response.choices else None
        if choice is None:
            return None

        tool_calls = getattr(choice.message, "tool_calls", None) or []
        if not tool_calls:
            return None

        tool_call = tool_calls[0]
        if tool_call.function.name != "classify_intent":
            return None

        # Parse the JSON arguments
        try:
            args = json.loads(tool_call.function.arguments)
        except (json.JSONDecodeError, TypeError):
            return None

        # Validate and normalise the primary intent
        intent = args.get("intent", "chitchat")
        if intent not in self.TOP_LEVEL_INTENTS:
            intent = "chitchat"

        # Clamp confidence
        confidence = float(args.get("confidence", 0.5))
        confidence = max(0.0, min(1.0, confidence))

        sub_intents = args.get("sub_intents") or []
        # Normalise sub-intent intents
        for sub in sub_intents:
            if sub.get("intent") not in self.TOP_LEVEL_INTENTS:
                sub["intent"] = "chitchat"

        return {
            "intent": intent,
            "confidence": round(confidence, 2),
            "sub_intents": sub_intents,
        }

    async def _decompose_via_llm(self, user_input: str) -> list[dict]:
        """Use DeepSeek function-calling to decompose a compound request."""
        response = await self.client.chat.completions.create(
            model=self._chat_model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You decompose compound user requests in a smart "
                        "education system into sequential sub-intents. "
                        "Each sub-intent must have: intent (one of: "
                        "teaching, notetaking, analytics, scores, users, "
                        "cross_domain, chitchat), description, dependencies "
                        "(list of 0-based indices of prerequisite steps), "
                        "and priority (1=highest, 5=lowest). For a "
                        "single-intent request, return a list with one "
                        "element and empty dependencies."
                    ),
                },
                {"role": "user", "content": user_input},
            ],
            tools=[
                {"type": "function", "function": self._DECOMPOSE_FUNCTION}
            ],
            tool_choice="auto",
            temperature=0.0,
            max_tokens=1024,
        )

        choice = response.choices[0] if response.choices else None
        if choice is None:
            return self._decompose_by_delimiters(user_input)

        tool_calls = getattr(choice.message, "tool_calls", None) or []
        if not tool_calls:
            return self._decompose_by_delimiters(user_input)

        try:
            args = json.loads(tool_calls[0].function.arguments)
            raw_sub_intents = args.get("sub_intents", [])
        except (json.JSONDecodeError, TypeError):
            return self._decompose_by_delimiters(user_input)

        # Normalise each sub-intent
        result: list[dict] = []
        for item in raw_sub_intents:
            intent = item.get("intent", "chitchat")
            if intent not in self.TOP_LEVEL_INTENTS:
                intent = "chitchat"

            deps: list[int] = []
            raw_deps = item.get("dependencies") or []
            for d in raw_deps:
                try:
                    deps.append(int(d))
                except (ValueError, TypeError):
                    pass

            priority = item.get("priority", 3)
            try:
                priority = int(priority)
            except (ValueError, TypeError):
                priority = 3
            priority = max(1, min(5, priority))

            result.append({
                "intent": intent,
                "description": str(item.get("description", "")),
                "dependencies": deps,
                "priority": priority,
            })

        return result if result else self._decompose_by_delimiters(user_input)

    def _decompose_by_delimiters(self, user_input: str) -> list[dict]:
        """Fallback: split compound requests on common delimiters.

        Splits on Chinese/English conjunctive words and punctuation,
        then performs a quick keyword classification per segment.
        Sequential dependencies are inferred: later segments depend on
        the first segment.
        """
        # Build the split regex from delimiters
        escaped = [re.escape(d) for d in self._DECOMPOSE_DELIMITERS]
        pattern = "|".join(escaped)
        parts = re.split(pattern, user_input, flags=re.IGNORECASE)
        parts = [p.strip() for p in parts if p.strip()]

        if not parts:
            # Nothing to split — return a single default entry
            return [{
                "intent": "teaching",
                "description": user_input[:100] if user_input else "",
                "dependencies": [],
                "priority": 1,
            }]

        result: list[dict] = []
        for segment in parts:
            kw = self._keyword_classify(segment)
            result.append({
                "intent": kw["intent"],
                "description": segment[:100],
                "dependencies": [],
                "priority": 1,
            })

        # For multi-segment decompositions, make segments [1:] depend on
        # segment [0] (the "root") so the DAG has at least some structure.
        if len(result) > 1:
            for i in range(1, len(result)):
                if not result[i]["dependencies"]:
                    result[i]["dependencies"] = [0]
                result[i]["priority"] = min(i + 1, 5)

        return result
