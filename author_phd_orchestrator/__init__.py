"""Controlled orchestration for academic author PhD-year search."""

from .runner import OrchestratorConfig, run_author, run_csv
from .state import AuthorState, EvidenceCandidate

__all__ = [
    "AuthorState",
    "EvidenceCandidate",
    "OrchestratorConfig",
    "run_author",
    "run_csv",
]

