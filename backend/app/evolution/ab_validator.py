"""ABValidator — validates A/B test results with statistical rigor.

Responsibilities:
  - Split traffic between old and new prompt/skill
  - Measure success rate, latency, user satisfaction
  - Statistical significance testing (z-test for proportions, Welch's t-test)
  - Automatically promote winner when significance threshold is met
  - Generate validation reports
"""

from __future__ import annotations

import json
import logging
import math
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from app.core.redis_client import redis_client
from app.evolution.prompt_optimizer import PromptOptimizer, PromptStatus

logger = logging.getLogger(__name__)


@dataclass
class ABTestConfig:
    """Configuration for an A/B test."""
    test_id: str = ""
    name: str = ""                      # Human-readable name
    prompt_id: str = ""                 # The prompt being tested
    control_version: int = 1            # Baseline (A)
    treatment_version: int = 2          # Variant (B)
    traffic_split: float = 0.5          # Fraction of traffic to treatment
    min_sample_size: int = 100          # Minimum samples per arm before concluding
    significance_level: float = 0.05    # p-value threshold
    min_effect_size: float = 0.02       # Minimum practical difference
    metrics: List[str] = field(default_factory=lambda: [
        "success_rate", "avg_latency_ms", "user_satisfaction"
    ])
    started_at: str = ""
    concluded_at: Optional[str] = None
    status: str = "pending"            # pending, running, completed, failed


@dataclass
class ArmResults:
    """Results for one arm of an A/B test."""
    version: int = 1
    total_requests: int = 0
    successes: int = 0
    failures: int = 0
    total_latency_ms: float = 0.0
    thumbs_up: int = 0
    thumbs_down: int = 0
    token_efficiency_sum: float = 0.0

    @property
    def success_rate(self) -> float:
        return self.successes / self.total_requests if self.total_requests > 0 else 0.0

    @property
    def avg_latency_ms(self) -> float:
        return self.total_latency_ms / self.total_requests if self.total_requests > 0 else 0.0

    @property
    def satisfaction_rate(self) -> float:
        total_feedback = self.thumbs_up + self.thumbs_down
        return self.thumbs_up / total_feedback if total_feedback > 0 else 0.0


@dataclass
class ValidationReport:
    """Complete A/B validation report."""
    test_id: str = ""
    control: Optional[ArmResults] = None
    treatment: Optional[ArmResults] = None
    success_rate_pvalue: Optional[float] = None
    success_rate_significant: bool = False
    latency_pvalue: Optional[float] = None
    latency_significant: bool = False
    satisfaction_pvalue: Optional[float] = None
    satisfaction_significant: bool = False
    winner: Optional[int] = None  # Winning version
    recommendation: str = ""
    generated_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class ABValidator:
    """Statistical validator for A/B tests on prompts and skills.

    Usage::

        validator = ABValidator()
        test_id = await validator.start_test(
            name="Explain prompt optimization",
            prompt_id="teaching_explain",
            control_version=3,
            treatment_version=4,
        )
        # … run test, collect data …
        report = await validator.validate(test_id)
        if report.winner:
            await validator.promote_winner(test_id)
    """

    AB_CONFIG_PREFIX = "evolution:ab_config:"
    AB_RESULTS_PREFIX = "evolution:ab_results:"

    def __init__(self) -> None:
        self.optimizer = PromptOptimizer()

    # ── Test lifecycle ──────────────────────────────────────────────────────

    async def start_test(
        self,
        name: str,
        prompt_id: str,
        control_version: int,
        treatment_version: int,
        traffic_split: float = 0.5,
        min_sample_size: int = 100,
        significance_level: float = 0.05,
    ) -> str:
        """Start a new A/B test and return its ID."""
        # Verify both versions exist
        ctrl = await self.optimizer.get_version(prompt_id, control_version)
        trt = await self.optimizer.get_version(prompt_id, treatment_version)
        if not ctrl or not trt:
            raise ValueError(f"One or both versions not found: {prompt_id} v{control_version}/v{treatment_version}")

        test_id = f"ab_{prompt_id}_{control_version}_v{treatment_version}_{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"

        config = ABTestConfig(
            test_id=test_id,
            name=name,
            prompt_id=prompt_id,
            control_version=control_version,
            treatment_version=treatment_version,
            traffic_split=traffic_split,
            min_sample_size=min_sample_size,
            significance_level=significance_level,
            started_at=datetime.now(timezone.utc).isoformat(),
            status="running",
        )

        await redis_client.set(
            f"{self.AB_CONFIG_PREFIX}{test_id}",
            json.dumps(self._config_to_dict(config), ensure_ascii=False),
        )
        await redis_client.expire(f"{self.AB_CONFIG_PREFIX}{test_id}", 30 * 24 * 3600)

        # Initialize empty results for both arms
        for ver in [control_version, treatment_version]:
            await redis_client.set(
                f"{self.AB_RESULTS_PREFIX}{test_id}:v{ver}",
                json.dumps(self._arm_to_dict(ArmResults(version=ver))),
            )
            await redis_client.expire(f"{self.AB_RESULTS_PREFIX}{test_id}:v{ver}", 30 * 24 * 3600)

        # Also integrate with the prompt optimizer's AB test
        await self.optimizer.start_ab_test(
            prompt_id, control_version, treatment_version, traffic_split, min_sample_size
        )

        logger.info("A/B test started: %s (ctrl=v%d, trt=v%d)", test_id, control_version, treatment_version)
        return test_id

    async def get_test_config(self, test_id: str) -> Optional[ABTestConfig]:
        """Retrieve A/B test configuration."""
        data = await redis_client.get(f"{self.AB_CONFIG_PREFIX}{test_id}")
        if not data:
            return None
        return self._dict_to_config(json.loads(data) if isinstance(data, str) else {})

    # ── Data recording ──────────────────────────────────────────────────────

    async def record_observation(
        self,
        test_id: str,
        version: int,
        success: bool,
        latency_ms: float,
        thumbs_up: bool = False,
        thumbs_down: bool = False,
        token_efficiency: float = 0.0,
    ) -> None:
        """Record a single observation for one arm of the test."""
        key = f"{self.AB_RESULTS_PREFIX}{test_id}:v{version}"
        data = await redis_client.get(key)
        if not data:
            logger.warning("No results key for test %s v%d", test_id, version)
            return

        arm = self._dict_to_arm(json.loads(data) if isinstance(data, str) else {})
        arm.total_requests += 1
        if success:
            arm.successes += 1
        else:
            arm.failures += 1
        arm.total_latency_ms += latency_ms
        if thumbs_up:
            arm.thumbs_up += 1
        if thumbs_down:
            arm.thumbs_down += 1
        arm.token_efficiency_sum += token_efficiency

        await redis_client.set(key, json.dumps(self._arm_to_dict(arm)))

    async def get_arm_results(self, test_id: str, version: int) -> Optional[ArmResults]:
        """Get current results for one arm."""
        data = await redis_client.get(f"{self.AB_RESULTS_PREFIX}{test_id}:v{version}")
        if not data:
            return None
        return self._dict_to_arm(json.loads(data) if isinstance(data, str) else {})

    # ── Validation ──────────────────────────────────────────────────────────

    async def validate(self, test_id: str) -> ValidationReport:
        """Run statistical validation on an A/B test.

        Performs z-tests for proportions (success rate, satisfaction) and
        Welch's t-test for latency.  Returns a ValidationReport with
        significance conclusions.
        """
        config = await self.get_test_config(test_id)
        if not config:
            return ValidationReport(test_id=test_id, recommendation="Test not found.")

        control_arm = await self.get_arm_results(test_id, config.control_version)
        treatment_arm = await self.get_arm_results(test_id, config.treatment_version)

        if not control_arm or not treatment_arm:
            return ValidationReport(test_id=test_id, recommendation="Missing arm data.")

        report = ValidationReport(
            test_id=test_id,
            control=control_arm,
            treatment=treatment_arm,
        )

        # Check minimum sample size
        if control_arm.total_requests < config.min_sample_size or treatment_arm.total_requests < config.min_sample_size:
            report.recommendation = (
                f"Insufficient sample size: "
                f"control={control_arm.total_requests}/{config.min_sample_size}, "
                f"treatment={treatment_arm.total_requests}/{config.min_sample_size}. "
                f"Continue collecting data."
            )
            return report

        # ── Z-test for success rate ─────────────────────────────────────────
        p1 = control_arm.success_rate
        p2 = treatment_arm.success_rate
        n1 = control_arm.total_requests
        n2 = treatment_arm.total_requests

        if p1 > 0 and p2 > 0 and n1 > 0 and n2 > 0:
            p_pool = (control_arm.successes + treatment_arm.successes) / (n1 + n2)
            se = math.sqrt(p_pool * (1 - p_pool) * (1 / n1 + 1 / n2))
            if se > 0:
                z_stat = (p2 - p1) / se
                # Two-tailed p-value from z-statistic (normal approximation)
                report.success_rate_pvalue = 2 * (1 - self._norm_cdf(abs(z_stat)))
                report.success_rate_significant = (
                    report.success_rate_pvalue < config.significance_level
                )

        # ── Welch's t-test for latency ──────────────────────────────────────
        m1 = control_arm.avg_latency_ms
        m2 = treatment_arm.avg_latency_ms
        # Approximate variance with Poisson-like assumption for latencies
        var1 = m1 * m1 / max(n1, 1)
        var2 = m2 * m2 / max(n2, 1)
        se_latency = math.sqrt(var1 / n1 + var2 / n2)
        if se_latency > 0:
            t_stat = (m1 - m2) / se_latency
            # Welch-Satterthwaite degrees of freedom (simplified)
            df_num = (var1 / n1 + var2 / n2) ** 2
            df_den = (var1 / n1) ** 2 / (n1 - 1) + (var2 / n2) ** 2 / (n2 - 1) if n1 > 1 and n2 > 1 else 1
            df = df_num / df_den if df_den > 0 else 1
            # Approximate p-value from t-distribution
            report.latency_pvalue = 2 * (1 - self._t_cdf(abs(t_stat), df))
            report.latency_significant = (
                report.latency_pvalue < config.significance_level
            )

        # ── Z-test for satisfaction ─────────────────────────────────────────
        s1 = control_arm.satisfaction_rate
        s2 = treatment_arm.satisfaction_rate
        if s1 > 0 and s2 > 0:
            sp1 = control_arm.thumbs_up
            sp2 = treatment_arm.thumbs_up
            sn1 = control_arm.thumbs_up + control_arm.thumbs_down
            sn2 = treatment_arm.thumbs_up + treatment_arm.thumbs_down
            if sn1 > 0 and sn2 > 0:
                s_pool = (sp1 + sp2) / (sn1 + sn2)
                s_se = math.sqrt(s_pool * (1 - s_pool) * (1 / sn1 + 1 / sn2))
                if s_se > 0:
                    z_stat_s = (s2 - s1) / s_se
                    report.satisfaction_pvalue = 2 * (1 - self._norm_cdf(abs(z_stat_s)))
                    report.satisfaction_significant = (
                        report.satisfaction_pvalue < config.significance_level
                    )

        # ── Determine winner ────────────────────────────────────────────────
        treatment_wins = 0
        control_wins = 0

        if report.success_rate_significant:
            if p2 > p1 + config.min_effect_size:
                treatment_wins += 1
            elif p1 > p2 + config.min_effect_size:
                control_wins += 1

        if report.latency_significant:
            if m2 < m1:  # Lower latency is better
                treatment_wins += 1
            elif m1 < m2:
                control_wins += 1

        if report.satisfaction_significant:
            if s2 > s1 + config.min_effect_size:
                treatment_wins += 1
            elif s1 > s2 + config.min_effect_size:
                control_wins += 1

        if treatment_wins > control_wins:
            report.winner = config.treatment_version
            report.recommendation = (
                f"Treatment (v{config.treatment_version}) wins on "
                f"{treatment_wins}/{treatment_wins + control_wins} significant metrics. "
                f"Recommended: promote to active."
            )
        elif control_wins > treatment_wins:
            report.winner = config.control_version
            report.recommendation = (
                f"Control (v{config.control_version}) remains better. "
                f"Treatment does not improve metrics."
            )
        else:
            report.recommendation = (
                "No statistically significant difference detected. "
                "Consider increasing sample size or accepting parity."
            )

        return report

    async def promote_winner(self, test_id: str) -> Dict[str, Any]:
        """Promote the winning version to ACTIVE if one exists."""
        report = await self.validate(test_id)
        if report.winner:
            config = await self.get_test_config(test_id)
            if config:
                await self.optimizer.activate_version(config.prompt_id, report.winner)
                config.status = "completed"
                config.concluded_at = datetime.now(timezone.utc).isoformat()
                await redis_client.set(
                    f"{self.AB_CONFIG_PREFIX}{test_id}",
                    json.dumps(self._config_to_dict(config), ensure_ascii=False),
                )
                logger.info("Promoted winner v%d for test %s", report.winner, test_id)
                return {"status": "promoted", "winner": report.winner, "test_id": test_id}
        return {"status": "no_winner", "reason": report.recommendation}

    # ── Statistical helpers ─────────────────────────────────────────────────

    def _norm_cdf(self, x: float) -> float:
        """Approximation of the standard normal CDF."""
        # Abramowitz and Stegun approximation
        if x < 0:
            return 1 - self._norm_cdf(-x)
        b = [0.319381530, -0.356563782, 1.781477937, -1.821255978, 1.330274429]
        t = 1 / (1 + 0.2316419 * x)
        poly = 0.0
        for coeff in reversed(b):
            poly = poly * t + coeff
        pdf = math.exp(-0.5 * x * x) / math.sqrt(2 * math.pi)
        return 1 - pdf * poly

    def _t_cdf(self, t: float, df: float) -> float:
        """Approximation of Student's t-distribution CDF using beta function."""
        if df <= 0:
            return self._norm_cdf(t)
        # Use the relationship with the incomplete beta function
        x = df / (df + t * t)
        # Approximation using regularized incomplete beta
        return 1 - 0.5 * self._regularized_beta(0.5 * df, 0.5, x)

    def _regularized_beta(self, a: float, b: float, x: float) -> float:
        """Approximation of regularized incomplete beta function I_x(a, b)."""
        if x > (a + 1) / (a + b + 2):
            return 1 - self._regularized_beta(b, a, 1 - x)
        # Use continued fraction representation
        front = math.exp(
            math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
            + a * math.log(x) + b * math.log(1 - x)
        ) / a
        # Lentz's continued fraction
        f = 1.0
        c = 1.0
        d = 1.0 - (a + b) * x / (a + 1)
        if abs(d) < 1e-30:
            d = 1e-30
        d = 1.0 / d
        h = d
        for m in range(1, 100):
            m2 = 2 * m
            # Even step
            aa = m * (b - m) * x / ((a + m2 - 1) * (a + m2))
            d = 1.0 + aa * d
            if abs(d) < 1e-30:
                d = 1e-30
            c = 1.0 + aa / c
            if abs(c) < 1e-30:
                c = 1e-30
            d = 1.0 / d
            h *= d * c
            # Odd step
            aa = -(a + m) * (a + b + m) * x / ((a + m2) * (a + m2 + 1))
            d = 1.0 + aa * d
            if abs(d) < 1e-30:
                d = 1e-30
            c = 1.0 + aa / c
            if abs(c) < 1e-30:
                c = 1e-30
            d = 1.0 / d
            del_ = d * c
            h *= del_
            if abs(del_ - 1.0) < 1e-10:
                break
        return front * (h - 1.0)

    # ── Serialization helpers ───────────────────────────────────────────────

    def _config_to_dict(self, c: ABTestConfig) -> Dict[str, Any]:
        return {
            "test_id": c.test_id,
            "name": c.name,
            "prompt_id": c.prompt_id,
            "control_version": c.control_version,
            "treatment_version": c.treatment_version,
            "traffic_split": c.traffic_split,
            "min_sample_size": c.min_sample_size,
            "significance_level": c.significance_level,
            "min_effect_size": c.min_effect_size,
            "metrics": c.metrics,
            "started_at": c.started_at,
            "concluded_at": c.concluded_at,
            "status": c.status,
        }

    @staticmethod
    def _dict_to_config(d: Dict[str, Any]) -> ABTestConfig:
        return ABTestConfig(
            test_id=d.get("test_id", ""),
            name=d.get("name", ""),
            prompt_id=d.get("prompt_id", ""),
            control_version=d.get("control_version", 1),
            treatment_version=d.get("treatment_version", 2),
            traffic_split=d.get("traffic_split", 0.5),
            min_sample_size=d.get("min_sample_size", 100),
            significance_level=d.get("significance_level", 0.05),
            min_effect_size=d.get("min_effect_size", 0.02),
            metrics=d.get("metrics", []),
            started_at=d.get("started_at", ""),
            concluded_at=d.get("concluded_at"),
            status=d.get("status", "pending"),
        )

    @staticmethod
    def _arm_to_dict(a: ArmResults) -> Dict[str, Any]:
        return {
            "version": a.version,
            "total_requests": a.total_requests,
            "successes": a.successes,
            "failures": a.failures,
            "total_latency_ms": a.total_latency_ms,
            "thumbs_up": a.thumbs_up,
            "thumbs_down": a.thumbs_down,
            "token_efficiency_sum": a.token_efficiency_sum,
        }

    @staticmethod
    def _dict_to_arm(d: Dict[str, Any]) -> ArmResults:
        return ArmResults(
            version=d.get("version", 1),
            total_requests=d.get("total_requests", 0),
            successes=d.get("successes", 0),
            failures=d.get("failures", 0),
            total_latency_ms=d.get("total_latency_ms", 0.0),
            thumbs_up=d.get("thumbs_up", 0),
            thumbs_down=d.get("thumbs_down", 0),
            token_efficiency_sum=d.get("token_efficiency_sum", 0.0),
        )
