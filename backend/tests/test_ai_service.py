from unittest.mock import patch

from app.ai_service import RULES, chunks, needs_review, retrieve, validate_report


def test_knowledge_sources_are_unique():
    records = list(chunks())
    assert len(records) >= 6
    assert len({record["source"] for record in records}) == len(records)


def test_hallucinated_citation_requires_manual_review():
    result = validate_report({"status": "Verified", "confidence": 0.9,
                              "explanation": "test", "citations": ["invented"]},
                             list(chunks()))
    assert result["status"] == "Needs Review"
    assert result["confidence"] is None


def test_valid_report_returns_source_text():
    source = next(chunks())
    result = validate_report({"status": "Verified", "confidence": 0.7,
                              "explanation": "demo check", "citations": [source["source"]]},
                             [source])
    assert result["sources"] == [source]
    assert result["confidence"] == 0.7


def test_fallback_is_not_an_automatic_rejection():
    assert needs_review("unavailable")["status"] == "Needs Review"


def test_degree_retrieval_excludes_language_and_grade_rules():
    all_records = list(chunks())
    points = [{"payload": record} for record in all_records]
    with patch("app.ai_service.embed", return_value=[[1.0]]), patch(
        "app.ai_service.call", return_value={"result": {"points": points}}
    ) as query:
        records = retrieve("degree certificate", "degree_certificate")
    assert {record["source"] for record in records} == RULES["degree_certificate"]
    assert query.call_args.args[2]["filter"]["must"][0]["match"]["any"] == sorted(
        RULES["degree_certificate"]
    )


def test_document_rules_have_matching_sources():
    sources = {record["source"] for record in chunks()}
    for allowed in RULES.values():
        assert allowed <= sources
