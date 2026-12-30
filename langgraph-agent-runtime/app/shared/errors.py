"""Shared kernel：领域错误基类（不感知 HTTP 状态码；映射在 presentation）。"""

from __future__ import annotations

from typing import Any


class DomainError(Exception):
    """所有领域/应用错误的基类。"""

    code: str = "DOMAIN_ERROR"
    http_status: int = 400

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        http_status: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code
        if http_status is not None:
            self.http_status = http_status
        self.details = details or {}
