from pathlib import Path

from fastapi import FastAPI, Request

from app import reminders
from app.config import get_settings
from app.headers import SECURITY_HEADERS, CSP
from app.routers import appointments, audit, auth, live, medicines, patients, records

app = FastAPI(title="Clinic Scheduler", docs_url="/api/docs", openapi_url="/api/openapi.json")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.update(SECURITY_HEADERS)
    path = request.url.path
    # The API docs page loads its script from a CDN.
    if path != "/api/docs":
        response.headers["Content-Security-Policy"] = CSP
    if path.startswith("/api/"):
        # Medical data must not stay in a browser or proxy cache.
        response.headers["Cache-Control"] = "no-store"
    return response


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


@app.get("/api/config")
def config() -> dict[str, bool]:
    return {"demo": get_settings().demo_mode}


# The built React app. API routes always take priority over these files.
dist = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if dist.is_dir():
    app.frontend("/", directory=str(dist))
