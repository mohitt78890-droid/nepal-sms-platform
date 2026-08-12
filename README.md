# Nepal SMS Platform MVP

A real-SMS production starter with SANDBOX as the safe default.

Features:
- **A full login-gated website** — dashboard, campaign sender, contacts, templates, campaign history, settings
- FastAPI REST API (the website is a client of its own API — every action is also callable externally)
- SQLite by default; PostgreSQL supported through DATABASE_URL
- Live overview dashboard with running totals
- Campaigns sent **concurrently in real time**, with a live progress bar
  (WebSocket push, not polling) while a campaign is in flight
- Contact address book: add manually or bulk-import CSV, with duplicate
  detection and tagging so you can target a segment ("newsletter", "vip", …)
- Reusable message templates
- Campaign history with per-campaign CSV report download
- Real provider adapters for Sparrow SMS, AakashSMS, and Laaffic
- Sandbox/live switch
- Dual auth: session login for the website, API-key auth for integrations
- Optional delivery-receipt webhook (`POST /api/v1/webhooks/delivery`)
- Health endpoint

## Getting started
```
cp .env.example .env      # then edit ADMIN_USERNAME / ADMIN_PASSWORD / SECRET_KEY
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```
Open http://127.0.0.1:8000, sign in with the credentials from `.env`, and you're
in — send a test message, import contacts, save a template, launch a campaign.

## How real-time sending works
- `POST /api/v1/campaigns` writes the campaign row, kicks off a background
  task, and returns immediately — it does not block on the SMS gateway.
- The background task fires all messages concurrently through an
  `asyncio.Semaphore(SMS_CONCURRENCY)` and a shared throttle so the overall
  send rate never exceeds `SMS_RATE_PER_SECOND` — tune both to match your
  provider's actual rate limit (check your provider's account terms; going
  over their limit gets requests rejected or the account flagged).
- Each result is written to the DB and pushed instantly over
  `GET /ws/campaigns/{campaign_id}` (WebSocket) so the dashboard's progress
  bar updates per-message instead of polling.
- Poll `GET /api/v1/campaigns/{campaign_id}` if you'd rather not use the socket.

This uses FastAPI's built-in `BackgroundTasks`, which runs in the same
process — good enough for an MVP / single-instance deployment. For higher
volume or multi-instance deployments, swap this for a real task queue
(Celery, RQ, or Dramatiq with Redis) so sending survives a server restart
and can scale across workers.

IMPORTANT:
- Default SMS_MODE=sandbox. No real SMS is sent.
- Real sending requires a provider account, approved sender ID/routes, and
  provider credentials — set SMS_MODE=live and SMS_PROVIDER=sparrow|aakash|laaffic
  in `.env`, plus that provider's token.
- Change ADMIN_USERNAME / ADMIN_PASSWORD / SECRET_KEY before deploying this
  anywhere reachable by anyone else.
- Before production, verify provider terms, sender-ID rules, consent/opt-in
  requirements, rate limits and applicable Nepal law (Nepal Telecommunications
  Authority rules on bulk/A2P messaging, and consent requirements for
  marketing messages).

Run:
python -m venv .venv
pip install -r requirements.txt
uvicorn app.main:app --reload

Open:
http://127.0.0.1:8000
API docs:
http://127.0.0.1:8000/docs
