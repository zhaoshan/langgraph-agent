"""Compilation 用例：校验 + 编译 + 指纹/缓存。"""

from __future__ import annotations

from collections import OrderedDict
from typing import Any

from app.contexts.compilation.application.dto import CompileResult, GraphBuildResult
from app.contexts.compilation.application.ports import (
    ModelFactoryPort,
    RetrieverPort,
    SpecGraphBuilderPort,
    ToolRunnerPort,
)
from app.contexts.compilation.domain.findings import Finding, ValidationReport
from app.contexts.compilation.domain.fingerprint import COMPILER_VERSION, spec_hash
from app.contexts.compilation.domain.lint import lint_spec
from app.contexts.compilation.domain.spec import AgentSpec
from app.contexts.compilation.domain.validation import validate_spec
from app.shared.errors import DomainError
from app.shared.logging import log_info, log_warning


class SpecValidationError(DomainError):
    code = "VALIDATION_FAILED"
    http_status = 422


class CompileAgentSpecUseCase:
    """编译 AgentSpec → CompiledStateGraph（含校验、lint、指纹、缓存）。"""

    def __init__(self, builder: SpecGraphBuilderPort, *, max_cache: int = 32) -> None:
        self._builder = builder
        self._max_cache = max_cache
        self._cache: OrderedDict[str, GraphBuildResult] = OrderedDict()

    def validate(self, spec: AgentSpec) -> list[Finding]:
        report = ValidationReport()
        report.extend(validate_spec(spec))
        report.extend(lint_spec(spec))
        return report.findings

    def execute(
        self,
        spec: AgentSpec,
        *,
        model_factory: ModelFactoryPort,
        tool_runner: ToolRunnerPort,
        retriever_port: RetrieverPort,
        checkpointer: Any = None,
        store: Any = None,
    ) -> CompileResult:
        findings = self.validate(spec)
        fp_hash = spec_hash(spec)
        errors = [f for f in findings if f.severity == "error"]
        if errors:
            log_warning("compiler", "spec validation failed", spec_hash=fp_hash[:12], errors=len(errors))
            return CompileResult(
                ok=False,
                spec_hash=fp_hash,
                compiler_version=COMPILER_VERSION,
                findings=findings,
            )

        key = f"{fp_hash}:{COMPILER_VERSION}"
        cached_result = self._cache.get(key)
        if cached_result is not None:
            self._cache.move_to_end(key)
            log_info("compiler", "compile cache hit", spec_hash=fp_hash[:12])
            return CompileResult(
                ok=True,
                spec_hash=fp_hash,
                compiler_version=COMPILER_VERSION,
                findings=findings,
                mermaid=cached_result.mermaid,
                graph=cached_result.graph,
                cached=True,
            )

        built = self._builder.build(
            spec,
            model_factory=model_factory,
            tool_runner=tool_runner,
            retriever_port=retriever_port,
            checkpointer=checkpointer,
            store=store,
        )
        self._cache[key] = built
        while len(self._cache) > self._max_cache:
            self._cache.popitem(last=False)
        log_info("compiler", "compiled agent spec", spec_hash=fp_hash[:12], nodes=len(spec.graph.nodes))
        return CompileResult(
            ok=True,
            spec_hash=fp_hash,
            compiler_version=COMPILER_VERSION,
            findings=findings,
            mermaid=built.mermaid,
            graph=built.graph,
            cached=False,
        )


class ValidateAgentSpecUseCase:
    def __init__(self, compiler: CompileAgentSpecUseCase) -> None:
        self._compiler = compiler

    def execute(self, spec: AgentSpec) -> dict[str, Any]:
        findings = self._compiler.validate(spec)
        errors = [f for f in findings if f.severity == "error"]
        warnings = [f for f in findings if f.severity == "warning"]
        return {
            "ok": not errors,
            "spec_hash": spec_hash(spec),
            "compiler_version": COMPILER_VERSION,
            "errors": [f.to_dict() for f in errors],
            "warnings": [f.to_dict() for f in warnings],
            "findings": [f.to_dict() for f in findings],
        }
