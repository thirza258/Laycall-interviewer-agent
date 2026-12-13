import logging
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.endpoints import (
    adaptive,
    ai,
    answers,
    assessments,
    auth,
    career,
    coaching,
    coding,
    hr_interviews,
    interviews,
    jobs,
    notifications,
    organizations,
    performance,
    resumes,
    system_design,
    users,
    voice,
)
from app.core.config import get_settings
from app.core.errors import AppError, app_error_handler, http_error_handler
from app.core.security.context import clear_request_context, request_id_var, set_request_context
from app.db.session import engine, AsyncSessionLocal
from app.llm.client import get_openrouter_client

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage app startup and shutdown lifecycle."""
    logger.info("Starting %s in %s mode", settings.APP_NAME, settings.APP_ENV)
    _validate_production_configuration()
    await _bootstrap_defaults()
    yield
    logger.info("Shutting down gracefully...")
    await _release_resources()


async def _bootstrap_defaults() -> None:
    """Seed prompt definitions without making startup brittle."""
    try:
        async with AsyncSessionLocal() as db:
            from app.ai.prompts.registry import PromptService
            from app.ai.settings import load_routing

            await PromptService(db).seed_defaults()
            await load_routing(db)
    except Exception as exc:
        logger.warning("Could not seed default prompts: %s", exc)


def _validate_production_configuration() -> None:
    if settings.APP_ENV.lower() != "production":
        return
    problems: list[str] = []
    insecure_secrets = {
        "dev-only-secret-change-me", "replace-with-openssl-rand-hex-32",
        "changeme", "secret", "your-secret-key",
    }
    if (
        settings.SECRET_KEY in insecure_secrets
        or len(settings.SECRET_KEY) < 32
        or settings.SECRET_KEY.lower().startswith(("change", "replace", "your-"))
    ):
        problems.append("SECRET_KEY must be a unique value of at least 32 characters.")
    if "*" in settings.ALLOWED_ORIGINS:
        problems.append("ALLOWED_ORIGINS must list explicit origins in production.")
    if settings.EMAIL_BACKEND == "smtp" and not settings.SMTP_HOST:
        problems.append("SMTP_HOST is required when EMAIL_BACKEND=smtp.")
    try:
        from app.core.security.ai_credentials import validate_encryption_keys

        validate_encryption_keys(settings.AI_CREDENTIALS_ENCRYPTION_KEYS)
    except ValueError:
        problems.append(
            "AI_CREDENTIALS_ENCRYPTION_KEYS must contain one or more valid Fernet keys."
        )
    if problems:
        raise RuntimeError("Insecure production configuration: " + " ".join(problems))
    if settings.MINIO_PUBLIC_URL:
        logger.warning("MINIO_PUBLIC_URL is set but resumes are served through expiring presigned URLs.")


async def _release_resources() -> None:
    try:
        await engine.dispose()
    except Exception as e:
        logger.warning("Database engine cleanup failed: %s", e)
    if not get_openrouter_client.cache_info().currsize:
        return
    try:
        await get_openrouter_client().close()
    except Exception as e:
        logger.warning("LLM client cleanup failed: %s", e)
    finally:
        get_openrouter_client.cache_clear()


app = FastAPI(
    title=settings.APP_NAME,
    version="2.0.0",
    debug=settings.DEBUG,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Client", "X-Request-ID", "Idempotency-Key"],
    expose_headers=["X-Request-ID"],
)


@app.middleware("http")
async def request_context_and_headers(request: Request, call_next):
    request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
    set_request_context(request_id=request_id)
    try:
        response = await call_next(request)
    finally:
        clear_request_context()
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "camera=(), geolocation=()"
    return response


app.add_exception_handler(AppError, app_error_handler)
app.add_exception_handler(HTTPException, http_error_handler)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    detail = [
        {"loc": list(error.get("loc", [])), "msg": error.get("msg", "Invalid value"), "type": error.get("type")}
        for error in exc.errors()
    ]
    return JSONResponse(
        status_code=422,
        content={
            "error": {
                "code": "VALIDATION_ERROR",
                "message": "; ".join(item["msg"] for item in detail) or "Validation failed.",
                "request_id": request_id_var.get(),
            },
            # Existing clients read `detail`; keep the FastAPI-compatible shape.
            "detail": detail,
        },
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.error("Unhandled error on %s %s: %s", request.method, request.url.path, exc, exc_info=True)
    request_id = request_id_var.get()
    return JSONResponse(
        status_code=500,
        content={
            "error": {
                "code": "INTERNAL_ERROR",
                "message": "An unexpected error occurred.",
                "request_id": request_id,
            },
            "detail": "An unexpected error occurred.",
        },
    )


app.include_router(auth.router)
app.include_router(users.router)
app.include_router(resumes.router)
app.include_router(interviews.router)
app.include_router(adaptive.router)
app.include_router(answers.router)
app.include_router(hr_interviews.router)
app.include_router(jobs.router)
app.include_router(ai.router)
app.include_router(ai.admin_router)
app.include_router(coaching.router)
app.include_router(performance.router)
app.include_router(coding.router)
app.include_router(system_design.router)
app.include_router(voice.router)
app.include_router(career.router)
app.include_router(assessments.router)
app.include_router(organizations.router)
app.include_router(notifications.router)


@app.get("/health")
async def health_check():
    return {"status": "healthy", "env": settings.APP_ENV}


@app.get("/health/live")
async def liveness():
    return {"status": "alive"}


@app.get("/health/ready")
async def readiness():
    checks = {"database": "ok", "storage": "disabled"}
    status_code = 200
    try:
        async with AsyncSessionLocal() as db:
            await db.execute(text("SELECT 1"))
    except Exception as exc:
        logger.error("Readiness database check failed: %s", exc)
        checks["database"] = "error"
        status_code = 503

    if settings.STORAGE_CONFIGURED:
        try:
            from app.core.minio_client import MinIOClient

            MinIOClient.get_client().bucket_exists(settings.MINIO_BUCKET)
            checks["storage"] = "ok"
        except Exception as exc:
            logger.error("Readiness storage check failed: %s", exc)
            checks["storage"] = "error"
            status_code = 503

    if settings.REDIS_URL:
        try:
            from redis.asyncio import from_url

            redis = from_url(settings.REDIS_URL, decode_responses=True)
            await redis.ping()
            checks["redis"] = "ok"
            await redis.aclose()
        except Exception as exc:
            logger.error("Readiness Redis check failed: %s", exc)
            checks["redis"] = "error"
            status_code = 503

    return JSONResponse({"status": "ready" if status_code == 200 else "degraded", "checks": checks},
                        status_code=status_code)