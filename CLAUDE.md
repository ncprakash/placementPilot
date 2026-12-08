# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project: PlacementPilot

Agentic AI SaaS that monitors a student's Gmail for college placement announcements, researches companies, fills forms using their uploaded CV, and semi-automatically applies (student approves before submission).

## Architecture

```
backend/   FastAPI + LangGraph agents + Celery workers
frontend/  Next.js 15 + Tailwind CSS + Supabase Auth
```

**Data flow:** Gmail email → email_monitor agent → job_parser → LangGraph pipeline (researcher → attach_cv → form_filler) → Supabase DB → frontend preview page → student approves → Playwright fills the form in a visible Chrome window (saved sign-in in `.browser-profile/`) → student clicks Submit. The backend must run without `--reload` on Windows.

**Key services:**
- Supabase: Postgres DB + Auth + file Storage (CVs, screenshots)
- Redis + Celery: background pipeline execution + Gmail polling (every 5 min)
- Claude API (claude-sonnet-4-6): all LLM steps; falls back to Groq (gpt-oss) when `ANTHROPIC_API_KEY` is empty (`backend/app/core/llm.py`)
- Tavily API: company research web search
- Playwright: browser automation for form filling

## Dev Commands

**Backend:**
```bash
cd backend
pip install -r requirements.txt
playwright install chromium
uvicorn app.main:app --reload           # API on :8000
celery -A app.tasks.celery_tasks.celery_app worker --loglevel=info
celery -A app.tasks.celery_tasks.celery_app beat --loglevel=info
```

**Frontend:**
```bash
cd frontend
npm install
npm run dev    # on :3000
```

**Full stack (Docker):**
```bash
docker-compose up --build   # starts redis, backend, celery worker+beat
# Run frontend separately with npm run dev
```

## Environment Setup

1. Copy `.env.example` → `.env` in project root, fill all values
2. Copy `frontend/.env.local.example` → `frontend/.env.local`, fill Supabase keys
3. Run `backend/app/db/schema.sql` in Supabase SQL editor
4. Create two Supabase Storage buckets: `cvs` (private) and `screenshots` (private)

## Key Files

| File | Purpose |
|---|---|
| `backend/app/agents/pipeline.py` | LangGraph state machine — main orchestrator |
| `backend/app/agents/job_parser.py` | Extract structured job data from email via Claude |
| `backend/app/agents/researcher.py` | Tavily web search → company summary |
| `backend/app/agents/form_filler.py` | Playwright reads forms and fills them; never submits |
| `backend/app/core/resume.py` | Student's uploaded CV in Supabase Storage (used as-is) |
| `backend/app/core/gmail.py` | Gmail OAuth2 client — read emails |
| `backend/app/tasks/celery_tasks.py` | Background tasks: Gmail polling, pipeline execution |
| `backend/app/db/schema.sql` | Supabase DB schema (run once) |
| `frontend/src/app/dashboard/page.tsx` | Job pipeline list view |
| `frontend/src/app/preview/[id]/page.tsx` | Full preview + Approve/Skip |
| `frontend/src/app/profile/page.tsx` | Student profile builder |
| `frontend/src/app/settings/page.tsx` | Gmail connect + email filter config |

## Job Status Pipeline

`new` → `parsing` → `researching` → `cv_ready` → `form_analyzed` → `ready_for_review` → `applying` → `applied`

Application status: `pending_review` → `approved` → `submitted`

## Deployment

- Backend + Celery: Railway (connect GitHub repo, add env vars)
- Frontend: Vercel (connect GitHub repo, add `NEXT_PUBLIC_*` env vars)
- Supabase: hosted (run schema.sql once in SQL editor)
- GitHub Actions: `.github/workflows/backend.yml` and `frontend.yml` auto-deploy on push to `main`

Secrets needed in GitHub: `RAILWAY_TOKEN`, `VERCEL_TOKEN`, `VERCEL_ORG_ID`, `VERCEL_PROJECT_ID`
