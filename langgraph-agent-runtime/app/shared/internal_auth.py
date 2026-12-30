"""内部 API 鉴权依赖（X-Internal-Token），shared kernel。"""

from __future__ import annotations

import hmac

from fastapi import Header

from app.config import get_settings
from app.shared.errors import DomainError


class InternalAuthError(DomainError):
    code = "UNAUTHORIZED"
    http_status = 401


async def require_internal_token(x_internal_token: str = Header(default="")) -> None:
    expected = get_settings().internal_token
    if not expected or not hmac.compare_digest(x_internal_token, expected):
        raise InternalAuthError("无效或缺失 X-Internal-Token")
