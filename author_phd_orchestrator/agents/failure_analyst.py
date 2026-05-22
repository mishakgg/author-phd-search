from __future__ import annotations

from typing import Any

from .llm import LLMConfig, chat_json

SYSTEM_PROMPT = """You classify pipeline failures for author PhD-year search.

Use the manual year only as post-run evaluation. Do not treat it as public evidence.

Return JSON only:
{
  "failure_type": "wrong_person" | "wrong_year_from_range_start" | "appointment_or_event_year" | "current_student_confusion" | "correct_source_found_parser_failed" | "correct_source_found_llm_failed" | "search_missed_source" | "manual_label_conflicts_with_public_evidence" | "unknown",
  "root_cause": "short explanation",
  "suggested_rule_change": "short concrete suggestion",
  "confidence": number
}
"""


def analyze_failure(prediction: dict[str, Any], manual_row: dict[str, Any], evidence_trace: dict[str, Any], config: LLMConfig | None = None) -> dict[str, Any]:
    payload = {
        "prediction": prediction,
        "manual_evaluation_row": manual_row,
        "evidence_trace": evidence_trace,
    }
    return chat_json(SYSTEM_PROMPT, payload, config=config)

