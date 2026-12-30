"""ID 生成：带类型前缀的 opaque string（与 api-contracts 约定一致）。"""

from __future__ import annotations

import uuid

PREFIXES = ("agt", "thr", "run", "int", "inst", "req")


def new_id(prefix: str) -> str:
    if prefix not in PREFIXES:
        raise ValueError(f"unknown id prefix: {prefix}")
    return f"{prefix}_{uuid.uuid4().hex[:24]}"
