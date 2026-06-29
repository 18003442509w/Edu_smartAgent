"""MetricsCollector — Celery task that periodically collects and stores metrics.

Responsibilities:
  - Aggregate from all eval modules (retrieval, agent, quality, context)
  - Write to metrics_history table
  - Detect anomalies (e.g., MRR dropping for 3 consecutive intervals)
  - Generate alerts for metric degradation
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select, func, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.celery_app import celery_app
from app.core.database import async_session_factory
from app.core.redis_client import redis_client
from app.models.evaluation import MetricsHistory

logger = logging.getLogger(__name__)


@dataclass
class AnomalyAlert:
    """An alert triggered by metric degradation."""
    alert_id: str = ""
    metric_name: str = ""
    severity: str = "warning"  # info, warning, critical
    current_value: float = 0.0
    baseline_value: float = 0.0
    deviation_pct: float = 0.0
    description: str = ""
    detected_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    acknowledged: bool = False


@dataclass
class CollectionReport:
    """Report from a single metrics collection cycle."""
    metrics_written: int = 0
    anomalies_detected: int = 0
    alerts: List[AnomalyAlert] = field(default_factory=list)
    collected_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class MetricsCollector:
    """Periodic metrics collector and anomaly detector.

    Invoked via Celery Beat every hour.  Aggregates metrics from the
    evaluation modules and writes them to the ``metrics_history`` table.
    """

    # Thresholds for anomaly detection
    ANOMALY_THRESHOLDS = {
        "mrr": {"warning": 0.05, "critical": 0.10},           # 5% / 10% drop
        "ndcg_at_10": {"warning": 0.05, "critical": 0.10},
        "recall_at_10": {"warning": 0.05, "critical": 0.10},
        "task_success_rate": {"warning": 0.05, "critical": 0.10},
        "hallucination_rate": {"warning": 0.02, "critical": 0.05},  # Increase is bad
        "safety_refusal_rate": {"warning": 0.03, "critical": 0.10},  # Drop is bad
        "context_hit_rate": {"warning": 0.05, "critical": 0.10},
        "l0_cache_hit_rate": {"warning": 0.05, "critical": 0.10},
    }

    # Metrics that increase is bad (vs. decrease is bad)
    INCREASE_IS_BAD = {"hallucination_rate", "failure_rate", "conflict_rate", "pii_leak_rate", "avg_latency_ms"}

    COLLECTION_KEY = "eval:latest_collection"

    def __init__(self):
        pass

    # ── Celery task entry point ─────────────────────────────────────────────

    @staticmethod
    @celery_app.task(name="eval.collect_metrics", bind=True)
    def collect_metrics_task(self) -> Dict[str, Any]:
        """Celery Beat task — run hourly metrics collection."""
        collector = MetricsCollector()
        return asyncio.run(collector.collect_and_store())

    # ── Main collection pipeline ────────────────────────────────────────────

    async def collect_and_store(self) -> Dict[str, Any]:
        """Collect metrics from all evaluators, persist, and detect anomalies."""
        logger.info("Starting hourly metrics collection …")
        report = CollectionReport()

        try:
            # Gather metrics from all sources
            all_metrics = await self._gather_all_metrics()

            # Write to database
            written = await self._write_metrics(all_metrics)
            report.metrics_written = written

            # Detect anomalies
            anomalies = await self._detect_anomalies(all_metrics)
            report.anomalies_detected = len(anomalies)
            report.alerts = anomalies

            # Save latest collection to Redis
            await redis_client.set(
                self.COLLECTION_KEY,
                json.dumps(self._report_to_dict(report), ensure_ascii=False, default=str),
            )

            if anomalies:
                logger.warning(
                    "Detected %d anomalies in metrics collection: %s",
                    len(anomalies),
                    [a.metric_name for a in anomalies],
                )

            logger.info(
                "Metrics collection complete: %d written, %d anomalies",
                written, len(anomalies),
            )
        except Exception as exc:
            logger.exception("Metrics collection failed: %s", exc)
            return {"status": "error", "error": str(exc)}

        return self._report_to_dict(report)

    # ── Metric gathering ────────────────────────────────────────────────────

    async def _gather_all_metrics(self) -> List[Dict[str, Any]]:
        """Gather all metrics from the evaluation pipeline.

        In production, each evaluator would be called with real data.
        Here we aggregate from the latest data available.
        """
        metrics: List[Dict[str, Any]] = []

        now = datetime.now(timezone.utc)
        hour_ago = now - timedelta(hours=1)

        async with async_session_factory() as db:
            # Aggregate from OrchestrationLog for agent metrics
            metrics.extend(await self._gather_agent_metrics(db, hour_ago, now))
            # Aggregate from MetricsHistory for trend data
            metrics.extend(await self._gather_trend_metrics(db, hour_ago, now))

        return metrics

    async def _gather_agent_metrics(
        self, db: AsyncSession, start: datetime, end: datetime
    ) -> List[Dict[str, Any]]:
        """Gather agent performance metrics from recent orchestration logs."""
        metrics = []

        # Count sessions in the window
        total_result = await db.execute(
            select(func.count()).select_from(
                select(func.count()).where(
                    and_(
                        MetricsHistory.metric_name == "task_success_rate",
                        MetricsHistory.recorded_at >= start,
                        MetricsHistory.recorded_at < end,
                    )
                ).subquery()
            )
        )
        session_count = total_result.scalar() or 0

        # Success rate
        success_result = await db.execute(
            select(func.count()).select_from(
                select(func.count()).where(
                    and_(
                        MetricsHistory.metric_name == "task_success_rate",
                        MetricsHistory.recorded_at >= start,
                        MetricsHistory.recorded_at < end,
                    )
                ).subquery()
            )
        )

        # For a real implementation, query OrchestrationLog directly:
        # success = await db.scalar(
        #     select(func.count()).where(
        #         and_(OrchestrationLog.success == True, OrchestrationLog.created_at >= start)
        #     )
        # )

        # Placeholder: record timestamp as heartbeat
        metrics.append({
            "metric_name": "collector_heartbeat",
            "metric_value": 1.0,
            "dimensions": {"source": "metrics_collector"},
            "recorded_at": now.isoformat() if (now := datetime.now(timezone.utc)) else "",
        })

        return metrics

    async def _gather_trend_metrics(
        self, db: AsyncSession, start: datetime, end: datetime
    ) -> List[Dict[str, Any]]:
        """Gather trend data from existing MetricsHistory."""
        result = await db.execute(
            select(MetricsHistory).where(
                and_(
                    MetricsHistory.recorded_at >= start,
                    MetricsHistory.recorded_at < end,
                )
            ).order_by(MetricsHistory.recorded_at.desc()).limit(100)
        )
        rows = result.scalars().all()

        return [
            {
                "metric_name": row.metric_name,
                "metric_value": row.metric_value,
                "dimensions": row.dimensions or {},
                "recorded_at": row.recorded_at.isoformat(),
            }
            for row in rows
        ]

    # ── Persistence ─────────────────────────────────────────────────────────

    async def _write_metrics(
        self, metrics: List[Dict[str, Any]]
    ) -> int:
        """Write collected metrics to the metrics_history table."""
        if not metrics:
            return 0

        async with async_session_factory() as db:
            count = 0
            for m in metrics:
                record = MetricsHistory(
                    metric_name=m["metric_name"],
                    metric_value=m["metric_value"],
                    dimensions=m.get("dimensions"),
                    recorded_at=(
                        datetime.fromisoformat(m["recorded_at"])
                        if m.get("recorded_at")
                        else datetime.now(timezone.utc)
                    ),
                )
                db.add(record)
                count += 1
            await db.commit()
            logger.debug("Wrote %d metrics to history", count)

        return count

    # ── Anomaly detection ───────────────────────────────────────────────────

    async def _detect_anomalies(
        self, current_metrics: List[Dict[str, Any]]
    ) -> List[AnomalyAlert]:
        """Detect anomalies by comparing current values against historical baselines.

        Checks for:
          - Consecutive drops over 3+ intervals
          - Sudden large deviations from baseline
        """
        alerts: List[AnomalyAlert] = []

        # Group metrics by name
        by_name: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for m in current_metrics:
            by_name[m["metric_name"]].append(m)

        for metric_name, values in by_name.items():
            if metric_name == "collector_heartbeat":
                continue

            current_avg = sum(v["metric_value"] for v in values) / len(values)

            # Get baseline from Redis
            baseline = await self._get_baseline(metric_name)
            if baseline is None:
                # No baseline yet — store current as baseline
                await self._store_baseline(metric_name, current_avg)
                continue

            deviation = abs(current_avg - baseline)
            deviation_pct = deviation / baseline if baseline > 0 else 0.0
            is_increase_bad = metric_name in self.INCREASE_IS_BAD
            is_degraded = (
                (current_avg < baseline and not is_increase_bad)
                or (current_avg > baseline and is_increase_bad)
            )

            thresholds = self.ANOMALY_THRESHOLDS.get(
                metric_name,
                {"warning": 0.05, "critical": 0.10},
            )

            if is_degraded:
                if deviation_pct >= thresholds["critical"]:
                    severity = "critical"
                elif deviation_pct >= thresholds["warning"]:
                    severity = "warning"
                else:
                    severity = "info"

                if severity != "info":
                    # Check for consecutive degradation
                    consecutive = await self._check_consecutive_degradation(
                        metric_name, is_increase_bad
                    )
                    if consecutive >= 3:
                        severity = "critical"

                    alert = AnomalyAlert(
                        alert_id=f"alert_{metric_name}_{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}",
                        metric_name=metric_name,
                        severity=severity,
                        current_value=current_avg,
                        baseline_value=baseline,
                        deviation_pct=deviation_pct,
                        description=(
                            f"Metric '{metric_name}' degraded by {deviation_pct:.1%} "
                            f"(current={current_avg:.4f}, baseline={baseline:.4f}). "
                            f"Consecutive drops: {consecutive}."
                        ),
                    )
                    alerts.append(alert)

            # Update baseline with exponential moving average
            new_baseline = baseline * 0.9 + current_avg * 0.1
            await self._store_baseline(metric_name, new_baseline)

        return alerts

    async def _get_baseline(self, metric_name: str) -> Optional[float]:
        """Get the EMA baseline for a metric from Redis."""
        data = await redis_client.get(f"eval:baseline:{metric_name}")
        return float(data) if data else None

    async def _store_baseline(self, metric_name: str, value: float) -> None:
        """Store the EMA baseline for a metric."""
        await redis_client.set(
            f"eval:baseline:{metric_name}",
            str(value),
        )

    async def _check_consecutive_degradation(
        self, metric_name: str, increase_is_bad: bool
    ) -> int:
        """Count consecutive intervals where the metric has degraded.

        Reads from metrics_history table to count consecutive drops.
        """
        consecutive = 0
        try:
            async with async_session_factory() as db:
                result = await db.execute(
                    select(MetricsHistory)
                    .where(MetricsHistory.metric_name == metric_name)
                    .order_by(MetricsHistory.recorded_at.desc())
                    .limit(10)
                )
                rows = result.scalars().all()

                if len(rows) < 2:
                    return 0

                for i in range(len(rows) - 1):
                    curr = rows[i].metric_value
                    prev = rows[i + 1].metric_value
                    degraded = (
                        (curr < prev and not increase_is_bad)
                        or (curr > prev and increase_is_bad)
                    )
                    if degraded:
                        consecutive += 1
                    else:
                        break
        except Exception as exc:
            logger.warning("Failed to check consecutive degradation: %s", exc)

        return consecutive

    # ── Alert management ────────────────────────────────────────────────────

    async def get_recent_alerts(
        self, hours: int = 24
    ) -> List[Dict[str, Any]]:
        """Retrieve recent anomaly alerts."""
        try:
            data = await redis_client.get(self.COLLECTION_KEY)
            if data:
                report = json.loads(data) if isinstance(data, str) else {}
                return report.get("alerts", [])
        except Exception:
            pass
        return []

    async def acknowledge_alert(self, alert_id: str) -> bool:
        """Acknowledge an alert (mark as seen by operator)."""
        try:
            data = await redis_client.get(self.COLLECTION_KEY)
            if data:
                report = json.loads(data) if isinstance(data, str) else {}
                for alert in report.get("alerts", []):
                    if alert.get("alert_id") == alert_id:
                        alert["acknowledged"] = True
                        await redis_client.set(
                            self.COLLECTION_KEY,
                            json.dumps(report, ensure_ascii=False, default=str),
                        )
                        return True
        except Exception:
            pass
        return False

    # ── Serialization ───────────────────────────────────────────────────────

    def _report_to_dict(self, report: CollectionReport) -> Dict[str, Any]:
        return {
            "metrics_written": report.metrics_written,
            "anomalies_detected": report.anomalies_detected,
            "alerts": [
                {
                    "alert_id": a.alert_id,
                    "metric_name": a.metric_name,
                    "severity": a.severity,
                    "current_value": a.current_value,
                    "baseline_value": a.baseline_value,
                    "deviation_pct": round(a.deviation_pct, 4),
                    "description": a.description,
                    "detected_at": a.detected_at,
                    "acknowledged": a.acknowledged,
                }
                for a in report.alerts
            ],
            "collected_at": report.collected_at,
        }
