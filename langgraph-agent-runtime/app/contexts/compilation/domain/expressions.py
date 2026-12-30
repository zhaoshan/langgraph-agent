"""安全的条件表达式求值（不使用 eval）。

支持：
- 字段路径：`intent`、`state.approval.approved`、`approval.approved`
- 运算符：== != > >= < <= in
- 右侧：带引号字符串、数字、true/false/null、或另一字段路径
- 逻辑组合：` and ` / ` or `（无括号，按 and 优先）
- 裸字段：truthy 判断
- `in`：左侧值 in 右侧列表字面量（如 [a, b]）或字段
"""

from __future__ import annotations

import re
from typing import Any

_MISSING = object()
_STR_RE = re.compile(r"""^(['"])(.*)\1$""")
_NUM_RE = re.compile(r"^-?\d+(?:\.\d+)?$")


def _lookup(path: str, state: dict[str, Any]) -> Any:
    path = path.strip()
    if path.startswith("state."):
        path = path[len("state.") :]
    cur: Any = state
    for part in path.split("."):
        if not part:
            return _MISSING
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return _MISSING
    return cur


def _parse_rhs(raw: str, state: dict[str, Any]) -> Any:
    raw = raw.strip()
    m = _STR_RE.match(raw)
    if m:
        return m.group(2)
    low = raw.lower()
    if low == "true":
        return True
    if low == "false":
        return False
    if low in {"null", "none"}:
        return None
    if _NUM_RE.match(raw):
        return float(raw) if "." in raw else int(raw)
    if raw.startswith("[") and raw.endswith("]"):
        items = [x.strip() for x in raw[1:-1].split(",") if x.strip()]
        return [_parse_rhs(x, state) for x in items]
    v = _lookup(raw, state)
    return None if v is _MISSING else v


def _atomic(expr: str, state: dict[str, Any]) -> bool:
    expr = expr.strip()
    if not expr:
        return False
    # 先匹配二元运算符（按长度优先，避免 == 被 = 截断；>= 与 > 等）
    for op in ("==", "!=", ">=", "<=", ">", "<", " in "):
        if op in expr:
            left_raw, right_raw = expr.split(op, 1)
            left = _lookup(left_raw, state)
            if left is _MISSING:
                left = None
            right = _parse_rhs(right_raw, state)
            try:
                if op == "==":
                    return left == right
                if op == "!=":
                    return left != right
                if op == ">=":
                    return left is not None and left >= right  # type: ignore[operator]
                if op == "<=":
                    return left is not None and left <= right  # type: ignore[operator]
                if op == ">":
                    return left is not None and left > right  # type: ignore[operator]
                if op == "<":
                    return left is not None and left < right  # type: ignore[operator]
                if op == " in ":
                    if isinstance(right, (list, tuple, set, str, dict)):
                        return left in right
                    return False
            except TypeError:
                return False
            return False
    val = _lookup(expr, state)
    return bool(val) if val is not _MISSING else False


def evaluate_condition(expr: str, state: dict[str, Any]) -> bool:
    """对条件表达式求值；解析失败抛 ValueError。"""
    text = expr.strip()
    if not text:
        raise ValueError("empty condition")
    # or 优先级低于 and
    or_parts = re.split(r"\s+or\s+", text)
    for or_part in or_parts:
        and_parts = re.split(r"\s+and\s+", or_part)
        if all(_atomic(p, state) for p in and_parts):
            return True
    return False


def validate_condition_syntax(expr: str) -> str | None:
    """返回错误信息；合法返回 None。"""
    text = expr.strip()
    if not text:
        return "条件表达式为空"
    # 粗校验：二元表达式的左侧必须是合法路径
    for or_part in re.split(r"\s+or\s+", text):
        for and_part in re.split(r"\s+and\s+", or_part):
            p = and_part.strip()
            if not p:
                return "条件表达式存在空子句"
            if any(op in p for op in ("==", "!=", ">=", "<=", ">", "<", " in ")):
                for op in ("==", "!=", ">=", "<=", ">", "<", " in "):
                    if op in p:
                        left, _ = p.split(op, 1)
                        if not re.match(r"^(?:state\.)?[A-Za-z_][\w]*(?:\.[A-Za-z_][\w]*)*$", left.strip()):
                            return f"非法字段路径：{left.strip()!r}"
                        break
            elif not re.match(r"^(?:state\.)?[A-Za-z_][\w]*(?:\.[A-Za-z_][\w]*)*$", p):
                return f"非法表达式：{p!r}"
    return None


def extract_keywords(text: str) -> list[str]:
    """从自然语言规则文本提取匹配关键词（2-gram 中文 + ASCII 单词），用于无 LLM 时的确定性路由。"""
    kws: list[str] = []
    for word in re.findall(r"[A-Za-z][A-Za-z0-9_]{1,}", text):
        kws.append(word.lower())
    for run in re.findall(r"[一-鿿]+", text):
        if len(run) <= 2:
            kws.append(run)
        else:
            kws.extend(run[i : i + 2] for i in range(len(run) - 1))
    # 去重保持顺序
    seen: set[str] = set()
    out: list[str] = []
    for k in kws:
        if k not in seen:
            seen.add(k)
            out.append(k)
    return out
