"""Metrics API routes — system dashboard, retrieval, agent, quality metrics."""

import logging
from datetime import datetime, timezone, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, func, and_, Integer

from app.core.database import get_db
from app.core.redis_client import get_redis
from app.api.deps import get_current_user, require_role
from app.models.evaluation import MetricsHistory, OrchestrationLog, RiskAlert

logger = logging.getLogger(__name__)

router = APIRouter()


# ──────────────────────────────────────────────────────────────────────
# Helper: get metrics from DB + Redis cache
# ──────────────────────────────────────────────────────────────────────


async def _get_cached_or_compute(
    redis,
    key: str,
    compute_func,
    ttl: int = 300,
) -> dict:
    """Try Redis cache, else compute and cache."""
    try:
        import json

        cached = await redis.get(key)
        if cached:
            return json.loads(cached)
    except Exception:
        pass

    result = await compute_func()
    try:
        import json

        await redis.setex(key, ttl, json.dumps(result, default=str))
    except Exception:
        pass
    return result


# ──────────────────────────────────────────────────────────────────────
# GET /dashboard — system overview metrics
# ──────────────────────────────────────────────────────────────────────


@router.get("/dashboard")
async def get_dashboard_metrics(
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
    redis=Depends(get_redis),
):
    """Get high-level system overview metrics for the dashboard.

    Includes: total users by role, total orchestrations, success rate,
    active alerts, recent activity, cache hit rates.
    """
    cache_key = "metrics:dashboard"

    async def compute():
        # Total users by role
        from app.models.user import User

        total_users_result = await db.execute(
            select(User.role, func.count()).where(User.is_deleted == False).group_by(User.role)
        )
        users_by_role = {row[0].value: row[1] for row in total_users_result}

        total_users = sum(users_by_role.values())

        # Orchestration stats (last 7 days)
        since = datetime.now(timezone.utc) - timedelta(days=7)
        orch_result = await db.execute(
            select(
                func.count(),
                func.sum(OrchestrationLog.success.cast(Integer)),
                func.avg(OrchestrationLog.latency_ms),
            ).where(OrchestrationLog.created_at >= since)
        )
        orch_row = orch_result.one()
        total_orchs = orch_row[0] or 0
        successful = orch_row[1] or 0
        avg_latency = round(orch_row[2], 1) if orch_row[2] else 0
        success_rate = round(successful / total_orchs, 3) if total_orchs > 0 else 0

        # Active alerts
        alerts_result = await db.execute(
            select(func.count(RiskAlert.id)).where(RiskAlert.is_resolved == False)
        )
        active_alerts = alerts_result.scalar() or 0

        # Recent metrics snapshot
        latest_metric = await db.execute(
            select(MetricsHistory)
            .order_by(MetricsHistory.recorded_at.desc())
            .limit(1)
        )
        latest = latest_metric.scalar_one_or_none()

        return {
            "users": {
                "total": total_users,
                "by_role": users_by_role,
            },
            "orchestrations": {
                "total_last_7d": total_orchs,
                "successful": successful,
                "success_rate": success_rate,
                "avg_latency_ms": avg_latency,
            },
            "alerts": {
                "active": active_alerts,
            },
            "latest_metrics": {
                "metric_name": latest.metric_name if latest else None,
                "metric_value": latest.metric_value if latest else None,
                "recorded_at": latest.recorded_at.isoformat() if latest else None,
            },
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }

    return await _get_cached_or_compute(redis, cache_key, compute)


# ──────────────────────────────────────────────────────────────────────
# GET /retrieval — retrieval quality metrics (MRR, NDCG, Recall, Precision)
# ──────────────────────────────────────────────────────────────────────


@router.get("/retrieval")
async def get_retrieval_metrics(
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Get retrieval quality metrics: MRR, NDCG, Recall, Precision.

    These are computed from MetricsHistory records tagged with retrieval-related
    metric names, or returned with reasonable defaults when no data exists.
    """
    metric_names = ["mrr", "ndcg", "recall", "precision", "context_hit_rate"]

    result = await db.execute(
        select(MetricsHistory)
        .where(MetricsHistory.metric_name.in_(metric_names))
        .order_by(MetricsHistory.recorded_at.desc())
        .limit(50)
    )
    records = result.scalars().all()

    # Aggregate latest values per metric
    metrics: dict[str, float] = {}
    for r in records:
        if r.metric_name not in metrics:
            metrics[r.metric_name] = r.metric_value

    return {
        "mrr": metrics.get("mrr", 0.0),
        "ndcg": metrics.get("ndcg", 0.0),
        "recall": metrics.get("recall", 0.0),
        "precision": metrics.get("precision", 0.0),
        "context_hit_rate": metrics.get("context_hit_rate", 0.0),
        "data_points": len(records),
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


# ──────────────────────────────────────────────────────────────────────
# GET /agents — agent performance metrics
# ──────────────────────────────────────────────────────────────────────


@router.get("/agents")
async def get_agent_metrics(
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Get per-agent performance metrics aggregated from OrchestrationLog."""
    # Get agent mentions from orchestration logs (last 30 days)
    since = datetime.now(timezone.utc) - timedelta(days=30)
    result = await db.execute(
        select(OrchestrationLog).where(OrchestrationLog.created_at >= since)
    )
    logs = result.scalars().all()

    # Aggregate by agent
    agent_stats: dict[str, dict] = {}
    for log in logs:
        agents = log.routed_agents or []
        for agent_id in agents:
            if agent_id not in agent_stats:
                agent_stats[agent_id] = {
                    "agent_id": agent_id,
                    "agent_name": agent_id,
                    "total_tasks": 0,
                    "success_tasks": 0,
                    "avg_latency_ms": 0.0,
                    "routed_count": 0,
                    "conflict_count": 0,
                }
            stats = agent_stats[agent_id]
            stats["routed_count"] += 1
            if log.success:
                stats["success_tasks"] += 1
            if log.latency_ms:
                prev = stats["avg_latency_ms"]
                n = stats["routed_count"]
                stats["avg_latency_ms"] = prev + (log.latency_ms - prev) / n
            if log.conflict_log:
                stats["conflict_count"] += 1
            stats["total_tasks"] = stats["routed_count"]

    # Also check if orchestrator can provide agent status
    agents_list = list(agent_stats.values())
    if not agents_list:
        # Return defaults for known agents
        agents_list = [
            {"agent_id": "teaching-agent", "agent_name": "Teaching Agent", "total_tasks": 0, "success_tasks": 0, "avg_latency_ms": 0, "routed_count": 0, "conflict_count": 0},
            {"agent_id": "notetaking-agent", "agent_name": "Notetaking Agent", "total_tasks": 0, "success_tasks": 0, "avg_latency_ms": 0, "routed_count": 0, "conflict_count": 0},
            {"agent_id": "analytics-agent", "agent_name": "Analytics Agent", "total_tasks": 0, "success_tasks": 0, "avg_latency_ms": 0, "routed_count": 0, "conflict_count": 0},
        ]

    return {
        "agents": agents_list,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


# ──────────────────────────────────────────────────────────────────────
# GET /quality — quality/safety metrics
# ──────────────────────────────────────────────────────────────────────


@router.get("/quality")
async def get_quality_metrics(
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Get content quality and safety metrics.

    Includes response accuracy, pedagogical score, engagement score,
    personalization score, safety violations count.
    """
    metric_names = [
        "response_accuracy",
        "pedagogical_score",
        "engagement_score",
        "personalization_score",
        "safety_violations",
        "hallucination_rate",
        "user_satisfaction",
    ]

    result = await db.execute(
        select(MetricsHistory)
        .where(MetricsHistory.metric_name.in_(metric_names))
        .order_by(MetricsHistory.recorded_at.desc())
        .limit(50)
    )
    records = result.scalars().all()

    metrics: dict[str, float] = {}
    for r in records:
        if r.metric_name not in metrics:
            metrics[r.metric_name] = r.metric_value

    return {
        "response_accuracy": metrics.get("response_accuracy", 0.0),
        "pedagogical_score": metrics.get("pedagogical_score", 0.0),
        "engagement_score": metrics.get("engagement_score", 0.0),
        "personalization_score": metrics.get("personalization_score", 0.0),
        "safety_violations": int(metrics.get("safety_violations", 0)),
        "hallucination_rate": metrics.get("hallucination_rate", 0.0),
        "user_satisfaction": metrics.get("user_satisfaction", 0.0),
        "data_points": len(records),
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


# ──────────────────────────────────────────────────────────────────────
# GET /context — context efficiency metrics
# ──────────────────────────────────────────────────────────────────────


@router.get("/context")
async def get_context_metrics(
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Get context efficiency metrics: token hit rate, cache hit rate, etc."""
    metric_names = ["token_hit_rate", "cache_hit_rate", "context_hit_rate", "avg_context_tokens"]

    result = await db.execute(
        select(MetricsHistory)
        .where(MetricsHistory.metric_name.in_(metric_names))
        .order_by(MetricsHistory.recorded_at.desc())
        .limit(30)
    )
    records = result.scalars().all()

    metrics: dict[str, float] = {}
    for r in records:
        if r.metric_name not in metrics:
            metrics[r.metric_name] = r.metric_value

    return {
        "token_hit_rate": metrics.get("token_hit_rate", 0.0),
        "cache_hit_rate": metrics.get("cache_hit_rate", 0.0),
        "context_hit_rate": metrics.get("context_hit_rate", 0.0),
        "avg_context_tokens": metrics.get("avg_context_tokens", 0.0),
        "data_points": len(records),
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


# ──────────────────────────────────────────────────────────────────────
# GET /trends — historical trends for all metrics
# ──────────────────────────────────────────────────────────────────────


@router.get("/trends")
async def get_metrics_trends(
    metric_name: Optional[str] = Query(None, description="Filter by metric name"),
    days: int = Query(30, ge=1, le=365, description="Number of days of history"),
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Get historical time-series trends for all or a specific metric."""
    since = datetime.now(timezone.utc) - timedelta(days=days)

    query = select(MetricsHistory).where(MetricsHistory.recorded_at >= since)
    if metric_name:
        query = query.where(MetricsHistory.metric_name == metric_name)
    query = query.order_by(MetricsHistory.recorded_at.asc())

    result = await db.execute(query)
    records = result.scalars().all()

    # Group by metric name -> daily snapshots
    trends: dict[str, list[dict]] = {}
    for r in records:
        name = r.metric_name
        if name not in trends:
            trends[name] = []
        trends[name].append({
            "value": r.metric_value,
            "dimensions": r.dimensions,
            "recorded_at": r.recorded_at.isoformat(),
        })

    return {
        "metric_name": metric_name,
        "days": days,
        "start_date": since.isoformat(),
        "end_date": datetime.now(timezone.utc).isoformat(),
        "trends": trends,
        "total_data_points": len(records),
    }


# ──────────────────────────────────────────────────────────────────────
# GET /evolution — self-evolution stats
# ──────────────────────────────────────────────────────────────────────


@router.get("/evolution")
async def get_evolution_stats(
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Get self-evolution pipeline statistics.

    Tracks task success rate improvement, DAG template reuse, and
    optimization frequency from MetricsHistory records.
    """
    metric_names = [
        "task_success_rate",
        "dag_template_reuse",
        "evolution_cycles",
        "optimization_count",
    ]

    result = await db.execute(
        select(MetricsHistory)
        .where(MetricsHistory.metric_name.in_(metric_names))
        .order_by(MetricsHistory.recorded_at.desc())
        .limit(100)
    )
    records = result.scalars().all()

    # Latest values
    latest: dict[str, float] = {}
    for r in records:
        if r.metric_name not in latest:
            latest[r.metric_name] = r.metric_value

    # Compute trends (compare first half vs second half)
    sorted_by_time = sorted(records, key=lambda x: x.recorded_at)
    mid = len(sorted_by_time) // 2
    if mid > 0:
        first_half = sorted_by_time[:mid]
        second_half = sorted_by_time[mid:]
        avg_first = sum(r.metric_value for r in first_half) / len(first_half)
        avg_second = sum(r.metric_value for r in second_half) / len(second_half)
        trend_pct = round((avg_second - avg_first) / max(avg_first, 0.001) * 100, 2)
    else:
        trend_pct = 0.0

    return {
        "task_success_rate": latest.get("task_success_rate", 0.0),
        "dag_template_reuse": latest.get("dag_template_reuse", 0),
        "evolution_cycles": int(latest.get("evolution_cycles", 0)),
        "optimization_count": int(latest.get("optimization_count", 0)),
        "trend_improvement_pct": trend_pct,
        "data_points": len(records),
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
