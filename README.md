# Clinic Scheduler

Live appointment booking for a clinic front desk. When one desk books or cancels a slot, every other open screen updates without a refresh, and the same slot can never be booked twice.

![Day view](docs/screenshot.png)

**Stack:** FastAPI, PostgreSQL, SQLAlchemy 2, Alembic, WebSockets, JWT, React (Vite)

## Design decisions

**No double booking.** A partial unique index on `(doctor_id, slot_date, start_time) WHERE status = 'booked'` makes the database enforce the rule. The API does not check "is it free?" first, because two requests can both pass that check. It inserts, and the second request gets `409 Conflict`. Cancelled rows are outside the index, so a freed slot can be booked again.

**Live updates across instances.** Each write sends a PostgreSQL `NOTIFY` inside the same transaction, so the event is delivered only if the commit succeeds. Every instance with connected browsers `LISTEN`s and forwards the event to its own WebSockets. This works with more than one server and needs no Redis.

**Dropped connections are expected.** The browser reconnects with a growing delay and refetches the day on every reconnect, so nothing missed while offline stays stale.

**Reschedule is one row update.** The booking number stays the same, and if the new slot is taken the old booking is untouched.

**Leave cannot strand patients.** A day with bookings cannot be marked as leave, and a row lock on the doctor stops a booking slipping in while leave is being saved.

**Password reset.** The emailed link works once and expires in 30 minutes. Only a hash of its token is stored, the reply is the same for unknown emails, and a reset signs out older logins.

**No patient data in events or URLs.** Events carry only the doctor id and date. The WebSocket token is sent as the first message, not as a query parameter.

## Run locally

Needs Python 3.12+, Node 22+ and PostgreSQL 16 (`docker compose up -d` starts one).

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env          # set JWT_SECRET
alembic upgrade head
python -m app.seed            # sample doctors
uvicorn app.main:app --reload # http://localhost:8000
```

For frontend work, run `npm install && npm run dev` inside `frontend/`. The built files in `frontend/dist` are committed so that deployment needs no Node step; run `npm run build` after changing the UI.

API docs are at `/api/docs`.

## Tests

Create an empty `clinic_test` database, then run `pytest`. The tests start two real server processes and cover:

- 20 simultaneous requests for one slot give exactly one booking
- a booking made on one server reaches a WebSocket on the other
- reschedule (including two moves into one slot), doctor leave and patient search
- cancel and rebook, invalid slots, login and token checks
- password reset: single use, expiry, no account discovery, real SMTP delivery to a test inbox

## Deploy on Vercel

1. Import the repository in Vercel.
2. Add a PostgreSQL database (for example Neon).
3. Set `DATABASE_URL`, `DATABASE_URL_UNPOOLED` (direct connection, needed for `LISTEN`) and `JWT_SECRET`.
4. For password reset emails, set `APP_URL` (your site address), `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD` and `MAIL_FROM`.
5. Deploy. The build step runs the migrations and adds the sample doctors.

## Limits

This is a demo. Anyone can create a staff account and every account sees all appointments, so do not enter real patient details. A real clinic would need invite-only accounts, roles, rate limiting and an audit trail.
