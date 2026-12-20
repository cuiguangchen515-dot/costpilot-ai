"""Custom exceptions and a single place to register FastAPI error handlers."""
from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import ValidationError

log = logging.getLogger(__name__)


class CostPilotError(Exception):
    """Base class for all CostPilot domain errors."""

    status_code: int = 400
    code: str = "costpilot_error"

    def __init__(self, message: str, details: Any = None):
        super().__init__(message)
        self.message = message
        self.details = details


class NotFoundError(CostPilotError):
    status_code = 404
    code = "not_found"


class ConflictError(CostPilotError):
    status_code = 409
    code = "conflict"


class AdapterNotAvailableError(CostPilotError):
    """Raised when an external adapter (EDA / LLM) cannot be reached."""

    status_code = 503
    code = "adapter_unavailable"


def _body(code: str, message: str, details: Any = None) -> dict:
    return {"error": {"code": code, "message": message, "details": details}}


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(CostPilotError)
    async def _costpilot_handler(_: Request, exc: CostPilotError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_body(exc.code, exc.message, exc.details),
        )

    @app.exception_handler(ValidationError)
    async def _validation_handler(_: Request, exc: ValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content=_body("validation_error", "request validation failed", exc.errors()),
        )

    @app.exception_handler(Exception)
    async def _unhandled_handler(_: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled exception: %s", exc)
        return JSONResponse(
            status_code=500,
            content=_body("internal_error", "an unexpected error occurred"),
        )
