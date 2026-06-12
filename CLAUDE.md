# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

AI-powered pharmaceutical document automation PoC for OO Pharmaceutical (OO제약). Three tasks integrated into a single webapp:

- **Task 1 (impurity)**: Impurity PDF → structure extraction + Word auto-fill
- **Task 2 (process-flow)**: Process validation PDF → Mermaid flowchart + Word generation
- **Task 3 (stability)**: Stability test report → data interpretation + shelf-life commentary Word

Deployed at: `https://<YOUR_CLOUDFRONT_DOMAIN>`

## Build & Run Commands

### Backend (FastAPI)
```bash
cd webapp/backend
pip install -r requirements.txt

# Local dev (serves frontend dist/ too)
cd /path/to/pharma-ai-doc-automation-demo
python -m uvicorn webapp.backend.main:app --host 0.0.0.0 --port 8000 --reload
```

### Frontend (React + Vite + Tailwind v4)
```bash
cd webapp/frontend
npm install
npm run build          # tsc && vite build → dist/
npm run dev            # vite dev server (port 5173, proxies /api → :8000)
```

### Tests (Backend only — no frontend tests exist)
```bash
# From repo root
python -m pytest webapp/backend/tests/ -v

# Single test
python -m pytest webapp/backend/tests/test_word_parser.py -v

# Skip integration tests (require AWS credentials + real PDFs)
python -m pytest webapp/backend/tests/ -v -m "not integration"
```

### Full deploy sequence
```bash
cd webapp/frontend && npm run build && cd ../infra && cdk deploy PharmaDocAutomationStack
```

## Architecture

### Three-layer webapp
```
CloudFront → S3 (React SPA)
           → ALB → ECS Fargate (FastAPI, 1 vCPU / 3 GB)
                     ├─ S3 Session Bucket (1-day lifecycle expiry)
                     ├─ Bedrock Claude Sonnet (AI extraction)
                     ├─ Upstage Document Parse (SageMaker, cross-account)
                     └─ Cognito JWT auth
```

### Backend package structure (`webapp/backend/`)
- **`main.py`** — FastAPI app, CORS, OriginVerify middleware, static file serving (local mode)
- **`config.py`** — all env-var-driven config (Bedrock, SageMaker, Cognito, S3)
- **`lambda_handler.py`** — Mangum wrapper (legacy Lambda deployment, not currently used)
- **`routers/`** — `pdf.py` (upload), `structures.py` (CRUD), `export.py` (download), `tasks.py` (pipeline execution + SSE)
- **`pipelines/`** — `base.py` (ProgressEmitter type), `impurity.py`, `process_flow.py`, `stability.py` — each orchestrates a multi-step pipeline
- **`services/`** — atomic services: `upstage_docparse.py` (SageMaker HTML OCR), `bedrock_llm.py`, `mermaid_generator.py`, `stability_generator.py`, `excel_parser.py`, `word_generator.py`, `s3_session.py`, etc.
- **`auth/`** — `cognito.py` (JWT verification with `cryptography` lib, no python-jose). `api_key.py` exists but is dead code.

### Frontend structure (`webapp/frontend/src/`)
- **`pages/`** — `HomePage` (task cards), `TaskPage` (3-step wizard), `LoginPage`
- **`components/task/`** — `Step1Upload`, `Step2Processing` (SSE progress), `Step3Result`
- **`components/results/`** — task-specific result views: `ImpurityResult`, `ProcessFlowResult` (Mermaid), `StabilityResult`
- **`api/`** — `client.ts` (presigned upload), `taskClient.ts` (run/status/download), `sse.ts` (EventSource)
- **`config/tasks.ts`** — task definitions (upload slots, processing steps, type mapping)

### Dual-mode operation
Controlled by `DEPLOYMENT_ENV` env var (`local` | `fargate` | `lambda`):
- **local**: uvicorn, filesystem sessions (`/tmp/structure-extractor-sessions`, max 10), no auth, serves `dist/`
- **fargate**: uvicorn in container, S3 sessions, Cognito JWT + Origin-Verify header

Every router has parallel `_local_*` and `_s3_*` helper functions, dispatched by `USE_S3_SESSIONS` flag.

### Pipeline pattern
All three tasks follow: `POST /api/tasks/{task}/run` → async pipeline → SSE progress via `GET /api/tasks/{task}/status/{session_id}` → results via `GET /api/tasks/{task}/result/{session_id}`. Pipelines use `asyncio.create_task()` with `run_in_executor()` for blocking I/O. In-memory `_jobs` dict stores job state — single Fargate worker (`--workers 1`) is intentional for this to work. On completion, `result_meta.json` is persisted to S3/disk for recovery after restarts.

### Task type normalization
Frontend uses `process-flow` (hyphen) but backend normalizes to `process_flow` (underscore) via `_normalize_task_type`. Both forms are accepted.

## Key Technical Decisions

- **SSE keepalive**: 15-second ping events to prevent CloudFront 60s read timeout from killing long-running pipelines (stability pipeline takes ~3 minutes)
- **Upstage Document Parse over plain OCR**: HTML output preserves table structure (rowspan/colspan), critical for Claude extraction accuracy on scanned PDFs. `upstage_ocr.py` (plain text) exists but is not used by current pipelines.
- **SageMaker payload limit**: PDFs split into 5-page groups (5MB cap, leaving headroom from 6MB real-time endpoint limit), with single-page fallback
- **Claude JSON defense**: LLM outputs are best-effort, so every nested dict access from Claude responses has `isinstance(..., dict)` guards (see `stability.py` and `stability_generator.py`). Process-flow pipeline retries JSON parse failures with a correction prompt.
- **Presigned URL upload**: Bypasses Lambda/API GW 6MB payload limit — client uploads directly to S3, then calls confirm endpoint
- **Cross-account SageMaker**: Demo account assumes role in marketplace account to invoke Upstage endpoints. STS creds refreshed every ~55 minutes.
- **SSE auth workaround**: `EventSource` cannot set custom headers, so SSE endpoint accepts JWT via `?token=` query param (alongside normal Bearer header)
- **Cognito newPasswordRequired**: Frontend auto-completes the challenge using the same password — PoC convenience for admin-created accounts
- **Mermaid rendering**: Dynamically imported, `securityLevel: 'loose'` for HTML labels, Korean font stack: `"Noto Sans KR", "Pretendard", sans-serif`

### Word templates
- **Task 1**: `impurity_template.docx` at `webapp/backend/templates/` (and `templates/` at repo root for local dev). Hardcoded row indices in `fill_impurity_template`.
- **Task 2**: Word file generated programmatically by `flow_generator.py` — no template needed.
- **Task 3**: User uploads their own `.docx` template. `STABILITY_EXTRACTION_SCHEMA` in `stability_generator.py` has hardcoded batch IDs for the pilot omeprazole product.

### Infrastructure notes
- Stack deploys to `us-east-1` (required for WAF CloudFront scope)
- WAF: rate limit 500 req/5min per IP, AWS managed rule sets
- ALB: `idle_timeout=300s` for SSE, restricted to CloudFront prefix list (no direct public access)
- CloudFront: 403/404 → `index.html` (SPA fallback), HSTS 2-year, `/api/*` path to ALB with caching disabled
- `Dockerfile` (Lambda) is legacy; `Dockerfile.fargate` is current. Both create `webapp/__init__.py` for package imports.

### Test fixtures
Real pharmaceutical PDFs live in `송부용 파일/` directory (Korean path with space — `conftest.py` uses `unicodedata.normalize("NFC")` to handle this).

## Language

Project documentation, commit messages, and code comments are in Korean. Variable names, function names, and code identifiers are in English.
