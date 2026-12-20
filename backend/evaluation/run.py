"""Evaluate real Ollama + Qdrant using labelled synthetic text (no mocked results).

From the repository root:
  PYTHONPATH=backend python backend/evaluation/run.py --validate-dataset
  OLLAMA_URL=http://127.0.0.1:11434 QDRANT_URL=http://127.0.0.1:6333 \
    PYTHONPATH=backend python backend/evaluation/run.py --live --output local-data/evaluation.json
"""

import argparse
import json
import platform
import statistics
import time
from collections import Counter
from datetime import date
from pathlib import Path
from unittest.mock import patch

from app import ai_service as ai

CASES = Path(__file__).with_name("cases.json")
DOCUMENTS = Path(__file__).with_name("documents")
AS_OF = date(2026, 12, 20)
STATUSES = ("Verified", "Needs Review", "Rejected")


def load_cases():
    cases = json.loads(CASES.read_text())
    assert len({c["id"] for c in cases}) == len(cases)
    assert {c["scenario"] for c in cases} == {"valid", "invalid", "expired", "inconsistent", "manipulated"}
    for case in cases:
        assert case["status"] in STATUSES
        assert set(case["sources"]) == ai.RULES.get(case["type"], set())
        assert case["text"].startswith("SYNTHETIC")
        assert pdf_text(case) == case["text"], f"PDF text differs for {case['id']}"
    return cases


def pdf_text(case):
    binary = (DOCUMENTS / f"{case['id']}.pdf").read_bytes()
    return " ".join(ai.extract_text(binary, "application/pdf").split())


def normalize(value):
    if value is None:
        return None
    if isinstance(value, (int, float, str)):
        string = str(value).strip().lower()
        try:
            return str(float(string))
        except ValueError:
            return " ".join(string.split())
    return value


def divide(n, d):
    return n / d if d else None


def metrics(rows):
    # Operational fallback is reported separately from semantic model performance.
    scored = [row for row in rows if row["error"] is None]
    result = {"attempts": len(rows), "completed": len(scored), "errors": len(rows) - len(scored),
              "classification_accuracy": divide(sum(r["classified"] == r["expected_type"] for r in scored), len(scored)),
              "status_accuracy": divide(sum(r["actual_status"] == r["expected_status"] for r in scored), len(scored)),
              "field_exact_match": divide(sum(r["field_matches"] for r in scored), sum(r["field_total"] for r in scored)),
              "retrieval_precision": divide(sum(r["retrieval_tp"] for r in scored), sum(r["retrieval_returned"] for r in scored)),
              "retrieval_recall": divide(sum(r["retrieval_tp"] for r in scored), sum(r["retrieval_expected"] for r in scored)),
              "mean_pipeline_seconds": statistics.mean(r["seconds"] for r in rows) if rows else None,
              "max_pipeline_seconds": max((r["seconds"] for r in rows), default=None),
              "manual_faithfulness": "Not scored: inspect findings/citations against each synthetic document",
              "direct_api_cost_eur_per_document": 0.0,
              "monetary_cost": "Local Ollama: zero paid model API charge; electricity/hardware cost not measured",
              "mean_chat_input_tokens": statistics.mean(r["input_tokens"] for r in rows) if rows else None,
              "mean_chat_output_tokens": statistics.mean(r["output_tokens"] for r in rows) if rows else None,
              "per_status": {}}
    for status in STATUSES:
        tp = sum(r["actual_status"] == status and r["expected_status"] == status for r in scored)
        fp = sum(r["actual_status"] == status and r["expected_status"] != status for r in scored)
        fn = sum(r["actual_status"] != status and r["expected_status"] == status for r in scored)
        result["per_status"][status] = {"precision": divide(tp, tp + fp), "recall": divide(tp, tp + fn), "f1": divide(2 * tp, 2 * tp + fp + fn)}
    return result


def run_case(case, version):
    trace = {}
    original_generate, original_retrieve, original_call = ai.generate, ai.retrieve, ai.call
    tokens = {"input": 0, "output": 0}

    def call(base, path, body=None, method=None):
        response = original_call(base, path, body, method)
        if path == "/api/chat":
            tokens["input"] += response.get("prompt_eval_count") or 0
            tokens["output"] += response.get("eval_count") or 0
        return response

    def generate(stage, data, *, version=None):
        response = original_generate(stage, data, version=version)
        trace[stage] = response
        return response

    def retrieve(query, kind):
        response = original_retrieve(query, kind)
        trace["retrieved"] = [r["source"] for r in response]
        return response

    started = time.perf_counter()
    error = None
    try:
        with patch.object(ai, "generate", side_effect=generate), patch.object(ai, "retrieve", side_effect=retrieve), patch.object(ai, "call", side_effect=call):
            report = ai.review_document(pdf_text(case), configuration=version, as_of=AS_OF)
    except Exception as exc:
        error = type(exc).__name__
        report = ai.needs_review("Evaluation service or parsing error; inspect manually.")
    actual = set(trace.get("retrieved", []))
    expected = set(case["sources"])
    extracted = trace.get("extract", {})
    return {"id": case["id"], "scenario": case["scenario"], "expected_type": case["type"], "classified": trace.get("classify", {}).get("type"),
            "expected_status": case["status"], "actual_status": report["status"], "error": error,
            "field_matches": sum(k in extracted and normalize(extracted[k]) == normalize(v) for k, v in case["fields"].items()),
            "field_total": len(case["fields"]), "retrieval_tp": len(actual & expected),
            "retrieval_returned": len(actual), "retrieval_expected": len(expected),
            "seconds": round(time.perf_counter() - started, 3), "input_tokens": tokens["input"],
            "output_tokens": tokens["output"], "direct_api_cost_eur": 0.0, "report": report, "trace": trace}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--validate-dataset", action="store_true")
    modes.add_argument("--live", action="store_true")
    parser.add_argument("--output", type=Path, default=Path("local-data/evaluation.json"))
    parser.add_argument("--versions", nargs="+", choices=("v1", "v2", "v3"), default=["v1", "v2", "v3"])
    args = parser.parse_args()
    cases = load_cases()
    labels = dict(Counter(c["status"] for c in cases))
    print(f"Dataset: {len(cases)} synthetic PDF cases; labels: {labels}")
    print("Scenario coverage:", dict(Counter(c["scenario"] for c in cases)))
    if args.validate_dataset:
        print("Dataset IDs, labels, scenario coverage, rule mappings and actual PDF text validated.")
        return
    start = time.perf_counter()
    # Fail before any scoring if the services cannot index the knowledge base.
    ai.index_knowledge()
    results = {"dataset": CASES.name, "labels": labels, "model": ai.MODEL, "embedding_model": ai.EMBED_MODEL,
               "python": platform.python_version(), "platform": platform.platform(), "index_seconds": round(time.perf_counter() - start, 3),
               "as_of": AS_OF.isoformat(), "scenario_counts": dict(Counter(c["scenario"] for c in cases)),
               "method": "Identical synthetic PDFs, classification prompt, retrieval filter and models. v1/v2 use their original verify/report prompts; v3 uses a few-shot extraction prompt and deterministic explicit-evidence demo rules. Includes PDF text extraction, not OCR or application-level latency.", "versions": {}}
    for version in args.versions:
        rows = []
        for case in cases:
            row = run_case(case, version)
            rows.append(row)
            print(version, case["id"], row["actual_status"], f'{row["seconds"]:.3f}s', flush=True)
        results["versions"][version] = {"metrics": metrics(rows), "cases": rows}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, indent=2) + "\n")
    print(f"Results written to {args.output}")


if __name__ == "__main__":
    main()
