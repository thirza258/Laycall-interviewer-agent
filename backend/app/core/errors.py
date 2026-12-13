"""Consistent application errors and request IDs."""
from __future__ import annotations

from uuid import uuid4

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse

from app.core.security.context import request_id_var


class AppError(HTTPException):
    def __init__(self, status_code: int, code: str, message: str, *, headers: dict | None = None):
        super().__init__(status_code=status_code, detail=message, headers=headers)
        self.code = code


class NotFoundError(AppError):
    def __init__(self, message: str = "Resource not found"):
        super().__init__(404, "NOT_FOUND", message)


class ForbiddenError(AppError):
    def __init__(self, message: str = "You do not have permission to access this resource."):
        super().__init__(403, "RESOURCE_ACCESS_DENIED", message)


class UnauthorizedError(AppError):
    def __init__(self, message: str = "Authentication required."):
        super().__init__(401, "UNAUTHENTICATED", message, headers={"WWW-Authenticate": "Bearer"})


class ConflictError(AppError):
    def __init__(self, message: str, code: str = "CONFLICT"):
        super().__init__(409, code, message)


class ValidationAppError(AppError):
    def __init__(self, message: str):
        super().__init__(422, "VALIDATION_ERROR", message)


async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "code": exc.code,
                "message": str(exc.detail),
                "request_id": request_id_var.get() or str(uuid4()),
            },
            # Keep `detail` for existing clients and tests.
            "detail": str(exc.detail),
        },
        headers=exc.headers,
    )


async def http_error_handler(request: Request, exc: HTTPException) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "code": _code_for_status(exc.status_code),
                "message": str(exc.detail),
                "request_id": request_id_var.get(),
            },
            "detail": exc.detail,
        },
        headers=exc.headers,
    )


def _code_for_status(status: int) -> str:
    return {
        400: "BAD_REQUEST",
        401: "UNAUTHENTICATED",
        403: "RESOURCE_ACCESS_DENIED",
        404: "NOT_FOUND",
        409: "CONFLICT",
        422: "VALIDATION_ERROR",
        429: "RATE_LIMITED",
        500: "INTERNAL_ERROR",
        502: "UPSTREAM_ERROR",
        503: "SERVICE_UNAVAILABLE",
        504: "UPSTREAM_TIMEOUT",
    }.get(status, "REQUEST_FAILED")