# DocVerify AI

AI-Powered Document Verification System
[![CI](https://github.com/Darshanvenky1566/DocVerify-AI/actions/workflows/ci.yml/badge.svg)](https://github.com/Darshanvenky1566/DocVerify-AI/actions/workflows/ci.yml)

## Project Information

- Student: Darshan Venkatesh
- Module: MIT 5.2 – Senior IT Project
- Institution: Mediadesign Hochschule
- Professor: Dr. Ali Alhosseini
- Semester: Winter Semester 2026/27
- Project format: Individual project

## Overview

DocVerify AI is a planned web platform that helps applicants submit
documents and supports reviewers in checking completeness, validity,
consistency, and compliance with defined requirements.

The system will use OCR, a large language model, and
Retrieval-Augmented Generation (RAG) to produce explainable findings
with references to verification rules.

A human reviewer makes the final decision. AI findings do not prove
document authenticity.

## Current Status

Phase 1 defined the product. Phase 2 implemented the authenticated submission and manual review workflow. Phase 3 added local AI-assisted review using OCR, Ollama, Qdrant retrieval and versioned prompts. Phase 4 adds isolated integration tests, deterministic AI safety tests, a labelled synthetic evaluation dataset and a reproducible live-model comparison runner. See the [Phase 4 report](docs/phase-4/Evaluation_and_Testing_Report.pdf) and [sprint notes](docs/sprints/phase-4.md). The expanded live evaluation completed 45 attempts and the pre-usability CI passed. See [usability results and follow-up](docs/phase-4/Usability_Testing_Results.md) for the recorded sessions, limitations and pending follow-up validation.

## Documentation
- [Phase 2 implementation sprint](docs/sprints/phase-2.md)
- [Phase 1 – Product Definition](docs/phase-1/product-definition.md)
- [Phase 3 AI integration](docs/sprints/phase-3.md)
- [Phase 4 evaluation and testing](docs/sprints/phase-4.md)
- [Phase 4 evidence](docs/phase-4/evidence/)

## Data Protection

Only synthetic or anonymized test documents will be used.
API keys and secrets must never be committed to this repository.

## Project Management

- [GitHub Repository](https://github.com/Darshanvenky1566/DocVerify-AI)
- [Product Backlog](https://github.com/users/Darshanvenky1566/projects/1/views/2)

The backlog contains user stories with acceptance criteria and
MoSCoW priorities. Check the current backlog for story status; acceptance claims are limited to the tested scope.

US01–US12 are Must priorities. US13 is optional (Could).
US14 is excluded from this release (Won't).

Future changes will use feature branches and pull requests.
Pull-request review and approval must follow the assignment requirements.


## Phase 2 setup

Install Docker Desktop and Git. Start Docker Desktop before running these commands.

```bash
git clone https://github.com/Darshanvenky1566/DocVerify-AI.git
cd DocVerify-AI
cp .env.example .env
```

Edit `.env` and replace `replace_with_your_own_password` with a password of your choice.

Start all four services and build the application images.

```bash
docker compose up -d --build
```

Open the reviewer dashboard at http://127.0.0.1:8080/.

Open Swagger UI at http://127.0.0.1:8004/docs.

PostgreSQL stores application data and uploaded files. Qdrant runs on port 6333 for the vector database infrastructure. The backend creates its database tables automatically at startup.

## Create accounts for a fresh installation

In Swagger, use `POST /auth/register` to create an applicant account. New accounts receive the applicant role.

To create a reviewer, register `reviewer-test@example.com` with a password of your choice, then run this command from the project folder.

```bash
docker compose exec db psql -U docverify -d docverify -c "UPDATE users SET role = 'reviewer' WHERE email = 'reviewer-test@example.com';"
```

Sign in to the reviewer dashboard using that email and the password you registered.

For an administrator account, register `admin-test@example.com`, then run the following command.

```bash
docker compose exec db psql -U docverify -d docverify -c "UPDATE users SET role = 'admin' WHERE email = 'admin-test@example.com';"
```

Use the administrator account with the administration endpoints in Swagger.

## Demonstration

1. Register and sign in as an applicant using Swagger.
2. Copy the returned access token into Swagger's Authorize dialog.
3. Create an application, upload a supported test document, and submit the application.
4. Sign in to the reviewer dashboard as a reviewer.
5. Open the submitted application's document list and download a document.
6. Approve or reject the application with a reason.
7. Sign in as the applicant again and list applications to see the updated status.

Use synthetic or anonymized documents for testing.

## Automated checks

GitHub Actions runs Python linting, automated API and AI contract tests, dataset validation, Compose validation, and backend/frontend image builds on every push and pull request. Integration tests use in-memory SQLite rather than your real database.

To run linting and tests locally with Python 3.11, first create a virtual environment if needed.

```bash
python3.11 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements-dev.txt
backend/.venv/bin/python -m ruff check backend/app backend/tests
PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests -q
```

## Stop the services

```bash
docker compose down
```

Named Docker volumes retain the database and vector database data between restarts.

## Administrator role management

After creating the first administrator using the setup instructions,
sign in through Swagger UI and authorize with the administrator token.

Use `PATCH /auth/admin/users/{user_id}/role` with:

```json
{"role": "reviewer"}

```

Supported roles are `applicant`, `reviewer`, and `admin`.
Unauthenticated requests return 401, non-admin requests return 403,
and unsupported roles return 422.
## Document uploads and checklist

In Swagger UI, applicants can upload PDF, PNG, JPG, or JPEG files,
one file per request, repeating the request for multiple documents.
Each file may be up to 10 MiB.

The upload form accepts a document type (`supporting`, `identity`, or
`qualification`) and optional notes of up to 2,000 characters.
File signatures and parser checks reject unsupported or unreadable files.

Use `GET /applications/{application_id}/document-checklist` to view
the current requirement: at least one accepted document.
The checklist includes uploaded document IDs and submission readiness.

### Updating an existing Phase 2 database

Fresh databases receive these columns automatically. For an existing
database created before document metadata was added, run:

```bash
docker compose exec -T db psql -U docverify -d docverify <<'SQL'
ALTER TABLE documents
ADD COLUMN IF NOT EXISTS document_type VARCHAR(50) NOT NULL DEFAULT 'supporting';
ALTER TABLE documents
ADD COLUMN IF NOT EXISTS notes VARCHAR(2000) NOT NULL DEFAULT '';
SQL
docker compose up -d --build backend
```

Existing documents are preserved and receive the type `supporting`
and empty notes.


## Phase 4 evaluation

After creating the Python environment above, from the repository root:

```bash
backend/.venv/bin/python -m ruff check backend/app backend/tests backend/evaluation
PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests -v
PYTHONPATH=backend backend/.venv/bin/python backend/evaluation/run.py --validate-dataset
```

To measure **actual model** performance, start Docker Desktop and Ollama, pull the models as described in Phase 3, then run:

```bash
docker compose up -d --build
OLLAMA_URL=http://127.0.0.1:11434 QDRANT_URL=http://127.0.0.1:6333 \
PYTHONPATH=backend backend/.venv/bin/python backend/evaluation/run.py --live --output local-data/evaluation.json
```

This evaluates the same 12 synthetic cases with both verify/report prompt versions. The runner compares exact normalized fields, classification, per-status precision/recall/F1, retrieval precision/recall and case processing time. It records errors separately and saves raw findings for manual faithfulness review. It does not measure document-level OCR or application-level 60-second latency; report those separately. Use the local demo Qdrant instance only; the runner indexes synthetic sources.

For optional browser evidence (separate install):

```bash
backend/.venv/bin/python -m pip install playwright
backend/.venv/bin/python -m playwright install chromium
PYTHONPATH=backend backend/.venv/bin/python backend/evaluation/browser_smoke.py
```

This uses isolated SQLite and an injected AI outage, opens the real frontend, and captures screenshots under `local-data/browser-evidence/`. It does not test live model inference. See the Phase 4 sprint notes for manual checks.

### Phase 4 extended evaluation update

The first real Mac run is retained in `docs/phase-4/evidence/evaluation-baseline.json` and analyzed in `docs/phase-4/Live_Evaluation_Baseline.md`. The revised 15-document dataset includes actual synthetic PDFs and five required scenario categories. Configuration v3 uses a few-shot extraction prompt plus conservative deterministic demo-policy evidence checks (not a general authenticity detector). Version v1/v2 remain available as baselines. v3 defaults to human review for non-demo layouts. The amended CI workflow includes an isolated browser smoke job; actual CI execution is still required.

```bash
# From the project root using the installed virtual environment:
PYTHONPATH=backend backend/.venv/bin/python backend/evaluation/run.py --validate-dataset
OLLAMA_URL=http://127.0.0.1:11434 QDRANT_URL=http://127.0.0.1:6333 \
PYTHONPATH=backend backend/.venv/bin/python backend/evaluation/run.py --live --output local-data/evaluation_extended.json
```

The full comparison uses identical PDFs for all three configurations. The command records paid model API cost (zero for local Ollama, excluding unmeasured electricity/hardware) and chat token counts where the Ollama service reports them. The 12-case baseline is preserved separately. An anonymized three-participant usability worksheet is provided at `docs/phase-4/Usability_Testing_Template.md`; recruit real participants and fill in actual observations before claiming completion.
