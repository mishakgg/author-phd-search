#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from author_phd_orchestrator.io import read_csv, write_csv  # noqa: E402
from author_phd_orchestrator.metrics import compare_predictions  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate locked PhD-year predictions against manual labels.")
    parser.add_argument("--predictions", required=True)
    parser.add_argument("--manual", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--summary-json", default="")
    parser.add_argument("--manual-year-column", default="manual_phd_year")
    parser.add_argument("--key-fields", default="filename,doi,author_position,author_name")
    args = parser.parse_args()

    key_fields = [field.strip() for field in args.key_fields.split(",") if field.strip()]
    rows, summary = compare_predictions(
        read_csv(args.predictions),
        read_csv(args.manual),
        key_fields=key_fields,
        manual_year_column=args.manual_year_column,
    )
    write_csv(args.output, rows)
    if args.summary_json:
        Path(args.summary_json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.summary_json).write_text(json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

