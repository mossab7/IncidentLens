#!/usr/bin/env python3
"""Run the versioned, fully offline deterministic finding contract evaluation."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.evaluation.findings import evaluate_corpus, load_corpus  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--offline",
        action="store_true",
        help="required acknowledgement: evaluation never uses network",
    )
    parser.add_argument(
        "--strict", action="store_true", help="exit nonzero unless every contract gate passes"
    )
    parser.add_argument("--output", type=Path, help="optional JSON report path")
    args = parser.parse_args()
    if not args.offline:
        parser.error("--offline is required; this evaluator does not access external services")
    corpus, digest = load_corpus()
    report = evaluate_corpus(corpus, digest)
    report["run"] = {
        "command": " ".join(["uv", "run", "python", *sys.argv]),
        "completed_at_utc": datetime.now(UTC).isoformat(),
    }
    rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    print(rendered, end="")
    return 0 if report["passed"] or not args.strict else 1


if __name__ == "__main__":
    raise SystemExit(main())
