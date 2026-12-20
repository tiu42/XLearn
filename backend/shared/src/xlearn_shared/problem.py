"""RFC 9457 problem+json responses with XLearn's extensions (8.3).

Every error carries a machine-readable ``code`` and a ``traceId``; clients pick the
message to show from ``code``, never from ``detail``.
"""

from __future__ import annotations

import logging
import uuid
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

PROBLEM_MEDIA_TYPE = "application/problem+json"
PROBLEM_TYPE_BASE = "https://xlearn.x.internal/problems/"

logger = logging.getLogger(__name__)


class FieldError(BaseModel):
    field: str
    code: str
    message: str | None = None


class Problem(BaseModel):
    type: str
    title: str
    status: int = Field(ge=400, le=599)
    code: str = Field(pattern=r"^[A-Z][A-Z0-9_]+$")
    trace_id: str = Field(alias="traceId", pattern=r"^[0-9a-f]{32}$")
    detail: str | None = None
    instance: str | None = None
    errors: list[FieldError] | None = None

    model_config = {"populate_by_name": True}


class ProblemError(Exception):
    """Raise from a service to answer with a problem+json response."""

    def __init__(
        self,
        status: int,
        code: str,
        title: str,
        detail: str | None = None,
        errors: list[FieldError] | None = None,
        headers: dict[str, str] | None = None,
        extensions: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(f"{status} {code}: {title}")
        self.status = status
        self.code = code
        self.title = title
        self.detail = detail
        self.errors = errors
        self.headers = headers
        # Extra members of the problem (RFC 9457 §3.2), camelCase, e.g. {"examTitle": ...}.
        self.extensions = extensions


# Default code for bare HTTP errors raised by the framework (e.g. unknown route).
_STATUS_CODES: dict[int, tuple[str, str]] = {
    400: ("VALIDATION_FAILED", "Dữ liệu không hợp lệ"),
    401: ("UNAUTHENTICATED", "Chưa đăng nhập"),
    403: ("FORBIDDEN", "Không có quyền"),
    404: ("NOT_FOUND", "Không tìm thấy"),
    405: ("METHOD_NOT_ALLOWED", "Phương thức không được hỗ trợ"),
    409: ("CONFLICT", "Xung đột trạng thái"),
    429: ("RATE_LIMITED", "Quá nhiều yêu cầu"),
}


def _trace_id() -> str:
    # Replaced by the OpenTelemetry trace id once telemetry is wired in.
    return uuid.uuid4().hex


def problem_response(
    request: Request,
    *,
    status: int,
    code: str,
    title: str,
    detail: str | None = None,
    errors: list[FieldError] | None = None,
    headers: dict[str, str] | None = None,
    extensions: dict[str, Any] | None = None,
) -> JSONResponse:
    problem = Problem(
        type=PROBLEM_TYPE_BASE + code.lower().replace("_", "-"),
        title=title,
        status=status,
        code=code,
        trace_id=_trace_id(),
        detail=detail,
        instance=request.url.path,
        errors=errors,
    )
    body = problem.model_dump(by_alias=True, exclude_none=True)
    if extensions:
        body = {**extensions, **body}  # never lets an extension replace a standard member
    return JSONResponse(
        body,
        status_code=status,
        media_type=PROBLEM_MEDIA_TYPE,
        headers=headers,
    )


def install_problem_handlers(app: FastAPI) -> None:
    """Make every error of ``app`` answer as problem+json."""

    async def on_problem(request: Request, exc: Exception) -> JSONResponse:
        assert isinstance(exc, ProblemError)
        return problem_response(
            request,
            status=exc.status,
            code=exc.code,
            title=exc.title,
            detail=exc.detail,
            errors=exc.errors,
            headers=exc.headers,
            extensions=exc.extensions,
        )

    async def on_validation(request: Request, exc: Exception) -> JSONResponse:
        assert isinstance(exc, RequestValidationError)
        errors = [
            FieldError(
                field=".".join(str(p) for p in err["loc"][1:]) or str(err["loc"][0]),
                code=str(err["type"]).upper(),
                message=err.get("msg"),
            )
            for err in exc.errors()
        ]
        return problem_response(
            request,
            status=400,
            code="VALIDATION_FAILED",
            title="Dữ liệu không hợp lệ",
            errors=errors,
        )

    async def on_http(request: Request, exc: Exception) -> JSONResponse:
        assert isinstance(exc, StarletteHTTPException)
        code, title = _STATUS_CODES.get(exc.status_code, ("HTTP_ERROR", "Lỗi"))
        detail: Any = exc.detail
        return problem_response(
            request,
            status=exc.status_code,
            code=code,
            title=title,
            detail=detail if isinstance(detail, str) else None,
            headers=getattr(exc, "headers", None),
        )

    async def on_unhandled(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error on %s", request.url.path)
        return problem_response(request, status=500, code="INTERNAL_ERROR", title="Lỗi hệ thống")

    app.add_exception_handler(ProblemError, on_problem)
    app.add_exception_handler(RequestValidationError, on_validation)
    app.add_exception_handler(StarletteHTTPException, on_http)
    app.add_exception_handler(Exception, on_unhandled)
