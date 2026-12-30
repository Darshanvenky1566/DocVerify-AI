# DocVerify AI

[![CI](https://github.com/Darshanvenky1566/DocVerify-AI/actions/workflows/ci.yml/badge.svg)](https://github.com/Darshanvenky1566/DocVerify-AI/actions/workflows/ci.yml)

AI-assisted document verification for a synthetic university admissions workflow. This is an academic prototype, not an authenticity checker or a production admissions system. The AI recommendation is provisional; a human reviewer alone makes the final application decision.

| Project information | Details |
|---|---|
| Student | Darshan Venkatesh |
| Programme / module | MSc IT Cybersecurity / MIT 5.2 – Senior IT Project |
| Institution | Mediadesign Hochschule, Berlin |
| Professor | Dr. Ali Alhosseini |
| Semester | Winter Semester 2026/27 |
| Format | Individual project |
| Repository | [DocVerify-AI](https://github.com/Darshanvenky1566/DocVerify-AI) |
| Final report | [Phase 5 final project report (PDF)](docs/phase-5/DocVerify_AI_Final_Project_Report.pdf) |
| Recorded presentation | [Watch the final project demonstration](https://mediadesignhochschule-my.sharepoint.com/:v:/g/personal/vedarshan_stud_mediadesign_de/IQDXcfuB-kMgS6UbnTu3xC3sAdAqytu_7iRohGOtrb0JMgM?nav=eyJyZWZlcnJhbEluZm8iOnsicmVmZXJyYWxBcHAiOiJPbmVEcml2ZUZvckJ1c2luZXNzIiwicmVmZXJyYWxNb2RlIjoidmlldyIsInJlZmVycmFsVmlldyI6Ik15RmlsZXNMaW5rQ29weSJ9fX0&e=e257YJ) |

## 1. Product and implemented scope

Applicants use the authenticated FastAPI endpoints (Swagger UI) to create an application, upload PDF/PNG/JPEG files with a document type and optional notes, check the submission checklist and submit it. The reviewer dashboard lists submitted applications, enables download/inspection and on-demand AI review, and records an approval or rejection with a reason. The applicant can subsequently see the updated status. Administrators can list users and assign user roles using authorized API endpoints.

- Access control: applicant ownership, reviewer-only review operations, administrator-only account role management, hashed passwords and expiring hashed bearer sessions.
- Documents: extension and signature checks, parser validation, 10 MiB upload limit per file; PDF direct text extraction and English/German image OCR; scanned PDFs without text require manual review or prior OCR conversion.
- AI: local Ollama classification/extraction, document-type-filtered Qdrant retrieval of synthetic reference sources, deterministic explicit-evidence verification (configuration v3), cited advisory report.
- Human review: the AI call cannot change application status; unavailable/invalid AI output defaults to Needs Review. The reviewer chooses and explains the final decision.
- Planned but not complete: applicant graphical UI, formal replacement/correction workflow, persistent AI-run provenance, full audit/analytics, conversational Q&A, rule/knowledge administration UI, cross-document consistency verification, report export, real signature/QR verification. No real accreditation or production readiness is claimed.

## 2. System architecture

```mermaid
flowchart LR
  A[Applicant via Swagger UI] --> B[FastAPI HTTP API]
  R[Reviewer browser] --> N[Nginx reviewer frontend]
  N -->|/api proxy| B
  M[Administrator via Swagger UI] --> B
  B -->|SQLAlchemy| P[(PostgreSQL 17)]
  B --> X[PDF parsing / image OCR]
  X --> S[AI service + demo policy]
  S -->|chat and embeddings| O[Ollama on host]
  S -->|index and query| Q[(Qdrant)]
  K[Bundled demo reference files and prompts] --> S
  S -->|advisory JSON| B
  B --> N
```

Four Docker Compose services: frontend (Nginx + static JavaScript), backend (Python 3.11 / FastAPI), db (PostgreSQL 17) and qdrant (vector storage). Ollama runs separately on the local host. The backend communicates with PostgreSQL and Qdrant over the Compose network; the frontend proxies relative `/api/` requests to the backend. Host-facing published ports are loopback-only.

## 3. Entity relationship diagram

This is the implemented relational schema, not a proposed schema. AI findings are produced on demand and are not persisted in a separate relational table.

```mermaid
erDiagram
  USERS ||--o{ LOGIN_SESSIONS : owns
  USERS ||--o{ APPLICATIONS : creates
  APPLICATIONS ||--o{ DOCUMENTS : contains
  APPLICATIONS ||--o| REVIEW_DECISIONS : receives
  USERS ||--o{ REVIEW_DECISIONS : records
  USERS {
    int id PK
    string email UK
    string password_hash
    string role
    datetime created_at
  }
  LOGIN_SESSIONS {
    int id PK
    int user_id FK
    string token_hash UK
    datetime expires_at
  }
  APPLICATIONS {
    int id PK
    int applicant_id FK
    string title
    string status
    datetime created_at
  }
  DOCUMENTS {
    int id PK
    int application_id FK
    string filename
    string content_type
    string document_type
    string notes
    binary content
    datetime uploaded_at
  }
  REVIEW_DECISIONS {
    int id PK
    int application_id FK, UK
    int reviewer_id FK
    string decision
    text reason
    datetime decided_at
  }
```

An application begins as `draft`; it becomes `submitted` only after at least one accepted upload. An authorized reviewer makes the single final `approved` or `rejected` decision. The database enforces one review decision per application, a valid decision value and valid role values. The stored document content is binary and loaded when needed. Qdrant stores demo reference paragraph vectors, not application records.

## 4. RAG / AI architecture

```mermaid
flowchart TD
  A[Authorized submitted-document review] --> B[Read document bytes]
  B --> C[PDF text extraction or image OCR]
  C --> D[Local Ollama classify v1 plus extract v3]
  K[Bundled synthetic knowledge Markdown] --> L[Split into paragraphs with source IDs]
  L --> M[Ollama nomic-embed-text embeddings]
  M --> N[(Qdrant cosine vector index)]
  D --> Q[Embed classification and document query]
  Q --> E[Retrieve only allowed document-type source IDs]
  N --> E
  E --> F{All required sources present?}
  F -->|Yes| G[Deterministic v3 demo policy checks explicit text]
  G --> H[Advisory status plus explanation and cited source excerpts]
  F -->|No| I[Needs Review fallback]
  D -->|Unknown type / invalid output| I
  C -->|Unreadable or service failure| I
  G -->|Error| I
  H --> J[Reviewer dashboard]
  I --> J
  J --> O[Human inspection and separate decision with reason]
```

- Model: `qwen2.5:3b`; embeddings: `nomic-embed-text`. Local Ollama JSON chat uses temperature 0.
- Knowledge: `backend/app/ai_assets/knowledge/`; paragraph-level source IDs are generated from filenames and paragraph indices, not external verified registries. Qdrant queries filter by document type and return only applicable IDs; complete coverage is required. 
- Supported AI classifications: degree certificate, transcript, language certificate. The upload metadata category is different from AI classification.
- Final configuration v3: model classifies and extracts fields (few-shot extraction); a deterministic policy checks explicit original document text against the fictional demo rules after retrieval. The extracted fields are measured in evaluation but are not the sole basis of the v3 verdict. The output returns status, explanation and retrieved source excerpts; the confidence field is null for v3. Non-demo layouts, ambiguous fields, unknown institutions, suspicious instruction-like text and unavailable evidence are deferred for human review.
- Historical v1/v2: verify/report model prompts retained for comparison, with typed citation and completeness checks. v3 intentionally does not generate an unconstrained final model verdict.
- The demo thresholds (e.g. fictional IELTS 6.0 and grade 6/10) are not universal admissions requirements. Retrieval completeness does not prove a document authentic. The AI has no final decision authority.

## 5. API documentation

OpenAPI / Swagger: [http://127.0.0.1:8004/docs](http://127.0.0.1:8004/docs); schema: `GET /openapi.json`. Direct API base: `http://127.0.0.1:8004`. Frontend uses `/api/` proxy paths. Protected endpoints require `Authorization: Bearer <access_token>` (in Swagger, paste the token itself in Authorize).

| Method | Route | Access | Purpose / successful result |
|---|---|---|---|
| GET | `/health` | Public | Service availability, 200 |
| POST | `/auth/register` | Public | Register applicant with email / password, 201 |
| POST | `/auth/login` | Public | Obtain bearer token (3600 s), 200 |
| GET | `/auth/me` | Signed in | Own ID, email, role, 200 |
| POST | `/auth/logout` | Signed in | Delete active session, 204 |
| GET | `/auth/admin/users` | Admin | List up to 100 users, 200 |
| PATCH | `/auth/admin/users/{user_id}/role` | Admin | Assign applicant, reviewer or admin, 200 |
| POST | `/applications` | Applicant | Create draft using title, 201 |
| GET | `/applications` | Applicant | List own applications, 200 |
| POST | `/applications/{application_id}/documents` | Owner / draft | Multipart upload, 201 |
| GET | `/applications/{application_id}/documents` | Owner | Own document metadata, 200 |
| GET | `/applications/{application_id}/document-checklist` | Owner | Types, size limit, IDs and readiness, 200 |
| POST | `/applications/{application_id}/submit` | Owner / draft | Submit after accepted upload, 200 |
| GET | `/reviews/queue` | Reviewer | Submitted applications, 200 |
| GET | `/reviews/{application_id}/documents` | Reviewer | Submitted application document metadata, 200 |
| GET | `/reviews/{application_id}/documents/{document_id}/download` | Reviewer | Download original document bytes, 200 |
| POST | `/reviews/{application_id}/documents/{document_id}/ai-review` | Reviewer | Advisory status, confidence (nullable), explanation, sources, 200 |
| POST | `/reviews/{application_id}/decision` | Reviewer | Persist human decision and update application status, 200 |

Example request bodies:

```json
{"email":"applicant-demo@example.com","password":"<your unique demo password>"}
```

```json
{"title":"Synthetic admissions demo"}
```

```json
{"role":"reviewer"}
```

```json
{"decision":"approved","reason":"Inspected the synthetic qualification and applicable fictional criteria."}
```

Uploads are multipart/form-data with `file`, optional `document_type` (supporting, identity or qualification; default supporting) and optional `notes` (up to 2,000 characters). Accepted extensions: pdf, png, jpg and jpeg. The form allows one file per request; repeat for additional files. Max 10 MiB per file. A successful AI response has `status` (Verified, Needs Review or Rejected), `confidence` (null in v3), `explanation`, and `sources` (each with source and text). A 200 response may legitimately be the safe fallback, not a successful semantic verification.

Typical errors: 401 absent/invalid/expired session, 403 disallowed role, 404 missing/not-owned item, 409 duplicate registration or wrong application state, 413 oversized upload, 415 unsupported/mismatched file, 422 invalid payload/content. A final-decision reason must be nonempty and at most 2,000 characters.

## 6. Setup and local deployment (macOS / Docker Desktop)

### Prerequisites
- Git and Docker Desktop with Docker Compose; Python 3.11 for local test tools.
- Ollama installed and running on the host. Download models (internet required initially):
  ```bash
  ollama pull qwen2.5:3b
  ollama pull nomic-embed-text
  ollama list
  ```
- The backend's default Ollama URL is `http://host.docker.internal:11434`. Use a reachable, trusted local host endpoint if the platform differs. On Docker Desktop confirm connectivity; do not expose Ollama to public networks.

### Start the stack

```bash
git clone https://github.com/Darshanvenky1566/DocVerify-AI.git
cd DocVerify-AI
cp .env.example .env
```

Open `.env` and replace the example `POSTGRES_PASSWORD` with a unique demo password. Never commit `.env` or tokens. If already working in the project and `.env` exists, keep it and skip the copy.

```bash
docker compose config --quiet
docker compose up -d --build
docker compose ps
curl http://127.0.0.1:8004/health
```

| Local URL | Service |
|---|---|
| http://127.0.0.1:8080/ | Reviewer dashboard |
| http://127.0.0.1:8004/docs | Swagger UI |
| http://127.0.0.1:6333 | Qdrant HTTP service |
| 127.0.0.1:5432 | PostgreSQL |

Fresh databases create tables on startup. PostgreSQL and Qdrant named volumes persist. For a database created before the Phase 2 metadata change, back it up and add missing columns only if needed (fresh installs skip this):

```bash
docker compose exec -T db psql -U docverify -d docverify <<'SQL'
ALTER TABLE documents ADD COLUMN IF NOT EXISTS document_type VARCHAR(50) NOT NULL DEFAULT 'supporting';
ALTER TABLE documents ADD COLUMN IF NOT EXISTS notes VARCHAR(2000) NOT NULL DEFAULT '';
SQL
```

### Create demo accounts and perform an end-to-end demo

1. In Swagger register two different fictional identities with unique passwords of at least 12 characters. For the demo, use `applicant-demo@example.com` and `reviewer-test@example.com`.
2. Bootstrap the reviewer on a local database (public registration never assigns a privileged role). In a controlled demo database only:

```bash
docker compose exec db psql -U docverify -d docverify -c "UPDATE users SET role='reviewer' WHERE email='reviewer-test@example.com';"
```

   If an administrator is needed, register a separate demo account and bootstrap it once using an analogous local DB update to role `admin`; thereafter use authorized administrator role endpoints.

3. Applicant: `POST /auth/login`, Authorize, `POST /applications`, note its ID. Upload `backend/evaluation/documents/D01.pdf` through the document endpoint with type qualification; query the checklist and submit. Log out.
4. Reviewer: open dashboard, sign in, Show documents, download and inspect the PDF, then Run AI review. Check displayed recommendation and source excerpts. If unavailable, the UI should show Needs Review; confirm Ollama and Qdrant are running and retry. Never present an outage as a successful AI verdict.
5. The reviewer selects Approve or Reject and enters a reason. Save, observe the queue item disappear and sign out. Re-authenticate as applicant in Swagger and list applications to verify the final status.

Synthetic fixtures only. Do not record login credentials, tokens, personal documents or private database contents.

### Local tests and repeat evaluation

```bash
python3.11 -m venv backend/.venv
source backend/.venv/bin/activate
python -m pip install -r backend/requirements-dev.txt
python -m ruff check backend/app backend/tests backend/evaluation
PYTHONPATH=backend python -m pytest backend/tests -q
PYTHONPATH=backend python backend/evaluation/run.py --validate-dataset
python -m pip install playwright
python -m playwright install chromium
PYTHONPATH=backend python backend/evaluation/browser_smoke.py
```

The automated API tests use isolated SQLite. Browser smoke uses an isolated fixture and intentionally injects an AI outage; it does not measure live inference. To run real comparison (first start Compose and Ollama; use local demo Qdrant only):

```bash
OLLAMA_URL=http://127.0.0.1:11434 QDRANT_URL=http://127.0.0.1:6333 \
PYTHONPATH=backend python backend/evaluation/run.py --live --output local-data/evaluation_extended.json
```

The script validates 15 PDFs and evaluates v1/v2/v3 with identical cases (historical evaluation as of 20 Dec 2026). It indexes the synthetic source corpus and saves raw cases/traces and metrics; manually inspect reports for unsupported claims.

### Stop / troubleshoot

```bash
docker compose logs backend --tail=80
docker compose down
```

Do not use `docker compose down -v` unless deliberately resetting a disposable demo; it deletes named volumes. If 8004, 8080, 5432 or 6333 is occupied, resolve the conflict or deliberately adjust port mappings. Check model names, host connectivity and local Qdrant if AI is unavailable. Rebuild after code changes. This is a local deployment procedure, not a publicly hosted production deployment.

## 7. CI/CD

```mermaid
flowchart LR
  A[Feature branch push or PR] --> B[GitHub Actions CI]
  B --> C[Python 3.11 and dependencies]
  C --> D[Ruff lint]
  D --> E[pytest]
  E --> F[Dataset validation]
  F --> G[Playwright Chromium browser smoke]
  G --> H[Docker Compose config validation]
  H --> I[Backend + frontend image builds]
  I --> J[Review passing checks before merge]
  J --> K[Manual local Compose deployment]
```

The workflow is `.github/workflows/ci.yml`; it uses read-only repository permissions and runs on pushes and pull requests. It validates configuration and builds images, but does not publish images, automatically deploy to production or run the live Ollama comparison. Keep main protected; create a feature branch, inspect the diff, open a pull request and merge after required checks pass. The last **recorded** Phase 4 validation was GitHub Actions CI #22, success (1m 40s), tested commit `f165945` on `feat/phase-4-evaluation`; see the Phase 4 evaluation report appendix. Confirm current final PR/CI separately; Phase 5 documentation does not change application logic.

## 8. Evaluation results (Phase 4, 20 December 2026)

15 labelled fictional PDFs: valid 4, invalid 7, expired 1, inconsistent 1, manipulated 2. Expected status distribution: Verified 4, Needs Review 9, Rejected 2. All 45 live attempts completed on macOS 26.2 arm64 / Python 3.11 / Qwen 2.5 3B / nomic-embed-text / Qdrant.

| Metric | v1 | v2 | v3 (selected) |
|---|---:|---:|---:|
| Classification accuracy | 100% | 100% | 100% |
| Exact fields | 46/51 (90.2%) | 46/51 (90.2%) | 46/51 (90.2%) |
| Status accuracy | 9/15 (60%) | 7/15 (46.7%) | 15/15 (100%) |
| Macro F1 | 0.250 | 0.295 | 1.000 |
| Applicable-source retrieval precision / recall | 100% / 100% | 100% / 100% | 100% / 100% |
| Manual final-report flag rate | 1/15 | 3/15 | 0/15 |
| Mean pipeline time | 7.563 s | 8.972 s | 4.862 s |
| Paid model API charge/document | EUR 0 | EUR 0 | EUR 0 |

v3 is a hybrid systematic policy change, not only a prompt improvement. Results are development-fixture performance, not independent generalization or authenticity detection. The manual flag rate is a report-level faithfulness proxy, not a token-level hallucination rate. Timing includes PDF text extraction, not OCR, indexing or whole-application turnaround. Hardware/electricity costs are not measured.

Software: 71 automated backend tests passed (one dependency deprecation warning); Mac reviewer browser smoke passed including AI-outage behavior and persistence; Phase 4 CI #22 passed. Three consented participants using the pre-improvement reviewer workflow reported ease 1/5 each. Observer-rated attempts: 12/18 independent, 6/18 assisted; download was not independently evidenced and all three were unsure who decides. The revised UI added explicit human-decision ownership, workflow guidance, advisory labeling and decision-reason help. Follow-up automated browser/CI checks passed; no new human usability score was measured.

## 9. Ethics, limitations and future work

Use fictional records. Treat document text as untrusted evidence. Local services reduce external disclosure, but there is no production privacy, comprehensive prompt-injection or forensic authenticity guarantee. Human oversight must remain meaningful; access, privacy, retention, calibration, accessibility and appeal policies would be needed before real use. SQLite isolation does not establish PostgreSQL concurrency behavior. Additional work includes independent held-out documents and OCR benchmarks, human usability retest, production-grade access/retention/audit controls, durable AI report provenance, correction/history flows, grounded Q&A, and broader scope with independently validated institutional rules.

## 10. Repository guide

| Path | Purpose |
|---|---|
| `frontend/` | Reviewer interface and Nginx reverse proxy |
| `backend/app/` | API handlers, ORM, AI service and demo policy |
| `backend/app/ai_assets/` | Versioned prompt files and fictional reference Markdown |
| `backend/evaluation/` | 15 synthetic PDF fixtures, labels, live comparison, browser/usability scripts |
| `backend/tests/` | Automated API and AI contract/policy tests |
| `docs/phase-1/` | Product definition and planned requirements |
| `docs/sprints/` | Prior implementation/evaluation notes |
| `docs/phase-4/` | Phase 4 report and measured evidence |
| `docs/phase-5/` | Final project report |
| `compose.yaml` | Four local service definitions |
| `.github/workflows/ci.yml` | CI validation and container image builds |

Individual project: Darshan Venkatesh. The final project report consolidates phases 1–4, implementation evidence and limitations. The recorded project demonstration is available through the presentation link above.
