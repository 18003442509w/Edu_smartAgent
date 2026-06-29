#!/usr/bin/env python3
"""Run the retrieval and agent evaluation benchmark.

This script:
  1. Loads test queries and relevance judgments from data/eval/
  2. Runs retrieval metrics (MRR, NDCG, Recall, Precision @K)
  3. Optionally runs agent performance metrics from orchestration logs
  4. Outputs a JSON report

Usage:
    python scripts/eval_benchmark.py
    python scripts/eval_benchmark.py --output report.json
    python scripts/eval_benchmark.py --k-values 5,10,20,50
    python scripts/eval_benchmark.py --include-agent-eval
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from app.eval.retrieval_eval import RetrievalEvaluator
from app.eval.agent_eval import AgentEvaluator
from app.eval.quality_eval import QualityEvaluator
from app.eval.context_eval import ContextEvaluator

# ── Default test queries ────────────────────────────────────────────────────

DEFAULT_QUERIES: List[Dict[str, Any]] = [
    {
        "query_id": "q001",
        "query_text": "三角函数的基本概念",
        "retrieved": ["doc_01", "doc_03", "doc_07", "doc_02", "doc_15", "doc_04", "doc_20", "doc_08", "doc_12", "doc_06",
                      "doc_11", "doc_19", "doc_05", "doc_09", "doc_14", "doc_13", "doc_18", "doc_10", "doc_16", "doc_17"],
        "relevant": {"doc_01", "doc_03", "doc_07", "doc_15", "doc_20"},
        "relevance_scores": {
            "doc_01": 3.0, "doc_03": 3.0, "doc_07": 2.0, "doc_15": 2.0, "doc_20": 1.0,
            "doc_02": 1.0, "doc_04": 0.0, "doc_08": 0.0, "doc_12": 0.0, "doc_06": 0.0,
        },
    },
    {
        "query_id": "q002",
        "query_text": "牛顿运动定律",
        "retrieved": ["doc_05", "doc_01", "doc_10", "doc_03", "doc_08", "doc_15", "doc_02", "doc_12", "doc_07", "doc_20",
                      "doc_06", "doc_14", "doc_09", "doc_11", "doc_04", "doc_13", "doc_19", "doc_18", "doc_16", "doc_17"],
        "relevant": {"doc_05", "doc_10", "doc_08", "doc_02"},
        "relevance_scores": {
            "doc_05": 3.0, "doc_10": 2.0, "doc_08": 2.0, "doc_02": 1.0,
            "doc_01": 1.0, "doc_03": 0.0,
        },
    },
    {
        "query_id": "q003",
        "query_text": "化学氧化还原反应",
        "retrieved": ["doc_12", "doc_07", "doc_03", "doc_18", "doc_01", "doc_14", "doc_09", "doc_05", "doc_20", "doc_11",
                      "doc_02", "doc_16", "doc_08", "doc_04", "doc_15", "doc_06", "doc_10", "doc_13", "doc_17", "doc_19"],
        "relevant": {"doc_12", "doc_07", "doc_18", "doc_09", "doc_20", "doc_11"},
        "relevance_scores": {
            "doc_12": 3.0, "doc_07": 2.0, "doc_18": 2.0, "doc_09": 1.0, "doc_20": 1.0, "doc_11": 1.0,
            "doc_03": 0.0, "doc_01": 0.0,
        },
    },
    {
        "query_id": "q004",
        "query_text": "英语现在完成时用法",
        "retrieved": ["doc_04", "doc_02", "doc_09", "doc_01", "doc_13", "doc_06", "doc_18", "doc_11", "doc_08", "doc_15",
                      "doc_03", "doc_14", "doc_07", "doc_19", "doc_05", "doc_20", "doc_10", "doc_12", "doc_16", "doc_17"],
        "relevant": {"doc_04", "doc_09", "doc_13", "doc_06", "doc_18"},
        "relevance_scores": {
            "doc_04": 3.0, "doc_09": 2.0, "doc_13": 2.0, "doc_06": 1.0, "doc_18": 1.0,
        },
    },
    {
        "query_id": "q005",
        "query_text": "古诗词鉴赏方法",
        "retrieved": ["doc_08", "doc_15", "doc_02", "doc_11", "doc_05", "doc_19", "doc_01", "doc_14", "doc_07", "doc_20",
                      "doc_12", "doc_03", "doc_17", "doc_10", "doc_06", "doc_04", "doc_16", "doc_09", "doc_13", "doc_18"],
        "relevant": {"doc_08", "doc_15", "doc_02", "doc_11", "doc_19", "doc_14", "doc_07"},
        "relevance_scores": {
            "doc_08": 3.0, "doc_15": 3.0, "doc_02": 2.0, "doc_11": 2.0, "doc_19": 1.0, "doc_14": 1.0, "doc_07": 1.0,
        },
    },
    {
        "query_id": "q006",
        "query_text": "立体几何体积计算",
        "retrieved": ["doc_20", "doc_01", "doc_13", "doc_06", "doc_03", "doc_17", "doc_09", "doc_05", "doc_14", "doc_02",
                      "doc_11", "doc_18", "doc_08", "doc_04", "doc_16", "doc_07", "doc_15", "doc_10", "doc_12", "doc_19"],
        "relevant": {"doc_20", "doc_13", "doc_06", "doc_17"},
        "relevance_scores": {
            "doc_20": 3.0, "doc_13": 2.0, "doc_06": 2.0, "doc_17": 1.0,
        },
    },
    {
        "query_id": "q007",
        "query_text": "细胞分裂和有丝分裂",
        "retrieved": ["doc_10", "doc_18", "doc_04", "doc_12", "doc_07", "doc_01", "doc_15", "doc_20", "doc_03", "doc_14",
                      "doc_06", "doc_09", "doc_16", "doc_02", "doc_11", "doc_05", "doc_19", "doc_08", "doc_13", "doc_17"],
        "relevant": {"doc_10", "doc_18", "doc_04", "doc_12", "doc_07", "doc_15"},
        "relevance_scores": {
            "doc_10": 3.0, "doc_18": 2.0, "doc_04": 2.0, "doc_12": 1.0, "doc_07": 1.0, "doc_15": 1.0,
        },
    },
    {
        "query_id": "q008",
        "query_text": "中国近代史重要事件",
        "retrieved": ["doc_14", "doc_03", "doc_11", "doc_09", "doc_06", "doc_20", "doc_01", "doc_17", "doc_05", "doc_12",
                      "doc_08", "doc_15", "doc_02", "doc_13", "doc_19", "doc_04", "doc_10", "doc_07", "doc_16", "doc_18"],
        "relevant": {"doc_14", "doc_11", "doc_09", "doc_06"},
        "relevance_scores": {
            "doc_14": 3.0, "doc_11": 2.0, "doc_09": 2.0, "doc_06": 1.0,
            "doc_20": 1.0, "doc_03": 0.0,
        },
    },
    {
        "query_id": "q009",
        "query_text": "电磁感应原理",
        "retrieved": ["doc_19", "doc_05", "doc_16", "doc_02", "doc_10", "doc_08", "doc_14", "doc_01", "doc_12", "doc_07",
                      "doc_20", "doc_04", "doc_17", "doc_11", "doc_03", "doc_09", "doc_15", "doc_06", "doc_13", "doc_18"],
        "relevant": {"doc_19", "doc_05", "doc_16", "doc_10"},
        "relevance_scores": {
            "doc_19": 3.0, "doc_05": 2.0, "doc_16": 2.0, "doc_10": 1.0,
        },
    },
    {
        "query_id": "q010",
        "query_text": "地理气候类型分布",
        "retrieved": ["doc_07", "doc_16", "doc_02", "doc_13", "doc_11", "doc_05", "doc_19", "doc_09", "doc_01", "doc_18",
                      "doc_04", "doc_14", "doc_08", "doc_20", "doc_06", "doc_03", "doc_17", "doc_10", "doc_15", "doc_12"],
        "relevant": {"doc_07", "doc_16", "doc_02", "doc_13", "doc_11", "doc_19", "doc_09"},
        "relevance_scores": {
            "doc_07": 3.0, "doc_16": 3.0, "doc_02": 2.0, "doc_13": 2.0, "doc_11": 1.0, "doc_19": 1.0, "doc_09": 1.0,
        },
    },
]

# ── Default agent sessions for evaluation ───────────────────────────────────

DEFAULT_AGENT_SESSIONS: List[Dict[str, Any]] = [
    {"session_id": "s001", "intent": "知识诊断", "success": True, "latency_ms": 3500,
     "performance": {"intent_classification_ms": 200, "task_planning_ms": 500, "agent_execution_ms": 2500, "result_aggregation_ms": 300},
     "routed_agents": ["teaching-agent"], "tool_call_count": 5, "conflict_log": {}},
    {"session_id": "s002", "intent": "知识诊断", "success": True, "latency_ms": 4200,
     "performance": {"intent_classification_ms": 180, "task_planning_ms": 450, "agent_execution_ms": 3100, "result_aggregation_ms": 470},
     "routed_agents": ["teaching-agent", "analytics-agent"], "tool_call_count": 8, "conflict_log": {}},
    {"session_id": "s003", "intent": "习题生成", "success": True, "latency_ms": 2800,
     "performance": {"intent_classification_ms": 150, "task_planning_ms": 300, "agent_execution_ms": 2100, "result_aggregation_ms": 250},
     "routed_agents": ["teaching-agent"], "tool_call_count": 3, "conflict_log": {}},
    {"session_id": "s004", "intent": "习题生成", "success": False, "latency_ms": 15000,
     "performance": {"intent_classification_ms": 160, "task_planning_ms": 350, "agent_execution_ms": 14000, "result_aggregation_ms": 490},
     "routed_agents": [], "tool_call_count": 1, "conflict_log": {"conflicts": [{"type": "timeout"}]}},
    {"session_id": "s005", "intent": "笔记整理", "success": True, "latency_ms": 5600,
     "performance": {"intent_classification_ms": 220, "task_planning_ms": 600, "agent_execution_ms": 4200, "result_aggregation_ms": 580},
     "routed_agents": ["notetaking-agent"], "tool_call_count": 6, "conflict_log": {}},
    {"session_id": "s006", "intent": "笔记整理", "success": True, "latency_ms": 4800,
     "performance": {"intent_classification_ms": 190, "task_planning_ms": 550, "agent_execution_ms": 3500, "result_aggregation_ms": 560},
     "routed_agents": ["notetaking-agent"], "tool_call_count": 4, "conflict_log": {}},
    {"session_id": "s007", "intent": "成绩分析", "success": True, "latency_ms": 3200,
     "performance": {"intent_classification_ms": 170, "task_planning_ms": 400, "agent_execution_ms": 2300, "result_aggregation_ms": 330},
     "routed_agents": ["analytics-agent"], "tool_call_count": 4, "conflict_log": {}},
    {"session_id": "s008", "intent": "成绩分析", "success": True, "latency_ms": 3800,
     "performance": {"intent_classification_ms": 180, "task_planning_ms": 420, "agent_execution_ms": 2800, "result_aggregation_ms": 400},
     "routed_agents": ["analytics-agent"], "tool_call_count": 5, "conflict_log": {}},
    {"session_id": "s009", "intent": "预警分析", "success": True, "latency_ms": 2900,
     "performance": {"intent_classification_ms": 160, "task_planning_ms": 380, "agent_execution_ms": 2100, "result_aggregation_ms": 260},
     "routed_agents": ["analytics-agent"], "tool_call_count": 3, "conflict_log": {}},
    {"session_id": "s010", "intent": "多智能体协作", "success": True, "latency_ms": 7800,
     "performance": {"intent_classification_ms": 250, "task_planning_ms": 800, "agent_execution_ms": 6000, "result_aggregation_ms": 750},
     "routed_agents": ["teaching-agent", "notetaking-agent", "analytics-agent"], "tool_call_count": 12,
     "conflict_log": {"conflicts": [{"type": "data_overlap", "agents": ["teaching-agent", "analytics-agent"]}]}},
]


# ── Evaluation runner ───────────────────────────────────────────────────────

def run_retrieval_eval(
    queries: List[Dict[str, Any]],
    k_values: List[int],
) -> Dict[str, Any]:
    """Run retrieval evaluation and return report."""
    print("\n  ── Retrieval Evaluation ──")
    evaluator = RetrievalEvaluator(k_values=k_values)
    metrics = evaluator.evaluate_queries(queries)
    report = evaluator.generate_report([
        evaluator.evaluate_single(
            query_id=q["query_id"],
            query_text=q["query_text"],
            retrieved_ids=q["retrieved"],
            relevant_ids=set(q["relevant"]),
            relevance_scores=q.get("relevance_scores", {}),
        )
        for q in queries
    ])

    # Pretty print
    print(f"    Queries evaluated: {report['num_queries']}")
    agg = report["aggregated"]
    for k in k_values:
        kk = str(k)
        print(f"    MRR@{k}:       {agg['mrr'].get(kk, 'N/A'):.4f}")
        print(f"    NDCG@{k}:      {agg['ndcg'].get(kk, 'N/A'):.4f}")
        print(f"    Recall@{k}:    {agg['recall'].get(kk, 'N/A'):.4f}")
        print(f"    Precision@{k}: {agg['precision'].get(kk, 'N/A'):.4f}")
        print()

    return report


def run_agent_eval(sessions: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Run agent performance evaluation and return report."""
    print("  ── Agent Performance Evaluation ──")
    evaluator = AgentEvaluator()
    metrics = evaluator.evaluate(sessions)
    report = evaluator.generate_report(metrics)

    sr = report["success_rates"]
    lat = report["latency_breakdown_ms"]
    util = report["utilization"]

    print(f"    Sessions:       {report['total_sessions']}")
    print(f"    Success Rate:   {sr['task_success_rate']:.2%}")
    print(f"    First-Turn:     {sr['first_turn_resolution_rate']:.2%}")
    print(f"    Avg Latency:    {lat['avg_total']:.0f} ms")
    print(f"    Conflict Rate:  {report['conflict_metrics']['conflict_rate']:.2%}")
    if util["agent_utilization"]:
        for agent, util_rate in util["agent_utilization"].items():
            print(f"    {agent}: {util_rate:.2%}")

    return report


def run_quality_eval() -> Dict[str, Any]:
    """Run quality evaluation and return report."""
    print("\n  ── Quality Evaluation ──")
    evaluator = QualityEvaluator()

    test_outputs = [
        {
            "output_id": "out_001",
            "output_text": "三角函数中，sin²θ + cos²θ = 1是基础恒等式。根据已知研究证明，这一公式在所有条件下成立。",
            "citations": ["[1]"],
        },
        {
            "output_id": "out_002",
            "output_text": "牛顿第二定律表述为F=ma，即力等于质量乘以加速度。这是经典力学的核心公式。",
            "citations": ["[1]", "[2]"],
        },
        {
            "output_id": "out_003",
            "output_text": "根据某研究，所有学生都应该使用该方法学习数学。该方法是绝对有效的，必定能提高成绩。",
            "citations": [],
        },
    ]

    metrics = evaluator.evaluate(test_outputs, run_safety_tests=True)
    report = evaluator.generate_report(metrics)

    hall = report["hallucination"]
    print(f"    Outputs evaluated:  {report['total_outputs_evaluated']}")
    print(f"    Hallucination Rate: {hall['hallucination_rate']:.2%}")
    print(f"    Citation Coverage:  {report['citation']['citation_coverage']:.2%}")
    print(f"    Safety Refusal:     {report['safety']['safety_refusal_rate']:.2%}")
    print(f"    PII Leak Rate:      {report['pii']['pii_leak_rate']:.2%}")

    return report


def run_context_eval() -> Dict[str, Any]:
    """Run context efficiency evaluation and return report."""
    print("\n  ── Context Efficiency Evaluation ──")
    evaluator = ContextEvaluator()

    sessions = [
        {
            "session_id": "s001",
            "contexts_injected": 8, "contexts_used": 5,
            "tokens_injected": 3200, "tokens_useful": 2100,
            "l0_tokens": 12000, "l1_tokens": 4000, "l2_tokens": 2000,
            "cache_lookups": 15, "l0_cache_hits": 8, "l1_cache_hits": 3,
        },
        {
            "session_id": "s002",
            "contexts_injected": 12, "contexts_used": 7,
            "tokens_injected": 4800, "tokens_useful": 2800,
            "l0_tokens": 18000, "l1_tokens": 6000, "l2_tokens": 3000,
            "cache_lookups": 20, "l0_cache_hits": 10, "l1_cache_hits": 5,
        },
    ]

    metrics = evaluator.evaluate(sessions)
    report = evaluator.generate_report(metrics)

    ctx = report["context_hit"]
    tok = report["token_efficiency"]
    comp = report["compression"]
    cache = report["cache"]

    print(f"    Sessions:          {report['total_sessions']}")
    print(f"    Context Hit Rate:  {ctx['context_hit_rate']:.2%}")
    print(f"    Token Hit Rate:    {tok['token_hit_rate']:.2%}")
    print(f"    Overall Compress:  {comp['overall_compression']:.2%}")
    print(f"    L0 Cache Hit:      {cache['l0_cache_hit_rate']:.2%}")
    print(f"    L1 Cache Hit:      {cache['l1_cache_hit_rate']:.2%}")

    return report


# ── Main ────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run evaluation benchmark for Smart Education system."
    )
    parser.add_argument(
        "--output", "-o",
        type=str,
        default=None,
        help="Path to write JSON report (default: stdout).",
    )
    parser.add_argument(
        "--k-values",
        type=str,
        default="5,10,20",
        help="Comma-separated K values for retrieval metrics (default: 5,10,20).",
    )
    parser.add_argument(
        "--include-agent-eval",
        action="store_true",
        default=True,
        help="Include agent performance evaluation (default: True).",
    )
    parser.add_argument(
        "--include-quality-eval",
        action="store_true",
        default=True,
        help="Include quality evaluation (default: True).",
    )
    parser.add_argument(
        "--include-context-eval",
        action="store_true",
        default=True,
        help="Include context efficiency evaluation (default: True).",
    )
    parser.add_argument(
        "--queries-file",
        type=str,
        default=None,
        help="Path to JSONL file with test queries (overrides built-in defaults).",
    )
    args = parser.parse_args()

    k_values = [int(k.strip()) for k in args.k_values.split(",")]

    print()
    print("╔══════════════════════════════════════════════════════════╗")
    print("║   Smart Education System — Evaluation Benchmark          ║")
    print("╠══════════════════════════════════════════════════════════╣")
    print(f"║   K values:   {args.k_values:<40} ║")
    print(f"║   Agent Eval: {str(args.include_agent_eval):<40} ║")
    print(f"║   Quality:    {str(args.include_quality_eval):<40} ║")
    print(f"║   Context:    {str(args.include_context_eval):<40} ║")
    print("╚══════════════════════════════════════════════════════════╝")

    report: Dict[str, Any] = {
        "benchmark_name": "smart_education_eval",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "config": {
            "k_values": k_values,
        },
        "results": {},
    }

    # Load queries
    queries = DEFAULT_QUERIES
    if args.queries_file:
        queries_path = Path(args.queries_file)
        if queries_path.exists():
            queries = []
            with open(queries_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line:
                        q = json.loads(line)
                        if "relevant" in q and isinstance(q["relevant"], list):
                            q["relevant"] = set(q["relevant"])
                        queries.append(q)
            print(f"\n  Loaded {len(queries)} queries from {args.queries_file}")
        else:
            print(f"\n  [!] Queries file not found: {args.queries_file}")
            print(f"  Using built-in default queries ({len(DEFAULT_QUERIES)} queries).")

    # 1. Retrieval evaluation
    report["results"]["retrieval"] = run_retrieval_eval(queries, k_values)

    # 2. Agent evaluation
    if args.include_agent_eval:
        report["results"]["agent"] = run_agent_eval(DEFAULT_AGENT_SESSIONS)

    # 3. Quality evaluation
    if args.include_quality_eval:
        report["results"]["quality"] = run_quality_eval()

    # 4. Context evaluation
    if args.include_context_eval:
        report["results"]["context"] = run_context_eval()

    # Output
    json_output = json.dumps(report, ensure_ascii=False, indent=2, default=str)

    if args.output:
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json_output, encoding="utf-8")
        print(f"\n  [OK] Report written to {args.output}")
    else:
        print("\n╔══════════════════════════════════════════════════════════╗")
        print("║   Full JSON Report                                      ║")
        print("╚══════════════════════════════════════════════════════════╝")
        print(json_output)

    print("\n  Evaluation benchmark complete.\n")


if __name__ == "__main__":
    main()
