"""M6 readout: analyse the reported run log into lift, intervals, cost, and sample-ratio checks."""

import argparse
import json
import math
from collections import Counter
from pathlib import Path
from typing import Any

from app.config import get_settings


def wilson_interval(successes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    margin = z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n) / denom
    return (max(0.0, centre - margin), min(1.0, centre + margin))


def diff_interval(p1: float, n1: int, p2: float, n2: int, z: float = 1.96) -> tuple[float, float]:
    if n1 == 0 or n2 == 0:
        return (0.0, 0.0)
    diff = p1 - p2
    se = math.sqrt(p1 * (1 - p1) / n1 + p2 * (1 - p2) / n2)
    return (diff - z * se, diff + z * se)


def analyse(rows: list[dict[str, Any]], token: str) -> dict[str, Any]:
    run_rows = [r for r in rows if r.get("run_token") == token]
    arms: dict[str, list[dict[str, Any]]] = {}
    for r in run_rows:
        arms.setdefault(r.get("arm") or "unknown", []).append(r)

    valid = {"correct", "refused_correct"}
    per_arm: dict[str, dict[str, Any]] = {}
    for arm, rs in sorted(arms.items()):
        verdicts = Counter(r["verdict"] for r in rs)
        n = len(rs)
        valid_n = sum(verdicts[v] for v in valid)
        rate = valid_n / n if n else 0.0
        lo, hi = wilson_interval(valid_n, n)
        latencies = sorted(r["latency_ms"] for r in rs if r.get("latency_ms"))
        per_arm[arm] = {
            "sessions": n,
            "verdicts": dict(verdicts),
            "valid_insights": valid_n,
            "valid_rate": rate,
            "valid_rate_ci95": [lo, hi],
            "latency_p50_ms": latencies[len(latencies) // 2] if latencies else None,
            "latency_p95_ms": latencies[int(len(latencies) * 0.95) - 1] if latencies else None,
        }

    control = per_arm.get("control", {})
    variant = per_arm.get("variant", {})
    lift = None
    lift_ci = None
    if control.get("sessions") and variant.get("sessions"):
        lift = variant["valid_rate"] - control["valid_rate"]
        lift_ci = list(diff_interval(variant["valid_rate"], variant["sessions"], control["valid_rate"], control["sessions"]))

    # sample ratio check: expect ~50/50 control/variant
    nc, nv = control.get("sessions", 0), variant.get("sessions", 0)
    total = nc + nv
    ratio_ok = total > 0 and abs(nc / total - 0.5) < 0.075

    held_back = [r for r in run_rows if r.get("held_back")]
    held_back_summary = Counter((r.get("arm"), r["verdict"]) for r in held_back)

    families: dict[str, Counter[str]] = {}
    for r in run_rows:
        families.setdefault(r.get("family") or "unknown", Counter())[f'{r.get("arm")}:{r["verdict"]}'] += 1

    return {
        "run_token": token,
        "sessions": len(run_rows),
        "per_arm": per_arm,
        "lift_variant_minus_control": lift,
        "lift_ci95": lift_ci,
        "sample_ratio": {"control": nc, "variant": nv, "ok": ratio_ok},
        "held_back": {f"{k[0]}:{k[1]}": v for k, v in held_back_summary.items()},
        "families": {f: dict(c) for f, c in sorted(families.items())},
        "errors": sum(1 for r in run_rows if r["verdict"] == "error"),
    }


def render_markdown(analysis: dict[str, Any]) -> str:
    lines = [
        "# FlagStrata reported-run readout",
        "",
        f"run token: `{analysis['run_token']}` — sessions: {analysis['sessions']}",
        "",
        "## Headline: meta-experiment valid-cohort-insight rate",
        "",
        "| arm | sessions | valid insights | valid rate | 95% CI | p50 ms | p95 ms |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for arm, stats in analysis["per_arm"].items():
        lo, hi = stats["valid_rate_ci95"]
        lines.append(
            f"| {arm} | {stats['sessions']} | {stats['valid_insights']} | "
            f"{stats['valid_rate']:.3f} | [{lo:.3f}, {hi:.3f}] | {stats['latency_p50_ms']} | {stats['latency_p95_ms']} |"
        )
    lift = analysis["lift_variant_minus_control"]
    if lift is not None and analysis["lift_ci95"]:
        lo, hi = analysis["lift_ci95"]
        lines += [
            "",
            f"**lift (variant − control): {lift:+.3f}** 95% CI [{lo:+.3f}, {hi:+.3f}]",
            "",
            (
                f"sample ratio check: control={analysis['sample_ratio']['control']} "
                f"variant={analysis['sample_ratio']['variant']} "
                f"({'ok' if analysis['sample_ratio']['ok'] else 'SUSPECT'})"
            ),
            "",
            "## verdict mix per family",
            "",
        ]
        for family, counts in analysis["families"].items():
            lines.append(f"- `{family}`: {counts}")
        lines += [
            "",
            "## held-back family (oracle honesty check)",
            "",
            f"`{analysis['held_back']}`",
            "",
            f"harness-level errors: {analysis['errors']}",
        ]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--token", default=None)
    parser.add_argument("--out", default="docs/readout.md")
    args = parser.parse_args()
    settings = get_settings()
    rows = [json.loads(line) for line in Path(settings.run_log_path).read_text().splitlines() if line.strip()]
    token = args.token or max((r.get("run_token") or "" for r in rows), default="")
    analysis = analyse(rows, token)
    Path(args.out).write_text(render_markdown(analysis))
    Path("docs/readout.json").write_text(json.dumps(analysis, indent=2, sort_keys=True))
    print(json.dumps({k: analysis[k] for k in ("run_token", "sessions", "lift_variant_minus_control", "lift_ci95", "sample_ratio")}, indent=2))


if __name__ == "__main__":
    main()
