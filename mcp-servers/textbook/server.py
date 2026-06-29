#!/usr/bin/env python3
"""Textbook Content MCP Server.

Implements the MCP (Model Context Protocol) over stdio JSON-RPC 2.0.

Tools:
  - get_chapter              — retrieve textbook chapter by subject/grade/chapter
  - search_content           — full-text search across textbook content
  - get_curriculum_standard  — retrieve curriculum standards for subject/grade

Transport: stdio (read JSON-RPC requests from stdin, write responses to stdout).
"""

from __future__ import annotations

import json
import logging
import os
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

# ── Logging: write to stderr to keep stdout clean for JSON-RPC ──────────────
logging.basicConfig(
    level=logging.INFO,
    format="[textbook] %(levelname)s %(message)s",
    stream=sys.stderr,
)
logger = logging.getLogger("textbook-server")


# ══════════════════════════════════════════════════════════════════════════════
# Textbook data (structured in-memory — in production loaded from JSON files)
# ══════════════════════════════════════════════════════════════════════════════

TEXTBOOK_DATA: Dict[str, Any] = {
    "数学": {
        "grade": "高一",
        "publisher": "人民教育出版社",
        "edition": "2019版",
        "chapters": [
            {
                "id": "math_ch1",
                "number": 1,
                "title": "集合与常用逻辑用语",
                "sections": [
                    {"number": "1.1", "title": "集合的概念", "content": "集合是数学中最基本的概念之一。我们把研究对象统称为元素，把一些元素组成的总体叫做集合。集合具有确定性、互异性和无序性。", "key_points": ["集合的定义", "元素与集合的关系", "集合的表示法：列举法、描述法"]},
                    {"number": "1.2", "title": "集合间的基本关系", "content": "子集：对于两个集合A、B，如果集合A中任意一个元素都是集合B中的元素，我们就说集合A是集合B的子集。真子集：如果A⊆B且A≠B，则称A是B的真子集。", "key_points": ["子集的定义", "真子集", "空集是任何集合的子集"]},
                    {"number": "1.3", "title": "集合的基本运算", "content": "并集：A∪B={x|x∈A或x∈B}。交集：A∩B={x|x∈A且x∈B}。补集：在全集中，不属于集合A的所有元素组成的集合称为A的补集。", "key_points": ["并集、交集、补集的定义", "集合运算的性质"]},
                ],
            },
            {
                "id": "math_ch2",
                "number": 2,
                "title": "一元二次函数、方程和不等式",
                "sections": [
                    {"number": "2.1", "title": "等式性质与不等式性质", "content": "等式的基本性质：对称性、传递性、可加性、可乘性。不等式的基本性质与等式类似，但方向性需要注意。", "key_points": ["等式的基本性质", "不等式的基本性质", "不等式的传递性"]},
                    {"number": "2.2", "title": "一元二次不等式", "content": "一元二次不等式ax²+bx+c>0（或<0）的解法：先化成标准形式，然后求对应的二次方程的根，根据二次项系数的符号和根的分布确定解集。", "key_points": ["二次函数的图像", "判别式法", "区间法解不等式"]},
                ],
            },
            {
                "id": "math_ch3",
                "number": 3,
                "title": "函数的概念与性质",
                "sections": [
                    {"number": "3.1", "title": "函数的概念", "content": "设A、B是非空的数集，如果按照某种确定的对应关系f，使对于集合A中的任意一个数x，在集合B中都有唯一确定的数f(x)和它对应，那么就称f:A→B为从集合A到集合B的一个函数。", "key_points": ["函数的定义", "定义域、值域", "函数的表示方法"]},
                    {"number": "3.2", "title": "函数的单调性", "content": "如果对于定义域I内某个区间D上的任意两个自变量的值x₁,x₂，当x₁<x₂时都有f(x₁)<f(x₂)，则称f(x)在区间D上是增函数。反之称为减函数。", "key_points": ["增函数与减函数", "单调区间", "单调性的判断方法"]},
                    {"number": "3.3", "title": "函数的奇偶性", "content": "奇函数：f(-x)=-f(x)，图像关于原点对称。偶函数：f(-x)=f(x)，图像关于y轴对称。", "key_points": ["奇函数定义", "偶函数定义", "奇偶性的判断"]},
                ],
            },
        ],
    },
    "物理": {
        "grade": "高一",
        "publisher": "人民教育出版社",
        "edition": "2019版",
        "chapters": [
            {
                "id": "phy_ch1",
                "number": 1,
                "title": "运动的描述",
                "sections": [
                    {"number": "1.1", "title": "质点 参考系", "content": "在某些情况下，我们可以忽略物体的大小和形状，把它简化为一个有质量的点，这样的点叫做质点。参考系是用来描述物体运动时选作标准的物体或物体系。", "key_points": ["质点模型", "参考系的选择", "坐标系"]},
                    {"number": "1.2", "title": "时间 位移", "content": "时刻指某一瞬时，时间是两时刻之间的间隔。位移表示物体位置的变化，是矢量。路程是物体运动轨迹的长度，是标量。", "key_points": ["时间与时刻", "位移与路程", "矢量和标量"]},
                    {"number": "1.3", "title": "速度", "content": "速度是描述物体运动快慢的物理量。平均速度=位移/时间。瞬时速度是物体在某一时刻或某一位置的速度。速率是瞬时速度的大小。", "key_points": ["平均速度", "瞬时速度", "速度与速率"]},
                ],
            },
        ],
    },
    "语文": {
        "grade": "高一",
        "publisher": "人民教育出版社",
        "edition": "2019版",
        "chapters": [
            {
                "id": "chn_ch1",
                "number": 1,
                "title": "现代文阅读",
                "sections": [
                    {"number": "1.1", "title": "沁园春·长沙", "content": "独立寒秋，湘江北去，橘子洲头。看万山红遍，层林尽染；漫江碧透，百舸争流。鹰击长空，鱼翔浅底，万类霜天竞自由。怅寥廓，问苍茫大地，谁主沉浮？", "key_points": ["意象分析", "情景关系", "词人的豪情壮志"]},
                    {"number": "1.2", "title": "立在地球边上放号", "content": "无数的白云正在空中怒涌，啊啊！好幅壮丽的北冰洋的晴景哟！无限的太平洋提起他全身的力量来要把地球推倒。", "key_points": ["现代诗歌特点", "意象的现代性", "情感表达"]},
                ],
            },
        ],
    },
}

CURRICULUM_STANDARDS = {
    "数学": {
        "高一": {
            "core_competencies": [
                "数学抽象", "逻辑推理", "数学建模",
                "直观想象", "数学运算", "数据分析",
            ],
            "content_standards": [
                {"area": "预备知识", "topics": ["集合", "常用逻辑用语", "相等关系与不等关系", "从函数观点看一元二次方程和一元二次不等式"]},
                {"area": "函数", "topics": ["函数概念与性质", "幂函数、指数函数、对数函数", "三角函数"]},
                {"area": "几何与代数", "topics": ["平面向量及其应用", "复数", "立体几何初步"]},
                {"area": "概率与统计", "topics": ["随机事件与概率", "随机事件的独立性"]},
            ],
            "teaching_hours": 128,
            "assessment_guidelines": "注重基础知识与基本技能，强调数学思想方法的渗透，考查学生的逻辑推理和问题解决能力。",
        },
    },
    "物理": {
        "高一": {
            "core_competencies": [
                "物理观念", "科学思维", "科学探究", "科学态度与责任",
            ],
            "content_standards": [
                {"area": "机械运动与物理模型", "topics": ["质点模型", "位移、速度和加速度", "匀变速直线运动"]},
                {"area": "相互作用与运动规律", "topics": ["重力、弹力、摩擦力", "牛顿运动定律", "超重与失重"]},
            ],
            "teaching_hours": 72,
            "assessment_guidelines": "重视实验探究能力的培养，强调物理建模和科学推理过程。",
        },
    },
}


# ══════════════════════════════════════════════════════════════════════════════
# Tool implementations
# ══════════════════════════════════════════════════════════════════════════════

def get_chapter(
    subject: str = "",
    grade: str = "高一",
    chapter: int = 0,
    chapter_id: str = "",
) -> Dict[str, Any]:
    """Retrieve textbook chapter by subject, grade, and chapter number or ID.

    Args:
        subject: Subject name (数学, 物理, 语文, etc.).
        grade: Grade level (default: 高一).
        chapter: Chapter number (1-indexed). Use 0 to return all chapters.
        chapter_id: Specific chapter ID (overrides chapter number).
    """
    logger.info(
        "get_chapter: subject=%s grade=%s chapter=%s id=%s",
        subject, grade, chapter, chapter_id,
    )

    book = TEXTBOOK_DATA.get(subject)
    if not book:
        return {"found": False, "message": f"No textbook data for subject '{subject}'."}

    if grade and book.get("grade") != grade:
        return {"found": False, "message": f"No textbook for '{subject}' at grade '{grade}'."}

    chapters = book.get("chapters", [])

    if chapter_id:
        for ch in chapters:
            if ch.get("id") == chapter_id:
                return {"found": True, "chapter": ch}
        return {"found": False, "message": f"Chapter '{chapter_id}' not found."}

    if chapter > 0:
        idx = chapter - 1
        if 0 <= idx < len(chapters):
            return {"found": True, "chapter": chapters[idx]}
        return {"found": False, "message": f"Chapter {chapter} not found (max {len(chapters)})."}

    # Return all chapters (without full content for listing)
    chapter_list = [
        {"id": ch["id"], "number": ch["number"], "title": ch["title"],
         "sections": [{"number": s["number"], "title": s["title"]} for s in ch.get("sections", [])]}
        for ch in chapters
    ]

    return {
        "subject": subject,
        "grade": book["grade"],
        "publisher": book.get("publisher"),
        "edition": book.get("edition"),
        "total_chapters": len(chapter_list),
        "chapters": chapter_list,
    }


def search_content(
    query: str = "",
    subject: str = "",
    max_results: int = 10,
) -> Dict[str, Any]:
    """Full-text search across textbook content.

    Args:
        query: Search query text.
        subject: Optional subject filter (数学, 物理, 语文).
        max_results: Maximum number of results.
    """
    logger.info("search_content: query=%s subject=%s", query, subject)

    if not query:
        return {"total": 0, "results": [], "message": "Query is required."}

    results = []
    query_lower = query.lower()

    subjects_to_search = [subject] if subject else list(TEXTBOOK_DATA.keys())

    for subj in subjects_to_search:
        book = TEXTBOOK_DATA.get(subj)
        if not book:
            continue

        for ch in book.get("chapters", []):
            for sec in ch.get("sections", []):
                content = sec.get("content", "")
                if query_lower in content.lower():
                    # Find the context around the match
                    idx = content.lower().find(query_lower)
                    start = max(0, idx - 30)
                    end = min(len(content), idx + len(query) + 50)
                    context = content[start:end]
                    if start > 0:
                        context = "…" + context
                    if end < len(content):
                        context = context + "…"

                    results.append({
                        "subject": subj,
                        "grade": book.get("grade"),
                        "chapter": f"{ch['number']}. {ch['title']}",
                        "section": f"{sec['number']} {sec['title']}",
                        "context": context,
                        "key_points": sec.get("key_points", []),
                    })

    results = results[:max_results]

    return {
        "query": query,
        "total": len(results),
        "results": results,
    }


def get_curriculum_standard(
    subject: str = "",
    grade: str = "高一",
) -> Dict[str, Any]:
    """Retrieve curriculum standards for a given subject and grade.

    Args:
        subject: Subject name (数学, 物理, etc.).
        grade: Grade level (default: 高一).
    """
    logger.info("get_curriculum_standard: subject=%s grade=%s", subject, grade)

    if not subject:
        # Return all available standards
        return {
            "available_subjects": {
                subj: list(grades.keys())
                for subj, grades in CURRICULUM_STANDARDS.items()
            },
        }

    subject_standards = CURRICULUM_STANDARDS.get(subject)
    if not subject_standards:
        return {"found": False, "message": f"No curriculum standards for '{subject}'."}

    grade_standards = subject_standards.get(grade)
    if not grade_standards:
        available = list(subject_standards.keys())
        return {
            "found": False,
            "message": f"No standards for grade '{grade}'. Available: {available}.",
        }

    return {
        "found": True,
        "subject": subject,
        "grade": grade,
        "standards": grade_standards,
    }


# ══════════════════════════════════════════════════════════════════════════════
# JSON-RPC 2.0 server (stdio transport)
# ══════════════════════════════════════════════════════════════════════════════

TOOLS: Dict[str, Callable] = {
    "get_chapter": get_chapter,
    "search_content": search_content,
    "get_curriculum_standard": get_curriculum_standard,
}

TOOL_SCHEMAS = {
    "get_chapter": {
        "name": "get_chapter",
        "description": "获取教材章节：按学科、年级和章节号获取教材内容",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subject": {"type": "string", "description": "学科（数学/物理/语文等）"},
                "grade": {"type": "string", "description": "年级（默认高一）", "default": "高一"},
                "chapter": {"type": "integer", "description": "章节号（1-indexed，0表示返回所有章节）"},
                "chapter_id": {"type": "string", "description": "章节ID（精确获取）"},
            },
        },
    },
    "search_content": {
        "name": "search_content",
        "description": "全文搜索教材内容：在教材中进行关键词搜索",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "搜索关键词（必填）"},
                "subject": {"type": "string", "description": "学科过滤（可选）"},
                "max_results": {"type": "integer", "description": "最大结果数", "default": 10},
            },
            "required": ["query"],
        },
    },
    "get_curriculum_standard": {
        "name": "get_curriculum_standard",
        "description": "获取课程标准：按学科和年级获取国家课程标准",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subject": {"type": "string", "description": "学科（数学/物理等）"},
                "grade": {"type": "string", "description": "年级（默认高一）", "default": "高一"},
            },
        },
    },
}


def handle_request(request: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Handle a single JSON-RPC 2.0 request."""
    req_id = request.get("id")

    def response(result=None, error=None):
        resp: Dict[str, Any] = {"jsonrpc": "2.0", "id": req_id}
        if error:
            resp["error"] = error
        else:
            resp["result"] = result
        return resp

    if request.get("jsonrpc") != "2.0":
        return response(error={"code": -32600, "message": "Invalid Request"})

    method = request.get("method", "")
    params = request.get("params", {}) or {}

    # ── Standard MCP methods ────────────────────────────────────────────
    if method == "initialize":
        return response({
            "protocolVersion": "2024-11-05",
            "serverInfo": {
                "name": "textbook",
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
                "message": f"Tool not found: {tool_name}",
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
        return None

    elif method == "ping":
        return response({"pong": True})

    else:
        return response(error={
            "code": -32601,
            "message": f"Method not found: {method}",
        })


def main() -> None:
    """Run the textbook MCP server on stdio."""
    logger.info("Textbook MCP server starting on stdio …")
    sys.stderr.write("[textbook] Server ready, waiting for requests …\n")
    sys.stderr.flush()

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue

        try:
            request = json.loads(line)
        except json.JSONDecodeError as exc:
            error_response = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {exc}"},
            }
            sys.stdout.write(json.dumps(error_response, ensure_ascii=False) + "\n")
            sys.stdout.flush()
            continue

        if isinstance(request, list):
            responses = [r for req in request if (r := handle_request(req)) is not None]
            if responses:
                sys.stdout.write(json.dumps(responses, ensure_ascii=False) + "\n")
                sys.stdout.flush()
            continue

        response = handle_request(request)
        if response is not None:
            sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
            sys.stdout.flush()

    logger.info("Textbook MCP server shutting down.")


if __name__ == "__main__":
    main()
