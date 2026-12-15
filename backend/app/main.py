from contextlib import asynccontextmanager
import importlib
import logging
from pathlib import Path
import secrets
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from .config import settings
from .database import engine
from . import models, models_commercial, models_operations

logging.basicConfig(
    level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s %(message)s"
)
logger = logging.getLogger("mayaflow")


@asynccontextmanager
async def lifespan(app):
    Path(settings.upload_dir).mkdir(parents=True, exist_ok=True)
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    logger.info("MayaFlow started in %s mode", settings.environment)
    yield
    engine.dispose()


app = FastAPI(
    title="MayaFlow Business Operations API",
    version="1.0.0",
    lifespan=lifespan,
    description="Tenant-isolated business operations. Authenticate with an HttpOnly session cookie; submit X-CSRF-Token on protected mutations.",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-CSRF-Token", "X-Requested-With"],
)
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=[host.strip() for host in settings.trusted_hosts.split(",") if host.strip()],
)


@app.middleware("http")
async def security_headers_and_origin(request: Request, call_next):
    request_id = secrets.token_hex(12)
    request.state.request_id = request_id
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        origin = request.headers.get("origin")
        is_webhook = request.url.path.startswith("/api/v1/webhooks/")
        if not is_webhook:
            if origin and origin.rstrip("/") not in settings.origins:
                return JSONResponse({"detail": "Request origin is not allowed."}, status_code=403)
            if not origin and request.headers.get("sec-fetch-site") == "cross-site":
                return JSONResponse(
                    {"detail": "Cross-site requests are not allowed."}, status_code=403
                )
        try:
            size = int(request.headers.get("content-length", "0"))
        except ValueError:
            return JSONResponse({"detail": "Invalid request length."}, status_code=400)
        if size > settings.max_upload_bytes + 1024 * 1024:
            return JSONResponse({"detail": "Request body is too large."}, status_code=413)
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
    if settings.production:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


@app.exception_handler(IntegrityError)
async def constraint_error(request, exc):
    # Do not log SQL parameters, tokens, financial data or user-entered content.
    logger.warning(
        "Constraint conflict request=%s", getattr(request.state, "request_id", "unknown")
    )
    return JSONResponse(
        {
            "detail": "This change conflicts with an existing record or relationship. Refresh and try again."
        },
        status_code=409,
    )


@app.get("/health", tags=["Operations"])
def health():
    return {"status": "ok", "service": "mayaflow", "version": "1.0.0"}


@app.get("/health/ready", tags=["Operations"])
def ready():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        if settings.redis_url:
            import redis

            redis.Redis.from_url(
                settings.redis_url, socket_connect_timeout=2, socket_timeout=2
            ).ping()
    except Exception:
        return JSONResponse({"status": "unavailable"}, status_code=503)
    return {"status": "ready"}


for module_name in (
    "auth",
    "organizations",
    "resources",
    "members",
    "collaboration",
    "documents",
    "public",
    "finance",
    "billing",
    "portals",
    "admin",
    "intelligence",
    "notifications",
    "reports",
):
    module = importlib.import_module(f"app.routers.{module_name}")
    app.include_router(module.router, prefix="/api/v1")
