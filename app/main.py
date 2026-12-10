import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.exc import IntegrityError, OperationalError
from starlette.exceptions import HTTPException

from app.api import router
from app.errors import DomainError
from app.config import settings
from app.db import engine

ROOT = Path(__file__).resolve().parent


@asynccontextmanager
async def lifespan(app):
    try:
        yield
    finally:
        engine.dispose()


app = FastAPI(
    title="Stagepass · Event commerce API",
    version="0.1.0",
    docs_url=None,
    redoc_url=None,
    lifespan=lifespan,
    description="USD-only, multi-tenant local event commerce. Mutating commerce commands require Idempotency-Key.",
)
app.include_router(router)
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
templates = Jinja2Templates(directory=ROOT / "templates")


@app.get("/docs", include_in_schema=False)
def api_docs(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="docs.html",
        context={
            "schema": app.openapi(),
            "methods": ("get", "post", "put", "patch", "delete", "head", "options"),
        },
    )


def error(request, code, message, status, details=None):
    return JSONResponse(
        {
            "error": {
                "code": code,
                "message": message,
                "details": details,
                "request_id": getattr(request.state, "request_id", ""),
            }
        },
        status_code=status,
    )


@app.middleware("http")
async def security_headers(request: Request, call_next):
    request.state.request_id = str(uuid.uuid4())
    origin = request.headers.get("origin")
    if request.method not in ("GET", "HEAD", "OPTIONS") and origin:
        parsed = urlsplit(origin)
        if parsed.netloc != request.headers.get("host") or parsed.scheme != request.url.scheme:
            return error(request, "origin_rejected", "Cross-origin mutation is not allowed", 403)
    response = await call_next(request)
    response.headers["X-Request-ID"] = request.state.request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; media-src 'self' blob:; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
    )
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(DomainError)
async def domain_error(request, exc):
    return error(request, exc.code, exc.message, exc.status)


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    details = [{"field": ".".join(map(str, e["loc"])), "message": e["msg"]} for e in exc.errors()]
    return error(request, "validation_error", "Check the highlighted request fields", 422, details)


@app.exception_handler(IntegrityError)
async def integrity_error(request, exc):
    return error(request, "constraint_conflict", "A duplicate or inconsistent record was rejected", 409)


@app.exception_handler(HTTPException)
async def http_error(request, exc):
    return error(request, "http_error", str(exc.detail), exc.status_code)


@app.exception_handler(OperationalError)
async def database_error(request, exc):
    return error(
        request,
        "database_unavailable",
        "Database unavailable or busy. Retry commands with the same idempotency key.",
        503,
    )


@app.get("/health", include_in_schema=False)
def health():
    from sqlalchemy import text

    from app.db import SessionLocal

    with SessionLocal() as db:
        db.execute(text("SELECT 1"))
    return {"status": "ok"}


@app.get("/sw.js", include_in_schema=False)
def service_worker():
    from fastapi.responses import FileResponse

    return FileResponse(
        ROOT / "static" / "sw.js",
        media_type="application/javascript",
        headers={"Service-Worker-Allowed": "/", "Cache-Control": "no-cache"},
    )


@app.get("/", include_in_schema=False)
@app.get("/login", include_in_schema=False)
@app.get("/portal", include_in_schema=False)
@app.get("/portal/{path:path}", include_in_schema=False)
@app.get("/events/{event_id}", include_in_schema=False)
@app.get("/account/{path:path}", include_in_schema=False)
def web(request: Request, path: str = "", event_id: str = ""):
    return templates.TemplateResponse(
        request=request, name="shell.html", context={"development": settings.app_env == "development"}
    )
