# SmartDesk
AI-assisted customer support API built with FastAPI, SQLAlchemy, and scikit-learn.

## Features
- Register and log in (JWT); `customer`, `agent`, and `admin` roles
- Tickets with comments, status workflow (`open` -> `in_progress` -> `resolved` -> `closed`), search, filters, pagination, and SLA response deadlines
- Automatic category and priority prediction using TF-IDF + Logistic Regression
- Similar solved tickets (TF-IDF cosine similarity) and reply drafts via Gemini (`gemini-3.5-flash` by default, or a template fallback if `GEMINI_API_KEY` is unset)
- Email alerts via FastAPI `BackgroundTasks` on ticket creation, status/assignment updates, and new comments (prints to the console if `SMTP_HOST` is not configured)
- Staff dashboard, in-memory login rate limit, pytest test suite, GitHub Actions, Dockerfile
- Simple HTML/CSS/plain JS web frontend served at `/` (register/login, customer tickets & comments, agent queue/filters/drafts, and agent dashboard)

## Setup (Windows PowerShell)
```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env      # set SECRET_KEY; optionally set GEMINI_API_KEY and SMTP_*
python -m pytest
python -m ml.train
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/ for the web interface, or http://127.0.0.1:8000/docs for the interactive API docs.
Promote a user to agent:
```powershell
python -m scripts.set_role you@example.com agent
```

## How it fits together
```text
client -> router -> dependency (who are you?) -> database
                 -> app/ai.py (classify, similar, draft)
                 -> app/notifications.py (background email or console alert)
```

## Model results
The classifier is trained on `ml/tickets.csv`, which contains **300 synthetic support tickets** (75 per category across `billing`, `technical`, `account`, `general`; 100 per priority across `high`, `medium`, `low`).

Running `python -m ml.train` checks for exact and near-duplicates (TF-IDF cosine similarity >= 0.75) and evaluates 5-fold stratified cross-validation:
- Dataset: 300 tickets | exact duplicates: 0 | near-duplicates (>=0.75): 0
- `category` `logistic` macro F1 = `0.71 (+/- 0.05)`
- `category` `naive_bayes` macro F1 = `0.67 (+/- 0.06)`
- `priority` `logistic` macro F1 = `0.78 (+/- 0.04)`
- `priority` `naive_bayes` macro F1 = `0.74 (+/- 0.04)`

## Limitations
- Training data consists of 300 synthetic sample tickets, so predictions may not generalize to real-world support text without real labeled data.
- The login rate limiter is stored in memory and resets on server restart.
- Email alerts run in-process via FastAPI `BackgroundTasks` (no persistent job queue or retry mechanism) and print to the console when `SMTP_HOST` is not set.
- No database migrations (e.g., Alembic) yet.
- SQLite by default. For PostgreSQL, set `DATABASE_URL=postgresql+psycopg://user:pass@host/db`.
