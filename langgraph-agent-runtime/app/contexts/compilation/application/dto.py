"""Compilation 应用层 DTO。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.contexts.compilation.domain.findings import Finding


@dataclass
class GraphBuildResult:
    graph: Any
    mermaid: str = ""


@dataclass
class CompileResult:
    ok: bool
    spec_hash: str
    compiler_version: str
    findings: list[Finding] = field(default_factory=list)
    mermaid: str = ""
    graph: Any = None
    cached: bool = False

    @property
    def errors(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == "error"]

    @property
    def warnings(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == "warning"]

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "spec_hash": self.spec_hash,
            "compiler_version": self.compiler_version,
            "cached": self.cached,
            "findings": [f.to_dict() for f in self.findings],
            "errors": [f.to_dict() for f in self.errors],
            "warnings": [f.to_dict() for f in self.warnings],
            "mermaid": self.mermaid,
        }
