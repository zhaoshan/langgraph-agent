"""统一错误响应（RFC 9457 problem+json）与异常处理器注册。"""

from __future__ import annotations

import logging
import uuid
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.shared.errors import DomainError

log = logging.getLogger("langgraph_agent")


def problem_response(
    *,
    status: int,
    code: str,
    detail: str,
    instance: str = "",
    title: str | None = None,
    request_id: str = "",
    extra: dict[str, Any] | None = None,
) -> JSONResponse:
    body: dict[str, Any] = {
        "type": f"https://langgraph-agent.local/problems/{code.lower()}",
        "title": title or code.replace("_", " ").title(),
        "status": status,
        "detail": detail,
        "instance": instance,
        "code": code,
        "request_id": request_id,
    }
    if extra:
        body.update(extra)
    return JSONResponse(status_code=status, content=body, media_type="application/problem+json")


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def _domain_error(request: Request, exc: DomainError) -> JSONResponse:
        return problem_response(
            status=exc.http_status,
            code=exc.code,
            detail=exc.message,
            instance=str(request.url.path),
            request_id=request.headers.get("x-request-id", "") or f"req_{uuid.uuid4().hex[:12]}",
            extra=exc.details or None,
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [
            {
                "field": ".".join(str(p) for p in err.get("loc", ())),
                "code": str(err.get("type", "invalid")),
                "message": str(err.get("msg", "")),
            }
            for err in exc.errors()
        ]
        return problem_response(
            status=422,
            code="VALIDATION_FAILED",
            detail="请求参数校验失败",
            instance=str(request.url.path),
            request_id=request.headers.get("x-request-id", ""),
            extra={"errors": errors},
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = {400: "BAD_REQUEST", 401: "UNAUTHORIZED", 403: "FORBIDDEN", 404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED"}.get(
            exc.status_code, "HTTP_ERROR"
        )
        return problem_response(
            status=exc.status_code,
            code=code,
            detail=str(exc.detail),
            instance=str(request.url.path),
            request_id=request.headers.get("x-request-id", ""),
        )

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled exception: %s", type(exc).__name__)
        return problem_response(
            status=500,
            code="INTERNAL_ERROR",
            detail="内部错误，请根据 request_id 排查",
            instance=str(request.url.path),
            request_id=request.headers.get("x-request-id", ""),
        )
