#!/usr/bin/env python3
"""Manually trigger a self-evolution cycle.

This script runs the full evolution pipeline:
  1. Collect  — Aggregate recent experiences from Redis Stream
  2. Mine     — Run pattern mining on collected experiences
  3. Distill  — Convert patterns into actionable improvements
  4. Validate — (Optional) run A/B validation on proposed changes

Usage:
    python scripts/evolution_run.py
    python scripts/evolution_run.py --skip-validation
    python scripts/evolution_run.py --dry-run
    python scripts/evolution_run.py --verbose
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from app.evolution.experience_collector import ExperienceCollector
from app.evolution.pattern_miner import PatternMiner, MiningReport
from app.evolution.distiller import Distiller, DistillationReport
from app.evolution.prompt_optimizer import PromptOptimizer, PromptStatus
from app.evolution.ab_validator import ABValidator


# ── ASCII banner ────────────────────────────────────────────────────────────

BANNER = r"""
╔══════════════════════════════════════════════════════════╗
║   Self-Evolution Engine — Manual Cycle Trigger           ║
║                                                          ║
║   Pipeline: Collect → Mine → Distill → Validate          ║
╚══════════════════════════════════════════════════════════╝
"""


# ── Step implementations ────────────────────────────────────────────────────

async def step_collect(verbose: bool = False) -> dict:
    """Step 1: Collect recent experiences."""
    print("\n  [1/4] Collecting experiences …")
    collector = ExperienceCollector()

    stream_len = await collector.get_stream_length()
    print(f"    Stream length: {stream_len}")

    if stream_len < 10:
        print(f"    [!] Low experience count ({stream_len}). Results may be noisy.")

    # Get feedback stats
    stats = await collector.get_feedback_stats(window_minutes=60)
    print(f"    Feedback (last 60m): 👍 {stats['thumbs_up']} | 👎 {stats['thumbs_down']}")
    print(f"    Implicit: regenerate={stats['regenerate']}, modify={stats['modify']}")

    experiences = await collector.get_recent(count=100)
    print(f"    Retrieved {len(experiences)} recent experiences.")

    return {
        "stream_length": stream_len,
        "experiences_retrieved": len(experiences),
        "feedback_stats": stats,
        "experiences": experiences if verbose else [],
    }


def step_mine(dry_run: bool = False, verbose: bool = False) -> dict:
    """Step 2: Mine patterns from collected experiences."""
    print("\n  [2/4] Mining patterns …")
    miner = PatternMiner()

    if dry_run:
        print("    [DRY RUN] Would mine patterns here.")
        return {"status": "dry_run", "message": "Mining skipped in dry-run mode."}

    result = miner.mine(min_experiences=10)  # Lower threshold for manual trigger
    status = result.get("status", "unknown")
    if status == "insufficient_data":
        print(f"    [!] Insufficient data: need at least 10 experiences.")
        return result

    report_data = result
    successful = len(report_data.get("successful_patterns", []))
    failures = len(report_data.get("failure_patterns", []))
    emerging = len(report_data.get("emerging_needs", []))

    print(f"    Successful patterns:  {successful}")
    print(f"    Failure patterns:     {failures}")
    print(f"    Emerging needs:       {emerging}")

    if verbose and successful > 0:
        for pat in report_data.get("successful_patterns", [])[:3]:
            print(f"      - Intent: {pat.get('intents', ['unknown'])[0]}, "
                  f"n={pat.get('sample_size', 0)}, "
                  f"confidence={pat.get('avg_confidence', 0):.2f}")

    if verbose and failures > 0:
        for pat in report_data.get("failure_patterns", [])[:3]:
            print(f"      - Intent: {pat.get('intents', ['unknown'])[0]}, "
                  f"n={pat.get('sample_size', 0)}, "
                  f"errors={pat.get('common_errors', [])[:2]}")

    if verbose and emerging > 0:
        for pat in report_data.get("emerging_needs", [])[:3]:
            print(f"      - Intent: {pat.get('intents', ['unknown'])[0]}, "
                  f"n={pat.get('sample_size', 0)}")

    return report_data


def step_distill(mining_result: dict, dry_run: bool = False, verbose: bool = False) -> dict:
    """Step 3: Distill patterns into actionable improvements."""
    print("\n  [3/4] Distilling improvements …")

    if dry_run:
        print("    [DRY RUN] Would distill patterns here.")
        return {"status": "dry_run", "message": "Distillation skipped in dry-run mode."}

    if mining_result.get("status") == "insufficient_data":
        print("    [skip] No patterns to distill (insufficient data).")
        return {"status": "skipped", "reason": "insufficient_data"}

    # Convert dict back to MiningReport
    report = MiningReport(
        total_experiences_analyzed=mining_result.get("total_experiences_analyzed", 0),
    )
    # Parse successful patterns
    for sp in mining_result.get("successful_patterns", []):
        from app.evolution.pattern_miner import PatternCluster
        cluster = PatternCluster(
            cluster_id=sp.get("cluster_id", ""),
            label="successful",
            intents=sp.get("intents", []),
            sample_size=sp.get("sample_size", 0),
            avg_confidence=sp.get("avg_confidence", 0),
            avg_latency_ms=sp.get("avg_latency_ms", 0),
            keywords=sp.get("keywords", []),
        )
        report.successful_patterns.append(cluster)

    for fp in mining_result.get("failure_patterns", []):
        from app.evolution.pattern_miner import PatternCluster
        cluster = PatternCluster(
            cluster_id=fp.get("cluster_id", ""),
            label="failing",
            intents=fp.get("intents", []),
            common_errors=fp.get("common_errors", []),
            sample_size=fp.get("sample_size", 0),
            avg_latency_ms=fp.get("avg_latency_ms", 0),
        )
        report.failure_patterns.append(cluster)

    for en in mining_result.get("emerging_needs", []):
        from app.evolution.pattern_miner import PatternCluster
        cluster = PatternCluster(
            cluster_id=en.get("cluster_id", ""),
            label="emerging_need",
            intents=en.get("intents", []),
            sample_size=en.get("sample_size", 0),
            keywords=en.get("keywords", []),
        )
        report.emerging_needs.append(cluster)

    distiller = Distiller()
    dist_report = distiller.distill(report)

    print(f"    Total actions:        {len(dist_report.actions)}")
    print(f"    Auto-applied:          {len(dist_report.auto_applied)}")
    print(f"    Pending human review:  {len(dist_report.pending_review)}")

    if verbose:
        for action in dist_report.actions:
            status = "[AUTO]" if not action.requires_review else "[REVIEW]"
            print(f"      {status} [{action.target.value}] {action.description[:100]}")

    return distiller.to_dict()


async def step_validate(
    distillation_result: dict,
    skip: bool = False,
    dry_run: bool = False,
    verbose: bool = False,
) -> dict:
    """Step 4: (Optional) Run A/B validation on proposed changes."""
    print("\n  [4/4] Validating changes …")

    if skip:
        print("    [skip] Validation skipped (--skip-validation).")
        return {"status": "skipped", "reason": "explicitly_skipped"}

    if dry_run:
        print("    [DRY RUN] Would run A/B validation here.")
        return {"status": "dry_run", "message": "Validation skipped in dry-run mode."}

    actions = distillation_result.get("actions", [])
    if not actions:
        print("    No actions to validate.")
        return {"status": "no_actions"}

    # For demo: create a test A/B test for the first prompt-related action
    validator = ABValidator()

    # Check if there's a prompt-related action to validate
    prompt_actions = [
        a for a in actions
        if a.get("target") in ("skills", "prompt")
    ]

    if not prompt_actions:
        print("    No prompt-related actions to validate.")
        return {"status": "no_prompt_actions"}

    # Create a dummy A/B test for demonstration
    print(f"    Found {len(prompt_actions)} prompt-related actions.")
    if verbose:
        for action in prompt_actions[:3]:
            print(f"      - {action.get('description', '')[:120]}")

    # In a real system, this would create actual A/B tests
    return {
        "status": "validation_ready",
        "actions_to_validate": len(prompt_actions),
        "message": "Validation ready — launch A/B tests for prompt changes.",
    }


# ── Summary ─────────────────────────────────────────────────────────────────

def print_summary(
    collection: dict,
    mining: dict,
    distillation: dict,
    validation: dict,
    duration_seconds: float,
) -> None:
    """Print a formatted summary of the evolution cycle."""
    print()
    print("╔══════════════════════════════════════════════════════════╗")
    print("║   Evolution Cycle Summary                                ║")
    print("╠══════════════════════════════════════════════════════════╣")

    exp_count = collection.get("experiences_retrieved", 0)
    print(f"║   Experiences:      {exp_count:<5}                            ║")

    if mining.get("status") == "insufficient_data":
        print(f"║   Mining:           Insufficient data                   ║")
    else:
        s = len(mining.get("successful_patterns", []))
        f = len(mining.get("failure_patterns", []))
        e = len(mining.get("emerging_needs", []))
        print(f"║   Patterns:         {s} success, {f} fail, {e} emerging        ║")

    total = len(distillation.get("actions", []))
    auto = len(distillation.get("auto_applied", []))
    review = len(distillation.get("pending_review", []))
    print(f"║   Actions:          {total} total ({auto} auto, {review} review) ║")

    val_status = validation.get("status", "skipped")
    print(f"║   Validation:       {val_status:<38} ║")

    print(f"║   Duration:         {duration_seconds:.1f}s                          ║")
    print(f"║   Timestamp:        {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')}         ║")
    print("╚══════════════════════════════════════════════════════════╝")
    print()


# ── Main ────────────────────────────────────────────────────────────────────

async def main(
    skip_validation: bool = False,
    dry_run: bool = False,
    verbose: bool = False,
    output_json: str | None = None,
) -> None:
    """Run the full self-evolution cycle."""
    print(BANNER)
    started = datetime.now(timezone.utc)

    if dry_run:
        print("  *** DRY RUN MODE — no persistent changes will be made ***")

    # Step 1: Collect
    collection = await step_collect(verbose=verbose)

    # Step 2: Mine
    mining = step_mine(dry_run=dry_run, verbose=verbose)

    # Step 3: Distill
    distillation = step_distill(mining, dry_run=dry_run, verbose=verbose)

    # Step 4: Validate
    validation = await step_validate(
        distillation,
        skip=skip_validation,
        dry_run=dry_run,
        verbose=verbose,
    )

    duration = (datetime.now(timezone.utc) - started).total_seconds()
    print_summary(collection, mining, distillation, validation, duration)

    # Output full JSON if requested
    if output_json:
        full_report = {
            "cycle_timestamp": started.isoformat(),
            "duration_seconds": duration,
            "dry_run": dry_run,
            "collection": collection,
            "mining": mining,
            "distillation": distillation,
            "validation": validation,
        }

        # Remove verbose experience data from JSON output
        if not verbose:
            full_report["collection"].pop("experiences", None)

        output_path = Path(output_json)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(
            json.dumps(full_report, ensure_ascii=False, indent=2, default=str),
            encoding="utf-8",
        )
        print(f"  [OK] Full report saved to {output_json}")

    print("  Evolution cycle complete.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Manually trigger a self-evolution cycle."
    )
    parser.add_argument(
        "--skip-validation",
        action="store_true",
        help="Skip the A/B validation step.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Run without persisting any changes.",
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Print detailed output.",
    )
    parser.add_argument(
        "--output", "-o",
        type=str,
        default=None,
        help="Path to save JSON report.",
    )
    args = parser.parse_args()

    asyncio.run(main(
        skip_validation=args.skip_validation,
        dry_run=args.dry_run,
        verbose=args.verbose,
        output_json=args.output,
    ))
