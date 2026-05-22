from author_phd_orchestrator.tools.parse import classify_text, detect_current_phd_student, extract_phd_year


def test_extracts_phd_year_after_degree():
    parsed = extract_phd_year("Jane Example CV. Education: Ph.D. in Economics, Stanford University, 2018.")
    assert parsed is not None
    assert parsed.year == 2018


def test_uses_range_end_for_phd_education():
    parsed = extract_phd_year("Education: 2006-2011 Ph.D. in Economics, University of Maryland.")
    assert parsed is not None
    assert parsed.year == 2011


def test_rejects_student_context_as_completed_year():
    parsed = extract_phd_year("Jane Example advised PhD students in 2020 and taught a doctoral course.")
    assert parsed is None


def test_detects_current_phd_student():
    is_student, excerpt = detect_current_phd_student("Jane Example is a PhD candidate in economics at Example University.")
    assert is_student
    assert "PhD candidate" in excerpt


def test_classify_requires_author_identity():
    result = classify_text(
        "Education: Ph.D. in Economics, 2018.",
        "CV",
        "Jane Example",
        "https://example.edu/cv.pdf",
    )
    assert result is None


def test_classify_same_person_exact_year():
    result = classify_text(
        "Jane Example CV. Education: Ph.D. in Economics, 2018.",
        "Jane Example CV",
        "Jane Example",
        "https://example.edu/cv.pdf",
    )
    assert result is not None
    assert result["phd_year"] == 2018

