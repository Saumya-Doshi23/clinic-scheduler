# Clinic Scheduler

Appointment and patient record app for a small clinic. Patients, doctors, reception and an admin each get their own view, and the schedule updates live across screens.

![Schedule](docs/screenshot.png)

Built with FastAPI, PostgreSQL, SQLAlchemy, WebSockets and React.

## What it does

- **Patient:** book, reschedule or cancel, see past check-ups and medicines, upload reports
- **Doctor:** see booked patients and their history, write check-ups and prescriptions, mark leave
- **Reception:** book for anyone, register walk-ins, hand out medicines, manage stock
- **Admin:** read any patient record and see who else opened it

## A few things I cared about

- Two people can't book the same slot. A partial unique index in Postgres handles it, even with parallel requests.
- Live updates use `LISTEN/NOTIFY`, so they work with more than one server instance.
- Permissions live in one file, `app/access.py`. Doctors only see their own patients, and reception can't read diagnoses or reports.
- Failed logins are rate limited, and staff access to records is logged.

## Run it

You need Python 3.12+ and PostgreSQL 16 (`docker compose up -d` starts one).

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env    # fill in JWT_SECRET, STAFF_PASSWORD, ADMIN_PASSWORD
alembic upgrade head
python -m app.seed
uvicorn app.main:app --reload
```

Open http://localhost:8000. Staff logins are `reception@clinic.demo`, `asha@clinic.demo` and `admin@clinic.demo`. Patients sign up themselves.

The built frontend is committed. If you change it, run `npm install && npm run build` in `frontend/`.

Tests need an empty `clinic_test` database: `pytest`

## Demo mode

`DEMO_MODE=true` on an empty database loads sample patients and one-click logins. Uploads, sign-up and email are off, and with `CRON_SECRET` set the data resets every night.

For Vercel, set the variables listed in `.env.example`.

## Note

This is a portfolio project, so please don't put real medical data in it. It has no two-factor login, email verification or virus scanning for uploads.
