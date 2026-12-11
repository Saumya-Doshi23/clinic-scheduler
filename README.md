# Clinic Scheduler

A small clinic management app with separate logins for patients, doctors, the front desk and an admin. Appointments update live on every open screen, and the same slot can never be booked twice.

![Schedule](docs/screenshot.png)

**Stack:** FastAPI, PostgreSQL, SQLAlchemy 2, Alembic, WebSockets, JWT, React (Vite)

## Who can do what

| | Patient | Doctor | Reception | Admin |
|---|---|---|---|---|
| Book, reschedule | own | | any patient | no |
| Cancel | own | own appointments (patient is emailed) | any patient (patient is emailed) | no |
| Upcoming appointment list | own | own | per patient | per patient |
| Day schedule | free/taken only | own patients' names | all names | no |
| Profile | own | read, own patients | all | read all |
| Check-ups | read own | write, own patients | no access | read all |
| Reports (upload, download) | own | own patients | no access | download all |
| Prescriptions | read own | own patients | read and dispense | read all |
| Medicine stock | | read | manage |  |
| Doctor leave | | own | any doctor |  |

All permission rules are in `app/access.py`. Another person's record answers `404`, the same as a missing one.

## Design decisions

- **No double booking:** a partial unique index on `(doctor_id, slot_date, start_time) WHERE status = 'booked'`. The API inserts and lets the database reject the second request.
- **Live updates across instances:** PostgreSQL `LISTEN/NOTIFY` inside the booking transaction. Events carry only doctor id and date.
- **Stock cannot go negative or be given twice:** dispensing uses two conditional updates in one transaction, backed by a check constraint.
- **Uploads:** type is judged by the file's first bytes, size is capped at 4 MB, and files are served only as attachments after a permission check. They are stored in PostgreSQL, which keeps the demo to one service.
- **Reminders:** one email each morning listing the day's medicines, only for patients who opted in. A row per patient per day stops repeats.
- **Access log:** each time staff or the admin view or change a patient record, a row records who, what and when. Only the admin can read it and the API offers no way to edit it. Someone with direct database access still could. Searching the patient list is not logged.
- **Password reset:** single-use link, 30 minutes, only a hash stored, and older logins are signed out.

## Security

- Passwords are bcrypt hashes. A password reset signs out older logins.
- Wrong logins are limited to 5 per account and address in 15 minutes, with looser limits per address and per account. Sign-up and forgot-password are limited too. The counts live in PostgreSQL, so all instances share them, and a burst of parallel requests cannot get past them.
- Every record request is checked against the signed-in role (`app/access.py`).
- Content-Security-Policy, frame blocking, `nosniff` and `no-store` on API answers.

Known gaps: no two-factor login, email addresses are not verified at sign-up, uploads are not virus scanned, sign-up reveals whether an email is registered, and someone with many addresses could use the per-account limit to block a person's login for 15 minutes.

## Public demo

Set `DEMO_MODE=true` on an **empty** database to get made-up patients and one-click logins for all four roles, with no passwords. Sign-up, password reset, uploads and email are switched off, and everything is rebuilt each night. Both the one-click login and the wipe refuse to work on a database that holds real accounts or patients.

## Run locally

Needs Python 3.12+, Node 22+ and PostgreSQL 16 (`docker compose up -d` starts one).

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env            # set JWT_SECRET, STAFF_PASSWORD, ADMIN_PASSWORD
alembic upgrade head
python -m app.seed              # doctors, medicines, staff logins
uvicorn app.main:app --reload   # http://localhost:8000
```

Staff logins: `reception@clinic.demo`, `asha@clinic.demo`, `rohan@clinic.demo`, `neha@clinic.demo`, with your `STAFF_PASSWORD`. The admin login is `admin@clinic.demo` with your `ADMIN_PASSWORD` (12+ characters). Patients sign up on the site.

For frontend work run `npm install && npm run dev` inside `frontend/`. The build in `frontend/dist` is committed, so run `npm run build` after UI changes.

## Tests

Create an empty `clinic_test` database, then run `pytest`. The tests start two real server processes and cover concurrent booking, permissions between patients and roles, uploads, dispensing, reminders, password reset and live updates.

## Deploy on Vercel

1. Import the repository and add a PostgreSQL database (for example Neon).
2. For a showcase set `DEMO_MODE=true`, `DATABASE_URL`, `DATABASE_URL_UNPOOLED`, `JWT_SECRET` and `CRON_SECRET`, and skip step 3. Otherwise set `DATABASE_URL`, `DATABASE_URL_UNPOOLED`, `JWT_SECRET`, `STAFF_PASSWORD`, `ADMIN_PASSWORD` and `CRON_SECRET`.
3. For emails also set `APP_URL`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD` and `MAIL_FROM`.
4. Deploy. The build runs the migrations and seed. `vercel.json` schedules the reminder job at 02:00 UTC (7:30 IST).

## Limits

This is a portfolio demo. Do not store real medical data in it. A real clinic would need email verification at sign-up, two-factor login, a tamper-proof audit store, virus scanning of uploads, encrypted file storage and a review against health data law.
