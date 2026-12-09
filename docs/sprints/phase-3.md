# Phase 3 — AI integration

The existing application and manual decisions remain unchanged. Reviewers can run an advisory AI review for each uploaded document in the submitted queue. Synthetic rules only; no authenticity or real accreditation claims.

```mermaid
flowchart TD
  A[Reviewer] --> B[Authenticated FastAPI review endpoint]
  B --> C[PDF parsing or image OCR]
  C --> D[Local Ollama classify and extract]
  K[Versioned demo knowledge] --> E[Local embeddings]
  E --> F[Qdrant vector index]
  D --> G[Retrieve relevant chunks]
  F --> G
  G --> H[Ollama verify and report]
  H --> I[Validate citations and JSON]
  I --> J[Dashboard advisory report]
```

## Local setup

Install Ollama on macOS and start it. Run `ollama pull qwen2.5:3b` and `ollama pull nomic-embed-text`. Set `OLLAMA_URL` if your Docker host connection differs. The Compose backend connects via `host.docker.internal`; verify Ollama is reachable from Docker Desktop. Only use locally controlled models and synthetic documents. Run `docker compose up --build -d` from the project root and open http://127.0.0.1:8080. Sign in as a reviewer, show documents, run AI review. Model downloads require internet. Do not commit `.env`.

## Verification

The AI service uses Ollama's embedding and chat APIs, Qdrant cosine similarity, and paragraph-sized chunks. Four versioned prompts live under `backend/app/ai_assets/prompts`. Sources are checked against retrieved identifiers before rendering. Missing evidence, malformed output, unavailable services, and unreadable text result in Needs Review. PNG/JPEG OCR uses English and German; scanned PDFs without a text layer require manual review or OCR conversion. Reports are generated on demand; model confidence is not calibrated, and the human reviewer retains final responsibility. Source identifier validation is not a guarantee of factual correctness.

## Test checklist (run locally before submission)

- Confirm the existing Phase 2 test suite and CI pass.
- Upload a synthetic text PDF and a readable PNG; submit, sign in as reviewer, run AI review.
- Confirm source excerpts and confidence appear without changing the application status.
- Stop Ollama and verify Needs Review appears; restore Ollama afterward.
- Try missing fields or a fictional unknown institution and inspect the output for uncertainty.
- Review output manually and submit a human decision through the existing form.
- Commit on a feature branch, open a pull request, and merge only after CI passes.

The first live smoke test exposed unrelated IELTS and grade criteria being applied to a degree certificate. Version 2 filters Qdrant retrieval by document classification and checks that every applicable source receives an outcome. Verify and report prompts are versioned separately; original v1 files are retained. The corrected live pipeline remains to be retested on the target Mac.
