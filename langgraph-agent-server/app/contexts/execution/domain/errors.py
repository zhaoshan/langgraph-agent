"""Execution（BFF 会话代理）领域错误。"""

from __future__ import annotations

from app.shared.errors import DomainError


class SessionNotFoundError(DomainError):
    code = "THREAD_NOT_FOUND"
    http_status = 404


class RunNotFoundError(DomainError):
    code = "RUN_NOT_FOUND"
    http_status = 404


class AgentNotAvailableError(DomainError):
    code = "AGENT_NOT_FOUND"
    http_status = 404


class AgentNotPublishedError(DomainError):
    code = "AGENT_NOT_PUBLISHED"
    http_status = 404


class VersionNotFoundError(DomainError):
    code = "VERSION_NOT_FOUND"
    http_status = 404


class InvalidSourceError(DomainError):
    code = "VALIDATION_FAILED"
    http_status = 422
