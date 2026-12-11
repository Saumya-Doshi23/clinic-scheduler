from pathlib import Path

from fastapi import FastAPI, Request

from app import reminders
from app.config import get_settings
from app.headers import SECURITY_HEADERS, CSP
from app.routers import appointments, audit, auth, live, medicines, patients, records

app = FastAPI(title="Clinic Scheduler", docs_url="/api/docs", openapi_url="/api/openapi.json")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    path = request.url.path
    page = not path.startswith(("/api/", "/assets/"))
    if page:
        # Vercel gives every file the same date, so the ETag only reflects the size.
        # A new index.html of the same size would get "304 Not Modified" and the
        # browser would keep loading a script that no longer exists.
        request.scope["headers"] = [
            (name, value)
            for name, value in request.scope["headers"]
            if name not in (b"if-none-match", b"if-modified-since")
        ]
    response = await call_next(request)
    response.headers.update(SECURITY_HEADERS)
    if page:
        for name in ("etag", "last-modified"):
            if name in response.headers:
                del response.headers[name]
        response.headers["Cache-Control"] = "no-store"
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
