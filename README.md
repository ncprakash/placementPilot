# PlacementPilot

An AI assistant for college placements. It watches your Gmail for placement announcements, researches each company, and fills the application form with your details and CV. **You check the form and click Submit.**

## Features

- Detects placement emails in Gmail, on demand or every 5 minutes
- Extracts company, role, CTC, eligibility, deadline and application link
- Researches the company and suggests interview tips
- Attaches your own uploaded CV, unchanged
- Fills Google Forms and ordinary web forms in a visible Chrome window
- Tracks each opportunity from detection to applied

## How it works

```mermaid
flowchart LR
    G[Gmail] --> W[Celery worker]
    W --> P[Filter and parse email]
    P --> R[Research company]
    R --> F[Read form and draft answers]
    F --> D[(Supabase)]
    D --> UI[Next.js app]
    UI --> A[FastAPI]
    A --> B[Chrome window: filled form]
    B --> S([You click Submit])
```

| Layer | Technology |
|---|---|
| Frontend | Next.js 15, Tailwind CSS |
| Backend | FastAPI, LangGraph, Celery |
| Data, login, files | Supabase |
| Queue | Redis |
| AI | Claude, or Groq if no Anthropic key is set |
| Web search | Tavily |
| Browser automation | Playwright |

## Requirements

- Python 3.12, Node.js 20 or newer, Docker (for Redis), Google Chrome
- A [Supabase](https://supabase.com) project
- A [Google Cloud](https://console.cloud.google.com) project for Gmail access
- An [Anthropic](https://console.anthropic.com) or [Groq](https://console.groq.com) API key
- A [Tavily](https://tavily.com) API key

## Setup

### 1. Install

```bash
cd backend
pip install -r requirements.txt
playwright install chromium

cd ../frontend
npm install
```

### 2. Supabase

1. In the SQL Editor, run [`backend/app/db/schema.sql`](backend/app/db/schema.sql).
2. Under Storage, create two **private** buckets: `cvs` and `screenshots`.
3. Optional, for local testing: turn off **Confirm email** under Authentication, because the built-in email service allows only a few messages per hour.

### 3. Google (Gmail access)

1. Enable the **Gmail API**.
2. Create an OAuth client of type **Web application** with this redirect URI:
   ```
   http://localhost:8000/api/auth/gmail/callback
   ```
3. Add your Gmail address under **Audience → Test users**.

### 4. Environment variables

Copy `.env.example` to `.env` in the project root:

| Variable | Description |
|---|---|
| `ANTHROPIC_API_KEY` | Claude key |
| `GROQ_API_KEY` | Used only when the Anthropic key is empty |
| `SUPABASE_URL` | Project URL |
| `SUPABASE_ANON_KEY` | Public (publishable) key |
| `SUPABASE_SERVICE_ROLE_KEY` | Secret key. Backend only |
| `GMAIL_CLIENT_ID`, `GMAIL_CLIENT_SECRET` | OAuth client |
| `TAVILY_API_KEY` | Company research |

The other values in the example file work as they are for local use.

Copy `frontend/.env.local.example` to `frontend/.env.local`:

```
NEXT_PUBLIC_SUPABASE_URL=your-project-url
NEXT_PUBLIC_SUPABASE_ANON_KEY=your-publishable-key
NEXT_PUBLIC_API_URL=http://localhost:8000
```

Never put the secret key in the frontend file.

## Running locally

Start each command in its own terminal, from the project root.

```bash
# 1. Redis
docker run --rm -p 6379:6379 redis:7-alpine
```
```bash
# 2. API
cd backend
uvicorn app.main:app
```
```bash
# 3. Worker (--pool=solo is needed on Windows)
cd backend
celery -A app.tasks.celery_tasks.celery_app worker --pool=solo --loglevel=info
```
```bash
# 4. Scheduler
cd backend
celery -A app.tasks.celery_tasks.celery_app beat --loglevel=info
```
```bash
# 5. Frontend
cd frontend
npm run dev
```

The app is at http://localhost:3000 and the API docs are at http://localhost:8000/docs.

> On Windows, do not run the API with `--reload`: the form window will fail to open. Restart the API and worker after changing code or `.env`.

## Using the app

1. Create an account and sign in.
2. **Profile:** add your details and upload your CV (PDF or Word, up to 5 MB).
3. **Settings:** connect Gmail and set your subject keywords, for example `placement`, `drive`, `internship`.
4. **Jobs:** click **Scan Gmail**.
5. Open a job, check the details, and click **Open & fill form**.
6. In the Chrome window, sign in if asked, check every answer, and click **Submit**.

Google Forms are marked as applied automatically. For other sites, click **Mark as applied**.

If your college blocks outside apps, forward placement emails to a personal Gmail account and connect that one.

## Project structure

```
backend/app/
  agents/        email monitor, parser, researcher, form filler, pipeline
  api/routes/    auth, profile, jobs, applications
  core/          settings, Gmail, LLM, CV storage
  tasks/         Celery tasks and schedule
  db/            schema.sql
frontend/src/
  app/           login, dashboard, preview, profile, settings
  components/    shared UI
```

## Troubleshooting

| Problem | Fix |
|---|---|
| `supabaseUrl is required` | Create `frontend/.env.local`, then restart the frontend |
| `Could not find the table` | Run `schema.sql` in Supabase |
| `permission denied for table` | Run the `GRANT` statements in `schema.sql` |
| `Bucket not found` | Create the `cvs` and `screenshots` buckets |
| Google says the OAuth client was deleted | Create a new client and update `.env` |
| Scan finds nothing | Check the worker terminal and your keywords |
| Gmail stops working after a week | Reconnect it. Google expires access for apps in testing mode |

## Privacy

Email text, your profile details and form questions are sent to the AI provider. Company names are sent to Tavily.

The form window saves your browser sign-ins in `.browser-profile/`. It is ignored by Git. Do not share it.

## Limitations

- Runs on your own computer only. Form filling needs a visible browser, so it does not work in Docker or on a hosted server.
- `docker-compose.yml` and the deployment workflows in `.github/workflows/` are not ready to use.
- Failed jobs have no retry button.
- Several emails about one company create several cards.
- The free plan's monthly application count does not reset.
- Not ready for multiple users: database access rules and billing need more work.
- Google may block sign-in from an automated browser. If it does, apply using the link.
- There is no automated test suite.
