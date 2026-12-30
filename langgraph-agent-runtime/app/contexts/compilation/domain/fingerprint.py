"""Spec 指纹：canonical JSON → sha256，外加编译器版本。"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from app.contexts.compilation.domain.spec import AgentSpec

COMPILER_VERSION = "1.0.0"


def canonical_json(spec: AgentSpec) -> str:
    data = spec.model_dump(by_alias=True, exclude_none=True)
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)


def spec_hash(spec: AgentSpec) -> str:
    return hashlib.sha256(canonical_json(spec).encode("utf-8")).hexdigest()


def fingerprint(spec: AgentSpec) -> dict[str, Any]:
    return {"spec_hash": spec_hash(spec), "compiler_version": COMPILER_VERSION}
