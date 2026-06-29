#!/usr/bin/env python3
"""Educational Resource Search MCP Server.

Implements the MCP (Model Context Protocol) over stdio JSON-RPC 2.0.

Tools:
  - search_edu_resources  — search educational materials by query/subject/grade
  - get_lesson_plan       — retrieve pre-built lesson plans
  - get_exercise_bank     — retrieve exercise sets by topic/difficulty

Transport: stdio (read JSON-RPC requests from stdin, write responses to stdout).
"""

from __future__ import annotations

import json
import logging
import os
import sys
import uuid
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

# ── Logging: write to stderr to keep stdout clean for JSON-RPC ──────────────
logging.basicConfig(
    level=logging.INFO,
    format="[edu-search] %(levelname)s %(message)s",
    stream=sys.stderr,
)
logger = logging.getLogger("edu-search")


# ══════════════════════════════════════════════════════════════════════════════
# Fallback data (used when external APIs are unavailable)
# ══════════════════════════════════════════════════════════════════════════════

FALLBACK_RESOURCES = [
    {
        "id": "edu_001",
        "title": "三角函数基础讲义",
        "subject": "数学",
        "grade": "高一",
        "type": "lecture_note",
        "description": "涵盖任意角、弧度制、三角函数定义和基本公式的完整讲义，适合第一轮学习使用。",
        "tags": ["三角函数", "基础", "讲义"],
        "url": "https://resources.example.com/math/trigonometry_basics.pdf",
        "author": "王老师",
    },
    {
        "id": "edu_002",
        "title": "牛顿力学全解",
        "subject": "物理",
        "grade": "高一",
        "type": "video",
        "description": "牛顿三大定律详细讲解视频，包含动画演示和典型例题，共计12课时。",
        "tags": ["力学", "牛顿定律", "视频"],
        "url": "https://resources.example.com/physics/newton_mechanics.mp4",
        "author": "赵老师",
    },
    {
        "id": "edu_003",
        "title": "英语时态专项训练",
        "subject": "英语",
        "grade": "高一",
        "type": "exercise_set",
        "description": "8种核心英语时态的专项练习，包含讲解、例题和答案，共200题。",
        "tags": ["时态", "语法", "练习"],
        "url": "https://resources.example.com/english/tenses_exercise.pdf",
        "author": "张老师",
    },
    {
        "id": "edu_004",
        "title": "氧化还原反应实验指导",
        "subject": "化学",
        "grade": "高一",
        "type": "lab_guide",
        "description": "8个氧化还原反应实验的详细操作步骤、安全须知和现象记录表格。",
        "tags": ["氧化还原", "实验", "化学"],
        "url": "https://resources.example.com/chemistry/redox_lab.pdf",
        "author": "陈老师",
    },
    {
        "id": "edu_005",
        "title": "文言文阅读突破",
        "subject": "语文",
        "grade": "高一",
        "type": "exercise_set",
        "description": "高考必考120个文言实词、18个文言虚词的系统讲解与练习。",
        "tags": ["文言文", "实词", "虚词", "阅读"],
        "url": "https://resources.example.com/chinese/classical_chinese.pdf",
        "author": "李老师",
    },
    {
        "id": "edu_006",
        "title": "细胞生物学知识框架",
        "subject": "生物",
        "grade": "高一",
        "type": "concept_map",
        "description": "从细胞膜到细胞核的完整知识框架图，包含各结构的功能和相互关系。",
        "tags": ["细胞", "知识框架", "结构功能"],
        "url": "https://resources.example.com/biology/cell_structure.png",
        "author": "生物教研组",
    },
    {
        "id": "edu_007",
        "title": "中国近代史时间线",
        "subject": "历史",
        "grade": "高一",
        "type": "timeline",
        "description": "1840-1949年中国近代史重大事件的完整时间线，包含事件因果分析。",
        "tags": ["近代史", "时间线", "事件"],
        "url": "https://resources.example.com/history/modern_china_timeline.pdf",
        "author": "历史教研组",
    },
    {
        "id": "edu_008",
        "title": "世界气候类型分布图",
        "subject": "地理",
        "grade": "高一",
        "type": "infographic",
        "description": "全球13种气候类型的分布图、特点和成因分析的图表集。",
        "tags": ["气候", "地理分布", "成因"],
        "url": "https://resources.example.com/geography/climate_types.jpg",
        "author": "地理教研组",
    },
]

FALLBACK_LESSON_PLANS = {
    "lp_math_trig": {
        "id": "lp_math_trig",
        "title": "三角函数（第一课时）— 任意角与弧度制",
        "subject": "数学",
        "grade": "高一",
        "duration_minutes": 45,
        "objectives": ["理解任意角的概念", "掌握弧度制的定义与换算", "能进行角度与弧度的互化"],
        "materials": ["PPT课件", "练习题单", "GeoGebra演示文件"],
        "procedure": [
            "导入：生活中的旋转现象（5分钟）",
            "新授：任意角的定义与象限角（15分钟）",
            "探究：弧度制的引入与换算（15分钟）",
            "练习：角度弧度互化（8分钟）",
            "总结与作业布置（2分钟）",
        ],
        "assessment": "课堂练习5题 + 课后作业10题",
    },
    "lp_physics_newton": {
        "id": "lp_physics_newton",
        "title": "牛顿第一定律 — 惯性",
        "subject": "物理",
        "grade": "高一",
        "duration_minutes": 45,
        "objectives": ["理解惯性的概念", "掌握牛顿第一定律的内容", "能解释生活中的惯性现象"],
        "materials": ["PPT课件", "气垫导轨实验装置", "惯性演示视频"],
        "procedure": [
            "导入：坐公交车时的体验（3分钟）",
            "实验：气垫导轨演示匀速运动（10分钟）",
            "新授：牛顿第一定律（15分钟）",
            "应用：生活中的惯性现象分析（12分钟）",
            "总结与作业（5分钟）",
        ],
        "assessment": "现象解释题5道",
    },
}

FALLBACK_EXERCISES: Dict[str, list] = {
    "三角函数": [
        {"id": "ex_001", "question": "将300°化为弧度。", "answer": "5π/3", "difficulty": "basic", "topic": "角度弧度互化"},
        {"id": "ex_002", "question": "若sinθ = 3/5，且θ在第一象限，求cosθ。", "answer": "4/5", "difficulty": "basic", "topic": "同角三角函数"},
        {"id": "ex_003", "question": "化简：sin(180°+α) + cos(90°+α)。", "answer": "-sinα - sinα = -2sinα", "difficulty": "intermediate", "topic": "诱导公式"},
        {"id": "ex_004", "question": "求函数y = 2sin(2x + π/3)的周期和振幅。", "answer": "周期π，振幅2", "difficulty": "intermediate", "topic": "三角函数图像"},
        {"id": "ex_005", "question": "求证：sin²α + sin²(60°+α) + sin²(60°-α) = 3/2。", "answer": "使用三角恒等变换证明", "difficulty": "advanced", "topic": "三角恒等变换"},
    ],
    "牛顿力学": [
        {"id": "ex_006", "question": "质量为2kg的物体受到10N的力作用，求加速度。", "answer": "5 m/s²", "difficulty": "basic", "topic": "牛顿第二定律"},
        {"id": "ex_007", "question": "一辆汽车以20m/s的速度行驶，紧急刹车后滑行了25m停下。求刹车过程中的加速度。", "answer": "-8 m/s²", "difficulty": "intermediate", "topic": "匀变速运动"},
        {"id": "ex_008", "question": "两个质量分别为m和3m的物体用轻绳连接，在光滑地面上受拉力F。求加速度和绳的拉力。", "answer": "a=F/4m，T=3F/4", "difficulty": "advanced", "topic": "连接体问题"},
    ],
}


# ══════════════════════════════════════════════════════════════════════════════
# Tool implementations
# ══════════════════════════════════════════════════════════════════════════════

def search_edu_resources(
    query: str = "",
    subject: str = "",
    grade: str = "",
    resource_type: str = "",
    max_results: int = 10,
) -> Dict[str, Any]:
    """Search educational resources by query, subject, grade, and type.

    Args:
        query: Free-text search query.
        subject: Subject filter (e.g., 数学, 物理, 英语).
        grade: Grade filter (e.g., 高一, 高二).
        resource_type: Resource type (lecture_note, video, exercise_set, etc.).
        max_results: Maximum number of results to return (default 10).
    """
    logger.info(
        "search_edu_resources: query=%s subject=%s grade=%s type=%s",
        query, subject, grade, resource_type,
    )

    results = list(FALLBACK_RESOURCES)

    # Filter
    if subject:
        results = [r for r in results if subject in r.get("subject", "")]
    if grade:
        results = [r for r in results if grade in r.get("grade", "")]
    if resource_type:
        results = [r for r in results if r.get("type") == resource_type]
    if query:
        query_lower = query.lower()
        filtered = []
        for r in results:
            score = 0
            title = r.get("title", "").lower()
            desc = r.get("description", "").lower()
            tags = " ".join(r.get("tags", [])).lower()
            if query_lower in title:
                score += 10
            if query_lower in desc:
                score += 5
            if query_lower in tags:
                score += 3
            if score > 0:
                filtered.append((r, score))
        filtered.sort(key=lambda x: x[1], reverse=True)
        results = [r for r, _ in filtered]

    results = results[:max_results]

    return {
        "total": len(results),
        "resources": results,
    }


def get_lesson_plan(
    subject: str = "",
    topic: str = "",
    lesson_plan_id: str = "",
) -> Dict[str, Any]:
    """Retrieve a pre-built lesson plan.

    Args:
        subject: Subject filter (数学, 物理, etc.).
        topic: Topic keyword for searching matching lesson plans.
        lesson_plan_id: Specific lesson plan ID to retrieve.
    """
    logger.info(
        "get_lesson_plan: subject=%s topic=%s id=%s",
        subject, topic, lesson_plan_id,
    )

    if lesson_plan_id:
        plan = FALLBACK_LESSON_PLANS.get(lesson_plan_id)
        if plan:
            return {"found": True, "lesson_plan": plan}
        return {"found": False, "message": f"Lesson plan '{lesson_plan_id}' not found."}

    # Search by subject/topic
    results = list(FALLBACK_LESSON_PLANS.values())
    if subject:
        results = [p for p in results if subject in p.get("subject", "")]
    if topic:
        topic_lower = topic.lower()
        results = [
            p for p in results
            if topic_lower in p.get("title", "").lower()
            or topic_lower in " ".join(p.get("objectives", [])).lower()
        ]

    return {
        "total": len(results),
        "lesson_plans": results,
    }


def get_exercise_bank(
    topic: str = "",
    difficulty: str = "",
    count: int = 10,
) -> Dict[str, Any]:
    """Retrieve exercises from the exercise bank.

    Args:
        topic: Topic keyword (e.g., 三角函数, 牛顿力学).
        difficulty: Difficulty level (basic, intermediate, advanced).
        count: Maximum number of exercises to return.
    """
    logger.info(
        "get_exercise_bank: topic=%s difficulty=%s count=%d",
        topic, difficulty, count,
    )

    # Collect exercises from matching topics
    results = []
    for topic_name, exercises in FALLBACK_EXERCISES.items():
        if not topic or topic.lower() in topic_name.lower():
            results.extend(exercises)

    # Filter by difficulty
    if difficulty:
        results = [e for e in results if e.get("difficulty") == difficulty]

    results = results[:count]

    return {
        "total": len(results),
        "exercises": results,
    }


# ══════════════════════════════════════════════════════════════════════════════
# JSON-RPC 2.0 server (stdio transport)
# ══════════════════════════════════════════════════════════════════════════════

# Tool registration map
TOOLS: Dict[str, Callable] = {
    "search_edu_resources": search_edu_resources,
    "get_lesson_plan": get_lesson_plan,
    "get_exercise_bank": get_exercise_bank,
}

TOOL_SCHEMAS = {
    "search_edu_resources": {
        "name": "search_edu_resources",
        "description": "搜索教育资源：支持按关键词、学科、年级和资源类型筛选",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "搜索关键词"},
                "subject": {"type": "string", "description": "学科（数学/物理/化学/生物/语文/英语/历史/地理/政治）"},
                "grade": {"type": "string", "description": "年级（高一/高二/高三）"},
                "resource_type": {"type": "string", "description": "资源类型（lecture_note/video/exercise_set/lab_guide/concept_map/timeline/infographic）"},
                "max_results": {"type": "integer", "description": "最大返回数量", "default": 10},
            },
        },
    },
    "get_lesson_plan": {
        "name": "get_lesson_plan",
        "description": "获取教案：按学科、主题或ID获取预制的教案",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subject": {"type": "string", "description": "学科过滤"},
                "topic": {"type": "string", "description": "主题关键词"},
                "lesson_plan_id": {"type": "string", "description": "教案ID（精确获取）"},
            },
        },
    },
    "get_exercise_bank": {
        "name": "get_exercise_bank",
        "description": "获取习题：按知识点和难度获取练习题",
        "inputSchema": {
            "type": "object",
            "properties": {
                "topic": {"type": "string", "description": "知识点主题"},
                "difficulty": {"type": "string", "description": "难度（basic/intermediate/advanced）"},
                "count": {"type": "integer", "description": "题目数量", "default": 10},
            },
        },
    },
}


def handle_request(request: Dict[str, Any]) -> Dict[str, Any]:
    """Handle a single JSON-RPC 2.0 request.

    Returns a JSON-RPC 2.0 response dict.
    """
    req_id = request.get("id")

    # Build base response envelope
    def response(result=None, error=None):
        resp: Dict[str, Any] = {"jsonrpc": "2.0", "id": req_id}
        if error:
            resp["error"] = error
        else:
            resp["result"] = result
        return resp

    # Validate JSON-RPC basics
    if request.get("jsonrpc") != "2.0":
        return response(error={"code": -32600, "message": "Invalid Request: jsonrpc must be '2.0'"})

    method = request.get("method", "")
    params = request.get("params", {}) or {}

    # ── Standard MCP methods ────────────────────────────────────────────
    if method == "initialize":
        return response({
            "protocolVersion": "2024-11-05",
            "serverInfo": {
                "name": "edu-search",
                "version": "1.0.0",
            },
            "capabilities": {
                "tools": {},
            },
        })

    elif method == "tools/list":
        return response({
            "tools": list(TOOL_SCHEMAS.values()),
        })

    elif method == "tools/call":
        tool_name = params.get("name", "")
        tool_args = params.get("arguments", {})
        if tool_name not in TOOLS:
            return response(error={
                "code": -32601,
                "message": f"Method not found: {tool_name}",
            })
        try:
            result = TOOLS[tool_name](**tool_args)
            return response({
                "content": [
                    {"type": "text", "text": json.dumps(result, ensure_ascii=False, indent=2)}
                ]
            })
        except TypeError as exc:
            return response(error={
                "code": -32602,
                "message": f"Invalid params for {tool_name}: {exc}",
            })
        except Exception as exc:
            logger.exception("Tool call failed: %s", tool_name)
            return response(error={
                "code": -32000,
                "message": f"Tool execution error: {exc}",
            })

    elif method == "resources/list":
        return response({"resources": []})

    elif method == "notifications/initialized":
        # Acknowledged notification — no response needed
        return None  # type: ignore[return-value]

    elif method == "ping":
        return response({"pong": True})

    else:
        return response(error={
            "code": -32601,
            "message": f"Method not found: {method}",
        })


def main() -> None:
    """Run the MCP server on stdio.

    Reads JSON-RPC requests line-by-line from stdin, writes
    JSON-RPC responses line-by-line to stdout.  Diagnostics
    are logged to stderr.
    """
    logger.info("edu-search MCP server starting on stdio …")

    # Signal readiness
    sys.stderr.write("[edu-search] Server ready, waiting for requests on stdin …\n")
    sys.stderr.flush()

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue

        try:
            request = json.loads(line)
        except json.JSONDecodeError as exc:
            logger.error("Invalid JSON received: %s", exc)
            error_response = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {exc}"},
            }
            sys.stdout.write(json.dumps(error_response, ensure_ascii=False) + "\n")
            sys.stdout.flush()
            continue

        # Handle batch requests (array of requests)
        if isinstance(request, list):
            responses = []
            for req in request:
                resp = handle_request(req)
                if resp is not None:  # Skip notification responses
                    responses.append(resp)
            if responses:
                sys.stdout.write(json.dumps(responses, ensure_ascii=False) + "\n")
                sys.stdout.flush()
            continue

        # Single request
        response = handle_request(request)
        if response is not None:
            sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
            sys.stdout.flush()

    logger.info("edu-search MCP server shutting down.")


if __name__ == "__main__":
    main()
