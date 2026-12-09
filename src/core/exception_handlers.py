from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from loguru import logger
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

from src.core.exceptions import AppError


def _format_validation_errors(exc: RequestValidationError) -> tuple[str, list[dict]]:
    formatted: list[dict] = []
    messages: list[str] = []

    for err in exc.errors():
        loc_parts = [str(part) for part in err.get("loc", ()) if part != "body"]
        field = ".".join(loc_parts) if loc_parts else "request"
        msg = str(err.get("msg", "Invalid value"))
        # Strip Pydantic's "Value error, " prefix for cleaner user-facing text
        if msg.startswith("Value error, "):
            msg = msg.removeprefix("Value error, ")
        formatted.append({"field": field, "message": msg})
        messages.append(f"{field}: {msg}" if loc_parts else msg)

    summary = "; ".join(messages) if messages else "Invalid request payload"
    return summary, formatted


def register_exception_handlers(app: FastAPI) -> None:
    """Register global exception handlers for consistent status codes, payloads, and logs."""

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        log_fn = logger.error if exc.status_code >= 500 else logger.warning
        log_fn(
            f"{request.method} {request.url.path} -> {exc.status_code} "
            f"[{exc.error_code}] {exc.message}"
        )
        headers = (
            {"WWW-Authenticate": "Bearer"}
            if exc.status_code == status.HTTP_401_UNAUTHORIZED
            else None
        )
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "detail": exc.message,
                "error_code": exc.error_code,
            },
            headers=headers,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        summary, errors = _format_validation_errors(exc)
        logger.warning(
            f"{request.method} {request.url.path} -> 422 [validation_error] {summary}"
        )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={
                "detail": summary,
                "error_code": "validation_error",
                "errors": errors,
            },
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(
        request: Request,
        exc: StarletteHTTPException,
    ) -> JSONResponse:
        log_fn = logger.error if exc.status_code >= 500 else logger.warning
        log_fn(
            f"{request.method} {request.url.path} -> {exc.status_code} {exc.detail}"
        )
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail},
            headers=getattr(exc, "headers", None),
        )

    @app.exception_handler(IntegrityError)
    async def handle_integrity_error(
        request: Request,
        exc: IntegrityError,
    ) -> JSONResponse:
        logger.warning(
            f"{request.method} {request.url.path} -> 409 [database_conflict] {exc}"
        )
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={
                "detail": "Operation conflicts with existing data.",
                "error_code": "database_conflict",
            },
        )

    @app.exception_handler(SQLAlchemyError)
    async def handle_sqlalchemy_error(
        request: Request,
        exc: SQLAlchemyError,
    ) -> JSONResponse:
        logger.exception(
            f"{request.method} {request.url.path} -> 500 [database_error] {exc}"
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "detail": "A database error occurred. Please try again later.",
                "error_code": "database_error",
            },
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(
        request: Request,
        exc: Exception,
    ) -> JSONResponse:
        logger.exception(
            f"{request.method} {request.url.path} -> 500 [internal_server_error] {exc}"
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "detail": "An unexpected internal server error occurred.",
                "error_code": "internal_server_error",
            },
        )
