"""Authz 骨架（阶段 2：dev provider + 权限点；阶段 6 接 IAM/gateway）。

- 权限点：resource:action（见 .claude/rules/api-contracts.md §10）
- dev 模式下解析 Authorization Bearer（忽略值）或 X-Dev-User/X-Dev-Tenant，授予全部权限
- 后续 gateway provider 在同一依赖里替换实现
"""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import Header

from app.config import get_settings
from app.shared.errors import DomainError

ALL_PERMISSIONS: frozenset[str] = frozenset(
    {
        "agent:read",
        "agent:write",
        "agent:publish",
        "agent:delete",
        "thread:read",
        "thread:write",
        "run:read",
        "run:stream",
        "run:cancel",
        "interrupt:resolve",
        "eval:read",
        "eval:write",
        "settings:write",
        "tool:read",
        "tool:manage",
    }
)


class AuthError(DomainError):
    code = "UNAUTHORIZED"
    http_status = 401


class ForbiddenError(DomainError):
    code = "FORBIDDEN"
    http_status = 403


@dataclass(frozen=True)
class AuthContext:
    user_id: str
    tenant_id: str
    permissions: frozenset[str]

    def can(self, permission: str) -> bool:
        return permission in self.permissions


def require(permission: str):
    """依赖工厂：`Depends(require("agent:read"))` → 校验权限并返回 AuthContext。"""

    async def _dependency(
        authorization: str = Header(default=""),
        x_dev_user: str = Header(default=""),
        x_dev_tenant: str = Header(default=""),
    ) -> AuthContext:
        settings = get_settings()
        user_id = x_dev_user or settings.dev_user_id
        tenant_id = x_dev_tenant or settings.dev_tenant_id
        if settings.auth_mode == "dev":
            ctx = AuthContext(user_id=user_id, tenant_id=tenant_id, permissions=ALL_PERMISSIONS)
        else:  # gateway/oidc 骨架：要求 Bearer token 存在
            if not authorization.lower().startswith("bearer "):
                raise AuthError("缺少 Bearer token")
            ctx = AuthContext(user_id=user_id, tenant_id=tenant_id, permissions=ALL_PERMISSIONS)
        if not ctx.can(permission):
            raise ForbiddenError(f"缺少权限: {permission}")
        return ctx

    return _dependency
