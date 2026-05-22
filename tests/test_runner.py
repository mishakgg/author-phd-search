from author_phd_orchestrator.runner import OrchestratorConfig, run_author


def test_run_author_uses_existing_valid_evidence_without_llm_or_search():
    row = {
        "author_name": "Jane Example",
        "publication_year": "2020",
        "evidence_excerpt": "Jane Example CV. Education: Ph.D. in Economics, Example University, 2016.",
        "evidence_source_url": "https://example.edu/jane-cv.pdf",
        "evidence_method": "fixture",
    }
    state = run_author(row, OrchestratorConfig(search_enabled=False, llm_enabled=False))
    assert state.status == "done"
    assert state.output is not None
    assert state.output["phd_year"] == "2016"

