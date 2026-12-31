"""ID 生成：带类型前缀的 opaque string。"""

from __future__ import annotations

import uuid

PREFIXES = ("agt", "ver", "spec", "ses", "thr", "run", "dset", "item", "evx", "evr", "req", "aud", "tool", "mcp", "skl", "kcol", "kdoc", "kchk")


def new_id(prefix: str) -> str:
    if prefix not in PREFIXES:
        raise ValueError(f"unknown id prefix: {prefix}")
    return f"{prefix}_{uuid.uuid4().hex[:24]}"
