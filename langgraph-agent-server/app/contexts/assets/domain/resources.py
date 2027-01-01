"""Assets 领域：MCP 服务器与技能注册表定义。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

from app.shared.errors import DomainError

_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$")
_SECRET_REF_RE = re.compile(r"^(?:env:[A-Za-z_][A-Za-z0-9_]*|secret://[A-Za-z0-9_./:-]+)$")
MCP_TRANSPORTS = frozenset({"http", "sse", "stdio"})
SKILL_MODES = frozenset({"llm", "script"})


class InvalidResourceError(DomainError):
    code = "INVALID_RESOURCE"
    http_status = 422


class ResourceNotFoundError(DomainError):
    code = "RESOURCE_NOT_FOUND"
    http_status = 404


class ResourceAlreadyExistsError(DomainError):
    code = "RESOURCE_ALREADY_EXISTS"
    http_status = 409


@dataclass(frozen=True)
class McpServerDefinition:
    server_id: str
    name: str = ""
    description: str = ""
    transport: str = "http"
    url: str = ""
    command: str = ""
    args: list[str] = field(default_factory=list)
    auth_ref: str = ""
    tools_allowlist: list[str] = field(default_factory=list)
    enabled: bool = True

    def normalized(self) -> McpServerDefinition:
        server_id = self.server_id.strip()
        if not _ID_RE.match(server_id):
            raise InvalidResourceError("MCP server id 非法")
        transport = (self.transport or "").strip().lower()
        if transport not in MCP_TRANSPORTS:
            raise InvalidResourceError(f"transport 非法：必须为 {', '.join(sorted(MCP_TRANSPORTS))}")
        url = (self.url or "").strip()
        command = (self.command or "").strip()
        if transport in {"http", "sse"}:
            parsed = urlparse(url)
            if parsed.scheme not in ("http", "https") or not parsed.netloc:
                raise InvalidResourceError("http/sse transport 必须配置 http(s) url")
        if transport == "stdio" and not command:
            raise InvalidResourceError("stdio transport 必须配置 command")
        auth_ref = (self.auth_ref or "").strip()
        if auth_ref and not _SECRET_REF_RE.match(auth_ref):
            raise InvalidResourceError("auth_ref 必须为 env:VAR 或 secret://... 引用（禁止明文密钥）")
        return McpServerDefinition(
            server_id=server_id,
            name=(self.name or "").strip() or server_id,
            description=(self.description or "").strip(),
            transport=transport,
            url=url,
            command=command,
            args=[str(a) for a in (self.args or [])],
            auth_ref=auth_ref,
            tools_allowlist=[str(t) for t in (self.tools_allowlist or [])],
            enabled=bool(self.enabled),
        )


@dataclass(frozen=True)
class SkillDefinition:
    skill_id: str
    name: str = ""
    description: str = ""
    mode: str = "llm"
    prompt: str = ""
    script: str = ""
    input_schema: dict[str, Any] = field(default_factory=dict)
    output_contract: dict[str, Any] = field(default_factory=dict)
    enabled: bool = True

    def normalized(self) -> SkillDefinition:
        skill_id = self.skill_id.strip()
        if not _ID_RE.match(skill_id):
            raise InvalidResourceError("技能 id 非法")
        name = (self.name or "").strip() or skill_id
        mode = (self.mode or "").strip().lower()
        if mode not in SKILL_MODES:
            raise InvalidResourceError(f"mode 非法：必须为 {', '.join(sorted(SKILL_MODES))}")
        if mode == "llm" and not (self.prompt or "").strip():
            raise InvalidResourceError("llm 模式技能必须配置 prompt")
        if mode == "script" and not (self.script or "").strip():
            raise InvalidResourceError("script 模式技能必须配置 script")
        if not isinstance(self.input_schema, dict) or not isinstance(self.output_contract, dict):
            raise InvalidResourceError("input_schema/output_contract 必须为对象")
        return SkillDefinition(
            skill_id=skill_id,
            name=name,
            description=(self.description or "").strip(),
            mode=mode,
            prompt=self.prompt or "",
            script=self.script or "",
            input_schema=self.input_schema,
            output_contract=self.output_contract,
            enabled=bool(self.enabled),
        )
