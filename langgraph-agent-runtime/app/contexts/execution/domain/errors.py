"""Execution 领域错误。"""

from __future__ import annotations

from typing import Any

from app.shared.errors import DomainError


class InstanceNotFoundError(DomainError):
    code = "AGENT_INSTANCE_NOT_FOUND"
    http_status = 404


class InstanceCapacityError(DomainError):
    code = "AGENT_INSTANCE_CAPACITY"
    http_status = 429


class ThreadNotFoundError(DomainError):
    code = "THREAD_NOT_FOUND"
    http_status = 404


class RunNotFoundError(DomainError):
    code = "RUN_NOT_FOUND"
    http_status = 404


class RunAlreadyActiveError(DomainError):
    code = "RUN_ALREADY_ACTIVE"
    http_status = 409


class InterruptNotPendingError(DomainError):
    code = "INTERRUPT_NOT_PENDING"
    http_status = 409


class RunExecutionError(DomainError):
    code = "RUN_EXECUTION_FAILED"
    http_status = 500

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(message, details=details)
