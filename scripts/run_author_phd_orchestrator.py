#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from author_phd_orchestrator.runner import OrchestratorConfig, run_csv  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Run controlled author PhD-year orchestration.")
    parser.add_argument("--input", required=True, help="Input author CSV.")
    parser.add_argument("--output", required=True, help="Output prediction CSV.")
    parser.add_argument("--checkpoint", default="", help="Optional JSONL state checkpoint path.")
    parser.add_argument("--limit", type=int, default=0, help="Limit rows for test runs.")
    parser.add_argument("--no-search", action="store_true", help="Disable web search.")
    parser.add_argument("--no-llm", action="store_true", help="Disable LLM adjudication.")
    parser.add_argument("--providers", default="tavily,serper,exa", help="Comma-separated provider order.")
    parser.add_argument("--max-queries-per-row", type=int, default=8)
    parser.add_argument("--max-results-per-query", type=int, default=5)
    parser.add_argument("--max-searches-per-row", type=int, default=8)
    parser.add_argument("--max-fetches-per-row", type=int, default=12)
    parser.add_argument("--max-llm-calls-per-row", type=int, default=1)
    parser.add_argument("--llm-provider", choices=["openrouter", "openai"], default="openrouter")
    parser.add_argument("--llm-model", default="")
    args = parser.parse_args()

    config = OrchestratorConfig(
        search_enabled=not args.no_search,
        llm_enabled=not args.no_llm,
        providers=[part.strip() for part in args.providers.split(",") if part.strip()],
        max_queries_per_row=args.max_queries_per_row,
        max_results_per_query=args.max_results_per_query,
        max_searches_per_row=args.max_searches_per_row,
        max_fetches_per_row=args.max_fetches_per_row,
        max_llm_calls_per_row=args.max_llm_calls_per_row,
        llm_provider=args.llm_provider,
        llm_model=args.llm_model,
        checkpoint_path=args.checkpoint or None,
    )
    states = run_csv(args.input, args.output, config, limit=args.limit)
    summary = {
        "rows": len(states),
        "done": sum(1 for state in states if state.status == "done"),
        "needs_review": sum(1 for state in states if state.status == "needs_review"),
        "exact_years": sum(1 for state in states if (state.output or {}).get("phd_year")),
        "output": args.output,
        "checkpoint": args.checkpoint,
    }
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

