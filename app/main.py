from pathlib import Path

from fastapi import FastAPI

from app import reminders
from app.routers import appointments, audit, auth, live, medicines, patients, records

app = FastAPI(title="Clinic Scheduler", docs_url="/api/docs", openapi_url="/api/openapi.json")
app.include_router(auth.router)
app.include_router(appointments.router)
app.include_router(patients.router)
app.include_router(records.router)
app.include_router(medicines.router)
app.include_router(reminders.router)
app.include_router(audit.router)
app.include_router(live.router)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


# The built React app. API routes always take priority over these files.
dist = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if dist.is_dir():
    app.frontend("/", directory=str(dist))
