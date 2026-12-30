"""Authoring 领域错误。"""

from __future__ import annotations

from typing import Any

from app.shared.errors import DomainError


class AgentNotFoundError(DomainError):
    code = "AGENT_NOT_FOUND"
    http_status = 404


class VersionNotFoundError(DomainError):
    code = "VERSION_NOT_FOUND"
    http_status = 404


class SpecConflictError(DomainError):
    code = "SPEC_HASH_MISMATCH"
    http_status = 409


class PreconditionFailedError(DomainError):
    code = "ETAG_MISMATCH"
    http_status = 412


class VersionConflictError(DomainError):
    code = "VERSION_CONFLICT"
    http_status = 409


class AgentNotPublishedError(DomainError):
    code = "AGENT_NOT_PUBLISHED"
    http_status = 404


class PublishBlockedError(DomainError):
    code = "SPEC_COMPILE_FAILED"
    http_status = 422

    def __init__(self, message: str, *, findings: list[dict[str, Any]] | None = None) -> None:
        super().__init__(message, details={"findings": findings or []})
