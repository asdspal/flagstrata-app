"""Compact cost report over the run log plus the service's measured spend."""

import argparse
import json
import sys
import urllib.request
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--log", default="docs/run_log.jsonl")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    rows = [json.loads(line) for line in Path(args.log).read_text().splitlines() if line.strip()]
    spend = json.loads(urllib.request.urlopen("http://127.0.0.1:18080/api/spend", timeout=5).read())
    report = {
        "measured_spend_usd": round(spend["spent_usd"], 4),
        "cap_usd": spend["cap_usd"],
        "prompt_tokens": spend["prompt_tokens"],
        "completion_tokens": spend["completion_tokens"],
        "sessions_in_log": len(rows),
        "per_session_usd": round(spend["spent_usd"] / max(len(rows), 1), 5),
        "within_cap": spend["spent_usd"] < spend["cap_usd"],
    }
    text = (
        "# Cost report\n\n"
        f"- measured spend: ${report['measured_spend_usd']} against the ${report['cap_usd']} cap\n"
        f"- tokens: {report['prompt_tokens']:,} prompt + {report['completion_tokens']:,} completion\n"
        f"- sessions in the run log: {report['sessions_in_log']} "
        f"({report['per_session_usd']} per session)\n"
        "- covers the reported 320-session run and the discarded warmup run; "
        "the spend tracker is per-process and resets if the API restarts\n"
    )
    Path("docs/cost_report.md").write_text(text)
    print(json.dumps(report, indent=2))
    if args.check:
        return 0 if report["within_cap"] and report["measured_spend_usd"] > 0 else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
