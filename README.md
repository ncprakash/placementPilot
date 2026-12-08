# PlacementPilot

An AI assistant for college placements. It watches your Gmail for placement announcements, gives you the application link and your CV, and researches each company. **You fill and submit the form yourself.**

## Features

- Detects placement emails in Gmail, on demand or every 5 minutes
- Extracts company, role, CTC, eligibility, deadline and application link
- Researches the company and suggests interview tips
- Shows the apply link (web or email) as soon as a job appears
- Keeps your uploaded CV one click away
- Can build a PDF CV from your profile
- Tracks each opportunity from detection to applied, one card per company, newest first

## How it works

```mermaid
flowchart LR
    G[Gmail] --> W[Celery worker]
    W --> P[Filter and parse email]
    P --> D[(Supabase: job and link)]
    P --> R[Attach CV and research company]
    R --> D
    D --> UI[Next.js app]
    UI --> S([You apply using the link])
```

| Layer | Technology |
|---|---|
| Frontend | Next.js 15, Tailwind CSS |
| Backend | FastAPI, LangGraph, Celery |
| Data, login, files | Supabase |
| Queue | Redis |
| AI | Claude, or Groq if no Anthropic key is set |
| Web search | Tavily |

## Requirements

- Python 3.12, Node.js 20 or newer, Docker (for Redis)
- A [Supabase](https://supabase.com) project
- A [Google Cloud](https://console.cloud.google.com) project for Gmail access
- An [Anthropic](https://console.anthropic.com) or [Groq](https://console.groq.com) API key
- A [Tavily](https://tavily.com) API key

## Setup

### 1. Install

```bash
cd backend
pip install -r requirements.txt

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

> Restart the API and worker after changing code or `.env`.

## Using the app

1. Create an account and sign in.
2. **Profile:** add your details and upload your CV (PDF or Word, up to 5 MB).
3. **Settings:** connect Gmail and set your subject keywords, for example `placement`, `drive`, `internship`.
4. **Jobs:** click **Scan Gmail**.
5. Click **Apply** on a job. Open the job to see the email, your CV and the company research.
6. After applying, click **Mark as applied**.

If your college blocks outside apps, forward placement emails to a personal Gmail account and connect that one.

## Project structure

```
backend/app/
  agents/        email monitor, parser, researcher, pipeline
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

Email text is sent to the AI provider. Company names are sent to Tavily.

## Limitations

- Set up for local use only.
- `docker-compose.yml` and the deployment workflows in `.github/workflows/` are not ready to use.
- Failed jobs have no retry button.
- One card per company: two different roles from the same company share a card.
- Not ready for multiple users: database access rules and billing need more work.
- Forms are not filled automatically.
- There is no automated test suite.
