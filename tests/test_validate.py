from author_phd_orchestrator.state import AuthorState, EvidenceCandidate
from author_phd_orchestrator.tools.validate import apply_validated_decision, validate_exact_decision


def test_validates_accepted_source_year():
    state = AuthorState(row_key="1", author={"author_name": "Jane Example"})
    state.add_evidence(
        EvidenceCandidate(
            source_id="ev_001",
            source_type="fetched_pdf",
            source_title="Jane Example CV",
            source_url="https://example.edu/cv.pdf",
            excerpt="Jane Example. Education: Ph.D. in Economics, 2018.",
        )
    )
    decision = {
        "decision": "accept_exact_phd_year",
        "same_person": True,
        "recommended_phd_year": 2018,
        "accepted_source_ids": ["ev_001"],
    }
    validation = validate_exact_decision(state, decision)
    assert validation["ok"] is True
    assert validation["year"] == 2018


def test_rejects_unsupported_llm_year():
    state = AuthorState(row_key="1", author={"author_name": "Jane Example"})
    state.add_evidence(
        EvidenceCandidate(
            source_id="ev_001",
            source_type="search_result",
            source_title="Seminar",
            source_url="https://example.edu/seminar",
            excerpt="Jane Example gave a seminar in 2018 after joining the department.",
        )
    )
    decision = {
        "decision": "accept_exact_phd_year",
        "same_person": True,
        "recommended_phd_year": 2018,
        "accepted_source_ids": ["ev_001"],
    }
    validation = validate_exact_decision(state, decision)
    assert validation["ok"] is False


def test_apply_validated_decision_writes_output():
    state = AuthorState(row_key="1", author={"author_name": "Jane Example"})
    state.add_evidence(
        EvidenceCandidate(
            source_id="ev_001",
            source_type="fetched_pdf",
            source_title="Jane Example CV",
            source_url="https://example.edu/cv.pdf",
            excerpt="Jane Example. Education: 2014-2018 Ph.D. in Economics.",
        )
    )
    output = apply_validated_decision(
        state,
        {
            "decision": "accept_exact_phd_year",
            "same_person": True,
            "recommended_phd_year": 2018,
            "accepted_source_ids": ["ev_001"],
        },
    )
    assert output["phd_year"] == "2018"
    assert output["needs_review"] == "0"

