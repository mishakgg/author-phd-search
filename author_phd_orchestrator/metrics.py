from __future__ import annotations

from collections import Counter
from typing import Any

from .tools.validate import safe_int


def compare_predictions(
    predictions: list[dict[str, Any]],
    manual_rows: list[dict[str, Any]],
    *,
    key_fields: list[str],
    manual_year_column: str,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    manual_by_key = {tuple(str(row.get(field, "")) for field in key_fields): row for row in manual_rows}
    out = []
    counts: Counter[str] = Counter()
    for prediction in predictions:
        key = tuple(str(prediction.get(field, "")) for field in key_fields)
        manual = manual_by_key.get(key, {})
        pred_year = safe_int(prediction.get("phd_year"))
        manual_year = safe_int(manual.get(manual_year_column))
        status = "not_evaluable"
        if manual_year:
            status = "match" if pred_year == manual_year else "mismatch"
        counts[status] += 1
        out.append(
            {
                **prediction,
                "manual_phd_year": str(manual_year or ""),
                "comparison_status": status,
            }
        )
    summary = {
        "rows": len(out),
        "counts": dict(counts),
        "evaluated": counts["match"] + counts["mismatch"],
        "matches": counts["match"],
        "match_rate": counts["match"] / max(1, counts["match"] + counts["mismatch"]),
    }
    return out, summary

