"""Compilation 对外契约（其它 context 只允许 import 本模块，不直接依赖本 context 的 domain/infra）。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError

from app.contexts.compilation.application.use_cases import CompileAgentSpecUseCase
from app.contexts.compilation.domain.fingerprint import COMPILER_VERSION, spec_hash
from app.contexts.compilation.domain.spec import AgentSpec
from app.shared.errors import DomainError


class CompileFailedError(DomainError):
    """跨 context 契约错误：AgentSpec 编译失败（422 + findings）。"""

    code = "SPEC_COMPILE_FAILED"
    http_status = 422

    def __init__(self, message: str, *, findings: list[dict[str, Any]] | None = None) -> None:
        super().__init__(message, details={"findings": findings or []})


@dataclass
class CompileOutcome:
    ok: bool
    spec_hash: str = ""
    compiler_version: str = COMPILER_VERSION
    graph: Any = None
    mermaid: str = ""
    findings: list[dict[str, Any]] = field(default_factory=list)

    @property
    def errors(self) -> list[dict[str, Any]]:
        return [f for f in self.findings if f.get("severity") == "error"]

    @property
    def warnings(self) -> list[dict[str, Any]]:
        return [f for f in self.findings if f.get("severity") == "warning"]


class AgentSpecCompilerFacade:
    """跨 context 门面：raw spec dict → CompileOutcome。"""

    def __init__(self, compiler: CompileAgentSpecUseCase) -> None:
        self._compiler = compiler

    def compile_spec(
        self,
        raw_spec: dict[str, Any],
        *,
        model_factory: Any,
        tool_runner: Any,
        retriever_port: Any,
        checkpointer: Any = None,
        store: Any = None,
    ) -> CompileOutcome:
        try:
            spec = AgentSpec.model_validate(raw_spec)
        except ValidationError as exc:
            findings = [
                {
                    "severity": "error",
                    "code": "SCHEMA_VALIDATION_FAILED",
                    "path": ".".join(str(p) for p in err.get("loc", ())),
                    "message": str(err.get("msg", "")),
                }
                for err in exc.errors()
            ]
            return CompileOutcome(ok=False, spec_hash="", findings=findings)

        result = self._compiler.execute(
            spec,
            model_factory=model_factory,
            tool_runner=tool_runner,
            retriever_port=retriever_port,
            checkpointer=checkpointer,
            store=store,
        )
        return CompileOutcome(
            ok=result.ok,
            spec_hash=result.spec_hash,
            compiler_version=result.compiler_version,
            graph=result.graph,
            mermaid=result.mermaid,
            findings=[f.to_dict() for f in result.findings],
        )

    def validate_spec(self, raw_spec: dict[str, Any]) -> dict[str, Any]:
        try:
            spec = AgentSpec.model_validate(raw_spec)
        except ValidationError as exc:
            findings = [
                {
                    "severity": "error",
                    "code": "SCHEMA_VALIDATION_FAILED",
                    "path": ".".join(str(p) for p in err.get("loc", ())),
                    "message": str(err.get("msg", "")),
                }
                for err in exc.errors()
            ]
            errors = findings
            return {
                "ok": False,
                "spec_hash": "",
                "compiler_version": COMPILER_VERSION,
                "errors": errors,
                "warnings": [],
                "findings": findings,
            }
        findings = [f.to_dict() for f in self._compiler.validate(spec)]
        errors = [f for f in findings if f["severity"] == "error"]
        warnings = [f for f in findings if f["severity"] == "warning"]
        return {
            "ok": not errors,
            "spec_hash": spec_hash(spec),
            "compiler_version": COMPILER_VERSION,
            "errors": errors,
            "warnings": warnings,
            "findings": findings,
        }
