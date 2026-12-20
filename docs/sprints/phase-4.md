# Phase 4 - Evaluation and Testing

**Project:** DocVerify AI | **Student:** Darshan Venkatesh | **Date:** 20 December 2026

## Scope and outcomes

Phase 4 keeps the Phase 3 application intact and adds reproducible, isolated tests, stronger AI output validation and a labelled synthetic evaluation harness. The original 12 tests passed before modifications. The 25 AI regression cases initially exposed three defects (22 passed, 3 failed); the fixes require one check per applicable source, typed source identifiers and a report that cites every applicable source. All 25 then passed. The full suite completed **54 passed, one dependency deprecation warning, 11.46 s** in the recorded run (Python 3.12.16 on Linux). This is test execution time, not live inference latency.

| Test group | Result | Scope |
| --- | --- | --- |
| Original API and AI tests | 12/12 | Health, protected routes, source validation/filtering |
| New workflow integration | 17/17 | Real API/auth/SQLAlchemy with in-memory SQLite (not PostgreSQL) |
| New AI contract and parsing | 25/25 | PDF text, controlled OCR adapter, mocked model/vector outputs, fail-closed checks |
| Ruff and JavaScript syntax | Pass | App, tests and evaluation scripts; frontend JavaScript parse |
| Real English OCR smoke | Pass | Local Tesseract recovered synthetic name/institution; German language pack absent |
| Labelled data validation | Pass | 12 fictional cases; 4 Verified, 6 Needs Review, 2 Rejected |
| Live model comparison | Not run | Ollama and Qdrant unavailable in test environment |
| Docker/PostgreSQL and browser | Not run | Docker absent; Chromium executable absent / download blocked |

Evidence is in `docs/phase-4/evidence/`; the PDF includes exact excerpts of captured output. The browser smoke script is provided to obtain real screenshots on the target Mac; no fabricated screenshots or live AI accuracy values are included.

## Reproduction

Run from the repository root using the existing Phase 3 virtual environment:

```bash
backend/.venv/bin/python -m pip install -r backend/requirements-dev.txt
backend/.venv/bin/python -m ruff check backend/app backend/tests backend/evaluation
PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests -v
PYTHONPATH=backend backend/.venv/bin/python backend/evaluation/run.py --validate-dataset
```

Run the live comparison after starting the local demo stack and models using the README. The harness uses the same labelled cases, classification, extraction, retrieval and output guards with v1 and v2 verification/report prompts. It reports exact-match classification/field/status accuracy, retrieval precision/recall, per-status precision/recall/F1 and latency; inspect raw results manually for evidence faithfulness. It excludes operational errors from semantic metrics and records them separately. These small synthetic cases do not establish accuracy on real documents or prove authenticity.

## Remaining live acceptance checks

1. Start Docker Desktop and Ollama; confirm all four Compose services and models are ready (`docker compose ps`, `ollama list`).
2. Use synthetic data only. Register an applicant, upload a small text PDF and a legible PNG through Swagger, submit, and sign in as reviewer. Capture upload (201), checklist, queue, AI result with applicable citations and human decision. Redact bearer tokens / credentials.
3. Run the prompt comparison (`backend/evaluation/run.py --live`) and capture actual metrics and failure cases; add them to the report. Compare v1/v2 on the same fixtures, document host hardware and model versions. Nothing is reported as measured until this run completes.
4. Test scanned PDFs (manual-review fallback), English/German image OCR, timeout/stopped-model fallback, and check status remains submitted until a human decides. Use the optional browser smoke script for deterministic dashboard evidence.
5. Measure the 60-second Phase 1 application target using up to three synthetic documents (each <= 5 pages). Record all timings, host hardware, cold/warm runs, and failure counts. Conduct consented usability and keyboard checks.
6. Push a Phase 4 feature branch and confirm GitHub Actions on the updated revision. Existing .env, production database and repository history must not be overwritten. No CI or deployment is claimed for this new revision.

## Limitations

The project remains a prototype with demo verification criteria, not an accreditation registry or authenticity detector. SQLite tests do not prove PostgreSQL locking/concurrency; mock responses do not prove model classification accuracy, retrieval quality or prompt-injection robustness. The current report confidence is not calibrated. Persistent AI run provenance, replacement requests, correction history, conversational Q&A, rule management and audit/analytics from the Phase 1 plan are not complete; the evaluation does not claim their acceptance criteria passed.

## Extended update after live Mac baseline

The original live evaluation finished on 20 December with 24/24 attempts completed. See `docs/phase-4/Live_Evaluation_Baseline.md` for actual numerical metrics and manual final-report faithfulness audit. After observing false Verified outputs, the v3 hybrid configuration was added with an explicit-evidence demo policy and a few-shot extraction prompt. The dataset now comprises 15 synthetic PDF files, with valid, invalid, expired, inconsistent and manipulated categories. Existing v1/v2 baselines are retained for controlled comparison. End-to-end browser execution is now configured in CI. The extended live run, actual GitHub CI, UI screenshot evidence and real usability observations are still required; the earlier PDF remains a draft pending these checks.

## Actual extended run and usability follow-up

See [recorded usability results and follow-up](../phase-4/Usability_Testing_Results.md) and the final PDF for measured results. Earlier pending statements above are historical. The pre-usability GitHub Actions run #21 passed; the follow-up UI revision needs separate browser/CI validation.
