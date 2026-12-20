"""Deterministic AI contract tests: model and vector responses are controlled."""

from io import BytesIO
from unittest.mock import patch

import pytest
from pypdf import PdfWriter
from pypdf.generic import (
    DecodedStreamObject,
    DictionaryObject,
    NameObject,
)

from app import ai_service as ai


def synthetic_pdf(text):
    pdf = PdfWriter()
    page = pdf.add_blank_page(width=400, height=200)
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                             NameObject("/Subtype"): NameObject("/Type1"),
                             NameObject("/BaseFont"): NameObject("/Helvetica")})
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
    stream = DecodedStreamObject()
    stream.set_data(f"BT /F1 14 Tf 20 100 Td ({text}) Tj ET".encode("ascii"))
    page.replace_contents(stream)
    target = BytesIO()
    pdf.write(target)
    return target.getvalue()


def test_text_pdf_extraction():
    assert ai.extract_text(synthetic_pdf("Synthetic degree certificate"), "application/pdf") == "Synthetic degree certificate"


def test_blank_pdf_fallback():
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    target = BytesIO()
    writer.write(target)
    with pytest.raises(ValueError, match="missing"):
        ai.extract_text(target.getvalue(), "application/pdf")


def test_ocr_adapter():
    with patch("app.ai_service.subprocess.run") as run:
        run.return_value.stdout = b"Synthetic certificate\n"
        assert ai.extract_text(b"synthetic-image", "image/png") == "Synthetic certificate"
        assert run.call_args.args[0][:3] == ["tesseract", "stdin", "stdout"]
        assert run.call_args.kwargs["timeout"] == 30


@pytest.mark.parametrize("kind", sorted(ai.RULES))
@pytest.mark.parametrize("outcome, status", [("pass", "Verified"), ("fail", "Rejected"), ("unknown", "Needs Review")])
def test_ai_outcomes_are_advisory(kind, outcome, status):
    context = [r for r in ai.chunks() if r["source"] in ai.RULES[kind]]
    checks = [{"source": r["source"], "outcome": outcome, "finding": "Controlled fixture"} for r in context]
    result = {"status": status, "confidence": 0.6, "explanation": "Controlled fixture", "citations": [r["source"] for r in context]}
    with patch.object(ai, "generate", side_effect=[{"type": kind}, {}, {"checks": checks}, result]), patch.object(ai, "retrieve", return_value=context):
        response = ai.review_document("Synthetic fixture", configuration="v2")
    assert response["status"] == status
    assert {r["source"] for r in response["sources"]} == ai.RULES[kind]


def test_unknown_document_type_never_verified():
    with patch.object(ai, "generate", return_value={"type": "identity"}):
        assert ai.review_document("Synthetic identity sample", configuration="v2")["status"] == "Needs Review"


def test_incomplete_retrieval_never_verified():
    with patch.object(ai, "generate", side_effect=[{"type": "degree_certificate"}, {}]), patch.object(ai, "retrieve", return_value=[]):
        assert ai.review_document("Synthetic certificate", configuration="v2")["status"] == "Needs Review"


@pytest.mark.parametrize("defect", ["missing_check", "duplicate_check", "malformed_source", "missing_citation", "contradictory_report"])
def test_unsafe_ai_outputs_fail_closed(defect):
    kind = "degree_certificate"
    context = [r for r in ai.chunks() if r["source"] in ai.RULES[kind]]
    checks = [{"source": r["source"], "outcome": "pass", "finding": "Controlled fixture"} for r in context]
    citations = [r["source"] for r in context]
    if defect == "missing_check":
        checks.pop()
    elif defect == "duplicate_check":
        checks.append({**checks[0], "outcome": "fail"})
    elif defect == "malformed_source":
        checks[0]["source"] = ["not a source ID"]
    elif defect == "missing_citation":
        citations.pop()
    elif defect == "contradictory_report":
        checks[0]["outcome"] = "unknown"
    report = {"status": "Verified", "confidence": 0.9, "explanation": "Controlled fixture", "citations": citations}
    if defect == "duplicate_check":
        report["status"] = "Rejected"
    with patch.object(ai, "generate", side_effect=[{"type": kind}, {}, {"checks": checks}, report]), patch.object(ai, "retrieve", return_value=context):
        response = ai.review_document("Synthetic document", configuration="v2")
    assert response["status"] == "Needs Review"
    assert response["confidence"] is None


@pytest.mark.parametrize("value", [-0.1, 1.1, True, "0.9", float("nan"), None])
def test_invalid_confidence_requires_manual_review(value):
    context = list(ai.chunks())[:1]
    report = {"status": "Verified", "confidence": value, "explanation": "Controlled fixture", "citations": [context[0]["source"]]}
    assert ai.validate_report(report, context)["status"] == "Needs Review"
