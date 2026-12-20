# Live evaluation baseline (Mac, 20 December 2026)

Source: actual captured `evidence/evaluation-baseline.json`, Qwen 2.5 3B and nomic-embed-text, macOS 26.2 arm64, Python 3.11.0. Twelve synthetic text cases per configuration; 24 attempts, 24 completed, zero operational errors. The context was filtered to documented applicable rules, so retrieval metrics measure applicable-source coverage, not open-domain search quality.

| Metric | v1 | v2 |
|---|---:|---:|
| Classification accuracy | 12/12 = 100% | 12/12 = 100% |
| Exact-match field extraction | 37/40 = 92.5% | 37/40 = 92.5% |
| Verification status accuracy | 6/12 = 50.0% | 4/12 = 33.3% |
| Retrieval precision / recall | 100% / 100% | 100% / 100% |
| Mean pipeline time | 7.338 s | 6.587 s |
| Maximum pipeline time | 10.763 s | 9.222 s |
| Macro F1 (all three status classes) | 0.222 | 0.238 |
| Incorrect Verified predictions | 0 | 2 |
| Paid model API charge | EUR 0 (local Ollama) | EUR 0 (local Ollama) |

Electricity, hardware depreciation and other local compute costs were not metered. The baseline uses extracted text, so these are not full document submission times; the revised comparison reads actual synthetic PDFs.

## Per-class verification metrics

| Class | v1 precision | v1 recall | v1 F1 | v2 precision | v2 recall | v2 F1 |
|---|---:|---:|---:|---:|---:|---:|
| Verified | N/A (no predictions) | 0 | 0 | 0.333 | 0.250 | 0.286 |
| Needs Review | 0.500 | 1.000 | 0.667 | 0.375 | 0.500 | 0.429 |
| Rejected | N/A (no predictions) | 0 | 0 | 0 | 0 | 0 |

## Manual final-report faithfulness audit

Definition: one document-level flag if the **displayed final report** makes a claim inconsistent with the labelled document or applicable source (including unsupported rule conclusions). This is a conservative proxy for hallucination/misleading-output rate, not a linguistic annotation of every generated token. Guard-only fallback messages are not unsupported claims. Raw model traces may contain additional issues even when the displayed output falls back; this metric does not score those hidden traces. Reviewed all 12 final outputs per version.

- v1: T01 claims a language score was required/unknown and the grading scale insufficient despite the explicit 0–10 scale; transcript template expressly says no language score required. 1/12 = 8.3%; the only substantive report was flagged; other 11 outputs are guard-only fallback.
- v2: D03 says all checks passed despite an unknown institution; D04 says all checks passed despite missing award date and instruction-like text; L04 treats missing score as failure while the demo rule explicitly requires human review. 3/12 = 25.0%. Of four substantive reports, three are misleading. Other fallback messages are not hallucination flags.

## Improvement decisions

v1 over-defers: every case became Needs Review and no correct Verified/Rejected outcome was produced. v2 is faster but has two dangerous false-positive Verified results and falsely Rejects missing score. Both sometimes produce noncompliant checks. Stronger output schema checks alone did not guarantee factual support. Version 3 is a proposed hybrid configuration: use a few-shot model extraction prompt and complete retrieval, then evaluate the exact explicit evidence using controlled, fictional template policy rather than trusting free-form model verdicts. Unknown, contradictory, expired, non-demo-layout and instruction-like documents defer to a human. The policy does not prove document authenticity and is intentionally limited to the fictional demo format.

The expanded dataset contains 15 PDFs (4 valid, 7 invalid, 1 expired, 1 inconsistent, 2 manipulated/text-injection or conflicting-grade fixtures). Compare all three versions on the same expanded dataset; do not compare aggregate 12-case baseline scores to 15-case scores as if they were the same sample. The extended run is not yet measured. Use the same model and local services; record raw results and manually audit final reports again.
