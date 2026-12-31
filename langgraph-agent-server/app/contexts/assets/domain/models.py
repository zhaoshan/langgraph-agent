"""Assets 领域：工具注册表实体与校验规则。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

from app.shared.errors import DomainError

TOOL_TYPES = frozenset({"builtin", "http", "mcp", "skill", "retriever"})
ALLOWED_TOOL_OVERRIDE_KEYS = frozenset(
    {"name", "description", "config", "input_schema", "timeout_seconds", "retry", "consequential", "approval_required"}
)

# 系统预置（内置实现）工具目录：仅展示与引用，不落平台工具表
DEFAULT_BUILTIN_TOOLS: tuple[dict[str, Any], ...] = (
    {
        "id": "current_time",
        "name": "当前时间",
        "description": "返回当前 UTC 时间 ISO 字符串",
        "type": "builtin",
        "config": {"builtin": "current_time"},
        "input_schema": {"type": "object", "properties": {"timezone": {"type": "string", "default": "UTC"}}},
    },
    {
        "id": "echo",
        "name": "Echo",
        "description": "回显输入参数（调试用）",
        "type": "builtin",
        "config": {"builtin": "echo"},
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "id": "http_request",
        "name": "HTTP 请求",
        "description": "发起通用 HTTP 请求（支持 secret_ref 鉴权）",
        "type": "builtin",
        "config": {"builtin": "http_request"},
        "input_schema": {
            "type": "object",
            "required": ["url"],
            "properties": {
                "url": {"type": "string"},
                "method": {"type": "string", "default": "GET"},
                "headers": {"type": "object"},
                "secret_ref": {"type": "string"},
            },
        },
    },
    {
        "id": "webfetch",
        "name": "网页抓取",
        "description": "抓取指定 URL 内容（截断返回）",
        "type": "builtin",
        "config": {"builtin": "webfetch"},
        "input_schema": {"type": "object", "required": ["url"], "properties": {"url": {"type": "string"}}},
    },
    {
        "id": "handoff",
        "name": "转人工",
        "description": "转交人工队列",
        "type": "builtin",
        "config": {"builtin": "handoff"},
        "input_schema": {"type": "object", "properties": {"queue": {"type": "string"}, "reason": {"type": "string"}}},
    },
)
_TOOL_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$")
_SECRET_REF_RE = re.compile(r"^(?:env:[A-Za-z_][A-Za-z0-9_]*|secret://[A-Za-z0-9_./:-]+)$")


class InvalidToolError(DomainError):
    code = "INVALID_TOOL"
    http_status = 422


class ToolNotFoundError(DomainError):
    code = "TOOL_NOT_FOUND"
    http_status = 404


class ToolAlreadyExistsError(DomainError):
    code = "TOOL_ALREADY_EXISTS"
    http_status = 409


def _validate_secret_ref_value(value: Any, path: str) -> None:
    if not isinstance(value, str) or not _SECRET_REF_RE.match(value.strip()):
        raise InvalidToolError(f"{path} 必须为 env:VAR 或 secret://... 引用（禁止明文密钥）")


def _walk_secret_refs(value: Any, path: str) -> None:
    if isinstance(value, dict):
        for k, v in value.items():
            child = f"{path}.{k}"
            if k == "secret_ref":
                _validate_secret_ref_value(v, child)
            else:
                _walk_secret_refs(v, child)
    elif isinstance(value, list):
        for i, v in enumerate(value):
            _walk_secret_refs(v, f"{path}[{i}]")


@dataclass(frozen=True)
class ToolDefinition:
    tool_id: str
    name: str = ""
    description: str = ""
    type: str = "builtin"
    config: dict[str, Any] = field(default_factory=dict)
    input_schema: dict[str, Any] = field(default_factory=dict)
    timeout_seconds: float | None = None
    retry: dict[str, Any] | None = None
    consequential: bool = False
    approval_required: bool = False
    enabled: bool = True

    def normalized(self) -> ToolDefinition:
        tool_id = self.tool_id.strip()
        if not _TOOL_ID_RE.match(tool_id):
            raise InvalidToolError("工具 id 非法：仅允许字母、数字及 . _ : -，长度 1~64")
        tool_type = (self.type or "").strip().lower()
        if tool_type not in TOOL_TYPES:
            raise InvalidToolError(f"type 非法：必须为 {', '.join(sorted(TOOL_TYPES))}")
        name = self.name.strip() or tool_id
        description = self.description.strip()
        if len(name) > 128:
            raise InvalidToolError("name 长度不能超过 128")
        if len(description) > 1000:
            raise InvalidToolError("description 长度不能超过 1000")
        config = self.config if isinstance(self.config, dict) else None
        if config is None:
            raise InvalidToolError("config 必须为对象")
        input_schema = self.input_schema if isinstance(self.input_schema, dict) else None
        if input_schema is None:
            raise InvalidToolError("input_schema 必须为对象")
        if input_schema and input_schema.get("type") not in (None, "object"):
            raise InvalidToolError("input_schema.type 必须为 object")
        timeout = self.timeout_seconds
        if timeout is not None and not (0 < float(timeout) <= 300):
            raise InvalidToolError("timeout_seconds 必须在 (0, 300] 之间")
        retry = self.retry
        if retry is not None:
            if not isinstance(retry, dict):
                raise InvalidToolError("retry 必须为对象")
            max_retries = retry.get("max_retries", 0)
            if not isinstance(max_retries, int) or isinstance(max_retries, bool) or not (0 <= max_retries <= 5):
                raise InvalidToolError("retry.max_retries 必须为 0~5 的整数")
            backoff_ms = retry.get("backoff_ms", 200)
            if not isinstance(backoff_ms, (int, float)) or isinstance(backoff_ms, bool) or not (0 <= backoff_ms <= 10000):
                raise InvalidToolError("retry.backoff_ms 必须在 0~10000 之间")
        _walk_secret_refs(config, "config")
        if tool_type == "builtin":
            builtin = config.get("builtin")
            if not isinstance(builtin, str) or not builtin.strip():
                raise InvalidToolError("builtin 工具必须在 config.builtin 指定内置实现名")
        if tool_type == "http":
            url = config.get("url")
            if not isinstance(url, str) or not url.strip():
                raise InvalidToolError("http 工具必须配置 config.url")
            parsed = urlparse(url)
            if parsed.scheme not in ("http", "https") or not parsed.netloc:
                raise InvalidToolError("config.url 必须为 http(s) URL")
            method = str(config.get("method") or "GET").upper()
            if method not in {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"}:
                raise InvalidToolError("config.method 非法")
        return ToolDefinition(
            tool_id=tool_id,
            name=name,
            description=description,
            type=tool_type,
            config=config,
            input_schema=input_schema,
            timeout_seconds=float(timeout) if timeout is not None else None,
            retry=retry,
            consequential=bool(self.consequential),
            approval_required=bool(self.approval_required),
            enabled=bool(self.enabled),
        )
