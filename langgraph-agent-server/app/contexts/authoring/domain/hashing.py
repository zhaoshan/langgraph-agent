"""Spec 规范化哈希（与 runtime 指纹口径一致：sort_keys + 紧凑分隔符）。"""

from __future__ import annotations

import hashlib
import json
from typing import Any


def canonical_json(spec: dict[str, Any]) -> str:
    return json.dumps(spec, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)


def spec_hash(spec: dict[str, Any]) -> str:
    return hashlib.sha256(canonical_json(spec).encode("utf-8")).hexdigest()
