"""模板渲染（纯函数）。"""

from __future__ import annotations

import re
from typing import Any

from app.shared.messages import last_user_text, message_role, text_of

_VAR_RE = re.compile(r"\{\{\s*([A-Za-z_][\w.]*)\s*\}\}")


def _lookup(values: dict[str, Any], path: str) -> Any:
    cur: Any = values
    for part in path.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return None
    return cur


def render_template(template: str, values: dict[str, Any]) -> str:
    if not template:
        return ""

    def repl(m: re.Match[str]) -> str:
        val = _lookup(values, m.group(1))
        if val is None:
            return m.group(0)
        if isinstance(val, (dict, list)):
            return str(val)
        return str(val)

    return _VAR_RE.sub(repl, template)


__all__ = ["render_template", "text_of", "message_role", "last_user_text"]
